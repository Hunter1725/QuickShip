"""Persistence port for the Order aggregate."""

from typing import Protocol
from uuid import UUID

from ...domain.entities.order import Order


class OrderRepository(Protocol):
    """Load and persist Order aggregates inside a UnitOfWork."""

    def add(self, order: Order) -> None:
        """Stage a newly created order for persistence."""
        ...

    def get_by_id(self, order_id: UUID) -> Order | None:
        """Load an order aggregate by its UUID."""
        ...

    def save(self, order: Order) -> None:
        """Stage changes to a loaded order for persistence."""
        ...
