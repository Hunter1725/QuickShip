"""OIDC scope enforcement and audit behavior for privileged DLQ redrive."""

from pathlib import Path

from fastapi.testclient import TestClient
from quickship_security.oidc import OIDCPrincipal

from local_workflow.engine import WorkflowEngine
from local_workflow.main import create_app
from local_workflow.security import get_current_principal
from local_workflow.store import LocalStore, utc_now


def _client(
    database_path: Path,
    scopes: frozenset[str] | None = None,
) -> tuple[TestClient, LocalStore]:
    store = LocalStore(database_path)
    app = create_app(engine=WorkflowEngine(store), run_worker=False)
    if scopes is not None:
        app.dependency_overrides[get_current_principal] = lambda: OIDCPrincipal(
            actor_id="operator-42", scopes=scopes
        )
    return TestClient(app), store


def _add_dlq_message(store: LocalStore, event_id: str = "event-1") -> None:
    with store.connect() as db:
        db.execute(
            "INSERT INTO queue_messages "
            "(queue_name, event_id, envelope, status, next_attempt_at) "
            "VALUES ('payment-dlq', ?, '{}', 'pending', ?)",
            (event_id, utc_now().isoformat()),
        )


def test_missing_token_is_rejected_for_redrive(tmp_path: Path) -> None:
    client, _store = _client(tmp_path / "no-token.sqlite3", scopes=None)
    response = client.post("/dlq/payment-dlq/redrive", json={"reason": "Retry after repair"})
    assert response.status_code == 401


def test_metrics_endpoint_refreshes_local_queue_gauges(tmp_path: Path) -> None:
    client, _store = _client(tmp_path / "metrics.sqlite3", scopes=None)

    response = client.get("/metrics")

    assert response.status_code == 200
    assert "quickship_queue_depth" in response.text
    assert "quickship_dlq_messages" in response.text


def test_authorized_redrive_requires_scope_and_reason_and_records_actor(tmp_path: Path) -> None:
    denied, store = _client(tmp_path / "denied.sqlite3", frozenset({"orders:read"}))
    _add_dlq_message(store)
    response = denied.post(
        "/dlq/payment-dlq/redrive?event_id=event-1",
        json={"reason": "Retry after provider repair"},
    )
    assert response.status_code == 403

    allowed, store = _client(tmp_path / "allowed.sqlite3", frozenset({"operations:redrive"}))
    _add_dlq_message(store)
    response = allowed.post(
        "/dlq/payment-dlq/redrive?event_id=event-1",
        json={"reason": "Retry after provider repair"},
    )
    assert response.status_code == 200
    assert response.json()["redriven"] == 1
    with store.connect() as db:
        audit = db.execute(
            "SELECT actor_id, action, resource_id, reason FROM security_audit_records"
        ).fetchone()
    assert tuple(audit) == (
        "operator-42",
        "operations.dlq_redrive",
        "payment-dlq",
        "Retry after provider repair",
    )


def test_redrive_rejects_blank_reason(tmp_path: Path) -> None:
    client, _store = _client(tmp_path / "blank-reason.sqlite3", frozenset({"operations:redrive"}))
    response = client.post("/dlq/payment-dlq/redrive", json={"reason": "  "})
    assert response.status_code == 400


def test_redrive_validation_never_echoes_card_data(tmp_path: Path) -> None:
    client, _store = _client(tmp_path / "card-data.sqlite3", frozenset({"operations:redrive"}))
    response = client.post(
        "/dlq/payment-dlq/redrive",
        json={"reason": "Customer card 4111 1111 1111 1111 cvv 123"},
    )
    assert response.status_code == 400
    assert "4111" not in response.text
    assert "123" not in response.text
