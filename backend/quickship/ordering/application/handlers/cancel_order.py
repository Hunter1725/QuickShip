"""Handler for cancelling an order."""

from ..commands.cancel_order import CancelOrderCommand
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler, collect_domain_events, require_order


class CancelOrderHandler(TransactionalHandler):
    """Cancel an order and stage its event inside one transaction."""

    def handle(self, command: CancelOrderCommand) -> None:
        def cancel(unit_of_work: UnitOfWork) -> None:
            order = require_order(unit_of_work, command.order_id)
            order.cancel(command.reason)
            unit_of_work.orders.save(order)
            collect_domain_events(unit_of_work, order)

        self._execute(cancel)
