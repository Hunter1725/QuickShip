"""Application event collector that stages events in the transactional outbox."""

from quickship.ordering.application.ports.event_collector import EventCollector
from quickship.ordering.domain.events.base import DomainEvent

from .outbox_repository import DjangoOutboxRepository


class DjangoEventCollector(EventCollector):
    """Persist each event through the UoW-owned outbox repository."""

    def __init__(self, outbox: DjangoOutboxRepository) -> None:
        self._outbox = outbox

    def collect(self, events: tuple[DomainEvent, ...]) -> None:
        for event in events:
            self._outbox.add(event)
