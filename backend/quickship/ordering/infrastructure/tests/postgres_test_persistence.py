"""PostgreSQL integration coverage for repositories, UnitOfWork, and outbox."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from django.core.cache import cache
from django.db import close_old_connections, connections, transaction

from quickship.ordering.application.dto.order_read_dto import OrderReadRecord
from quickship.ordering.domain.entities.order import Order
from quickship.ordering.domain.entities.order_item import OrderItem
from quickship.ordering.domain.events.order_events import OrderSubmitted
from quickship.ordering.domain.value_objects.address import Address
from quickship.ordering.domain.value_objects.money import Money
from quickship.ordering.domain.value_objects.quantity import Quantity
from quickship.ordering.infrastructure.adapters.exceptions import OptimisticLockError
from quickship.ordering.infrastructure.adapters.order_read_cache import (
    DjangoOrderReadCache,
)
from quickship.ordering.infrastructure.adapters.order_read_repository import (
    DjangoOrderReadRepository,
)
from quickship.ordering.infrastructure.adapters.order_repository import DjangoOrderRepository
from quickship.ordering.infrastructure.adapters.outbox_repository import DjangoOutboxRepository
from quickship.ordering.infrastructure.adapters.unit_of_work import PostgresUnitOfWork
from quickship.ordering.infrastructure.django.models import (
    OrderItemRecord,
    OrderRecord,
    OutboxMessageRecord,
)

pytestmark = pytest.mark.django_db(transaction=True)

ADDRESS = Address(
    recipient_name="Mina Nguyen",
    line1="12 Tran Hung Dao",
    line2="Apartment 4",
    city="Da Nang",
    region="Da Nang",
    postal_code="550000",
    country_code="vn",
)


def _new_order(*, item_count: int = 1) -> Order:
    order = Order.create(uuid4(), ADDRESS, "usd")
    for index in range(item_count):
        order.add_item(
            product_id=uuid4(),
            product_name=f"Product {index + 1}",
            unit_price=Money(Decimal("12.340000000001"), "USD"),
            quantity=Quantity(index + 1),
        )
    return order


def _persist(order: Order) -> None:
    with PostgresUnitOfWork() as unit_of_work:
        unit_of_work.orders.add(order)
        unit_of_work.commit()


def _event_for(order_id: UUID, order_number: object) -> OrderSubmitted:
    from quickship.ordering.domain.value_objects.order_number import OrderNumber

    assert isinstance(order_number, OrderNumber)
    return OrderSubmitted(
        event_id=uuid4(),
        aggregate_id=order_id,
        occurred_at=datetime.now(UTC),
        order_number=order_number,
        subtotal=Money(Decimal("1.25"), "USD"),
        item_count=1,
        total_quantity=1,
    )


def test_save_and_reload_maps_order_items_and_value_objects() -> None:
    order = _new_order(item_count=2)
    _persist(order)

    with PostgresUnitOfWork() as unit_of_work:
        restored = unit_of_work.orders.get_by_id(order.id)

    assert isinstance(restored, Order)
    assert restored.id == order.id
    assert restored.customer_id == order.customer_id
    assert restored.order_number == order.order_number
    assert restored.status == order.status
    assert restored.currency == "USD"
    assert restored.subtotal.amount == Decimal("37.020000000003")
    assert restored.shipping_address == ADDRESS
    assert len(restored.items) == 2
    assert all(isinstance(item, OrderItem) for item in restored.items)
    assert {item.id for item in restored.items} == {item.id for item in order.items}
    assert {item.quantity.value for item in restored.items} == {1, 2}
    assert OrderRecord.objects.get(pk=order.id).version == 0
    assert OrderItemRecord.objects.filter(order_id=order.id).count() == 2


def test_optimistic_lock_rejects_stale_aggregate_write() -> None:
    order = _new_order()
    _persist(order)
    stale_repository = DjangoOrderRepository()
    with transaction.atomic():
        stale_order = stale_repository.get_by_id(order.id)
    assert stale_order is not None

    with PostgresUnitOfWork() as unit_of_work:
        current_order = unit_of_work.orders.get_by_id(order.id)
        assert current_order is not None
        current_order.add_item(uuid4(), "Another item", Money(Decimal("2.00"), "USD"), Quantity(1))
        unit_of_work.orders.save(current_order)
        unit_of_work.commit()

    stale_order.add_item(uuid4(), "Stale item", Money(Decimal("3.00"), "USD"), Quantity(1))
    with pytest.raises(OptimisticLockError):
        with transaction.atomic():
            stale_repository.save(stale_order)

    assert OrderRecord.objects.get(pk=order.id).version == 1
    assert OrderItemRecord.objects.filter(order_id=order.id).count() == 2


def test_order_and_outbox_event_are_written_atomically() -> None:
    order = _new_order()
    with PostgresUnitOfWork() as unit_of_work:
        unit_of_work.orders.add(order)
        order.submit()
        unit_of_work.orders.save(order)
        events = order.pull_domain_events()
        unit_of_work.event_collector.collect(events)
        unit_of_work.commit()

    persisted_order = OrderRecord.objects.get(pk=order.id)
    message = OutboxMessageRecord.objects.get(aggregate_id=order.id)
    assert persisted_order.status == "PENDING_PAYMENT"
    assert persisted_order.version == 1
    assert message.id == events[0].event_id
    assert message.event_type == "ordering.order_submitted.v1"
    assert message.payload["event_id"] == str(events[0].event_id)
    assert message.payload["data"]["subtotal"]["amount"] == "12.340000000001"


def test_order_write_rolls_back_when_outbox_staging_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order = _new_order()

    def fail_add(
        self: DjangoOutboxRepository,
        event: object,
        **metadata: object,
    ) -> None:
        raise RuntimeError("simulated outbox failure")

    monkeypatch.setattr(DjangoOutboxRepository, "add", fail_add)
    with pytest.raises(RuntimeError, match="simulated outbox failure"):
        with PostgresUnitOfWork() as unit_of_work:
            unit_of_work.orders.add(order)
            order.submit()
            unit_of_work.orders.save(order)
            unit_of_work.event_collector.collect(order.pull_domain_events())
            unit_of_work.commit()

    assert not OrderRecord.objects.filter(pk=order.id).exists()
    assert not OrderItemRecord.objects.filter(order_id=order.id).exists()
    assert not OutboxMessageRecord.objects.filter(aggregate_id=order.id).exists()


def test_two_workers_claim_distinct_rows_with_skip_locked() -> None:
    events = [_event_for(uuid4(), _new_order().order_number) for _ in range(2)]
    with transaction.atomic():
        repository = DjangoOutboxRepository()
        for event in events:
            repository.add(event)

    barrier = Barrier(2)

    def claim_one() -> list[UUID]:
        close_old_connections()
        try:
            with transaction.atomic():
                claimed = DjangoOutboxRepository().get_unpublished_batch(1)
                identifiers = [row.id for row in claimed]
                barrier.wait(timeout=10)
                return identifiers
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: claim_one(), range(2)))

    assert all(len(batch) == 1 for batch in results)
    claimed_ids = [message_id for batch in results for message_id in batch]
    assert len(set(claimed_ids)) == 2
    assert set(claimed_ids) == {event.event_id for event in events}


def test_outbox_mark_published_and_failed() -> None:
    order = _new_order()
    first_event = _event_for(order.id, order.order_number)
    second_event = _event_for(order.id, order.order_number)
    with transaction.atomic():
        repository = DjangoOutboxRepository()
        repository.add(first_event)
        repository.add(second_event)

    published_at = datetime.now(UTC)
    with transaction.atomic():
        repository = DjangoOutboxRepository()
        repository.mark_published(first_event.event_id, published_at)
        repository.mark_failed(second_event.event_id, "temporary broker error")

    published = OutboxMessageRecord.objects.get(pk=first_event.event_id)
    failed = OutboxMessageRecord.objects.get(pk=second_event.event_id)
    assert published.published_at == published_at
    assert failed.published_at is None
    assert failed.publish_attempts == 1
    assert failed.last_error == "temporary broker error"

    with transaction.atomic():
        pending = DjangoOutboxRepository().get_unpublished_batch(10)
    assert [row.id for row in pending] == [second_event.event_id]


def test_repositories_return_domain_and_application_records_not_orm_models() -> None:
    order = _new_order()
    _persist(order)

    with PostgresUnitOfWork() as unit_of_work:
        aggregate = unit_of_work.orders.get_by_id(order.id)
    projection = DjangoOrderReadRepository().get_by_id(order.id)

    assert isinstance(aggregate, Order)
    assert isinstance(projection, OrderReadRecord)
    assert not isinstance(aggregate, OrderRecord)
    assert not isinstance(projection, OrderRecord)
    assert projection is not None
    assert projection.items[0].unit_price == Decimal("12.340000000001")


def test_order_cache_invalidation_runs_only_after_a_successful_order_commit() -> None:
    order = _new_order()
    key = DjangoOrderReadCache.key_for(order.id)
    cache.set(key, "stale read model", timeout=60)

    with PostgresUnitOfWork() as unit_of_work:
        unit_of_work.orders.add(order)
        assert cache.get(key) == "stale read model"
        unit_of_work.commit()

    assert cache.get(key) is None

    rolled_back_order = _new_order()
    rollback_key = DjangoOrderReadCache.key_for(rolled_back_order.id)
    cache.set(rollback_key, "stale read model", timeout=60)
    with pytest.raises(RuntimeError, match="force rollback"):
        with PostgresUnitOfWork() as unit_of_work:
            unit_of_work.orders.add(rolled_back_order)
            unit_of_work.commit()
            raise RuntimeError("force rollback")

    assert cache.get(rollback_key) == "stale read model"
    assert not OrderRecord.objects.filter(pk=rolled_back_order.id).exists()
