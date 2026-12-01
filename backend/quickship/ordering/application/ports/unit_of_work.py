"""Transaction-boundary port for Ordering write use cases."""

from __future__ import annotations

from types import TracebackType
from typing import Protocol

from .event_collector import EventCollector
from .order_repository import OrderRepository


class UnitOfWork(Protocol):
    """Coordinate aggregate persistence and event staging in one transaction.

    Implementations roll back on an exception or when the context exits without
    a successful call to commit().
    """

    @property
    def orders(self) -> OrderRepository:
        """Repository participating in this transaction."""
        ...

    @property
    def event_collector(self) -> EventCollector:
        """Event staging port participating in this transaction."""
        ...

    def __enter__(self) -> UnitOfWork:
        """Open the transaction boundary."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        """Commit cleanup or rollback when the transaction did not commit."""
        ...

    def commit(self) -> None:
        """Commit order changes and staged events atomically."""
        ...

    def rollback(self) -> None:
        """Rollback all changes staged in this unit of work."""
        ...
