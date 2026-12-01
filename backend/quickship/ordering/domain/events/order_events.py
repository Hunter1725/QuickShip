"""Immutable events raised by Order aggregate transitions."""

from dataclasses import dataclass

from ..value_objects.money import Money
from ..value_objects.order_number import OrderNumber
from .base import DomainEvent


@dataclass(frozen=True, slots=True)
class OrderSubmitted(DomainEvent):
    """An order has passed draft validation and is awaiting payment."""

    order_number: OrderNumber
    subtotal: Money
    item_count: int
    total_quantity: int


@dataclass(frozen=True, slots=True)
class OrderCancelled(DomainEvent):
    """An order was cancelled before confirmation."""

    order_number: OrderNumber
    reason: str


@dataclass(frozen=True, slots=True)
class OrderConfirmed(DomainEvent):
    """An order was confirmed after inventory reservation."""

    order_number: OrderNumber
