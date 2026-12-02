"""Order aggregate root and its valid state transitions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from ..errors import (
    CurrencyMismatchError,
    EmptyOrderError,
    InvalidCancellationReasonError,
    InvalidOrderStateError,
    OrderItemConflictError,
    OrderItemNotFoundError,
)
from ..events.base import DomainEvent
from ..events.order_events import OrderCancelled, OrderConfirmed, OrderSubmitted
from ..value_objects.address import Address
from ..value_objects.money import Money
from ..value_objects.order_number import OrderNumber
from ..value_objects.quantity import Quantity
from .order_item import OrderItem


class OrderStatus(StrEnum):
    """Lifecycle states owned by the Order aggregate."""

    DRAFT = "DRAFT"
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PAYMENT_AUTHORIZED = "PAYMENT_AUTHORIZED"
    INVENTORY_RESERVED = "INVENTORY_RESERVED"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class _OrderIdentity:
    id: UUID
    customer_id: UUID
    order_number: OrderNumber


class Order:
    """Aggregate root that protects order lines and lifecycle invariants."""

    __slots__ = (
        "_identity",
        "_shipping_address",
        "_currency",
        "_status",
        "_items",
        "_events",
    )

    def __init__(
        self,
        identity: _OrderIdentity,
        shipping_address: Address,
        currency: str,
    ) -> None:
        self._identity = identity
        self._shipping_address = shipping_address
        self._currency = Money(Decimal("0"), currency).currency
        self._status = OrderStatus.DRAFT
        self._items: dict[UUID, OrderItem] = {}
        self._events: list[DomainEvent] = []

    @classmethod
    def create(
        cls,
        customer_id: UUID,
        shipping_address: Address,
        currency: str,
        *,
        order_number: OrderNumber | None = None,
    ) -> Order:
        """Create a draft order with UUID-backed aggregate and public IDs."""
        if not isinstance(customer_id, UUID):
            raise TypeError("customer_id must be a UUID")
        if not isinstance(shipping_address, Address):
            raise TypeError("shipping_address must be an Address")
        resolved_number = order_number or OrderNumber.generate()
        if not isinstance(resolved_number, OrderNumber):
            raise TypeError("order_number must be an OrderNumber")
        return cls(
            identity=_OrderIdentity(
                id=uuid4(),
                customer_id=customer_id,
                order_number=resolved_number,
            ),
            shipping_address=shipping_address,
            currency=currency,
        )

    @classmethod
    def reconstitute(
        cls,
        *,
        order_id: UUID,
        customer_id: UUID,
        order_number: OrderNumber,
        shipping_address: Address,
        currency: str,
        status: OrderStatus,
        items: tuple[OrderItem, ...],
    ) -> Order:
        """Rebuild a persisted aggregate without invoking creation side effects."""
        if not isinstance(order_id, UUID) or not isinstance(customer_id, UUID):
            raise TypeError("Order and customer identifiers must be UUIDs")
        if not isinstance(order_number, OrderNumber):
            raise TypeError("order_number must be an OrderNumber")
        if not isinstance(shipping_address, Address):
            raise TypeError("shipping_address must be an Address")
        if not isinstance(status, OrderStatus):
            raise TypeError("status must be an OrderStatus")

        order = cls(
            identity=_OrderIdentity(
                id=order_id,
                customer_id=customer_id,
                order_number=order_number,
            ),
            shipping_address=shipping_address,
            currency=currency,
        )
        order._status = status
        for item in items:
            if not isinstance(item, OrderItem):
                raise TypeError("items must contain OrderItem instances")
            if item.unit_price.currency != order.currency:
                raise CurrencyMismatchError("Persisted order item currency does not match order")
            if item.product_id in order._items:
                raise OrderItemConflictError("Persisted order contains duplicate product lines")
            order._items[item.product_id] = item

        if status not in (OrderStatus.DRAFT, OrderStatus.CANCELLED) and not order._items:
            raise EmptyOrderError("A non-draft active order must contain at least one item")
        return order

    @property
    def id(self) -> UUID:
        """The aggregate identifier used by domain events."""
        return self._identity.id

    @property
    def customer_id(self) -> UUID:
        """The customer identifier supplied by the owning application."""
        return self._identity.customer_id

    @property
    def order_number(self) -> OrderNumber:
        """The printable public order number."""
        return self._identity.order_number

    @property
    def shipping_address(self) -> Address:
        """The immutable delivery-address snapshot."""
        return self._shipping_address

    @property
    def currency(self) -> str:
        """The currency fixed when the order is created."""
        return self._currency

    @property
    def status(self) -> OrderStatus:
        """The current lifecycle state; transitions must use aggregate methods."""
        return self._status

    @property
    def items(self) -> tuple[OrderItem, ...]:
        """An immutable snapshot of the order's item collection."""
        return tuple(self._items.values())

    @property
    def item_count(self) -> int:
        """The number of distinct product lines."""
        return len(self._items)

    @property
    def total_quantity(self) -> int:
        """The total number of product units across all order lines."""
        return sum(item.quantity.value for item in self._items.values())

    @property
    def subtotal(self) -> Money:
        """The sum of line subtotals in the order currency."""
        return sum(
            (item.subtotal for item in self._items.values()),
            start=Money.zero(self.currency),
        )

    @property
    def domain_events(self) -> tuple[DomainEvent, ...]:
        """Return pending events as an immutable snapshot."""
        return tuple(self._events)

    def add_item(
        self,
        product_id: UUID,
        product_name: str,
        unit_price: Money,
        quantity: Quantity,
    ) -> OrderItem:
        """Add a product snapshot or increase its existing line quantity."""
        self._ensure_draft("add items")
        if not isinstance(product_id, UUID):
            raise TypeError("product_id must be a UUID")
        if not isinstance(unit_price, Money):
            raise TypeError("unit_price must be Money")
        if not isinstance(quantity, Quantity):
            raise TypeError("quantity must be Quantity")
        if unit_price.currency != self.currency:
            raise CurrencyMismatchError(
                f"Order uses {self.currency}; item uses {unit_price.currency}"
            )

        existing = self._items.get(product_id)
        if existing is None:
            item = OrderItem(
                id=uuid4(),
                product_id=product_id,
                product_name=product_name,
                unit_price=unit_price,
                quantity=quantity,
            )
        else:
            candidate_name = product_name.strip() if isinstance(product_name, str) else ""
            if existing.product_name != candidate_name or existing.unit_price != unit_price:
                raise OrderItemConflictError(
                    "An existing product line must retain its name and unit-price snapshot"
                )
            item = existing.with_quantity(existing.quantity + quantity)

        self._items[product_id] = item
        return item

    def remove_item(self, product_id: UUID) -> OrderItem:
        """Remove and return a product line from a draft order."""
        self._ensure_draft("remove items")
        if not isinstance(product_id, UUID):
            raise TypeError("product_id must be a UUID")
        try:
            return self._items.pop(product_id)
        except KeyError as exc:
            raise OrderItemNotFoundError(f"Product {product_id} is not in this order") from exc

    def submit(self) -> None:
        """Submit a non-empty draft and raise OrderSubmitted."""
        self._ensure_status(OrderStatus.DRAFT, "submit")
        if not self._items:
            raise EmptyOrderError("An empty order cannot be submitted")
        self._status = OrderStatus.PENDING_PAYMENT
        self._events.append(
            OrderSubmitted(
                event_id=uuid4(),
                aggregate_id=self.id,
                occurred_at=datetime.now(UTC),
                order_number=self.order_number,
                subtotal=self.subtotal,
                item_count=self.item_count,
                total_quantity=self.total_quantity,
            )
        )

    def mark_payment_authorized(self) -> None:
        """Move a submitted order to the payment-authorized state."""
        self._transition(OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_AUTHORIZED)

    def mark_inventory_reserved(self) -> None:
        """Move a payment-authorized order to the inventory-reserved state."""
        self._transition(OrderStatus.PAYMENT_AUTHORIZED, OrderStatus.INVENTORY_RESERVED)

    def confirm(self) -> None:
        """Confirm the order only after inventory has been reserved."""
        self._ensure_status(OrderStatus.INVENTORY_RESERVED, "confirm")
        self._status = OrderStatus.CONFIRMED
        self._events.append(
            OrderConfirmed(
                event_id=uuid4(),
                aggregate_id=self.id,
                occurred_at=datetime.now(UTC),
                order_number=self.order_number,
            )
        )

    def cancel(self, reason: str) -> None:
        """Cancel any unconfirmed order and record the reason."""
        if self.status in (OrderStatus.CONFIRMED, OrderStatus.CANCELLED):
            raise InvalidOrderStateError(f"Cannot cancel an order in {self.status.value} state")
        if not isinstance(reason, str) or not reason.strip():
            raise InvalidCancellationReasonError("Cancellation reason cannot be blank")
        normalized_reason = reason.strip()
        self._status = OrderStatus.CANCELLED
        self._events.append(
            OrderCancelled(
                event_id=uuid4(),
                aggregate_id=self.id,
                occurred_at=datetime.now(UTC),
                order_number=self.order_number,
                reason=normalized_reason,
            )
        )

    def pull_domain_events(self) -> tuple[DomainEvent, ...]:
        """Return and clear events accumulated since the previous pull."""
        events = tuple(self._events)
        self._events.clear()
        return events

    def _transition(self, expected: OrderStatus, target: OrderStatus) -> None:
        self._ensure_status(expected, f"move to {target.value}")
        self._status = target

    def _ensure_draft(self, operation: str) -> None:
        self._ensure_status(OrderStatus.DRAFT, operation)

    def _ensure_status(self, expected: OrderStatus, operation: str) -> None:
        if self.status is not expected:
            raise InvalidOrderStateError(
                f"Cannot {operation} an order in {self.status.value} state"
            )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Order) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
