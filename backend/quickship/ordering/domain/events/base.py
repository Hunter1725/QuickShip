"""Common metadata for immutable domain events."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Event metadata with a UTC-aware occurrence time."""

    event_id: UUID
    aggregate_id: UUID
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID) or not isinstance(self.aggregate_id, UUID):
            raise TypeError("Domain event identifiers must be UUIDs")
        if not isinstance(self.occurred_at, datetime):
            raise TypeError("occurred_at must be a datetime")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Domain event timestamps must be timezone-aware")
        object.__setattr__(self, "occurred_at", self.occurred_at.astimezone(UTC))
