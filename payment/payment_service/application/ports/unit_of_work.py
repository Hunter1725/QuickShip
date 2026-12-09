"""Payment UnitOfWork and local persistence ports."""

from types import TracebackType
from typing import Protocol, Self
from uuid import UUID

from payment_service.domain.events import PaymentDomainEvent

from .payment_repository import PaymentRepository


class ProcessedMessageRepository(Protocol):
    """Deduplication keys for at-least-once message delivery."""

    def contains(self, consumer_name: str, event_id: UUID) -> bool: ...

    def add(self, consumer_name: str, event_id: UUID, aggregate_id: UUID) -> None: ...


class OutgoingEventRepository(Protocol):
    """Transactional persistence for Payment integration events."""

    def add(
        self,
        events: tuple[PaymentDomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None: ...


class PaymentAuditRepository(Protocol):
    """Append security audit records in the same Payment transaction."""

    def record_refund(self, payment_id: UUID, actor_id: str, reason: str) -> None: ...


class PaymentUnitOfWork(Protocol):
    """Atomic boundary for Payment, deduplication, and outgoing events."""

    payments: PaymentRepository
    processed_messages: ProcessedMessageRepository
    outgoing_events: OutgoingEventRepository
    audit_records: PaymentAuditRepository

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...
