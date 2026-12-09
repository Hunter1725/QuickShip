"""In-memory Payment persistence ports for isolated application tests."""

from __future__ import annotations

from copy import deepcopy
from types import TracebackType
from typing import Self
from uuid import UUID

from payment_service.application.ports.payment_repository import PaymentRepository
from payment_service.application.ports.unit_of_work import (
    OutgoingEventRepository,
    PaymentUnitOfWork,
    ProcessedMessageRepository,
)
from payment_service.domain.entities.payment import Payment
from payment_service.domain.events import PaymentDomainEvent


class MemoryStore:
    """Shared state behind each in-memory UnitOfWork."""

    def __init__(self) -> None:
        self.payments: dict[UUID, Payment] = {}
        self.order_index: dict[UUID, UUID] = {}
        self.processed: set[tuple[str, UUID]] = set()
        self.events: list[PaymentDomainEvent] = []
        self.audit_records: list[tuple[UUID, str, str]] = []
        self.fail_outbox = False


class MemoryUnitOfWork:
    """UnitOfWork fake that restores its snapshot on errors or missing commit."""

    payments: PaymentRepository
    processed_messages: ProcessedMessageRepository
    outgoing_events: OutgoingEventRepository

    def __init__(self, store: MemoryStore) -> None:
        self._store = store
        self._snapshot: (
            tuple[
                dict[UUID, Payment],
                dict[UUID, UUID],
                set[tuple[str, UUID]],
                list[PaymentDomainEvent],
                list[tuple[UUID, str, str]],
            ]
            | None
        ) = None
        self._committed = False

    def __enter__(self) -> Self:
        self._snapshot = deepcopy(
            (
                self._store.payments,
                self._store.order_index,
                self._store.processed,
                self._store.events,
                self._store.audit_records,
            )
        )
        self._committed = False
        self.payments = MemoryPaymentRepository(self._store)
        self.processed_messages = MemoryProcessedMessageRepository(self._store)
        self.outgoing_events = MemoryOutgoingEventRepository(self._store)
        self.audit_records = MemoryPaymentAuditRepository(self._store)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is not None or not self._committed:
            if self._snapshot is not None:
                (
                    self._store.payments,
                    self._store.order_index,
                    self._store.processed,
                    self._store.events,
                    self._store.audit_records,
                ) = deepcopy(self._snapshot)

    def commit(self) -> None:
        self._committed = True


class MemoryPaymentRepository:
    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def get_by_id(self, payment_id: UUID) -> Payment | None:
        return self._store.payments.get(payment_id)

    def get_by_order_id(self, order_id: UUID) -> Payment | None:
        payment_id = self._store.order_index.get(order_id)
        return self._store.payments.get(payment_id) if payment_id is not None else None

    def add(self, payment: Payment) -> None:
        self._store.payments[payment.id] = payment
        self._store.order_index[payment.order_id] = payment.id

    def save(self, payment: Payment) -> None:
        self.add(payment)


class MemoryProcessedMessageRepository:
    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def contains(self, consumer_name: str, event_id: UUID) -> bool:
        return (consumer_name, event_id) in self._store.processed

    def add(self, consumer_name: str, event_id: UUID, aggregate_id: UUID) -> None:
        del aggregate_id
        self._store.processed.add((consumer_name, event_id))


class MemoryOutgoingEventRepository:
    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def add(
        self,
        events: tuple[PaymentDomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        del correlation_id, causation_id, traceparent
        if self._store.fail_outbox:
            raise RuntimeError("Injected outgoing event persistence failure")
        self._store.events.extend(events)


class MemoryPaymentAuditRepository:
    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def record_refund(self, payment_id: UUID, actor_id: str, reason: str) -> None:
        self._store.audit_records.append((payment_id, actor_id, reason))


class MemoryUnitOfWorkFactory:
    def __init__(self, store: MemoryStore) -> None:
        self.store = store

    def __call__(self) -> PaymentUnitOfWork:
        return MemoryUnitOfWork(self.store)
