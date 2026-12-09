"""PostgreSQL-backed Payment UnitOfWork."""

from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from payment_service.application.exceptions import ConcurrentPaymentWriteError
from payment_service.application.ports.payment_repository import PaymentRepository
from payment_service.application.ports.unit_of_work import (
    OutgoingEventRepository,
    PaymentAuditRepository,
    ProcessedMessageRepository,
)
from payment_service.infrastructure.persistence.repositories import (
    SqlAlchemyOutgoingEventRepository,
    SqlAlchemyPaymentAuditRepository,
    SqlAlchemyPaymentRepository,
    SqlAlchemyProcessedMessageRepository,
)


class SqlAlchemyPaymentUnitOfWork:
    """Commit Payment, processed-message, and outgoing-event writes atomically."""

    payments: PaymentRepository
    processed_messages: ProcessedMessageRepository
    outgoing_events: OutgoingEventRepository
    audit_records: PaymentAuditRepository

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._committed = False

    def __enter__(self) -> Self:
        self._session = self._session_factory()
        self._committed = False
        self.payments = SqlAlchemyPaymentRepository(self._session)
        self.processed_messages = SqlAlchemyProcessedMessageRepository(self._session)
        self.outgoing_events = SqlAlchemyOutgoingEventRepository(self._session)
        self.audit_records = SqlAlchemyPaymentAuditRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        if exc_type is not None or not self._committed:
            self._session.rollback()
        self._session.close()
        self._session = None

    def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("UnitOfWork must be entered before commit")
        try:
            self._session.commit()
            self._committed = True
        except IntegrityError as error:
            self._session.rollback()
            raise ConcurrentPaymentWriteError(
                "A duplicate Payment or consumer/event record was committed concurrently"
            ) from error


def unit_of_work_factory() -> SqlAlchemyPaymentUnitOfWork:
    """Create a UnitOfWork using the configured Payment database session factory."""
    from payment_service.infrastructure.persistence.session import get_session_factory

    return SqlAlchemyPaymentUnitOfWork(get_session_factory())
