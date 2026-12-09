"""PostgreSQL API integration tests for the versioned Ordering REST surface."""

from decimal import Decimal
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from django.test import RequestFactory
from quickship_security.oidc import OIDCPrincipal
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.test import APIClient

from quickship.ordering.infrastructure.adapters.outbox_repository import DjangoOutboxRepository
from quickship.ordering.infrastructure.django.models import (
    OrderRecord,
    OutboxMessageRecord,
    SecurityAuditRecord,
)
from quickship.ordering.presentation.rest.errors import problem_exception_handler
from shared.web.oidc_authentication import OIDCUser

pytestmark = pytest.mark.django_db(transaction=True)

PRODUCT_ID = UUID("00000000-0000-4000-8000-000000000001")
ADDRESS = {
    "recipient_name": "Mina Nguyen",
    "line1": "12 Tran Hung Dao",
    "line2": "Apartment 4",
    "city": "Da Nang",
    "region": "Da Nang",
    "postal_code": "550000",
    "country_code": "VN",
}
CREATE_ORDER_BODY = {
    "customer_id": "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
    "currency": "USD",
    "shipping_address": ADDRESS,
}


@pytest.fixture(autouse=True)
def development_api_settings(settings: Any) -> None:
    settings.QUICKSHIP_DEVELOPMENT_CATALOG_ENABLED = True
    settings.QUICKSHIP_DEVELOPMENT_CATALOG = {
        str(PRODUCT_ID): {
            "name": "Demo Widget",
            "unit_price": "19.99",
            "currency": "USD",
        }
    }


def _authenticated_client() -> APIClient:
    client = APIClient()
    client.force_authenticate(
        user=cast(
            Any,
            OIDCUser(
                OIDCPrincipal(
                    actor_id="postgres-api-test-operator",
                    scopes=frozenset(
                        {"orders:read", "orders:write", "payments:refund", "operations:redrive"}
                    ),
                )
            ),
        )
    )
    return client


def _create_order(client: APIClient) -> str:
    response = client.post("/api/v1/orders", CREATE_ORDER_BODY, format="json")
    assert response.status_code == 201
    return str(response.data["order_id"])


def _add_item(client: APIClient, order_id: str) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/orders/{order_id}/items",
        {"product_id": str(PRODUCT_ID), "quantity": 2},
        format="json",
    )
    assert response.status_code == 200
    return response.data


def test_create_order_and_get_order_returns_explicit_read_data() -> None:
    client = _authenticated_client()
    created = client.post("/api/v1/orders", CREATE_ORDER_BODY, format="json")

    assert created.status_code == 201
    order_id = UUID(str(created.data["order_id"]))
    assert created.data["status"] == "DRAFT"
    assert created["Location"].endswith(f"/api/v1/orders/{order_id}")
    audit = SecurityAuditRecord.objects.get(resource_id=order_id)
    assert audit.actor_id == "postgres-api-test-operator"
    assert audit.action == "orders.create"

    retrieved = client.get(f"/api/v1/orders/{order_id}")
    assert retrieved.status_code == 200
    assert retrieved.data["order_id"] == str(order_id)
    assert retrieved.data["shipping_address"]["country_code"] == "VN"
    assert Decimal(retrieved.data["subtotal"]["amount"]) == Decimal("0")


def test_order_collection_lists_recent_orders_with_bounded_limit() -> None:
    client = _authenticated_client()
    first_id = _create_order(client)
    second_id = _create_order(client)

    response = client.get("/api/v1/orders?limit=1")
    invalid_limit = client.get("/api/v1/orders?limit=101")

    assert response.status_code == 200
    assert response.data["count"] == 1
    assert len(response.data["orders"]) == 1
    assert response.data["orders"][0]["order_id"] == second_id
    assert first_id != second_id
    assert invalid_limit.status_code == 400


def test_add_item_and_delete_item_by_item_uuid() -> None:
    client = _authenticated_client()
    order_id = _create_order(client)

    added = _add_item(client, order_id)
    item = added["items"][0]
    assert item["product_id"] == str(PRODUCT_ID)
    assert item["product_name"] == "Demo Widget"
    assert Decimal(item["unit_price"]["amount"]) == Decimal("19.99")
    assert item["quantity"] == 2

    deleted = client.delete(f"/api/v1/orders/{order_id}/items/{item['item_id']}")
    assert deleted.status_code == 200
    assert deleted.data["items"] == []


def test_submit_returns_202_location_and_persists_order_and_outbox() -> None:
    client = _authenticated_client()
    order_id = _create_order(client)
    _add_item(client, order_id)

    response = client.post(f"/api/v1/orders/{order_id}/submit", {}, format="json")

    assert response.status_code == 202
    assert response.data["status"] == "PENDING_PAYMENT"
    assert response["Location"].endswith(f"/api/v1/orders/{order_id}")
    assert OrderRecord.objects.get(pk=order_id).status == "PENDING_PAYMENT"
    assert OutboxMessageRecord.objects.filter(aggregate_id=order_id).count() == 1


def test_cancel_returns_202_and_persists_cancellation_event() -> None:
    client = _authenticated_client()
    order_id = _create_order(client)

    response = client.post(
        f"/api/v1/orders/{order_id}/cancel",
        {"reason": "Customer changed their mind"},
        format="json",
    )

    assert response.status_code == 202
    assert response.data["status"] == "CANCELLED"
    assert response["Location"].endswith(f"/api/v1/orders/{order_id}")
    message = OutboxMessageRecord.objects.get(aggregate_id=order_id)
    assert message.event_type == "ordering.order_cancelled.v1"
    audit = SecurityAuditRecord.objects.get(resource_id=order_id, action="orders.cancel")
    assert audit.actor_id == "postgres-api-test-operator"
    assert audit.reason == "Customer changed their mind"


def test_cancel_reason_rejects_card_data_without_persisting_or_echoing_it() -> None:
    client = _authenticated_client()
    order_id = _create_order(client)
    response = client.post(
        f"/api/v1/orders/{order_id}/cancel",
        {"reason": "Card 4111 1111 1111 1111 cvv 123"},
        format="json",
    )
    assert response.status_code == 400
    assert "4111" not in str(response.data)
    assert not SecurityAuditRecord.objects.filter(
        resource_id=order_id, action="orders.cancel"
    ).exists()


def test_order_api_requires_a_bearer_token() -> None:
    response = APIClient().get("/api/v1/orders")
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("payload", "error_field"),
    [
        (
            {"customer_id": "not-a-uuid", "currency": "USD", "shipping_address": ADDRESS},
            "customer_id",
        ),
        (
            {
                "customer_id": CREATE_ORDER_BODY["customer_id"],
                "currency": "US",
                "shipping_address": ADDRESS,
            },
            "currency",
        ),
        (
            {
                "customer_id": CREATE_ORDER_BODY["customer_id"],
                "currency": "USD",
                "shipping_address": {},
            },
            "shipping_address",
        ),
    ],
)
def test_create_invalid_payload_returns_problem_details(
    payload: dict[str, Any],
    error_field: str,
) -> None:
    response = _authenticated_client().post("/api/v1/orders", payload, format="json")

    assert response.status_code == 400
    assert response["Content-Type"] == "application/problem+json"
    assert response.data["title"] == "Bad Request"
    assert response.data["status"] == 400
    assert error_field in response.data["errors"]
    assert response.data["correlation_id"] == response["X-Correlation-ID"]


def test_not_found_responses_use_problem_details() -> None:
    client = _authenticated_client()
    missing_order_id = uuid4()

    missing_order = client.get(f"/api/v1/orders/{missing_order_id}")
    assert missing_order.status_code == 404
    assert missing_order.data["title"] == "Not Found"
    assert missing_order.data["correlation_id"] == missing_order["X-Correlation-ID"]

    order_id = _create_order(client)
    missing_product = client.post(
        f"/api/v1/orders/{order_id}/items",
        {"product_id": str(uuid4()), "quantity": 1},
        format="json",
    )
    assert missing_product.status_code == 404
    assert missing_product.data["status"] == 404

    missing_item = client.delete(f"/api/v1/orders/{order_id}/items/{uuid4()}")
    assert missing_item.status_code == 404
    assert missing_item.data["status"] == 404

    unknown_path = client.get("/api/v1/not-a-route")
    assert unknown_path.status_code == 404
    assert unknown_path["Content-Type"] == "application/problem+json"


def test_invalid_item_payload_and_state_conflict_are_mapped() -> None:
    client = _authenticated_client()
    order_id = _create_order(client)
    bad_quantity = client.post(
        f"/api/v1/orders/{order_id}/items",
        {"product_id": str(PRODUCT_ID), "quantity": 0},
        format="json",
    )
    assert bad_quantity.status_code == 400
    assert bad_quantity.data["errors"]["quantity"]

    empty_submit = client.post(f"/api/v1/orders/{order_id}/submit", {}, format="json")
    assert empty_submit.status_code == 409
    assert empty_submit.data["title"] == "Conflict"

    _add_item(client, order_id)
    accepted = client.post(f"/api/v1/orders/{order_id}/submit", {}, format="json")
    assert accepted.status_code == 202
    add_after_submit = client.post(
        f"/api/v1/orders/{order_id}/items",
        {"product_id": str(PRODUCT_ID), "quantity": 1},
        format="json",
    )
    assert add_after_submit.status_code == 409


def test_correlation_id_is_propagated_or_generated() -> None:
    client = _authenticated_client()
    propagated = client.post(
        "/api/v1/orders",
        CREATE_ORDER_BODY,
        format="json",
        HTTP_X_CORRELATION_ID="client-request-42",
    )
    assert propagated["X-Correlation-ID"] == "client-request-42"

    generated = client.get(f"/api/v1/orders/{propagated.data['order_id']}")
    generated_id = UUID(generated["X-Correlation-ID"])
    assert generated.status_code == 200
    assert generated_id.version == 4


def test_authentication_and_authorization_errors_map_to_401_and_403() -> None:
    request = RequestFactory().get(
        "/api/v1/orders",
        HTTP_X_CORRELATION_ID="auth-check",
    )
    request.__dict__["correlation_id"] = "auth-check"

    unauthenticated = problem_exception_handler(NotAuthenticated(), {"request": request})
    forbidden = problem_exception_handler(PermissionDenied(), {"request": request})

    assert unauthenticated.status_code == 401
    assert unauthenticated.data["correlation_id"] == "auth-check"
    assert forbidden.status_code == 403


def test_openapi_schema_and_swagger_ui_are_available() -> None:
    client = _authenticated_client()

    schema = client.get("/api/v1/schema")
    swagger = client.get("/api/v1/docs")

    assert schema.status_code == 200
    assert "/api/v1/orders" in schema.data["paths"]
    assert "/api/v1/orders/{order_id}/submit" in schema.data["paths"]
    assert swagger.status_code == 200
    assert b"SwaggerUIBundle" in swagger.content


def test_outbox_failure_rolls_back_submit_and_hides_internal_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _authenticated_client()
    order_id = _create_order(client)
    _add_item(client, order_id)

    def fail_outbox(self: DjangoOutboxRepository, event: object) -> None:
        raise RuntimeError("database internals must not escape")

    monkeypatch.setattr(DjangoOutboxRepository, "add", fail_outbox)
    response = client.post(f"/api/v1/orders/{order_id}/submit", {}, format="json")

    assert response.status_code == 500
    assert response["Content-Type"] == "application/problem+json"
    assert response.data["detail"] == (
        "An unexpected error occurred. Contact support with the correlation ID."
    )
    assert "database internals must not escape" not in str(response.data)
    assert response.data["correlation_id"] == response["X-Correlation-ID"]
    assert OrderRecord.objects.get(pk=order_id).status == "DRAFT"
    assert not OutboxMessageRecord.objects.filter(aggregate_id=order_id).exists()
