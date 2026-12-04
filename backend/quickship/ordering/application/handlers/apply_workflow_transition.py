"""Idempotent application boundary for saga-driven Order transitions."""

from quickship.ordering.domain.entities.order import OrderStatus

from ..commands.apply_workflow_transition import ApplyWorkflowTransitionCommand
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler, collect_domain_events, require_order


class ApplyWorkflowTransitionHandler(TransactionalHandler):
    """Apply a callback from the local saga without exposing persistence to HTTP."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        super().__init__(unit_of_work)

    def handle(self, command: ApplyWorkflowTransitionCommand) -> OrderStatus:
        def apply(unit_of_work: UnitOfWork) -> OrderStatus:
            order = require_order(unit_of_work, command.order_id)
            if command.action == "payment-authorized":
                if order.status is OrderStatus.PENDING_PAYMENT:
                    order.mark_payment_authorized()
                    unit_of_work.orders.save(order)
                elif order.status is not OrderStatus.PAYMENT_AUTHORIZED:
                    order.mark_payment_authorized()
            elif command.action == "inventory-reserved":
                if order.status is OrderStatus.PAYMENT_AUTHORIZED:
                    order.mark_inventory_reserved()
                    unit_of_work.orders.save(order)
                elif order.status not in (OrderStatus.INVENTORY_RESERVED, OrderStatus.CONFIRMED):
                    order.mark_inventory_reserved()
            elif command.action == "confirm":
                if order.status is OrderStatus.INVENTORY_RESERVED:
                    order.confirm()
                    unit_of_work.orders.save(order)
                    collect_domain_events(
                        unit_of_work,
                        order,
                        correlation_id=command.correlation_id,
                        causation_id=command.causation_id,
                        traceparent=command.traceparent,
                    )
                elif order.status is not OrderStatus.CONFIRMED:
                    order.confirm()
            elif command.action == "cancel":
                if order.status is OrderStatus.CANCELLED:
                    return order.status
                order.cancel(command.reason)
                unit_of_work.orders.save(order)
                collect_domain_events(
                    unit_of_work,
                    order,
                    correlation_id=command.correlation_id,
                    causation_id=command.causation_id,
                    traceparent=command.traceparent,
                )
            else:
                raise ValueError(f"Unsupported workflow transition: {command.action}")
            return order.status

        return self._execute(apply)
