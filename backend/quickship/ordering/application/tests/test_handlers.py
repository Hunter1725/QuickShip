"""In-memory tests for Ordering command and query handlers."""

from decimal import Decimal
from uuid import uuid4

import pytest

from quickship.ordering.application.commands import (
    AddOrderItemCommand,
    CancelOrderCommand,
    CreateOrderCommand,
    RemoveOrderItemCommand,
    SubmitOrderCommand,
)
from quickship.ordering.application.dto import (
    AddressInput,
    AddressReadRecord,
    CatalogProductSnapshot,
    MoneyDTO,
    OrderItemReadRecord,
    OrderReadRecord,
)
from quickship.ordering.application.exceptions import (
    ApplicationRuleViolationError,
    CatalogProductNotFoundError,
    OrderNotFoundError,
)
from quickship.ordering.application.handlers import (
    AddOrderItemHandler,
    CancelOrderHandler,
    CreateOrderHandler,
    GetOrderHandler,
    RemoveOrderItemHandler,
    SubmitOrderHandler,
)
from quickship.ordering.application.handlers.list_orders import ListOrdersHandler
from quickship.ordering.application.queries import GetOrderQuery
from quickship.ordering.application.queries.list_orders import ListOrdersQuery
from quickship.ordering.application.tests.fakes import (
    InMemoryCatalogReader,
    InMemoryEventCollector,
    InMemoryOrderReadRepository,
    InMemoryOrderRepository,
    InMemoryUnitOfWork,
)
from quickship.ordering.domain import (
    Address,
    Money,
    Order,
    OrderCancelled,
    OrderStatus,
    OrderSubmitted,
)
from quickship.ordering.domain.errors import EmptyOrderError


def test_create_order_commits_and_stores_a_draft_order(
    order_repository: InMemoryOrderRepository,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    command = CreateOrderCommand(
        customer_id=uuid4(),
        shipping_address=AddressInput(
            recipient_name="Taylor Park",
            line1="15 Pine Road",
            city="Denver",
            postal_code="80202",
            country_code="us",
        ),
        currency="USD",
    )

    order_id = CreateOrderHandler(unit_of_work).handle(command)

    order = order_repository.get_by_id(order_id)
    assert order is not None
    assert order.status is OrderStatus.DRAFT
    assert order.customer_id == command.customer_id
    assert order.shipping_address.country_code == "US"
    assert unit_of_work.commit_count == 1
    assert unit_of_work.rollback_count == 0


def test_add_order_item_uses_a_catalog_product_snapshot(
    draft_order: Order,
    order_repository: InMemoryOrderRepository,
    catalog_reader: InMemoryCatalogReader,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    order_repository.add(draft_order)
    product_id = uuid4()
    catalog_reader.products[product_id] = CatalogProductSnapshot(
        product_id=product_id,
        name="Wool blanket",
        unit_price=Decimal("89.50"),
        currency="USD",
    )

    AddOrderItemHandler(unit_of_work, catalog_reader).handle(
        AddOrderItemCommand(order_id=draft_order.id, product_id=product_id, quantity=2)
    )

    updated_order = order_repository.get_by_id(draft_order.id)
    assert updated_order is not None
    added_item = next(item for item in updated_order.items if item.product_id == product_id)
    assert added_item.product_name == "Wool blanket"
    assert added_item.unit_price == Money(Decimal("89.50"), "USD")
    assert added_item.quantity.value == 2
    assert unit_of_work.commit_count == 1


def test_add_order_item_raises_when_catalog_product_is_missing(
    catalog_reader: InMemoryCatalogReader,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    command = AddOrderItemCommand(order_id=uuid4(), product_id=uuid4(), quantity=1)

    with pytest.raises(CatalogProductNotFoundError):
        AddOrderItemHandler(unit_of_work, catalog_reader).handle(command)

    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 0


def test_remove_order_item_saves_the_updated_aggregate(
    draft_order: Order,
    order_repository: InMemoryOrderRepository,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    removed_product_id = draft_order.items[0].product_id
    order_repository.add(draft_order)

    RemoveOrderItemHandler(unit_of_work).handle(
        RemoveOrderItemCommand(order_id=draft_order.id, product_id=removed_product_id)
    )

    updated_order = order_repository.get_by_id(draft_order.id)
    assert updated_order is not None
    assert all(item.product_id != removed_product_id for item in updated_order.items)
    assert unit_of_work.commit_count == 1


def test_submit_order_commits_and_collects_domain_events(
    draft_order: Order,
    order_repository: InMemoryOrderRepository,
    event_collector: InMemoryEventCollector,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    order_repository.add(draft_order)

    SubmitOrderHandler(unit_of_work).handle(SubmitOrderCommand(order_id=draft_order.id))

    saved_order = order_repository.get_by_id(draft_order.id)
    assert saved_order is not None
    assert saved_order.status is OrderStatus.PENDING_PAYMENT
    assert len(event_collector.events) == 1
    assert isinstance(event_collector.events[0], OrderSubmitted)
    assert event_collector.events[0].aggregate_id == draft_order.id
    assert unit_of_work.commit_count == 1


def test_submit_empty_order_maps_domain_error_and_rolls_back(
    order_repository: InMemoryOrderRepository,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    empty_order = Order.create(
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
    order_repository.add(empty_order)

    with pytest.raises(ApplicationRuleViolationError) as raised:
        SubmitOrderHandler(unit_of_work).handle(SubmitOrderCommand(order_id=empty_order.id))

    assert isinstance(raised.value.domain_error, EmptyOrderError)
    assert isinstance(raised.value.__cause__, EmptyOrderError)
    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 1
    restored_order = order_repository.get_by_id(empty_order.id)
    assert restored_order is not None
    assert restored_order.status is OrderStatus.DRAFT


def test_cancel_order_collects_cancellation_event(
    draft_order: Order,
    order_repository: InMemoryOrderRepository,
    event_collector: InMemoryEventCollector,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    order_repository.add(draft_order)

    CancelOrderHandler(unit_of_work).handle(
        CancelOrderCommand(order_id=draft_order.id, reason="Customer request")
    )

    cancelled_order = order_repository.get_by_id(draft_order.id)
    assert cancelled_order is not None
    assert cancelled_order.status is OrderStatus.CANCELLED
    assert isinstance(event_collector.events[0], OrderCancelled)
    assert event_collector.events[0].reason == "Customer request"
    assert unit_of_work.commit_count == 1


def test_transaction_rolls_back_order_and_events_when_commit_fails(
    draft_order: Order,
    order_repository: InMemoryOrderRepository,
    event_collector: InMemoryEventCollector,
    unit_of_work: InMemoryUnitOfWork,
) -> None:
    order_repository.add(draft_order)
    unit_of_work.fail_commit = True

    with pytest.raises(RuntimeError, match="Simulated commit failure"):
        SubmitOrderHandler(unit_of_work).handle(SubmitOrderCommand(order_id=draft_order.id))

    restored_order = order_repository.get_by_id(draft_order.id)
    assert restored_order is not None
    assert restored_order.status is OrderStatus.DRAFT
    assert event_collector.events == []
    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 1


def test_get_order_maps_read_record_to_explicit_read_dto() -> None:
    read_repository = InMemoryOrderReadRepository()
    order_id = uuid4()
    customer_id = uuid4()
    product_id = uuid4()
    item_id = uuid4()
    read_repository.records[order_id] = OrderReadRecord(
        order_id=order_id,
        order_number="QS-EXAMPLE",
        customer_id=customer_id,
        shipping_address=AddressReadRecord(
            recipient_name="Avery Chen",
            line1="2 Lake Avenue",
            city="Madison",
            postal_code="53703",
            country_code="US",
        ),
        currency="USD",
        status="PENDING_PAYMENT",
        items=(
            OrderItemReadRecord(
                item_id=item_id,
                product_id=product_id,
                product_name="Travel mug",
                unit_price=Decimal("14.25"),
                quantity=2,
            ),
        ),
        subtotal=Decimal("28.50"),
    )

    result = GetOrderHandler(read_repository).handle(GetOrderQuery(order_id=order_id))

    assert result.order_id == order_id
    assert result.order_number == "QS-EXAMPLE"
    assert result.customer_id == customer_id
    assert result.shipping_address.city == "Madison"
    assert result.status == "PENDING_PAYMENT"
    assert result.items[0].unit_price == MoneyDTO(Decimal("14.25"), "USD")
    assert result.items[0].subtotal == MoneyDTO(Decimal("28.50"), "USD")
    assert result.subtotal == MoneyDTO(Decimal("28.50"), "USD")


def test_get_order_raises_application_not_found_error() -> None:
    with pytest.raises(OrderNotFoundError):
        GetOrderHandler(InMemoryOrderReadRepository()).handle(GetOrderQuery(order_id=uuid4()))


def test_list_orders_returns_bounded_read_dtos() -> None:
    repository = InMemoryOrderReadRepository()
    order_id = uuid4()
    repository.records[order_id] = OrderReadRecord(
        order_id=order_id,
        order_number="QS-LIST-1",
        customer_id=uuid4(),
        shipping_address=AddressReadRecord(
            recipient_name="Jordan Lee",
            line1="8 Harbor Way",
            city="Seattle",
            postal_code="98101",
            country_code="US",
        ),
        currency="USD",
        status="DRAFT",
        items=(),
        subtotal=Decimal("0"),
    )

    results = ListOrdersHandler(repository).handle(ListOrdersQuery(limit=1))

    assert len(results) == 1
    assert results[0].order_id == order_id
    assert results[0].items == ()
    with pytest.raises(ValueError, match="between 1 and 100"):
        ListOrdersHandler(repository).handle(ListOrdersQuery(limit=101))
