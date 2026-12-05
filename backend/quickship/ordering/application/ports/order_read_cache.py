"""Cache port for explicit order read models."""

from typing import Protocol
from uuid import UUID

from ..dto.order_read_dto import OrderReadDTO


class OrderReadCache(Protocol):
    """Provide best-effort cache access for a single-order read model."""

    def get(self, order_id: UUID) -> OrderReadDTO | None:
        """Return the cached order projection or None on a miss/unavailable cache."""
        ...

    def set(self, order_id: UUID, order: OrderReadDTO) -> None:
        """Store an order projection using the configured expiry."""
        ...

    def invalidate(self, order_id: UUID) -> None:
        """Remove an order projection after its database transaction commits."""
        ...
