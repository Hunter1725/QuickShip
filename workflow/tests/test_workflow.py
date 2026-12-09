"""Local integration tests for saga branches, queue durability, and redrive."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import httpx
import pytest

from local_workflow.engine import WorkflowEngine
from local_workflow.envelope import InvalidEnvelope, make_envelope, validate_envelope
from local_workflow.store import LocalStore, utc_now

PRODUCT_ID = UUID("19e6ed76-67f6-48b0-8c72-18a07fbe8c0d")


class FakeServices:
    """In-process idempotent Payment and Ordering service boundaries."""

    def __init__(self, store: LocalStore) -> None:
        self.store = store
        self.payment_events: dict[str, dict[str, str]] = {}
        self.refund_events: dict[str, dict[str, str]] = {}
        self.payment_seen: set[str] = set()
        self.order_actions: list[tuple[str, str]] = []
        self.scenarios: dict[str, str] = {}
        self.fail_payment_attempts = 0
        self.refund_count = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        payload = json.loads(request.content) if request.content else {}
        if path.endswith("/scenario"):
            order_id = path.split("/")[-2]
            self.scenarios[order_id] = payload["scenario"]
            return httpx.Response(200, json={"status": "configured"})
        if path == "/internal/events":
            if self.fail_payment_attempts:
                self.fail_payment_attempts -= 1
                return httpx.Response(503, json={"detail": "temporary provider failure"})
            event_id = payload["event_id"]
            order_id = payload["aggregate_id"]
            if event_id not in self.payment_seen:
                self.payment_seen.add(event_id)
                event_type = (
                    "PaymentRejected"
                    if self.scenarios.get(order_id) == "reject"
                    else "PaymentAuthorized"
                )
                payment_id = str(uuid4())
                self.payment_events[order_id] = {"payment_id": payment_id, "event_type": event_type}
                data = {
                    "payment_id": payment_id,
                    "order_id": order_id,
                    "amount": payload["data"]["subtotal"]["amount"],
                    "currency": payload["data"]["subtotal"]["currency"],
                }
                if event_type == "PaymentRejected":
                    data["reason"] = "Development rejection"
                self.store.publish(
                    make_envelope(
                        event_type,
                        UUID(payment_id),
                        data,
                        correlation_id=UUID(payload["correlation_id"]),
                        causation_id=UUID(event_id),
                        traceparent=payload["traceparent"],
                    )
                )
            return httpx.Response(200, json={"status": "processed"})
        if path.endswith("/refund") and path.startswith("/internal/orders/"):
            order_id = path.split("/")[-2]
            if order_id not in self.refund_events:
                self.refund_count += 1
                payment = self.payment_events[order_id]
                event = make_envelope(
                    "PaymentRefunded",
                    UUID(payment["payment_id"]),
                    {
                        "payment_id": payment["payment_id"],
                        "order_id": order_id,
                        "amount": "10.00",
                        "currency": "USD",
                    },
                    correlation_id=UUID(payload["correlation_id"]),
                    causation_id=UUID(payload["event_id"]),
                    traceparent=payload.get("traceparent"),
                )
                self.store.publish(event)
                self.refund_events[order_id] = {"event_id": event["event_id"]}
            return httpx.Response(200, json={"status": "REFUNDED"})
        if path.startswith("/internal/workflow/orders/"):
            parts = path.split("/")
            order_id, action = parts[-2], parts[-1]
            self.order_actions.append((order_id, action))
            if action == "confirm":
                self.store.publish(
                    make_envelope(
                        "OrderConfirmed",
                        UUID(order_id),
                        {"order_number": f"QS-{order_id[:8]}"},
                        correlation_id=UUID(payload.get("correlation_id", order_id)),
                        causation_id=uuid4(),
                    )
                )
            return httpx.Response(200, json={"order_id": order_id, "status": action})
        return httpx.Response(404, json={"detail": "not found"})


@pytest.fixture
def setup(tmp_path):
    store = LocalStore(tmp_path / "workflow.sqlite3", max_attempts=3)
    services = FakeServices(store)
    client = httpx.Client(transport=httpx.MockTransport(services.handle))
    engine = WorkflowEngine(
        store,
        payment_url="http://payment",
        ordering_url="http://ordering",
        saga_timeout_seconds=60,
        http_client=client,
    )
    return store, services, engine


def order_submitted(store: LocalStore, *, order_id: UUID | None = None) -> dict[str, object]:
    selected = order_id or uuid4()
    event = make_envelope(
        "OrderSubmitted",
        selected,
        {
            "order_number": f"QS-{selected.hex[:12].upper()}",
            "subtotal": {"amount": "10.00", "currency": "USD"},
            "items": [
                {
                    "product_id": str(PRODUCT_ID),
                    "product_name": "Sample item",
                    "quantity": 2,
                    "unit_price": "5.00",
                    "currency": "USD",
                }
            ],
        },
    )
    store.publish(event)
    return event


def test_event_envelope_has_version_correlation_causation_and_trace_context() -> None:
    order_id = uuid4()
    event = make_envelope("OrderCancelled", order_id, {"reason": "test"}, causation_id=uuid4())
    validate_envelope(event)
    assert event["specversion"] == "1.0"
    assert event["schema_version"] == 1
    assert event["correlation_id"] == str(order_id)
    assert event["causation_id"] is not None
    assert len(event["traceparent"].split("-")) == 4


def test_json_schema_rejects_invalid_order_snapshot() -> None:
    event = make_envelope("OrderCancelled", uuid4(), {"reason": "test"})
    event["event_type"] = "OrderSubmitted"
    with pytest.raises(InvalidEnvelope):
        validate_envelope(event)


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        (None, "COMPLETED"),
        ("payment", "CANCELLED"),
        ("inventory", "CANCELLED"),
        ("shipping", "CANCELLED"),
    ],
)
def test_complete_workflow_and_compensations(setup, scenario, expected) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    order_id = event["aggregate_id"]
    if scenario == "payment":
        store.set_control("payment", order_id, "reject")
    elif scenario == "inventory":
        store.set_control("inventory", order_id, "fail")
    elif scenario == "shipping":
        store.set_control("shipping", order_id, "fail")

    engine.tick()

    saga = store.get_saga(order_id)
    assert saga is not None
    assert saga["status"] == expected
    milestones = saga["state"]["milestones"]
    with store.connect() as db:
        reservations = db.execute(
            "SELECT COUNT(*) AS count FROM inventory_reservations WHERE order_id=?", (order_id,)
        ).fetchone()["count"]
        shipment_count = db.execute(
            "SELECT COUNT(*) AS count FROM shipments WHERE order_id=?", (order_id,)
        ).fetchone()["count"]
        notification_count = db.execute(
            "SELECT COUNT(*) AS count FROM notification_records WHERE order_id=?", (order_id,)
        ).fetchone()["count"]
        topic_count = db.execute(
            "SELECT COUNT(*) AS count FROM topic_publications WHERE event_id IN "
            "(SELECT event_id FROM notification_records WHERE order_id=?)",
            (order_id,),
        ).fetchone()["count"]
    if scenario == "payment":
        assert "PAYMENT_REJECTED" in milestones
        assert reservations == 0 and shipment_count == 0 and services.refund_count == 0
        assert (order_id, "cancel") in services.order_actions
    elif scenario == "inventory":
        assert "PAYMENT_AUTHORIZED" in milestones
        assert "INVENTORY_FAILED" in milestones
        assert reservations == 0 and shipment_count == 0
        assert services.refund_count == 1
        assert (order_id, "cancel") in services.order_actions
    elif scenario == "shipping":
        assert "INVENTORY_RESERVED" in milestones
        assert "SHIPMENT_FAILED" in milestones
        assert "INVENTORY_RELEASED" in milestones
        assert reservations == 1 and shipment_count == 0
        assert services.refund_count == 1
        assert (order_id, "cancel") in services.order_actions
        with store.connect() as db:
            assert (
                db.execute(
                    "SELECT released FROM inventory_reservations WHERE order_id=?", (order_id,)
                ).fetchone()["released"]
                == 1
            )
    else:
        assert milestones == [
            "DRAFT",
            "PENDING_PAYMENT",
            "PAYMENT_AUTHORIZED",
            "INVENTORY_RESERVED",
            "SHIPMENT_CREATED",
            "CONFIRMED",
        ]
        assert reservations == 1 and shipment_count == 1
        assert notification_count == 1 and topic_count == 1
        assert (order_id, "payment-authorized") in services.order_actions
        assert (order_id, "inventory-reserved") in services.order_actions
        assert (order_id, "confirm") in services.order_actions
        assert store.queue_messages("email-notifications")[0]["status"] == "done"
        assert store.queue_messages("audit-notifications")[0]["status"] == "done"


def test_direct_order_cancellation_creates_saga_explanation(setup) -> None:
    store, _services, engine = setup
    order_id = uuid4()
    event = make_envelope("OrderCancelled", order_id, {"reason": "Customer changed plans"})

    store.publish(event)
    engine.tick()

    saga = store.get_saga(str(order_id))
    assert saga is not None
    assert saga["status"] == "CANCELLED"
    assert saga["state"]["last_error"] == "Customer changed plans"
    assert saga["state"]["milestones"] == ["DRAFT", "CANCELLED"]


def test_duplicate_order_submitted_has_one_payment_and_one_reservation(setup) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    engine.tick()
    assert store.duplicate("payment-order-submitted", event["event_id"])
    engine.tick()
    assert len(services.payment_seen) == 1
    with store.connect() as db:
        assert (
            db.execute(
                "SELECT COUNT(*) AS count FROM inventory_reservations WHERE order_id=?",
                (event["aggregate_id"],),
            ).fetchone()["count"]
            == 1
        )


def test_duplicate_compensation_command_has_one_refund(setup) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    store.set_control("inventory", event["aggregate_id"], "fail")
    engine.tick()
    refund = next(
        message["envelope"]
        for message in store.queue_messages("payment-order-submitted")
        if message["envelope"].get("event_type") == "RefundPayment"
    )
    assert store.duplicate("payment-order-submitted", refund["event_id"])
    engine.tick()
    assert services.refund_count == 1
    assert store.get_saga(event["aggregate_id"])["status"] == "CANCELLED"


def test_poison_event_reaches_payment_dlq_after_bounded_attempts(setup) -> None:
    store, _services, engine = setup
    poison = {
        "event_id": str(uuid4()),
        "event_type": "OrderSubmitted",
        "aggregate_id": str(uuid4()),
        "data": {},
    }
    store.publish(poison, validate=False)
    for _ in range(3):
        assert engine.process_one("payment-order-submitted")
        with store.connect() as db:
            db.execute(
                "UPDATE queue_messages SET next_attempt_at=? "
                "WHERE queue_name='payment-order-submitted' AND status='pending'",
                (utc_now().isoformat(),),
            )
    dlq = store.queue_messages("payment-dlq", pending_only=True)
    assert len(dlq) == 1
    assert dlq[0]["event_id"] == poison["event_id"]
    assert dlq[0]["receive_count"] == 3


def test_safe_redrive_retries_a_repaired_transient_failure(setup) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    services.fail_payment_attempts = 3
    for _ in range(3):
        engine.process_one("payment-order-submitted")
        with store.connect() as db:
            db.execute(
                "UPDATE queue_messages SET next_attempt_at=? "
                "WHERE queue_name='payment-order-submitted' AND status='pending'",
                (utc_now().isoformat(),),
            )
    assert len(store.queue_messages("payment-dlq", pending_only=True)) == 1
    assert (
        store.redrive(
            "payment-dlq",
            event["event_id"],
            actor_id="test-operator",
            reason="Retry after correcting provider configuration",
        )
        == 1
    )
    assert engine.process_one("payment-order-submitted")
    assert event["event_id"] in services.payment_seen
    assert store.queue_messages("payment-order-submitted")[-1]["status"] == "done"


def test_outbox_restart_duplicate_publish_is_deduplicated(setup) -> None:
    store, _services, _engine = setup
    event = order_submitted(store)
    assert store.publish(event) is False
    assert (
        len(
            [
                row
                for row in store.queue_messages("payment-order-submitted")
                if row["event_id"] == event["event_id"]
            ]
        )
        == 1
    )


def test_consumer_restart_reclaims_an_expired_message_lease(setup) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    claim = store.claim("payment-order-submitted", lease_seconds=1)
    assert claim is not None
    with store.connect() as db:
        db.execute(
            "UPDATE queue_messages SET locked_until=? "
            "WHERE queue_name='payment-order-submitted' AND event_id=?",
            ("2000-01-01T00:00:00+00:00", event["event_id"]),
        )
    restarted = WorkflowEngine(
        store,
        payment_url="http://payment",
        ordering_url="http://ordering",
        http_client=httpx.Client(transport=httpx.MockTransport(services.handle)),
    )
    assert restarted.process_one("payment-order-submitted")
    assert event["event_id"] in services.payment_seen


def test_saga_timeout_cancels_an_order_waiting_for_payment(setup) -> None:
    store, services, engine = setup
    event = order_submitted(store)
    assert engine.process_one("workflow-saga")
    with store.connect() as db:
        db.execute(
            "UPDATE sagas SET deadline_at=? WHERE order_id=?",
            ("2000-01-01T00:00:00+00:00", event["aggregate_id"]),
        )
    assert engine.expire_sagas() == 1
    assert store.get_saga(event["aggregate_id"])["status"] == "TIMED_OUT"
    assert (event["aggregate_id"], "cancel") in services.order_actions
