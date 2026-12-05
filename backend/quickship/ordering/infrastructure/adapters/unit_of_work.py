"""PostgreSQL UnitOfWork for atomic aggregate and outbox writes."""

from __future__ import annotations

from types import TracebackType
from typing import Any
from uuid import UUID

from django.db import connections, transaction

from quickship.ordering.application.ports.event_collector import EventCollector
from quickship.ordering.application.ports.order_repository import OrderRepository
from quickship.ordering.application.ports.unit_of_work import UnitOfWork

from .event_collector import DjangoEventCollector
from .order_read_cache import DjangoOrderReadCache
from .order_repository import DjangoOrderRepository
from .outbox_repository import DjangoOutboxRepository


class PostgresUnitOfWork(UnitOfWork):
    """Commit order snapshots and their outbox events in one atomic block."""

    def __init__(self, *, using: str = "default") -> None:
        self._using = using
        self._atomic: Any | None = None
        self._entered = False
        self._commit_requested = False
        self._orders: DjangoOrderRepository | None = None
        self._outbox: DjangoOutboxRepository | None = None
        self._event_collector: DjangoEventCollector | None = None

    @property
    def orders(self) -> OrderRepository:
        if self._orders is None:
            raise RuntimeError("UnitOfWork must be entered before accessing repositories")
        return self._orders

    @property
    def event_collector(self) -> EventCollector:
        if self._event_collector is None:
            raise RuntimeError("UnitOfWork must be entered before accessing repositories")
        return self._event_collector

    def __enter__(self) -> PostgresUnitOfWork:
        if self._entered:
            raise RuntimeError("A UnitOfWork instance cannot be re-entered while active")
        self._assert_postgres()
        self._atomic = transaction.atomic(using=self._using)
        self._atomic.__enter__()
        self._entered = True
        self._commit_requested = False
        self._orders = DjangoOrderRepository(using=self._using)
        self._outbox = DjangoOutboxRepository(using=self._using)
        self._event_collector = DjangoEventCollector(self._outbox)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        if not self._entered or self._atomic is None:
            raise RuntimeError("UnitOfWork was not entered")
        atomic = self._atomic
        try:
            if exc_type is None and not self._commit_requested:
                transaction.set_rollback(True, using=self._using)
            elif exc_type is None and self._orders is not None:
                for order_id in self._orders.changed_order_ids:

                    def invalidate_cached_order(changed_order_id: UUID = order_id) -> None:
                        DjangoOrderReadCache().invalidate(changed_order_id)

                    transaction.on_commit(invalidate_cached_order, using=self._using)
            return atomic.__exit__(exc_type, exc_value, traceback)
        finally:
            self._atomic = None
            self._entered = False

    def commit(self) -> None:
        if not self._entered:
            raise RuntimeError("Cannot commit a UnitOfWork that is not active")
        self._commit_requested = True

    def rollback(self) -> None:
        if not self._entered:
            raise RuntimeError("Cannot roll back a UnitOfWork that is not active")
        transaction.set_rollback(True, using=self._using)
        self._commit_requested = False

    def _assert_postgres(self) -> None:
        if connections[self._using].vendor != "postgresql":
            raise RuntimeError("PostgresUnitOfWork requires a PostgreSQL connection")
