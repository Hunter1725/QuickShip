"""Local queue consumers and persisted Order saga orchestration."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
from opentelemetry import propagate
from quickship_security.observability import (
    SAGA_COMPLETIONS,
    SAGA_FAILURES,
    causation_id_var,
    correlation_id_var,
    event_id_var,
    order_id_var,
    start_consumer_span,
)

from .envelope import make_envelope, validate_envelope
from .store import LocalStore, utc_now

logger = logging.getLogger("quickship.local_workflow")
WORK_QUEUES = (
    "payment-order-submitted",
    "inventory-command",
    "shipping-command",
    "workflow-saga",
    "notification-dispatch",
    "email-notifications",
    "audit-notifications",
)
_EVENT_MILESTONES = {
    "OrderSubmitted": "PENDING_PAYMENT",
    "PaymentAuthorized": "PAYMENT_AUTHORIZED",
    "PaymentRejected": "PAYMENT_REJECTED",
    "InventoryReserved": "INVENTORY_RESERVED",
    "InventoryReservationFailed": "INVENTORY_FAILED",
    "InventoryReleased": "INVENTORY_RELEASED",
    "ShipmentCreated": "SHIPMENT_CREATED",
    "ShipmentCreationFailed": "SHIPMENT_FAILED",
    "PaymentRefunded": "PAYMENT_REFUNDED",
    "OrderConfirmed": "CONFIRMED",
    "OrderCancelled": "CANCELLED",
}


class WorkflowEngine:
    """Drive local event consumers while retaining all queue and saga state."""

    def __init__(
        self,
        store: LocalStore,
        *,
        payment_url: str | None = None,
        ordering_url: str | None = None,
        saga_timeout_seconds: int = 300,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.store = store
        self.payment_url = (
            payment_url or os.environ.get("PAYMENT_SERVICE_URL", "http://payment:8001")
        ).rstrip("/")
        self.ordering_url = (
            ordering_url or os.environ.get("ORDERING_SERVICE_URL", "http://ordering:8000")
        ).rstrip("/")
        self.saga_timeout_seconds = saga_timeout_seconds
        self._http = http_client or httpx.Client(timeout=5.0)

    def tick(self, limit: int = 100) -> int:
        processed = 0
        made_progress = True
        while processed < limit and made_progress:
            made_progress = False
            for queue_name in WORK_QUEUES:
                if processed >= limit:
                    break
                if self.process_one(queue_name):
                    processed += 1
                    made_progress = True
        return processed

    def process_one(self, queue_name: str) -> bool:
        message = self.store.claim(queue_name)
        if message is None:
            return False
        envelope = message["envelope"]
        correlation_token = correlation_id_var.set(str(envelope.get("correlation_id", "")))
        causation_token = causation_id_var.set(str(envelope.get("causation_id") or ""))
        order_token = order_id_var.set(str(envelope.get("aggregate_id", "")))
        event_token = event_id_var.set(str(envelope.get("event_id", "")))
        try:
            with start_consumer_span(
                f"{queue_name} process", str(envelope.get("traceparent", ""))
            ) as span:
                span.set_attribute("messaging.destination.name", queue_name)
                span.set_attribute("messaging.message.id", str(envelope.get("event_id", "")))
                span.set_attribute("quickship.order_id", str(envelope.get("aggregate_id", "")))
                try:
                    validate_envelope(envelope)
                    self._dispatch(queue_name, envelope)
                except Exception as error:
                    is_dlq = self.store.fail(queue_name, message["message_id"], str(error))
                    logger.warning(
                        "consumer failed",
                        extra={"error_code": type(error).__name__},
                    )
                    if is_dlq:
                        span.set_attribute("messaging.message.dead_lettered", True)
                    return True
                self.store.complete(message["message_id"])
                logger.info("consumer completed")
                return True
        finally:
            correlation_id_var.reset(correlation_token)
            causation_id_var.reset(causation_token)
            order_id_var.reset(order_token)
            event_id_var.reset(event_token)

    def expire_sagas(self) -> int:
        expired = 0
        for saga in self.store.due_sagas():
            order_id = saga["order_id"]
            state = saga["state"]
            event_id = str(uuid4())
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if (
                    db.execute(
                        "SELECT 1 FROM sagas WHERE order_id=? AND status=? AND deadline_at<=?",
                        (order_id, saga["status"], utc_now().isoformat()),
                    ).fetchone()
                    is None
                ):
                    db.rollback()
                    continue
                try:
                    if saga["status"] == "PAYMENT_PENDING":
                        self._ordering(
                            order_id,
                            "cancel",
                            "Payment authorization timed out",
                            state,
                            state.get("last_event_id"),
                        )
                        status = "TIMED_OUT"
                        outputs: list[dict[str, Any]] = []
                    elif saga["status"] == "INVENTORY_PENDING":
                        status = "REFUND_PENDING"
                        outputs = [
                            self._command(
                                "RefundPayment",
                                order_id,
                                {"reason": "Payment authorization timed out"},
                                state,
                                event_id,
                            )
                        ]
                    elif saga["status"] == "SHIPPING_PENDING":
                        status = "RELEASE_PENDING"
                        outputs = [
                            self._command(
                                "ReleaseInventoryRequested", order_id, {}, state, event_id
                            )
                        ]
                    else:
                        continue
                except Exception:
                    db.rollback()
                    continue
                state["last_error"] = "Saga step deadline expired"
                self._write_saga(db, order_id, status, state, self._deadline())
                for output in outputs:
                    self.store._publish_in_transaction(db, output)
                db.commit()
                expired += 1
        return expired

    def _dispatch(self, queue_name: str, event: dict[str, Any]) -> None:
        if queue_name == "payment-order-submitted":
            if event["event_type"] == "RefundPayment":
                self._payment_command(event)
            else:
                self._payment_order_submitted(event)
        elif queue_name == "inventory-command":
            self._inventory_command(event)
        elif queue_name == "shipping-command":
            self._shipping_command(event)
        elif queue_name == "workflow-saga":
            self._saga_event(event)
        elif queue_name == "notification-dispatch":
            self._notification_dispatch(event)
        elif queue_name in ("email-notifications", "audit-notifications"):
            self._notification_sink(queue_name, event)

    def _payment_order_submitted(self, event: dict[str, Any]) -> None:
        order_id = event["aggregate_id"]
        scenario = self.store.get_control("payment", order_id)
        if scenario:
            self._http.post(
                f"{self.payment_url}/internal/dev/orders/{order_id}/scenario",
                json={"scenario": scenario},
                headers=self._internal_headers(),
            ).raise_for_status()
            self.store.take_control("payment", order_id)
        self._http.post(
            f"{self.payment_url}/internal/events", json=event, headers=self._internal_headers()
        ).raise_for_status()

    def _payment_command(self, event: dict[str, Any]) -> None:
        if event["event_type"] != "RefundPayment":
            raise ValueError("Unsupported Payment command")
        order_id = event["aggregate_id"]
        self._http.post(
            f"{self.payment_url}/internal/orders/{order_id}/refund",
            json={
                "event_id": event["event_id"],
                "correlation_id": event["correlation_id"],
                "traceparent": event["traceparent"],
                "reason": event["data"].get("reason", "Automated saga compensation"),
            },
            headers=self._internal_headers(),
        ).raise_for_status()

    def _inventory_command(self, event: dict[str, Any]) -> None:
        event_id = event["event_id"]
        order_id = event["aggregate_id"]
        event_type = event["event_type"]
        is_release = event_type == "ReleaseInventoryRequested"
        if event_type not in ("InventoryReservationRequested", "ReleaseInventoryRequested"):
            raise ValueError("Unsupported Inventory command")
        control = self.store.get_control("inventory", order_id) if not is_release else None
        fail = control in ("fail", "fail_once")
        output_type = (
            "InventoryReservationFailed"
            if fail
            else "InventoryReleased"
            if is_release
            else "InventoryReserved"
        )
        data: dict[str, Any] = {"order_id": order_id}
        if fail:
            data["reason"] = "Development inventory reservation failure"
        if not is_release and not fail:
            data["items"] = event["data"]["items"]
        output = self._derived(output_type, event, data)

        def apply(db: sqlite3.Connection) -> None:
            if control == "fail_once":
                db.execute(
                    "DELETE FROM development_controls "
                    "WHERE control_name='inventory' AND order_id=?",
                    (order_id,),
                )
            if is_release:
                db.execute(
                    "UPDATE inventory_reservations SET released=1 WHERE order_id=?", (order_id,)
                )
            elif not fail:
                for item in event["data"]["items"]:
                    db.execute(
                        "INSERT OR IGNORE INTO inventory_reservations "
                        "(order_id, product_id, quantity) VALUES (?, ?, ?)",
                        (order_id, item["product_id"], item["quantity"]),
                    )

        self.store.record_effect(f"inventory.{event_type}.v1", event_id, apply, [output])

    def _shipping_command(self, event: dict[str, Any]) -> None:
        if event["event_type"] != "ShipmentCreationRequested":
            raise ValueError("Unsupported Shipping command")
        order_id = event["aggregate_id"]
        event_id = event["event_id"]
        control = self.store.get_control("shipping", order_id)
        fail = control in ("fail", "fail_once")
        output_type = "ShipmentCreationFailed" if fail else "ShipmentCreated"
        shipment_id = str(uuid4())
        data = {"order_id": order_id}
        if fail:
            data["reason"] = "Development shipment creation failure"
        else:
            data["shipment_id"] = shipment_id
        output = self._derived(output_type, event, data)

        def apply(db: sqlite3.Connection) -> None:
            if control == "fail_once":
                db.execute(
                    "DELETE FROM development_controls WHERE control_name='shipping' AND order_id=?",
                    (order_id,),
                )
            if not fail:
                db.execute(
                    "INSERT OR IGNORE INTO shipments "
                    "(order_id, shipment_id, created_at) VALUES (?, ?, ?)",
                    (order_id, shipment_id, utc_now().isoformat()),
                )

        self.store.record_effect("shipping.create_shipment.v1", event_id, apply, [output])

    def _saga_event(self, event: dict[str, Any]) -> None:
        event_id = event["event_id"]
        event_type = event["event_type"]
        order_id = str(event.get("data", {}).get("order_id", event["aggregate_id"]))
        consumer_name = "ordering.order_saga.v1"
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM processed_messages WHERE consumer_name=? AND event_id=?",
                (consumer_name, event_id),
            ).fetchone():
                db.commit()
                return
            row = db.execute(
                "SELECT status, state FROM sagas WHERE order_id=?", (order_id,)
            ).fetchone()
            state = json.loads(row["state"]) if row else {}
            status = row["status"] if row else "PAYMENT_PENDING"
            db.commit()

        outputs: list[dict[str, Any]] = []
        deadline = self._deadline()
        callback: tuple[str, str] | None = None

        if event_type == "OrderSubmitted":
            if row is None:
                state = {
                    "correlation_id": event["correlation_id"],
                    "traceparent": event["traceparent"],
                    "order_number": event["data"]["order_number"],
                    "items": event["data"]["items"],
                    "milestones": ["DRAFT", "PENDING_PAYMENT"],
                    "last_event_id": event_id,
                }
                status = "PAYMENT_PENDING"
        elif row is None and event_type == "OrderCancelled":
            state = {
                "correlation_id": event["correlation_id"],
                "traceparent": event["traceparent"],
                "milestones": ["DRAFT"],
                "last_error": event["data"].get("reason", "Order cancelled"),
            }
            status = "CANCELLED"
        elif row is None:
            raise RuntimeError("Saga state is missing; OrderSubmitted must be processed first")
        elif event_type == "PaymentAuthorized":
            if status == "TIMED_OUT":
                status = "REFUND_PENDING"
                outputs.append(
                    self._command(
                        "RefundPayment",
                        order_id,
                        {"reason": "Payment authorization completed after saga timeout"},
                        state,
                        event_id,
                    )
                )
            elif status == "PAYMENT_PENDING":
                callback = ("payment-authorized", "")
                status = "INVENTORY_PENDING"
                outputs.append(
                    self._command(
                        "InventoryReservationRequested",
                        order_id,
                        {"items": state["items"]},
                        state,
                        event_id,
                    )
                )
        elif event_type == "PaymentRejected":
            reason = event["data"].get("reason", "Payment rejected")
            callback = ("cancel", reason)
            status = "CANCELLED"
            state["last_error"] = reason
        elif event_type == "InventoryReserved" and status == "INVENTORY_PENDING":
            callback = ("inventory-reserved", "")
            status = "SHIPPING_PENDING"
            outputs.append(
                self._command("ShipmentCreationRequested", order_id, {}, state, event_id)
            )
        elif event_type == "InventoryReservationFailed":
            status = "REFUND_PENDING"
            state["last_error"] = event["data"].get("reason", "Inventory reservation failed")
            outputs.append(
                self._command(
                    "RefundPayment",
                    order_id,
                    {"reason": state["last_error"]},
                    state,
                    event_id,
                )
            )
        elif event_type == "ShipmentCreated":
            callback = ("confirm", "")
            status = "CONFIRMATION_PENDING"
        elif event_type == "ShipmentCreationFailed":
            status = "RELEASE_PENDING"
            state["last_error"] = event["data"].get("reason", "Shipment creation failed")
            outputs.append(
                self._command("ReleaseInventoryRequested", order_id, {}, state, event_id)
            )
        elif event_type == "InventoryReleased" and status == "RELEASE_PENDING":
            status = "REFUND_PENDING"
            outputs.append(
                self._command(
                    "RefundPayment",
                    order_id,
                    {"reason": state.get("last_error", "Shipment creation failed")},
                    state,
                    event_id,
                )
            )
        elif event_type == "PaymentRefunded":
            if status not in ("CANCELLED", "COMPLETED"):
                callback = ("cancel", state.get("last_error", "Order workflow compensated"))
                status = "CANCELLED"
        elif event_type == "OrderConfirmed":
            status = "COMPLETED"
        elif event_type == "OrderCancelled":
            status = "CANCELLED"
            state["last_error"] = event["data"].get("reason", "Order cancelled")

        milestone = _EVENT_MILESTONES.get(event_type)
        if milestone:
            milestones = state.setdefault("milestones", ["DRAFT"])
            if milestone not in milestones:
                milestones.append(milestone)

        if callback:
            self._ordering(order_id, callback[0], callback[1], state, event_id)
        state["last_event_id"] = event_id
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM processed_messages WHERE consumer_name=? AND event_id=?",
                (consumer_name, event_id),
            ).fetchone():
                db.commit()
                return
            self._write_saga(db, order_id, status, state, deadline)
            for output in outputs:
                self.store._publish_in_transaction(db, output)
            db.execute(
                "INSERT INTO processed_messages "
                "(consumer_name, event_id, processed_at) VALUES (?, ?, ?)",
                (consumer_name, event_id, utc_now().isoformat()),
            )
            db.commit()

    def _notification_dispatch(self, event: dict[str, Any]) -> None:
        if event["event_type"] != "OrderConfirmed":
            raise ValueError("Notification dispatch accepts OrderConfirmed only")
        order_id = event["aggregate_id"]
        outputs = [
            self._derived(
                "EmailNotification",
                event,
                {"order_id": order_id, "order_number": event["data"]["order_number"]},
            ),
            self._derived(
                "AuditNotification", event, {"order_id": order_id, "event_type": "OrderConfirmed"}
            ),
        ]

        def apply(db: sqlite3.Connection) -> None:
            db.execute(
                "INSERT OR IGNORE INTO notification_records "
                "(order_id, event_id, notified_at, payload) VALUES (?, ?, ?, ?)",
                (order_id, event["event_id"], utc_now().isoformat(), json.dumps(event["data"])),
            )
            db.execute(
                "INSERT OR IGNORE INTO topic_publications "
                "(topic_name, event_id, payload, published_at) VALUES (?, ?, ?, ?)",
                (
                    "quickship-notifications",
                    event["event_id"],
                    json.dumps(event),
                    utc_now().isoformat(),
                ),
            )

        self.store.record_effect("notification.dispatch.v1", event["event_id"], apply, outputs)

    def _notification_sink(self, queue_name: str, event: dict[str, Any]) -> None:
        self.store.record_effect(f"{queue_name}.v1", event["event_id"], lambda _db: None, [])

    def _ordering(
        self,
        order_id: str,
        action: str,
        reason: str,
        state: dict[str, Any],
        causation_id: str | None = None,
    ) -> None:
        response = self._http.post(
            f"{self.ordering_url}/internal/workflow/orders/{order_id}/{action}",
            json={
                "reason": reason,
                "correlation_id": state.get("correlation_id", order_id),
                "causation_id": causation_id,
                "traceparent": state.get("traceparent"),
            },
            headers={
                "traceparent": state.get("traceparent", ""),
                **self._internal_headers(),
            },
        )
        response.raise_for_status()

    def _command(
        self,
        event_type: str,
        order_id: str,
        data: dict[str, Any],
        state: dict[str, Any],
        causation_id: str,
    ) -> dict[str, Any]:
        return make_envelope(
            event_type,
            UUID(order_id),
            data,
            correlation_id=UUID(state.get("correlation_id", order_id)),
            causation_id=UUID(causation_id),
            traceparent=self._current_traceparent() or state.get("traceparent"),
        )

    @staticmethod
    def _derived(event_type: str, cause: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
        carrier: dict[str, str] = {}
        propagate.inject(carrier)
        return make_envelope(
            event_type,
            UUID(cause["aggregate_id"]),
            data,
            correlation_id=UUID(cause["correlation_id"]),
            causation_id=UUID(cause["event_id"]),
            traceparent=carrier.get("traceparent", cause["traceparent"]),
        )

    @staticmethod
    def _current_traceparent() -> str | None:
        carrier: dict[str, str] = {}
        propagate.inject(carrier)
        return carrier.get("traceparent")

    def _deadline(self) -> str:
        return (utc_now() + timedelta(seconds=self.saga_timeout_seconds)).isoformat()

    @staticmethod
    def _internal_headers() -> dict[str, str]:
        headers = {
            "X-QuickShip-Workflow-Token": os.environ.get("WORKFLOW_INTERNAL_TOKEN", ""),
            "X-Correlation-ID": correlation_id_var.get(),
            "X-Causation-ID": causation_id_var.get(),
        }
        propagate.inject(headers)
        return headers

    @staticmethod
    def _write_saga(
        db: sqlite3.Connection,
        order_id: str,
        status: str,
        state: dict[str, Any],
        deadline: str,
    ) -> None:
        prior = db.execute("SELECT status FROM sagas WHERE order_id=?", (order_id,)).fetchone()
        previous_status = str(prior["status"]) if prior else ""
        if status == "COMPLETED" and previous_status != "COMPLETED":
            SAGA_COMPLETIONS.inc()
        if status in {"CANCELLED", "TIMED_OUT"} and previous_status not in {
            "CANCELLED",
            "TIMED_OUT",
        }:
            SAGA_FAILURES.labels("timeout" if status == "TIMED_OUT" else "cancelled").inc()
        now = utc_now().isoformat()
        db.execute(
            "INSERT INTO sagas(order_id, status, state, deadline_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(order_id) DO UPDATE SET status=excluded.status, state=excluded.state, "
            "deadline_at=excluded.deadline_at, updated_at=excluded.updated_at",
            (order_id, status, json.dumps(state), deadline, now),
        )
