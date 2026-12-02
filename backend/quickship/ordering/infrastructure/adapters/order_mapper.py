"""Translate between persistence records and the pure Python Order aggregate."""

from decimal import Decimal

from quickship.ordering.domain.entities.order import Order, OrderStatus
from quickship.ordering.domain.entities.order_item import OrderItem
from quickship.ordering.domain.value_objects.address import Address
from quickship.ordering.domain.value_objects.money import Money
from quickship.ordering.domain.value_objects.order_number import OrderNumber
from quickship.ordering.domain.value_objects.quantity import Quantity

from ..django.models import OrderItemRecord, OrderRecord


class OrderMapper:
    """Map explicit relational snapshots without leaking models into the domain."""

    @staticmethod
    def to_domain(record: OrderRecord) -> Order:
        """Reconstitute an Order and its item entities from ORM records."""
        items = tuple(
            OrderItem(
                id=item_record.id,
                product_id=item_record.product_id,
                product_name=item_record.product_name_snapshot,
                unit_price=Money(Decimal(item_record.unit_price), record.currency),
                quantity=Quantity(item_record.quantity),
            )
            for item_record in record.items.all()
        )
        return Order.reconstitute(
            order_id=record.id,
            customer_id=record.customer_id,
            order_number=OrderNumber(record.order_number),
            shipping_address=Address(
                recipient_name=record.recipient_name,
                line1=record.address_line1,
                line2=record.address_line2,
                city=record.city,
                region=record.region,
                postal_code=record.postal_code,
                country_code=record.country_code,
            ),
            currency=record.currency,
            status=OrderStatus(record.status),
            items=items,
        )

    @staticmethod
    def order_fields(order: Order) -> dict[str, object]:
        """Return core order fields for ORM insertion or optimistic update."""
        address = order.shipping_address
        return {
            "customer_id": order.customer_id,
            "order_number": order.order_number.value,
            "status": order.status.value,
            "currency": order.currency,
            "total_amount": order.subtotal.amount,
            "recipient_name": address.recipient_name,
            "address_line1": address.line1,
            "address_line2": address.line2,
            "city": address.city,
            "region": address.region,
            "postal_code": address.postal_code,
            "country_code": address.country_code,
        }

    @staticmethod
    def item_records(order: Order, record: OrderRecord) -> list[OrderItemRecord]:
        """Build child records for a complete aggregate snapshot replacement."""
        return [
            OrderItemRecord(
                id=item.id,
                order=record,
                product_id=item.product_id,
                product_name_snapshot=item.product_name,
                unit_price=item.unit_price.amount,
                quantity=item.quantity.value,
            )
            for item in order.items
        ]
