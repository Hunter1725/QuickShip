"""Shared transaction orchestration for command handlers."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar
from uuid import UUID

from ...domain.entities.order import Order
from ...domain.errors import DomainError
from ...domain.events.base import DomainEvent
from ..exceptions.application_error import ApplicationRuleViolationError
from ..exceptions.order_not_found import OrderNotFoundError
from ..ports.unit_of_work import UnitOfWork

ResultT = TypeVar("ResultT")


class TransactionalHandler:
    """Run an action inside a UnitOfWork and translate domain failures."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    def _execute(self, action: Callable[[UnitOfWork], ResultT]) -> ResultT:
        try:
            with self._unit_of_work as unit_of_work:
                result = action(unit_of_work)
                unit_of_work.commit()
                return result
        except DomainError as error:
            raise ApplicationRuleViolationError(error) from error


def require_order(unit_of_work: UnitOfWork, order_id: UUID) -> Order:
    """Load an aggregate or raise an application-specific not-found error."""
    order = unit_of_work.orders.get_by_id(order_id)
    if order is None:
        raise OrderNotFoundError(order_id)
    return order


def collect_domain_events(
    unit_of_work: UnitOfWork,
    order: Order,
    *,
    correlation_id: UUID | None = None,
    causation_id: UUID | None = None,
    traceparent: str | None = None,
) -> None:
    """Stage and clear events raised during the current aggregate operation."""
    events: tuple[DomainEvent, ...] = order.pull_domain_events()
    if events:
        unit_of_work.event_collector.collect(
            events,
            correlation_id=correlation_id,
            causation_id=causation_id,
            traceparent=traceparent,
        )
