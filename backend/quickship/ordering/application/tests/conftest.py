"""Fixtures for pure Ordering application tests."""

from decimal import Decimal
from uuid import uuid4

import pytest

from quickship.ordering.application.tests.fakes import (
    InMemoryCatalogReader,
    InMemoryEventCollector,
    InMemoryOrderRepository,
    InMemoryUnitOfWork,
)
from quickship.ordering.domain import Address, Money, Order, Quantity


@pytest.fixture
def order_repository() -> InMemoryOrderRepository:
    return InMemoryOrderRepository()


@pytest.fixture
def event_collector() -> InMemoryEventCollector:
    return InMemoryEventCollector()


@pytest.fixture
def unit_of_work(
    order_repository: InMemoryOrderRepository,
    event_collector: InMemoryEventCollector,
) -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork(order_repository, event_collector)


@pytest.fixture
def catalog_reader() -> InMemoryCatalogReader:
    return InMemoryCatalogReader()


@pytest.fixture
def draft_order() -> Order:
    order = Order.create(
        customer_id=uuid4(),
        shipping_address=Address(
            recipient_name="Jamie Rivera",
            line1="8 Cedar Lane",
            city="Austin",
            postal_code="78701",
            country_code="US",
        ),
        currency="USD",
    )
    order.add_item(
        product_id=uuid4(),
        product_name="Desk lamp",
        unit_price=Money(Decimal("24.95"), "USD"),
        quantity=Quantity(1),
    )
    return order
