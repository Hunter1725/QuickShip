"""Map persistence-neutral order projections to application read DTOs."""

from quickship.ordering.application.dto.order_read_dto import (
    AddressDTO,
    MoneyDTO,
    OrderItemReadDTO,
    OrderReadDTO,
    OrderReadRecord,
)


def map_order_read_record(record: OrderReadRecord) -> OrderReadDTO:
    """Return an explicit order read DTO from a repository projection."""
    address = AddressDTO(
        recipient_name=record.shipping_address.recipient_name,
        line1=record.shipping_address.line1,
        line2=record.shipping_address.line2,
        city=record.shipping_address.city,
        region=record.shipping_address.region,
        postal_code=record.shipping_address.postal_code,
        country_code=record.shipping_address.country_code,
    )
    items = tuple(
        OrderItemReadDTO(
            item_id=item.item_id,
            product_id=item.product_id,
            product_name=item.product_name,
            unit_price=MoneyDTO(item.unit_price, record.currency),
            quantity=item.quantity,
            subtotal=MoneyDTO(item.unit_price * item.quantity, record.currency),
        )
        for item in record.items
    )
    return OrderReadDTO(
        order_id=record.order_id,
        order_number=record.order_number,
        customer_id=record.customer_id,
        shipping_address=address,
        currency=record.currency,
        status=record.status,
        items=items,
        subtotal=MoneyDTO(record.subtotal, record.currency),
    )
