"""Deterministic shipping-fee policy used when preparing an order quote."""

from dataclasses import dataclass

from ..entities.order import Order
from ..errors import CurrencyMismatchError
from ..value_objects.money import Money


@dataclass(frozen=True, slots=True)
class ShippingFeeCalculator:
    """Calculate a base fee plus a configured charge per ordered unit."""

    base_fee: Money
    per_unit_fee: Money

    def __post_init__(self) -> None:
        if self.base_fee.currency != self.per_unit_fee.currency:
            raise CurrencyMismatchError("Shipping fee rates must use the same currency")

    def calculate(self, order: Order) -> Money:
        """Return zero for an empty order, otherwise apply the configured rate."""
        if order.currency != self.base_fee.currency:
            raise CurrencyMismatchError(
                f"Order uses {order.currency}; shipping rate uses {self.base_fee.currency}"
            )
        if order.total_quantity == 0:
            return Money.zero(order.currency)
        return self.base_fee + self.per_unit_fee * order.total_quantity
