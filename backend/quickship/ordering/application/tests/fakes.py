"""In-memory adapters used only by Ordering application tests."""

from __future__ import annotations

from copy import deepcopy
from types import TracebackType
from typing import Self
from uuid import UUID

from ...domain.entities.order import Order
from ...domain.events.base import DomainEvent
from ..dto.catalog_product_snapshot import CatalogProductSnapshot
from ..dto.order_read_dto import OrderReadRecord
from ..ports.event_collector import EventCollector
from ..ports.order_repository import OrderRepository


class InMemoryOrderRepository:
    """Dictionary-backed OrderRepository fake with snapshot restore support."""

    def __init__(self) -> None:
        self._orders: dict[UUID, Order] = {}

    def add(self, order: Order) -> None:
        if order.id in self._orders:
            raise ValueError(f"Order {order.id} already exists")
        self._orders[order.id] = order

    def get_by_id(self, order_id: UUID) -> Order | None:
        return self._orders.get(order_id)

    def save(self, order: Order) -> None:
        if order.id not in self._orders:
            raise KeyError(f"Order {order.id} is not tracked by this repository")
        self._orders[order.id] = order

    def snapshot(self) -> dict[UUID, Order]:
        return deepcopy(self._orders)

    def restore(self, snapshot: dict[UUID, Order]) -> None:
        self._orders = snapshot


class InMemoryCatalogReader:
    """Dictionary-backed CatalogReader fake."""

    def __init__(self) -> None:
        self.products: dict[UUID, CatalogProductSnapshot] = {}

    def get_product(self, product_id: UUID) -> CatalogProductSnapshot | None:
        return self.products.get(product_id)


class InMemoryEventCollector:
    """List-backed event collector that participates in fake rollback."""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def collect(
        self,
        events: tuple[DomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        del correlation_id, causation_id, traceparent
        self.events.extend(events)

    def restore(self, snapshot: list[DomainEvent]) -> None:
        self.events = snapshot


class InMemoryUnitOfWork:
    """Fake transaction that snapshots repository and event state."""

    def __init__(
        self,
        orders: InMemoryOrderRepository,
        event_collector: InMemoryEventCollector,
    ) -> None:
        self._orders = orders
        self._event_collector = event_collector
        self.fail_commit = False
        self.commit_count = 0
        self.rollback_count = 0
        self._active = False
        self._committed = False
        self._order_snapshot: dict[UUID, Order] | None = None
        self._event_snapshot: list[DomainEvent] | None = None

    @property
    def orders(self) -> OrderRepository:
        return self._orders

    @property
    def event_collector(self) -> EventCollector:
        return self._event_collector

    def __enter__(self) -> Self:
        if self._active:
            raise RuntimeError("UnitOfWork is already active")
        self._active = True
        self._committed = False
        self._order_snapshot = self._orders.snapshot()
        self._event_snapshot = deepcopy(self._event_collector.events)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        if exc_type is not None or not self._committed:
            self.rollback()
        self._active = False
        self._order_snapshot = None
        self._event_snapshot = None
        return None

    def commit(self) -> None:
        if not self._active:
            raise RuntimeError("UnitOfWork is not active")
        if self.fail_commit:
            raise RuntimeError("Simulated commit failure")
        self._committed = True
        self.commit_count += 1

    def rollback(self) -> None:
        if self._order_snapshot is None or self._event_snapshot is None:
            raise RuntimeError("No transaction snapshot is available")
        self._orders.restore(self._order_snapshot)
        self._event_collector.restore(self._event_snapshot)
        self.rollback_count += 1


class InMemoryOrderReadRepository:
    """Dictionary-backed OrderReadRepository fake."""

    def __init__(self) -> None:
        self.records: dict[UUID, OrderReadRecord] = {}

    def get_by_id(self, order_id: UUID) -> OrderReadRecord | None:
        return self.records.get(order_id)

    def list_recent(self, *, limit: int = 50) -> tuple[OrderReadRecord, ...]:
        return tuple(self.records.values())[:limit]
