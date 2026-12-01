"""Unit tests for the ordering shipping-fee policy."""

from decimal import Decimal
from uuid import uuid4

import pytest

from quickship.ordering.domain import Money, Order, Quantity
from quickship.ordering.domain.errors import CurrencyMismatchError
from quickship.ordering.domain.services import ShippingFeeCalculator


def test_shipping_fee_is_base_plus_per_ordered_unit(draft_order: Order) -> None:
    draft_order.add_item(
        product_id=uuid4(),
        product_name="Notebook",
        unit_price=Money(Decimal("8.00"), "USD"),
        quantity=Quantity(3),
    )
    calculator = ShippingFeeCalculator(
        base_fee=Money(Decimal("5.00"), "USD"),
        per_unit_fee=Money(Decimal("1.25"), "USD"),
    )

    assert calculator.calculate(draft_order) == Money(Decimal("8.75"), "USD")


def test_empty_order_has_no_shipping_fee(draft_order: Order) -> None:
    calculator = ShippingFeeCalculator(
        base_fee=Money(Decimal("5.00"), "USD"),
        per_unit_fee=Money(Decimal("1.25"), "USD"),
    )

    assert calculator.calculate(draft_order) == Money.zero("USD")


def test_shipping_fee_requires_matching_rate_currencies(draft_order: Order) -> None:
    with pytest.raises(CurrencyMismatchError):
        ShippingFeeCalculator(
            base_fee=Money(Decimal("5.00"), "USD"),
            per_unit_fee=Money(Decimal("1.25"), "EUR"),
        )

    calculator = ShippingFeeCalculator(
        base_fee=Money(Decimal("5.00"), "EUR"),
        per_unit_fee=Money(Decimal("1.25"), "EUR"),
    )
    with pytest.raises(CurrencyMismatchError):
        calculator.calculate(draft_order)
