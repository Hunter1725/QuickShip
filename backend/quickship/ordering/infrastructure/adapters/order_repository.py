"""PostgreSQL-backed repository for the Ordering aggregate."""

from uuid import UUID

from django.db import connections
from django.db.models import F
from django.utils import timezone

from quickship.ordering.application.ports.order_repository import OrderRepository
from quickship.ordering.domain.entities.order import Order

from ..django.models import OrderItemRecord, OrderRecord
from .exceptions import OptimisticLockError, RepositoryUsageError
from .order_mapper import OrderMapper


class DjangoOrderRepository(OrderRepository):
    """Persist Order snapshots with compare-and-swap optimistic locking."""

    def __init__(self, *, using: str = "default") -> None:
        self._using = using
        self._loaded_versions: dict[UUID, int] = {}
        self._changed_order_ids: set[UUID] = set()

    @property
    def changed_order_ids(self) -> frozenset[UUID]:
        """Return aggregate IDs written during this UnitOfWork."""
        return frozenset(self._changed_order_ids)

    def add(self, order: Order) -> None:
        """Insert a new aggregate and all its item records in the active UoW."""
        self._require_transaction()
        record = OrderRecord.objects.using(self._using).create(
            id=order.id,
            version=0,
            **OrderMapper.order_fields(order),
        )
        records = OrderMapper.item_records(order, record)
        if records:
            OrderItemRecord.objects.using(self._using).bulk_create(records)
        self._loaded_versions[order.id] = 0
        self._changed_order_ids.add(order.id)

    def get_by_id(self, order_id: UUID) -> Order | None:
        """Load and map an aggregate, retaining its version for a later save."""
        self._require_transaction()
        try:
            record = (
                OrderRecord.objects.using(self._using).prefetch_related("items").get(pk=order_id)
            )
        except OrderRecord.DoesNotExist:
            return None
        self._loaded_versions[order_id] = record.version
        return OrderMapper.to_domain(record)

    def save(self, order: Order) -> None:
        """Replace the snapshot only if its persisted version has not changed."""
        self._require_transaction()
        expected_version = self._loaded_versions.get(order.id)
        if expected_version is None:
            raise RepositoryUsageError(
                f"Order {order.id} must be loaded or added by this repository before save"
            )

        updated = (
            OrderRecord.objects.using(self._using)
            .filter(pk=order.id, version=expected_version)
            .update(
                **OrderMapper.order_fields(order),
                version=F("version") + 1,
                updated_at=timezone.now(),
            )
        )
        if updated != 1:
            raise OptimisticLockError(order.id)

        record = OrderRecord.objects.using(self._using).get(pk=order.id)
        OrderItemRecord.objects.using(self._using).filter(order_id=order.id).delete()
        records = OrderMapper.item_records(order, record)
        if records:
            OrderItemRecord.objects.using(self._using).bulk_create(records)
        self._loaded_versions[order.id] = expected_version + 1
        self._changed_order_ids.add(order.id)

    def _require_transaction(self) -> None:
        if not connections[self._using].in_atomic_block:
            raise RepositoryUsageError("Order repository operations require an active UnitOfWork")
