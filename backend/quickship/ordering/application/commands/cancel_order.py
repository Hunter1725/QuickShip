"""Command for cancelling an order."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CancelOrderCommand:
    """Immutable order identifier and reason for cancellation."""

    order_id: UUID
    reason: str
