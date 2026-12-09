"""Payment REST API tests using in-memory application ports."""

from fastapi.testclient import TestClient
from quickship_security.oidc import OIDCPrincipal

from payment_service.application.handlers.get_payment import GetPayment
from payment_service.application.handlers.process_order_submitted import ProcessOrderSubmitted
from payment_service.application.handlers.refund_payment import RefundPayment
from payment_service.infrastructure.providers.fake_provider import (
    FakePaymentProvider,
    ProviderScenario,
)
from payment_service.main import create_app
from payment_service.presentation.api.dependencies import get_get_payment, get_refund_payment
from payment_service.presentation.api.security import get_current_principal
from tests.fakes import MemoryStore, MemoryUnitOfWorkFactory
from tests.helpers import order_submitted


def _client(
    scopes: frozenset[str] | None = frozenset(
        {"orders:read", "orders:write", "payments:refund", "operations:redrive"}
    ),
) -> tuple[TestClient, MemoryStore, FakePaymentProvider]:
    store = MemoryStore()
    provider = FakePaymentProvider()
    unit_of_work_factory = MemoryUnitOfWorkFactory(store)
    app = create_app()
    app.dependency_overrides[get_get_payment] = lambda: GetPayment(unit_of_work_factory)
    app.dependency_overrides[get_refund_payment] = lambda: RefundPayment(
        unit_of_work_factory,
        provider,
    )
    if scopes is not None:
        app.dependency_overrides[get_current_principal] = lambda: OIDCPrincipal(
            actor_id="test-operator", scopes=scopes
        )
    return TestClient(app), store, provider


def test_get_payment_endpoint_returns_decimal_as_string_and_propagates_correlation() -> None:
    client, store, provider = _client()
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )

    response = client.get(
        f"/api/v1/payments/{payment.payment_id}",
        headers={"X-Correlation-ID": "payment-test-42"},
    )

    assert response.status_code == 200
    assert response.json()["amount"] == {"amount": "29.95", "currency": "USD"}
    assert "provider_reference" not in response.json()
    assert "refund_reference" not in response.json()
    assert response.headers["X-Correlation-ID"] == "payment-test-42"


def test_metrics_endpoint_is_scrapable_without_an_access_token() -> None:
    client, _store, _provider = _client(scopes=None)

    response = client.get("/metrics")

    assert response.status_code == 200
    assert "quickship_http_requests_total" in response.text


def test_get_payment_by_order_endpoint_returns_the_matching_payment() -> None:
    client, store, provider = _client()
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )

    response = client.get(f"/api/v1/payments/by-order/{payment.order_id}")

    assert response.status_code == 200
    assert response.json()["payment_id"] == str(payment.payment_id)
    assert response.json()["order_id"] == str(payment.order_id)


def test_refund_endpoint_is_idempotent() -> None:
    client, store, provider = _client()
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )

    payload = {"reason": "Customer requested a refund"}
    first = client.post(f"/api/v1/payments/{payment.payment_id}/refund", json=payload)
    second = client.post(f"/api/v1/payments/{payment.payment_id}/refund", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["status"] == "REFUNDED"
    assert provider.refund_attempts == 1
    assert store.audit_records == [
        (payment.payment_id, "test-operator", "Customer requested a refund")
    ]


def test_payment_api_problem_details_cover_not_found_and_invalid_uuid() -> None:
    client, _, _ = _client()

    not_found = client.get("/api/v1/payments/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    invalid_id = client.get("/api/v1/payments/not-a-uuid")

    assert not_found.status_code == 404
    assert not_found.headers["content-type"].startswith("application/problem+json")
    assert not_found.json()["correlation_id"]
    assert invalid_id.status_code == 400
    assert invalid_id.json()["errors"]


def test_refund_state_conflict_uses_problem_details() -> None:
    client, store, provider = _client()
    message = order_submitted()
    provider.set_authorization_scenarios(message.aggregate_id, ProviderScenario.REJECT)
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(message)

    response = client.post(
        f"/api/v1/payments/{payment.payment_id}/refund",
        json={"reason": "Customer requested a refund"},
    )

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["correlation_id"]


def test_missing_token_is_401_and_missing_refund_scope_is_403() -> None:
    unauthenticated, _, _ = _client(scopes=None)
    missing = unauthenticated.get("/api/v1/payments/by-order/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    assert missing.status_code == 401

    read_only, store, provider = _client(frozenset({"orders:read"}))
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )
    denied = read_only.post(
        f"/api/v1/payments/{payment.payment_id}/refund",
        json={"reason": "Customer request"},
    )
    assert denied.status_code == 403
    assert store.audit_records == []


def test_refund_requires_nonblank_reason() -> None:
    client, store, provider = _client()
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )
    response = client.post(f"/api/v1/payments/{payment.payment_id}/refund", json={"reason": "  "})
    assert response.status_code == 400
    assert provider.refund_attempts == 0


def test_refund_reason_rejects_card_data_instead_of_persisting_it() -> None:
    client, store, provider = _client()
    payment = ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider).handle(
        order_submitted()
    )
    response = client.post(
        f"/api/v1/payments/{payment.payment_id}/refund",
        json={"reason": "Customer card 4111 1111 1111 1111 cvv 123"},
    )
    assert response.status_code == 400
    assert provider.refund_attempts == 0
    assert store.audit_records == []


def test_payment_api_openapi_and_swagger_are_versioned() -> None:
    client, _, _ = _client()

    schema = client.get("/api/v1/openapi.json")
    swagger = client.get("/api/v1/docs")

    assert schema.status_code == 200
    assert "/api/v1/payments/{payment_id}" in schema.json()["paths"]
    assert "/api/v1/payments/{payment_id}/refund" in schema.json()["paths"]
    assert swagger.status_code == 200
