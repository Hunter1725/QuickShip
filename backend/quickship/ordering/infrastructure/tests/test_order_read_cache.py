"""Isolated behavior tests for the best-effort order read cache."""

from collections.abc import Iterator
from decimal import Decimal
from time import sleep
from uuid import UUID, uuid4

import pytest
from django.conf import settings
from django.core.cache import cache
from rest_framework.permissions import IsAuthenticated
from rest_framework.test import APIClient

from quickship.ordering.application.dto.order_read_dto import (
    AddressReadRecord,
    MoneyDTO,
    OrderReadDTO,
    OrderReadRecord,
)
from quickship.ordering.application.handlers.get_order import GetOrderHandler
from quickship.ordering.application.queries.get_order import GetOrderQuery
from quickship.ordering.infrastructure.adapters import order_read_cache as cache_adapter
from quickship.ordering.infrastructure.adapters.order_read_cache import (
    DjangoOrderReadCache,
    order_cache_key,
)
from quickship.ordering.presentation.rest.views import OrderDetailView


class InMemoryOrderReadRepository:
    def __init__(self, record: OrderReadRecord | None) -> None:
        self.record = record
        self.calls = 0

    def get_by_id(self, order_id: UUID) -> OrderReadRecord | None:
        self.calls += 1
        if self.record is None or self.record.order_id != order_id:
            return None
        return self.record

    def list_recent(self, *, limit: int = 50) -> tuple[OrderReadRecord, ...]:
        del limit
        return ()


class UnavailableCache:
    def get(self, key: str) -> None:
        del key
        raise ConnectionError("Redis is unavailable")

    def set(self, key: str, value: object, timeout: int) -> None:
        del key, value, timeout
        raise ConnectionError("Redis is unavailable")

    def delete(self, key: str) -> None:
        del key
        raise ConnectionError("Redis is unavailable")


def _record(order_id: UUID, *, status: str = "DRAFT") -> OrderReadRecord:
    return OrderReadRecord(
        order_id=order_id,
        order_number="QS-CACHE-1",
        customer_id=UUID("11111111-1111-4111-8111-111111111111"),
        shipping_address=AddressReadRecord(
            recipient_name="Avery Chen",
            line1="2 Lake Avenue",
            city="Madison",
            postal_code="53703",
            country_code="US",
        ),
        currency="USD",
        status=status,
        items=(),
        subtotal=Decimal("0.00"),
    )


@pytest.fixture(autouse=True)
def clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def test_cache_miss_reads_postgres_projection_and_caches_correct_dto() -> None:
    order_id = uuid4()
    repository = InMemoryOrderReadRepository(_record(order_id, status="PENDING_PAYMENT"))
    read_cache = DjangoOrderReadCache()

    result = GetOrderHandler(repository, read_cache).handle(GetOrderQuery(order_id))

    assert result.order_id == order_id
    assert result.status == "PENDING_PAYMENT"
    assert result.subtotal == MoneyDTO(Decimal("0.00"), "USD")
    assert repository.calls == 1
    assert cache.get(f"order:v1:{order_id}") == result


def test_cache_hit_returns_the_cached_read_model_without_a_repository_read() -> None:
    order_id = uuid4()
    cached = GetOrderHandler(
        InMemoryOrderReadRepository(_record(order_id, status="PENDING_PAYMENT"))
    ).handle(GetOrderQuery(order_id))
    repository = InMemoryOrderReadRepository(None)
    read_cache = DjangoOrderReadCache()
    read_cache.set(order_id, cached)

    result = GetOrderHandler(repository, read_cache).handle(GetOrderQuery(order_id))

    assert result == cached
    assert result.shipping_address.city == "Madison"
    assert repository.calls == 0


def test_invalidation_removes_cached_value_and_next_read_uses_repository() -> None:
    order_id = uuid4()
    read_cache = DjangoOrderReadCache()
    old_value = GetOrderHandler(
        InMemoryOrderReadRepository(_record(order_id, status="DRAFT"))
    ).handle(GetOrderQuery(order_id))
    read_cache.set(order_id, old_value)
    read_cache.invalidate(order_id)
    repository = InMemoryOrderReadRepository(_record(order_id, status="CONFIRMED"))

    fresh_value = GetOrderHandler(repository, read_cache).handle(GetOrderQuery(order_id))

    assert fresh_value.status == "CONFIRMED"
    assert repository.calls == 1
    assert cache.get(f"order:v1:{order_id}") == fresh_value


def test_expired_value_falls_back_to_repository_and_refreshes_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order_id = uuid4()
    old_value = GetOrderHandler(
        InMemoryOrderReadRepository(_record(order_id, status="DRAFT"))
    ).handle(GetOrderQuery(order_id))
    read_cache = DjangoOrderReadCache()
    monkeypatch.setattr(settings, "ORDER_READ_CACHE_TTL_SECONDS", 0.01)
    read_cache.set(order_id, old_value)
    sleep(0.03)
    repository = InMemoryOrderReadRepository(_record(order_id, status="CONFIRMED"))

    result = GetOrderHandler(repository, read_cache).handle(GetOrderQuery(order_id))

    assert result.status == "CONFIRMED"
    assert repository.calls == 1
    assert cache.get(f"order:v1:{order_id}") == result


def test_redis_outage_falls_back_to_repository_and_cache_write_is_best_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order_id = uuid4()
    monkeypatch.setattr(cache_adapter, "cache", UnavailableCache())
    repository = InMemoryOrderReadRepository(_record(order_id, status="DRAFT"))

    result = GetOrderHandler(repository, DjangoOrderReadCache()).handle(GetOrderQuery(order_id))

    assert result.status == "DRAFT"
    assert repository.calls == 1


def test_cache_key_uses_the_documented_versioned_order_namespace() -> None:
    order_id = uuid4()
    assert DjangoOrderReadCache.key_for(order_id) == f"order:v1:{order_id}"
    assert order_cache_key(f"order:v1:{order_id}", "ignored", 1) == f"order:v1:{order_id}"


def test_unauthorized_request_is_rejected_before_order_cache_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(OrderDetailView, "permission_classes", [IsAuthenticated])
    called = False

    def cache_get(self: DjangoOrderReadCache, order_id: UUID) -> OrderReadDTO | None:
        nonlocal called
        del self, order_id
        called = True
        return None

    monkeypatch.setattr(DjangoOrderReadCache, "get", cache_get)
    client = APIClient()
    response = client.get(f"/api/v1/orders/{uuid4()}")

    assert response.status_code in {401, 403}
    assert not called
