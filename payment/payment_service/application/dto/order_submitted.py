"""Consumer-facing representation of Ordering's OrderSubmitted envelope."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from payment_service.domain.value_objects.payment_amount import PaymentAmount


@dataclass(frozen=True, slots=True)
class OrderSubmittedMessage:
    """Minimal immutable event contract consumed by Payment."""

    event_id: UUID
    aggregate_id: UUID
    occurred_at: datetime
    order_number: str
    amount: PaymentAmount
    correlation_id: UUID | None = None
    traceparent: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID) or not isinstance(self.aggregate_id, UUID):
            raise TypeError("OrderSubmitted identifiers must be UUIDs")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("OrderSubmitted occurred_at must be timezone-aware")
        if not isinstance(self.amount, PaymentAmount):
            raise TypeError("amount must be a PaymentAmount")
        if not isinstance(self.order_number, str) or not self.order_number.strip():
            raise ValueError("order_number must be non-empty")
        object.__setattr__(self, "occurred_at", self.occurred_at.astimezone(UTC))
        object.__setattr__(self, "order_number", self.order_number.strip())
        if self.correlation_id is None:
            object.__setattr__(self, "correlation_id", self.aggregate_id)
