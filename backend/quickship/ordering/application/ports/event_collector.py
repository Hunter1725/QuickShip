"""Port for staging domain events within the current unit of work."""

from typing import Protocol
from uuid import UUID

from ...domain.events.base import DomainEvent


class EventCollector(Protocol):
    """Stage events so the UnitOfWork can commit them atomically with an order."""

    def collect(
        self,
        events: tuple[DomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        """Stage a batch of events; delivery is outside this port's contract."""
        ...
