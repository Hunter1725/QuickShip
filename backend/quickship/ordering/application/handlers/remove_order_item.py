"""Handler for removing an item from an order."""

from ..commands.remove_order_item import RemoveOrderItemCommand
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler, collect_domain_events, require_order


class RemoveOrderItemHandler(TransactionalHandler):
    """Remove an order line and persist the aggregate in one transaction."""

    def handle(self, command: RemoveOrderItemCommand) -> None:
        def remove_item(unit_of_work: UnitOfWork) -> None:
            order = require_order(unit_of_work, command.order_id)
            order.remove_item(command.product_id)
            unit_of_work.orders.save(order)
            collect_domain_events(unit_of_work, order)

        self._execute(remove_item)
