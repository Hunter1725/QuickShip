"""Unit tests for Ordering value objects."""

from decimal import Decimal

import pytest

from quickship.ordering.domain import Address, Money, OrderNumber, Quantity
from quickship.ordering.domain.errors import (
    CurrencyMismatchError,
    InvalidAddressError,
    InvalidMoneyError,
    InvalidQuantityError,
)


def test_money_equality_and_arithmetic() -> None:
    first = Money(Decimal("4.20"), "usd")
    second = Money(Decimal("1.3"), "USD")

    assert first == Money(Decimal("4.2"), "USD")
    assert first.currency == "USD"
    assert first + second == Money(Decimal("5.50"), "USD")
    assert first - second == Money(Decimal("2.90"), "USD")
    assert second * 3 == Money(Decimal("3.9"), "USD")


def test_money_arithmetic_rejects_currency_mismatch() -> None:
    usd = Money(Decimal("1"), "USD")
    eur = Money(Decimal("1"), "EUR")

    with pytest.raises(CurrencyMismatchError):
        _ = usd + eur

    with pytest.raises(CurrencyMismatchError):
        _ = usd - eur


@pytest.mark.parametrize("amount", [Decimal("-0.01"), Decimal("NaN"), Decimal("Infinity")])
def test_money_rejects_negative_or_non_finite_amounts(amount: Decimal) -> None:
    with pytest.raises(InvalidMoneyError):
        Money(amount, "USD")


def test_money_requires_decimal_amount() -> None:
    with pytest.raises(TypeError):
        Money(2.5, "USD")  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [0, -1])
def test_quantity_must_be_greater_than_zero(value: int) -> None:
    with pytest.raises(InvalidQuantityError):
        Quantity(value)


def test_quantity_rejects_bool_even_though_bool_is_an_int() -> None:
    with pytest.raises(InvalidQuantityError):
        Quantity(True)


def test_address_normalizes_postal_fields_and_country_code() -> None:
    address = Address(
        recipient_name="  Morgan Lee ",
        line1="  42 Market Street ",
        city=" Portland ",
        postal_code=" 97201 ",
        country_code="us",
    )

    assert address.recipient_name == "Morgan Lee"
    assert address.line1 == "42 Market Street"
    assert address.city == "Portland"
    assert address.postal_code == "97201"
    assert address.country_code == "US"


def test_address_rejects_blank_required_fields() -> None:
    with pytest.raises(InvalidAddressError):
        Address("Morgan Lee", " ", "Portland", "97201", "US")


def test_order_number_uses_a_uuid_backed_printable_format() -> None:
    first = OrderNumber.generate()
    second = OrderNumber.generate()

    assert first != second
    assert str(first).startswith("QS-")
    assert len(str(first)) == 35
