"""Command for adding a catalog product to an order."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AddOrderItemCommand:
    """Immutable identifiers and requested quantity for an order line."""

    order_id: UUID
    product_id: UUID
    quantity: int
