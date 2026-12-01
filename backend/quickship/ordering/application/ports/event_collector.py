"""Port for staging domain events within the current unit of work."""

from typing import Protocol

from ...domain.events.base import DomainEvent


class EventCollector(Protocol):
    """Stage events so the UnitOfWork can commit them atomically with an order."""

    def collect(self, events: tuple[DomainEvent, ...]) -> None:
        """Stage a batch of events; delivery is outside this port's contract."""
        ...
