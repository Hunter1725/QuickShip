"""Poll Ordering's transactional outbox and publish through the local bus port."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "quickship_config.settings.local")

import django

django.setup()

from django.db import transaction  # noqa: E402
from quickship_security.observability import (  # noqa: E402
    OUTBOX_PUBLISH_DELAY,
    causation_id_var,
    configure_logging,
    configure_telemetry,
    correlation_id_var,
    event_id_var,
    order_id_var,
    start_producer_span,
)

from quickship.ordering.infrastructure.adapters.outbox_repository import (  # noqa: E402
    DjangoOutboxRepository,
)
from quickship.ordering.infrastructure.django.models import OutboxMessageRecord  # noqa: E402

logger = logging.getLogger("quickship.ordering.outbox_publisher")
EVENT_TYPES = {
    "ordering.order_submitted.v1": "OrderSubmitted",
    "ordering.order_cancelled.v1": "OrderCancelled",
    "ordering.order_confirmed.v1": "OrderConfirmed",
}


def envelope_for(record: OutboxMessageRecord) -> dict[str, object]:
    event_type = EVENT_TYPES.get(record.event_type)
    if event_type is None:
        raise ValueError(f"No local event mapping for {record.event_type}")
    trace_id = uuid4().hex
    span_id = uuid4().hex[:16]
    return {
        "specversion": "1.0",
        "schema_version": 1,
        "event_id": str(record.id),
        "event_type": event_type,
        "aggregate_id": str(record.aggregate_id),
        "occurred_at": record.occurred_at.astimezone(UTC).isoformat(),
        "correlation_id": record.payload.get("correlation_id", str(record.aggregate_id)),
        "causation_id": record.payload.get("causation_id"),
        "traceparent": record.payload.get("traceparent") or f"00-{trace_id}-{span_id}-01",
        "data": record.payload["data"],
    }


def publish(envelope: dict[str, object]) -> None:
    internal_token = os.environ.get("WORKFLOW_INTERNAL_TOKEN", "")
    if not internal_token:
        raise RuntimeError("WORKFLOW_INTERNAL_TOKEN is required for event publication")
    with start_producer_span("outbox.publish", str(envelope.get("traceparent", ""))) as span:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "X-QuickShip-Workflow-Token": internal_token,
            "X-Correlation-ID": str(envelope.get("correlation_id", "")),
            "X-Causation-ID": str(envelope.get("causation_id", "") or ""),
        }
        from opentelemetry import propagate

        propagate.inject(headers)
        envelope["traceparent"] = headers.get("traceparent", str(envelope["traceparent"]))
        request = Request(
            os.environ.get("LOCAL_EVENT_BUS_URL", "http://local-workflow:8020/events"),
            data=json.dumps(envelope).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            span.set_attribute("messaging.destination.name", "quickship-event-bus")
            span.set_attribute("messaging.message.id", str(envelope.get("event_id", "")))
            if response.status not in (200, 202):
                raise RuntimeError(f"Local bus returned HTTP {response.status}")


def run_once() -> int:
    sent = 0
    with transaction.atomic():
        repository = DjangoOutboxRepository()
        records = repository.get_unpublished_batch(50, max_attempts=8)
        for record in records:
            try:
                envelope = envelope_for(record)
                correlation_token = correlation_id_var.set(str(envelope["correlation_id"]))
                causation_token = causation_id_var.set(str(envelope.get("causation_id") or ""))
                order_token = order_id_var.set(str(envelope["aggregate_id"]))
                event_token = event_id_var.set(str(envelope["event_id"]))
                try:
                    publish(envelope)
                finally:
                    correlation_id_var.reset(correlation_token)
                    causation_id_var.reset(causation_token)
                    order_id_var.reset(order_token)
                    event_id_var.reset(event_token)
                repository.mark_published(record.id, datetime.now(UTC))
                OUTBOX_PUBLISH_DELAY.labels("ordering").observe(
                    max(
                        0.0,
                        (datetime.now(UTC) - record.occurred_at.astimezone(UTC)).total_seconds(),
                    )
                )
                sent += 1
            except (HTTPError, URLError, TimeoutError, ValueError, RuntimeError) as error:
                repository.mark_failed(record.id, type(error).__name__)
                logger.error("outbox publish failed", extra={"error_code": type(error).__name__})
    return sent


def main() -> None:
    configure_telemetry("quickship-ordering-outbox")
    configure_logging("quickship-ordering-outbox")
    while True:
        try:
            count = run_once()
            if count:
                logger.info(json.dumps({"message": "outbox batch published", "count": count}))
        except Exception:
            logger.exception("Ordering outbox polling failed")
        time.sleep(float(os.environ.get("OUTBOX_POLL_SECONDS", "0.5")))


if __name__ == "__main__":
    main()
