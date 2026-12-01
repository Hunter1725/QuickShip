"""Handler for submitting an order."""

from ..commands.submit_order import SubmitOrderCommand
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler, collect_domain_events, require_order


class SubmitOrderHandler(TransactionalHandler):
    """Submit an order and stage the resulting event before commit."""

    def handle(self, command: SubmitOrderCommand) -> None:
        def submit(unit_of_work: UnitOfWork) -> None:
            order = require_order(unit_of_work, command.order_id)
            order.submit()
            unit_of_work.orders.save(order)
            collect_domain_events(unit_of_work, order)

        self._execute(submit)
