"""Shared fixtures for Ordering domain tests."""

from uuid import uuid4

import pytest

from quickship.ordering.domain import Address, Order


@pytest.fixture
def delivery_address() -> Address:
    return Address(
        recipient_name="Morgan Lee",
        line1="42 Market Street",
        city="Portland",
        postal_code="97201",
        country_code="us",
        region="OR",
    )


@pytest.fixture
def draft_order(delivery_address: Address) -> Order:
    return Order.create(
        customer_id=uuid4(),
        shipping_address=delivery_address,
        currency="USD",
    )
