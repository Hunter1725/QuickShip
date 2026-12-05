"""Read low-overhead queue depth and oldest active message age from local SQLite."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime


QUEUE_NAMES = (
    "payment-order-submitted",
    "payment-dlq",
    "inventory-command",
    "inventory-dlq",
    "shipping-command",
    "shipping-dlq",
    "workflow-saga",
    "workflow-saga-dlq",
    "notification-dispatch",
    "notification-dlq",
    "email-notifications",
    "email-notifications-dlq",
    "audit-notifications",
    "audit-notifications-dlq",
)


def main() -> None:
    database_path = os.environ.get("LOCAL_WORKFLOW_DB", "/data/local-workflow.sqlite3")
    now = datetime.now(UTC)
    metrics = {name: {"depth": 0, "oldest_message_age_seconds": 0.0} for name in QUEUE_NAMES}

    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True, timeout=5)
    try:
        rows = connection.execute(
            "SELECT queue_name, envelope FROM queue_messages "
            "WHERE status IN ('pending', 'processing') ORDER BY message_id"
        )
        oldest_by_queue: dict[str, datetime] = {}
        for queue_name, serialized_envelope in rows:
            if queue_name not in metrics:
                metrics[queue_name] = {"depth": 0, "oldest_message_age_seconds": 0.0}
            metrics[queue_name]["depth"] += 1
            envelope = json.loads(serialized_envelope)
            occurred_at = datetime.fromisoformat(envelope["occurred_at"].replace("Z", "+00:00"))
            previous = oldest_by_queue.get(queue_name)
            if previous is None or occurred_at < previous:
                oldest_by_queue[queue_name] = occurred_at

        for queue_name, occurred_at in oldest_by_queue.items():
            metrics[queue_name]["oldest_message_age_seconds"] = max(
                0.0, (now - occurred_at.astimezone(UTC)).total_seconds()
            )
    finally:
        connection.close()

    print(json.dumps({"sampled_at": now.isoformat(), "queues": metrics}, separators=(",", ":")))


if __name__ == "__main__":
    main()
