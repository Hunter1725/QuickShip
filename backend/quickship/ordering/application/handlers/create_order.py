"""Handler for creating an order."""

from uuid import UUID

from ...domain.entities.order import Order
from ...domain.value_objects.address import Address
from ..commands.create_order import CreateOrderCommand
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler


class CreateOrderHandler(TransactionalHandler):
    """Create and persist a draft order in one UnitOfWork."""

    def handle(self, command: CreateOrderCommand) -> UUID:
        def create(unit_of_work: UnitOfWork) -> UUID:
            order = Order.create(
                customer_id=command.customer_id,
                shipping_address=Address(
                    recipient_name=command.shipping_address.recipient_name,
                    line1=command.shipping_address.line1,
                    line2=command.shipping_address.line2,
                    city=command.shipping_address.city,
                    region=command.shipping_address.region,
                    postal_code=command.shipping_address.postal_code,
                    country_code=command.shipping_address.country_code,
                ),
                currency=command.currency,
            )
            unit_of_work.orders.add(order)
            return order.id

        return self._execute(create)
