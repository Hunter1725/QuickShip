"""Command for removing a product line from an order."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RemoveOrderItemCommand:
    """Immutable order and product identifiers for a removal request."""

    order_id: UUID
    product_id: UUID
