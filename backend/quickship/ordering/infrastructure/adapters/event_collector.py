"""Application event collector that stages events in the transactional outbox."""

from uuid import UUID

from quickship.ordering.application.ports.event_collector import EventCollector
from quickship.ordering.domain.events.base import DomainEvent

from .outbox_repository import DjangoOutboxRepository


class DjangoEventCollector(EventCollector):
    """Persist each event through the UoW-owned outbox repository."""

    def __init__(self, outbox: DjangoOutboxRepository) -> None:
        self._outbox = outbox

    def collect(
        self,
        events: tuple[DomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        for event in events:
            self._outbox.add(
                event,
                correlation_id=correlation_id,
                causation_id=causation_id,
                traceparent=traceparent,
            )
