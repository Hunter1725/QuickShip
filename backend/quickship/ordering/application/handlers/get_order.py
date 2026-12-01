"""Handler for mapping an order projection to a read DTO."""

from ..dto.order_read_dto import (
    AddressDTO,
    MoneyDTO,
    OrderItemReadDTO,
    OrderReadDTO,
)
from ..exceptions.order_not_found import OrderNotFoundError
from ..ports.order_read_repository import OrderReadRepository
from ..queries.get_order import GetOrderQuery


class GetOrderHandler:
    """Read an order projection and return a transport-neutral DTO."""

    def __init__(self, order_read_repository: OrderReadRepository) -> None:
        self._order_read_repository = order_read_repository

    def handle(self, query: GetOrderQuery) -> OrderReadDTO:
        record = self._order_read_repository.get_by_id(query.order_id)
        if record is None:
            raise OrderNotFoundError(query.order_id)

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
