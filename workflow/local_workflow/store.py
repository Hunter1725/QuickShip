"""Durable SQLite-backed local bus, queue leases, deduplication, and saga state."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from quickship_security.observability import DLQ_COUNT, QUEUE_DEPTH, QUEUE_OLDEST_AGE

from .resources import DLQ_SOURCES, QUEUES, ROUTES


def utc_now() -> datetime:
    return datetime.now(UTC)


class LocalStore:
    """Keep local messaging state durable across worker and container restarts."""

    def __init__(self, database_path: str | Path, max_attempts: int = 3) -> None:
        self.database_path = str(database_path)
        self.max_attempts = max_attempts
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS published_events (
                    event_id TEXT PRIMARY KEY,
                    envelope TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS queue_messages (
                    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    queue_name TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    envelope TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    receive_count INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT NOT NULL,
                    locked_until TEXT,
                    last_error TEXT,
                    UNIQUE(queue_name, event_id)
                );
                CREATE INDEX IF NOT EXISTS queue_pending_idx
                    ON queue_messages(queue_name, status, next_attempt_at);
                CREATE TABLE IF NOT EXISTS processed_messages (
                    consumer_name TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    processed_at TEXT NOT NULL,
                    PRIMARY KEY(consumer_name, event_id)
                );
                CREATE TABLE IF NOT EXISTS sagas (
                    order_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    state TEXT NOT NULL,
                    deadline_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS saga_deadline_idx ON sagas(deadline_at, status);
                CREATE TABLE IF NOT EXISTS inventory_reservations (
                    order_id TEXT NOT NULL,
                    product_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    released INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(order_id, product_id)
                );
                CREATE TABLE IF NOT EXISTS shipments (
                    order_id TEXT PRIMARY KEY,
                    shipment_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS notification_records (
                    order_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    notified_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS topic_publications (
                    topic_name TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    PRIMARY KEY(topic_name, event_id)
                );
                CREATE TABLE IF NOT EXISTS local_resources (
                    resource_type TEXT NOT NULL,
                    resource_name TEXT NOT NULL,
                    attributes TEXT NOT NULL,
                    PRIMARY KEY(resource_type, resource_name)
                );
                CREATE TABLE IF NOT EXISTS development_controls (
                    control_name TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    value TEXT NOT NULL,
                    PRIMARY KEY(control_name, order_id)
                );
                CREATE TABLE IF NOT EXISTS security_audit_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                );
                """
            )
            for queue_name, dlq_name in QUEUES.items():
                db.execute(
                    "INSERT OR IGNORE INTO local_resources "
                    "(resource_type, resource_name, attributes) "
                    "VALUES ('sqs', ?, ?)",
                    (queue_name, json.dumps({"dead_letter_queue": dlq_name})),
                )
                db.execute(
                    "INSERT OR IGNORE INTO local_resources "
                    "(resource_type, resource_name, attributes) "
                    "VALUES ('sqs-dlq', ?, '{}')",
                    (dlq_name,),
                )
            db.execute(
                "INSERT OR IGNORE INTO local_resources "
                "(resource_type, resource_name, attributes) "
                "VALUES ('eventbridge-bus', 'quickship-event-bus', '{}')"
            )
            db.execute(
                "INSERT OR IGNORE INTO local_resources(resource_type, resource_name, attributes) "
                "VALUES ('sns-topic', 'quickship-notifications', '{}')"
            )
            for queue_name in ("email-notifications", "audit-notifications"):
                db.execute(
                    "INSERT OR IGNORE INTO local_resources "
                    "(resource_type, resource_name, attributes) "
                    "VALUES ('sns-subscription', 'quickship-notifications->' || ?, '{}')",
                    (queue_name,),
                )

    def resources(self) -> list[dict[str, str]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT resource_type, resource_name, attributes FROM local_resources "
                "ORDER BY resource_type, resource_name"
            ).fetchall()
            return [dict(row) for row in rows]

    def update_metrics(self) -> None:
        """Refresh pending, oldest-message and DLQ gauges from durable local queue rows."""
        grouped: dict[str, list[tuple[str, str]]] = {}
        with self.connect() as db:
            rows = db.execute(
                "SELECT queue_name, status, envelope FROM queue_messages "
                "WHERE status IN ('pending', 'processing')"
            ).fetchall()
            dead_rows = db.execute(
                "SELECT queue_name, COUNT(*) AS count FROM queue_messages "
                "WHERE status='pending' GROUP BY queue_name"
            ).fetchall()
        for row in rows:
            grouped.setdefault(str(row["queue_name"]), []).append(
                (str(row["status"]), str(row["envelope"]))
            )
        for queue_name, dlq_name in QUEUES.items():
            messages = grouped.get(queue_name, [])
            QUEUE_DEPTH.labels(queue_name).set(len(messages))
            ages = []
            for _, envelope_text in messages:
                try:
                    occurred_at = datetime.fromisoformat(
                        json.loads(envelope_text)["occurred_at"].replace("Z", "+00:00")
                    )
                    if occurred_at.tzinfo is None:
                        occurred_at = occurred_at.replace(tzinfo=UTC)
                    ages.append(max(0.0, (utc_now() - occurred_at).total_seconds()))
                except (ValueError, KeyError, TypeError):
                    continue
            QUEUE_OLDEST_AGE.labels(queue_name).set(max(ages, default=0.0))
            dlq_count = next(
                (int(row["count"]) for row in dead_rows if row["queue_name"] == dlq_name), 0
            )
            DLQ_COUNT.labels(dlq_name).set(dlq_count)

    def publish(self, envelope: dict[str, Any], *, validate: bool = True) -> bool:
        from .envelope import validate_envelope

        if validate:
            validate_envelope(envelope)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            inserted = self._publish_in_transaction(db, envelope)
            db.commit()
            return inserted

    def _publish_in_transaction(self, db: sqlite3.Connection, envelope: dict[str, Any]) -> bool:
        event_id = str(envelope.get("event_id", ""))
        event_type = str(envelope.get("event_type", ""))
        if not event_id or not event_type:
            event_id = event_id or f"poison:{datetime.now(UTC).timestamp()}"
        cursor = db.execute(
            "INSERT OR IGNORE INTO published_events(event_id, envelope, created_at) "
            "VALUES (?, ?, ?)",
            (event_id, json.dumps(envelope, separators=(",", ":")), utc_now().isoformat()),
        )
        if cursor.rowcount == 0:
            return False
        queues = ROUTES.get(event_type, ())
        for queue_name in queues:
            db.execute(
                "INSERT OR IGNORE INTO queue_messages "
                "(queue_name, event_id, envelope, status, next_attempt_at) "
                "VALUES (?, ?, ?, 'pending', ?)",
                (
                    queue_name,
                    event_id,
                    json.dumps(envelope, separators=(",", ":")),
                    utc_now().isoformat(),
                ),
            )
        return True

    def claim(self, queue_name: str, lease_seconds: int = 30) -> dict[str, Any] | None:
        now = utc_now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE queue_messages SET status='pending', locked_until=NULL "
                "WHERE queue_name=? AND status='processing' AND locked_until < ?",
                (queue_name, now.isoformat()),
            )
            row = db.execute(
                "SELECT message_id, envelope, receive_count FROM queue_messages "
                "WHERE queue_name=? AND status='pending' AND next_attempt_at<=? "
                "ORDER BY message_id LIMIT 1",
                (queue_name, now.isoformat()),
            ).fetchone()
            if row is None:
                db.commit()
                return None
            db.execute(
                "UPDATE queue_messages SET status='processing', locked_until=? WHERE message_id=?",
                ((now + timedelta(seconds=lease_seconds)).isoformat(), row["message_id"]),
            )
            db.commit()
            return {
                "message_id": row["message_id"],
                "envelope": json.loads(row["envelope"]),
                "receive_count": row["receive_count"],
            }

    def complete(self, message_id: int) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE queue_messages SET status='done', locked_until=NULL WHERE message_id=?",
                (message_id,),
            )

    def fail(self, queue_name: str, message_id: int, error: str) -> bool:
        """Retry with bounded exponential delay, then move to its dedicated DLQ."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT event_id, envelope, receive_count FROM queue_messages WHERE message_id=?",
                (message_id,),
            ).fetchone()
            if row is None:
                db.rollback()
                return False
            attempts = int(row["receive_count"]) + 1
            dlq = QUEUES[queue_name]
            if attempts >= self.max_attempts:
                db.execute(
                    "UPDATE queue_messages SET status='dead', receive_count=?, last_error=?, "
                    "locked_until=NULL "
                    "WHERE message_id=?",
                    (attempts, error[:1000], message_id),
                )
                db.execute(
                    "INSERT OR IGNORE INTO queue_messages "
                    "(queue_name, event_id, envelope, status, receive_count, next_attempt_at, "
                    "last_error) "
                    "VALUES (?, ?, ?, 'pending', ?, ?, ?)",
                    (
                        dlq,
                        row["event_id"],
                        row["envelope"],
                        attempts,
                        utc_now().isoformat(),
                        error[:1000],
                    ),
                )
                db.commit()
                return True
            delay = min(2 ** (attempts - 1), 30)
            db.execute(
                "UPDATE queue_messages SET status='pending', receive_count=?, last_error=?, "
                "next_attempt_at=?, locked_until=NULL WHERE message_id=?",
                (
                    attempts,
                    error[:1000],
                    (utc_now() + timedelta(seconds=delay)).isoformat(),
                    message_id,
                ),
            )
            db.commit()
            return False

    def redrive(
        self,
        dlq_name: str,
        event_id: str | None = None,
        *,
        actor_id: str,
        reason: str,
    ) -> int:
        source = DLQ_SOURCES.get(dlq_name)
        if source is None:
            raise ValueError(f"Unknown dead-letter queue {dlq_name}")
        if not actor_id.strip() or not reason.strip():
            raise ValueError("Redrive actor and reason are required")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            query = (
                "SELECT message_id, event_id FROM queue_messages "
                "WHERE queue_name=? AND status='pending'"
            )
            params: list[Any] = [dlq_name]
            if event_id:
                query += " AND event_id=?"
                params.append(event_id)
            rows = db.execute(query, params).fetchall()
            for row in rows:
                db.execute(
                    "UPDATE queue_messages SET status='done' WHERE message_id=?",
                    (row["message_id"],),
                )
                db.execute(
                    "UPDATE queue_messages SET status='pending', receive_count=0, last_error=NULL, "
                    "next_attempt_at=?, locked_until=NULL WHERE queue_name=? AND event_id=?",
                    (utc_now().isoformat(), source, row["event_id"]),
                )
            db.execute(
                "INSERT INTO security_audit_records "
                "(actor_id, action, resource_id, reason, occurred_at) "
                "VALUES (?, 'operations.dlq_redrive', ?, ?, ?)",
                (actor_id, dlq_name, reason.strip(), utc_now().isoformat()),
            )
            db.commit()
            return len(rows)

    def duplicate(self, queue_name: str, event_id: str) -> bool:
        with self.connect() as db:
            cursor = db.execute(
                "UPDATE queue_messages SET status='pending', next_attempt_at=?, locked_until=NULL "
                "WHERE queue_name=? AND event_id=? AND status='done'",
                (utc_now().isoformat(), queue_name, event_id),
            )
            return cursor.rowcount == 1

    def queue_messages(
        self, queue_name: str, *, pending_only: bool = False
    ) -> list[dict[str, Any]]:
        with self.connect() as db:
            query = (
                "SELECT event_id, envelope, status, receive_count, last_error "
                "FROM queue_messages WHERE queue_name=?"
            )
            if pending_only:
                query += " AND status='pending'"
            query += " ORDER BY message_id"
            rows = db.execute(query, (queue_name,)).fetchall()
            return [
                {
                    "event_id": row["event_id"],
                    "envelope": json.loads(row["envelope"]),
                    "status": row["status"],
                    "receive_count": row["receive_count"],
                    "last_error": row["last_error"],
                }
                for row in rows
            ]

    def set_control(self, control_name: str, order_id: str, value: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO development_controls(control_name, order_id, value) VALUES (?, ?, ?) "
                "ON CONFLICT(control_name, order_id) DO UPDATE SET value=excluded.value",
                (control_name, order_id, value),
            )

    def get_control(self, control_name: str, order_id: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT value FROM development_controls WHERE control_name=? AND order_id=?",
                (control_name, order_id),
            ).fetchone()
            return str(row["value"]) if row else None

    def take_control(self, control_name: str, order_id: str) -> str | None:
        """Read and consume one-shot development behavior atomically."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM development_controls WHERE control_name=? AND order_id=?",
                (control_name, order_id),
            ).fetchone()
            if row is not None:
                db.execute(
                    "DELETE FROM development_controls WHERE control_name=? AND order_id=?",
                    (control_name, order_id),
                )
            db.commit()
            return str(row["value"]) if row else None

    def get_saga(self, order_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM sagas WHERE order_id=?", (order_id,)).fetchone()
            if row is None:
                return None
            return {
                "order_id": row["order_id"],
                "status": row["status"],
                "state": json.loads(row["state"]),
                "deadline_at": row["deadline_at"],
                "updated_at": row["updated_at"],
            }

    def due_sagas(self, now: datetime | None = None) -> list[dict[str, Any]]:
        timestamp = (now or utc_now()).isoformat()
        with self.connect() as db:
            rows = db.execute(
                "SELECT order_id, status, state, deadline_at FROM sagas "
                "WHERE deadline_at<=? AND status NOT IN ('COMPLETED','CANCELLED','TIMED_OUT')",
                (timestamp,),
            ).fetchall()
            return [dict(row) | {"state": json.loads(row["state"])} for row in rows]

    def record_effect(
        self,
        consumer_name: str,
        event_id: str,
        apply: Callable[[sqlite3.Connection], None],
        output_events: Sequence[dict[str, Any]],
    ) -> bool:
        """Atomically commit local consumer effects, idempotency key, and produced events."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute(
                "SELECT 1 FROM processed_messages WHERE consumer_name=? AND event_id=?",
                (consumer_name, event_id),
            ).fetchone()
            if exists:
                db.commit()
                return False
            apply(db)
            for output in output_events:
                self._publish_in_transaction(db, output)
            db.execute(
                "INSERT INTO processed_messages "
                "(consumer_name, event_id, processed_at) VALUES (?, ?, ?)",
                (consumer_name, event_id, utc_now().isoformat()),
            )
            db.commit()
            return True
