"""Immutable events emitted by Payment aggregate transitions."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_reference import ProviderReference


@dataclass(frozen=True, slots=True)
class PaymentDomainEvent:
    """Metadata common to all Payment events."""

    event_id: UUID
    aggregate_id: UUID
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID) or not isinstance(self.aggregate_id, UUID):
            raise TypeError("Payment event identifiers must be UUIDs")
        if not isinstance(self.occurred_at, datetime):
            raise TypeError("Payment event occurred_at must be a datetime")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Payment event timestamps must be timezone-aware")
        object.__setattr__(self, "occurred_at", self.occurred_at.astimezone(UTC))


@dataclass(frozen=True, slots=True)
class PaymentAuthorized(PaymentDomainEvent):
    """An Order payment was authorized."""

    payment_id: UUID
    order_id: UUID
    amount: PaymentAmount
    provider_reference: ProviderReference


@dataclass(frozen=True, slots=True)
class PaymentRejected(PaymentDomainEvent):
    """An Order payment authorization was rejected."""

    payment_id: UUID
    order_id: UUID
    amount: PaymentAmount
    provider_reference: ProviderReference
    reason: str


@dataclass(frozen=True, slots=True)
class PaymentRefunded(PaymentDomainEvent):
    """An authorized payment was refunded."""

    payment_id: UUID
    order_id: UUID
    amount: PaymentAmount
    provider_reference: ProviderReference
    refund_reference: ProviderReference
