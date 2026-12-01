"""Unit tests for Order aggregate behavior and emitted events."""

from dataclasses import FrozenInstanceError
from datetime import UTC
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from quickship.ordering.domain import (
    Money,
    Order,
    OrderCancelled,
    OrderConfirmed,
    OrderItem,
    OrderStatus,
    OrderSubmitted,
    Quantity,
)
from quickship.ordering.domain.errors import (
    CurrencyMismatchError,
    EmptyOrderError,
    InvalidCancellationReasonError,
    InvalidOrderStateError,
    OrderItemConflictError,
    OrderItemNotFoundError,
)


def add_product(
    order: Order,
    product_id: UUID | None = None,
    *,
    name: str = "Ceramic mug",
    price: Money | None = None,
    quantity: int = 1,
) -> OrderItem:
    resolved_product_id = uuid4() if product_id is None else product_id
    resolved_price = Money(Decimal("12.50"), "USD") if price is None else price
    return order.add_item(
        product_id=resolved_product_id,
        product_name=name,
        unit_price=resolved_price,
        quantity=Quantity(quantity),
    )


def test_adding_an_order_item_captures_product_snapshot(draft_order: Order) -> None:
    product_id = uuid4()
    item = add_product(draft_order, product_id, quantity=2)

    assert draft_order.items == (item,)
    assert item.product_id == product_id
    assert item.product_name == "Ceramic mug"
    assert item.subtotal == Money(Decimal("25.00"), "USD")
    assert draft_order.subtotal == Money(Decimal("25.00"), "USD")


def test_adding_existing_product_increases_quantity_and_keeps_item_identity(
    draft_order: Order,
) -> None:
    product_id = uuid4()
    original = add_product(draft_order, product_id, quantity=2)

    updated = add_product(draft_order, product_id, quantity=3)

    assert updated.id == original.id
    assert updated.quantity == Quantity(5)
    assert draft_order.item_count == 1
    assert draft_order.total_quantity == 5
    assert draft_order.subtotal == Money(Decimal("62.50"), "USD")


def test_existing_product_cannot_change_its_snapshot(draft_order: Order) -> None:
    product_id = uuid4()
    add_product(draft_order, product_id)

    with pytest.raises(OrderItemConflictError):
        add_product(draft_order, product_id, price=Money(Decimal("13.00"), "USD"))


def test_item_currency_must_match_order_currency(draft_order: Order) -> None:
    with pytest.raises(CurrencyMismatchError):
        add_product(draft_order, price=Money(Decimal("12.50"), "EUR"))


def test_removing_item_updates_order_totals(draft_order: Order) -> None:
    product_id = uuid4()
    added = add_product(draft_order, product_id)

    removed = draft_order.remove_item(product_id)

    assert removed == added
    assert draft_order.items == ()
    assert draft_order.item_count == 0
    assert draft_order.total_quantity == 0
    assert draft_order.subtotal == Money.zero("USD")


def test_removing_missing_product_raises_domain_error(draft_order: Order) -> None:
    with pytest.raises(OrderItemNotFoundError):
        draft_order.remove_item(uuid4())


def test_submitting_an_empty_order_is_rejected(draft_order: Order) -> None:
    with pytest.raises(EmptyOrderError):
        draft_order.submit()

    assert draft_order.status is OrderStatus.DRAFT
    assert draft_order.domain_events == ()


def test_submitting_a_valid_order_changes_status_and_emits_event(draft_order: Order) -> None:
    add_product(draft_order, quantity=2)

    draft_order.submit()

    assert draft_order.status is OrderStatus.PENDING_PAYMENT
    event = draft_order.domain_events[0]
    assert isinstance(event, OrderSubmitted)
    assert event.aggregate_id == draft_order.id
    assert event.order_number == draft_order.order_number
    assert event.subtotal == Money(Decimal("25.00"), "USD")
    assert event.item_count == 1
    assert event.total_quantity == 2
    assert event.event_id != draft_order.id
    assert event.occurred_at.tzinfo is UTC


def test_order_cannot_be_modified_after_submission(draft_order: Order) -> None:
    product_id = uuid4()
    add_product(draft_order, product_id)
    draft_order.submit()

    with pytest.raises(InvalidOrderStateError):
        add_product(draft_order)
    with pytest.raises(InvalidOrderStateError):
        draft_order.remove_item(product_id)


def test_items_and_status_cannot_be_mutated_through_public_properties(
    draft_order: Order,
) -> None:
    item = add_product(draft_order)

    with pytest.raises(AttributeError):
        draft_order.status = OrderStatus.CONFIRMED  # type: ignore[misc]
    with pytest.raises(AttributeError):
        draft_order.items.append(item)  # type: ignore[attr-defined]
    with pytest.raises(FrozenInstanceError):
        item.quantity = Quantity(5)  # type: ignore[misc]

    assert draft_order.status is OrderStatus.DRAFT
    assert draft_order.items == (item,)


def test_invalid_state_transitions_are_rejected(draft_order: Order) -> None:
    with pytest.raises(InvalidOrderStateError):
        draft_order.mark_payment_authorized()
    with pytest.raises(InvalidOrderStateError):
        draft_order.mark_inventory_reserved()
    with pytest.raises(InvalidOrderStateError):
        draft_order.confirm()

    add_product(draft_order)
    draft_order.submit()
    with pytest.raises(InvalidOrderStateError):
        draft_order.mark_inventory_reserved()


def test_confirm_requires_reserved_inventory_and_emits_event(draft_order: Order) -> None:
    add_product(draft_order)
    draft_order.submit()
    draft_order.mark_payment_authorized()
    draft_order.mark_inventory_reserved()

    draft_order.confirm()

    assert draft_order.status is OrderStatus.CONFIRMED
    assert isinstance(draft_order.domain_events[-1], OrderConfirmed)
    assert draft_order.domain_events[-1].aggregate_id == draft_order.id


def test_confirmed_order_cannot_be_cancelled(draft_order: Order) -> None:
    add_product(draft_order)
    draft_order.submit()
    draft_order.mark_payment_authorized()
    draft_order.mark_inventory_reserved()
    draft_order.confirm()

    with pytest.raises(InvalidOrderStateError):
        draft_order.cancel("Customer changed their mind")


def test_cancel_requires_reason_and_emits_event(draft_order: Order) -> None:
    with pytest.raises(InvalidCancellationReasonError):
        draft_order.cancel("  ")

    draft_order.cancel(" Customer request ")

    assert draft_order.status is OrderStatus.CANCELLED
    event = draft_order.domain_events[-1]
    assert isinstance(event, OrderCancelled)
    assert event.aggregate_id == draft_order.id
    assert event.reason == "Customer request"
    assert event.occurred_at.tzinfo is UTC


def test_event_queue_can_be_pulled_once(draft_order: Order) -> None:
    add_product(draft_order)
    draft_order.submit()

    first_pull = draft_order.pull_domain_events()

    assert len(first_pull) == 1
    assert isinstance(first_pull[0], OrderSubmitted)
    assert draft_order.domain_events == ()
    assert draft_order.pull_domain_events() == ()
