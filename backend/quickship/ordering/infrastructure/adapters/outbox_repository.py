"""Transactional persistence adapter for domain-event outbox records."""

from datetime import UTC, datetime
from uuid import UUID

from django.db import connections
from django.db.models import F, QuerySet
from django.utils import timezone
from quickship_security.observability import current_traceparent

from quickship.ordering.domain.events.base import DomainEvent
from quickship.ordering.domain.events.order_events import (
    OrderCancelled,
    OrderConfirmed,
    OrderSubmitted,
)

from ..django.models import OutboxMessageRecord
from .exceptions import (
    OutboxMessageNotFoundError,
    RepositoryUsageError,
    UnsupportedDomainEventError,
)

type OutboxBatch = list[OutboxMessageRecord]


class DjangoOutboxRepository:
    """Store event envelopes and claim unpublished rows using PostgreSQL locks."""

    def __init__(self, *, using: str = "default") -> None:
        self._using = using

    def add(
        self,
        event: DomainEvent,
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        """Add one serialized domain event inside the current database transaction."""
        self._require_transaction()
        event_type, data = self._serialize_data(event)
        occurred_at = event.occurred_at.astimezone(UTC)
        payload: dict[str, object] = {
            "event_id": str(event.event_id),
            "aggregate_id": str(event.aggregate_id),
            "occurred_at": occurred_at.isoformat(),
            "data": data,
        }
        if correlation_id is not None:
            payload["correlation_id"] = str(correlation_id)
        if causation_id is not None:
            payload["causation_id"] = str(causation_id)
        current_trace = current_traceparent(traceparent)
        if current_trace is not None:
            payload["traceparent"] = current_trace
        OutboxMessageRecord.objects.using(self._using).create(
            id=event.event_id,
            aggregate_id=event.aggregate_id,
            event_type=event_type,
            payload=payload,
            occurred_at=occurred_at,
        )

    def get_unpublished_batch(self, batch_size: int, *, max_attempts: int = 8) -> OutboxBatch:
        """Claim a bounded pending batch; callers must hold the transaction open."""
        self._require_transaction()
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        if connections[self._using].vendor != "postgresql":
            raise RepositoryUsageError("Outbox claiming with SKIP LOCKED requires PostgreSQL")
        rows: QuerySet[OutboxMessageRecord] = (
            OutboxMessageRecord.objects.using(self._using)
            .filter(published_at__isnull=True, publish_attempts__lt=max_attempts)
            .order_by("occurred_at", "id")
            .select_for_update(skip_locked=True)
        )
        return list(rows[:batch_size])

    def mark_published(
        self,
        message_id: UUID,
        published_at: datetime | None = None,
    ) -> None:
        """Mark an outbox row published; repeated calls remain harmless."""
        self._require_transaction()
        timestamp = published_at or timezone.now()
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("published_at must be timezone-aware")
        updated = (
            OutboxMessageRecord.objects.using(self._using)
            .filter(pk=message_id)
            .update(published_at=timestamp)
        )
        if updated != 1:
            raise OutboxMessageNotFoundError(f"Outbox message {message_id} was not found")

    def mark_failed(self, message_id: UUID, error: str) -> None:
        """Increment attempts and retain a diagnostic for an unpublished row."""
        self._require_transaction()
        if not isinstance(error, str) or not error.strip():
            raise ValueError("error must be a non-empty string")
        updated = (
            OutboxMessageRecord.objects.using(self._using)
            .filter(pk=message_id, published_at__isnull=True)
            .update(publish_attempts=F("publish_attempts") + 1, last_error=error.strip())
        )
        if updated != 1:
            raise OutboxMessageNotFoundError(
                f"Unpublished outbox message {message_id} was not found"
            )

    def _require_transaction(self) -> None:
        if not connections[self._using].in_atomic_block:
            raise RepositoryUsageError("Outbox operations require an active database transaction")

    def _serialize_data(self, event: DomainEvent) -> tuple[str, dict[str, object]]:
        if isinstance(event, OrderSubmitted):
            from ..django.models import OrderItemRecord

            items = [
                {
                    "product_id": str(item.product_id),
                    "product_name": item.product_name_snapshot,
                    "quantity": item.quantity,
                    "unit_price": format(item.unit_price, "f"),
                    "currency": event.subtotal.currency,
                }
                for item in OrderItemRecord.objects.using(self._using)
                .filter(order_id=event.aggregate_id)
                .order_by("product_id")
            ]
            return "ordering.order_submitted.v1", {
                "order_number": str(event.order_number),
                "subtotal": {
                    "amount": str(event.subtotal.amount),
                    "currency": event.subtotal.currency,
                },
                "item_count": event.item_count,
                "total_quantity": event.total_quantity,
                "items": items,
            }
        if isinstance(event, OrderCancelled):
            return "ordering.order_cancelled.v1", {
                "order_number": str(event.order_number),
                "reason": event.reason,
            }
        if isinstance(event, OrderConfirmed):
            return "ordering.order_confirmed.v1", {
                "order_number": str(event.order_number),
            }
        raise UnsupportedDomainEventError(f"No outbox serializer for {type(event).__name__}")
