"""Read-only order projection adapter for application query handlers."""

from uuid import UUID

from quickship.ordering.application.dto.order_read_dto import (
    AddressReadRecord,
    OrderItemReadRecord,
    OrderReadRecord,
)
from quickship.ordering.application.ports.order_read_repository import OrderReadRepository
from quickship.ordering.domain.value_objects.order_number import OrderNumber

from ..django.models import OrderRecord


class DjangoOrderReadRepository(OrderReadRepository):
    """Return persistence-neutral read records instead of ORM models."""

    def __init__(self, *, using: str = "default") -> None:
        self._using = using

    def get_by_id(self, order_id: UUID) -> OrderReadRecord | None:
        """Build an explicit projection from one order and its item rows."""
        try:
            record = (
                OrderRecord.objects.using(self._using).prefetch_related("items").get(pk=order_id)
            )
        except OrderRecord.DoesNotExist:
            return None

        return self._to_read_record(record)

    def list_recent(self, *, limit: int = 50) -> tuple[OrderReadRecord, ...]:
        """Return a bounded page of recent records without exposing ORM objects."""
        records = (
            OrderRecord.objects.using(self._using)
            .order_by("-updated_at", "-created_at")
            .prefetch_related("items")[:limit]
        )
        return tuple(self._to_read_record(record) for record in records)

    @staticmethod
    def _to_read_record(record: OrderRecord) -> OrderReadRecord:
        return OrderReadRecord(
            order_id=record.id,
            order_number=str(OrderNumber(record.order_number)),
            customer_id=record.customer_id,
            shipping_address=AddressReadRecord(
                recipient_name=record.recipient_name,
                line1=record.address_line1,
                line2=record.address_line2,
                city=record.city,
                region=record.region,
                postal_code=record.postal_code,
                country_code=record.country_code,
            ),
            currency=record.currency,
            status=record.status,
            items=tuple(
                OrderItemReadRecord(
                    item_id=item.id,
                    product_id=item.product_id,
                    product_name=item.product_name_snapshot,
                    unit_price=item.unit_price,
                    quantity=item.quantity,
                )
                for item in record.items.all()
            ),
            subtotal=record.total_amount,
        )
