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
from quickship_security.logging import install_secret_redaction  # noqa: E402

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
    body = json.dumps(envelope).encode("utf-8")
    request = Request(
        os.environ.get("LOCAL_EVENT_BUS_URL", "http://local-workflow:8020/events"),
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-QuickShip-Workflow-Token": internal_token,
        },
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        if response.status not in (200, 202):
            raise RuntimeError(f"Local bus returned HTTP {response.status}")


def run_once() -> int:
    sent = 0
    with transaction.atomic():
        repository = DjangoOutboxRepository()
        records = repository.get_unpublished_batch(50, max_attempts=8)
        for record in records:
            try:
                publish(envelope_for(record))
                repository.mark_published(record.id, datetime.now(UTC))
                sent += 1
            except (HTTPError, URLError, TimeoutError, ValueError, RuntimeError) as error:
                repository.mark_failed(record.id, str(error))
                logger.error(
                    json.dumps(
                        {
                            "message": "outbox publish failed",
                            "event_id": str(record.id),
                            "error": str(error),
                        },
                        sort_keys=True,
                    )
                )
    return sent


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    install_secret_redaction()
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
