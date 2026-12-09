"""Poll Payment's transactional outbox and publish through the local event-bus port."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from quickship_security.logging import install_secret_redaction
from sqlalchemy import select
from sqlalchemy.orm import Session

from payment_service.infrastructure.persistence.initialize import initialize_schema
from payment_service.infrastructure.persistence.models import OutgoingEventRecord
from payment_service.infrastructure.persistence.session import get_engine

logger = logging.getLogger("quickship.payment.outbox_publisher")
EVENT_TYPES = {
    "payment.authorized.v1": "PaymentAuthorized",
    "payment.rejected.v1": "PaymentRejected",
    "payment.refunded.v1": "PaymentRefunded",
}


def envelope_for(record: OutgoingEventRecord) -> dict[str, object]:
    event_type = EVENT_TYPES.get(record.event_type)
    if event_type is None:
        raise ValueError(f"No local event mapping for {record.event_type}")
    payload = record.payload
    data = payload["data"]
    return {
        "specversion": "1.0",
        "schema_version": 1,
        "event_id": str(record.event_id),
        "event_type": event_type,
        "aggregate_id": str(record.aggregate_id),
        "occurred_at": record.occurred_at.astimezone(UTC).isoformat(),
        "correlation_id": payload.get("correlation_id", data["order_id"]),
        "causation_id": payload.get("causation_id"),
        "traceparent": payload.get("traceparent") or f"00-{uuid4().hex}-{uuid4().hex[:16]}-01",
        "data": data,
    }


def _send(envelope: dict[str, object]) -> None:
    import os

    internal_token = os.environ.get("WORKFLOW_INTERNAL_TOKEN", "")
    if not internal_token:
        raise RuntimeError("WORKFLOW_INTERNAL_TOKEN is required for event publication")
    request = Request(
        os.environ.get("LOCAL_EVENT_BUS_URL", "http://local-workflow:8020/events"),
        data=json.dumps(envelope).encode("utf-8"),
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
    with Session(get_engine()) as session, session.begin():
        records = session.scalars(
            select(OutgoingEventRecord)
            .where(
                OutgoingEventRecord.published_at.is_(None), OutgoingEventRecord.publish_attempts < 8
            )
            .order_by(OutgoingEventRecord.occurred_at, OutgoingEventRecord.event_id)
            .with_for_update(skip_locked=True)
            .limit(50)
        ).all()
        for record in records:
            try:
                _send(envelope_for(record))
                record.published_at = datetime.now(UTC)
                sent += 1
            except (HTTPError, URLError, TimeoutError, ValueError, RuntimeError) as error:
                record.publish_attempts += 1
                record.last_error = str(error)[:1000]
                logger.error(
                    json.dumps(
                        {
                            "message": "outbox publish failed",
                            "event_id": str(record.event_id),
                            "error": str(error),
                        },
                        sort_keys=True,
                    )
                )
    return sent


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    install_secret_redaction()
    initialize_schema()
    while True:
        try:
            count = run_once()
            if count:
                logger.info(json.dumps({"message": "outbox batch published", "count": count}))
        except Exception:
            logger.exception("Payment outbox polling failed")
        time.sleep(float(os.environ.get("OUTBOX_POLL_SECONDS", "0.5")))


if __name__ == "__main__":
    main()
