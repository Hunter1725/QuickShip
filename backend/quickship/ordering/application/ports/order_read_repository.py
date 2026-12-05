"""Read port for persistence-neutral order projections."""

from typing import Protocol
from uuid import UUID

from ..dto.order_read_dto import OrderReadRecord


class OrderReadRepository(Protocol):
    """Return an order projection rather than an aggregate for query use cases."""

    def get_by_id(self, order_id: UUID) -> OrderReadRecord | None:
        """Return the read projection for an order, if present."""
        ...

    def list_recent(self, *, limit: int = 50) -> tuple[OrderReadRecord, ...]:
        """Return the most recently updated order projections, bounded by limit."""
        ...
