"""Command for submitting an order."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SubmitOrderCommand:
    """Immutable identifier for the order being submitted."""

    order_id: UUID
