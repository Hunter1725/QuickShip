"""Immutable order-line entity owned by the Order aggregate."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from ..errors import InvalidOrderItemError
from ..value_objects.money import Money
from ..value_objects.quantity import Quantity


@dataclass(frozen=True, slots=True, eq=False)
class OrderItem:
    """A product snapshot and quantity captured inside an order."""

    id: UUID
    product_id: UUID
    product_name: str
    unit_price: Money
    quantity: Quantity

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.product_id, UUID):
            raise TypeError("OrderItem and product identifiers must be UUIDs")
        if not isinstance(self.unit_price, Money):
            raise TypeError("unit_price must be Money")
        if not isinstance(self.quantity, Quantity):
            raise TypeError("quantity must be Quantity")
        if not isinstance(self.product_name, str) or not self.product_name.strip():
            raise InvalidOrderItemError("Product name cannot be blank")
        object.__setattr__(self, "product_name", self.product_name.strip())

    @property
    def subtotal(self) -> Money:
        """Return unit price multiplied by the line quantity."""
        return self.unit_price * self.quantity.value

    def with_quantity(self, quantity: Quantity) -> OrderItem:
        """Return the same line identity with a replacement quantity."""
        return OrderItem(
            id=self.id,
            product_id=self.product_id,
            product_name=self.product_name,
            unit_price=self.unit_price,
            quantity=quantity,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, OrderItem) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
