"""Payment PostgreSQL integration tests; run against the Payment database only."""

from __future__ import annotations

from uuid import UUID

import pytest
from payment_service.application.handlers.process_order_submitted import ProcessOrderSubmitted
from payment_service.domain.events import PaymentDomainEvent
from payment_service.infrastructure.persistence.models import (
    OutgoingEventRecord,
    PaymentBase,
    PaymentRecord,
    ProcessedMessageRecord,
)
from payment_service.infrastructure.persistence.session import get_engine, get_session_factory
from payment_service.infrastructure.persistence.unit_of_work import (
    SqlAlchemyPaymentUnitOfWork,
    unit_of_work_factory,
)
from payment_service.infrastructure.providers.fake_provider import FakePaymentProvider
from sqlalchemy import func, select, text

from tests.helpers import order_submitted


@pytest.fixture(scope="module", autouse=True)
def ensure_payment_schema() -> None:
    PaymentBase.metadata.create_all(bind=get_engine())


def test_payment_database_is_independent_from_ordering_tables() -> None:
    engine = get_engine()
    with engine.connect() as connection:
        database_name = connection.scalar(text("SELECT current_database()"))
        ordering_tables = {
            "orders": connection.scalar(text("SELECT to_regclass('public.orders')")),
            "order_items": connection.scalar(text("SELECT to_regclass('public.order_items')")),
            "outbox_messages": connection.scalar(
                text("SELECT to_regclass('public.outbox_messages')")
            ),
        }
        payment_tables = {
            "payments": connection.scalar(text("SELECT to_regclass('public.payments')")),
            "processed_messages": connection.scalar(
                text("SELECT to_regclass('public.processed_messages')")
            ),
            "outgoing_events": connection.scalar(
                text("SELECT to_regclass('public.outgoing_events')")
            ),
        }

    assert database_name == engine.url.database
    assert all(table is None for table in ordering_tables.values())
    assert all(table is not None for table in payment_tables.values())


def test_duplicate_order_submitted_persists_one_payment_processed_key_and_event() -> None:
    message = order_submitted()
    handler = ProcessOrderSubmitted(unit_of_work_factory, FakePaymentProvider())

    first = handler.handle(message)
    second = handler.handle(message)

    assert first.payment_id == second.payment_id
    with get_engine().connect() as connection:
        assert (
            connection.scalar(
                select(func.count())
                .select_from(PaymentRecord)
                .where(PaymentRecord.order_id == message.aggregate_id)
            )
            == 1
        )
        assert (
            connection.scalar(
                select(func.count())
                .select_from(ProcessedMessageRecord)
                .where(ProcessedMessageRecord.event_id == message.event_id)
            )
            == 1
        )
        assert (
            connection.scalar(
                select(func.count())
                .select_from(OutgoingEventRecord)
                .where(OutgoingEventRecord.aggregate_id == first.payment_id)
            )
            == 1
        )


def test_payment_processed_key_and_outgoing_event_roll_back_with_payment_write() -> None:
    message = order_submitted()

    class FailingOutgoingEvents:
        def add(
            self,
            events: tuple[PaymentDomainEvent, ...],
            *,
            correlation_id: UUID | None = None,
            causation_id: UUID | None = None,
            traceparent: str | None = None,
        ) -> None:
            del events, correlation_id, causation_id, traceparent
            raise RuntimeError("Injected Payment outbox failure")

    class FailingOutboxUnitOfWork(SqlAlchemyPaymentUnitOfWork):
        def __enter__(self) -> FailingOutboxUnitOfWork:
            unit_of_work = super().__enter__()
            self.outgoing_events = FailingOutgoingEvents()
            return unit_of_work

    def factory() -> FailingOutboxUnitOfWork:
        return FailingOutboxUnitOfWork(get_session_factory())

    handler = ProcessOrderSubmitted(factory, FakePaymentProvider())

    with pytest.raises(RuntimeError, match="Injected Payment outbox failure"):
        handler.handle(message)

    with get_engine().connect() as connection:
        assert (
            connection.scalar(
                select(func.count())
                .select_from(PaymentRecord)
                .where(PaymentRecord.order_id == message.aggregate_id)
            )
            == 0
        )
        assert (
            connection.scalar(
                select(func.count())
                .select_from(ProcessedMessageRecord)
                .where(ProcessedMessageRecord.event_id == message.event_id)
            )
            == 0
        )
        assert (
            connection.scalar(
                select(func.count())
                .select_from(OutgoingEventRecord)
                .where(OutgoingEventRecord.aggregate_id == message.aggregate_id)
            )
            == 0
        )
