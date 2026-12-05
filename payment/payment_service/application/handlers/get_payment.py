"""Get Payment use case."""

from collections.abc import Callable
from uuid import UUID

from payment_service.application.dto.payment_read_dto import PaymentReadDTO
from payment_service.application.exceptions import PaymentNotFoundError
from payment_service.application.ports.unit_of_work import PaymentUnitOfWork

from .mapping import to_read_dto


class GetPayment:
    """Return an explicit read DTO for a Payment."""

    def __init__(self, unit_of_work_factory: Callable[[], PaymentUnitOfWork]) -> None:
        self._unit_of_work_factory = unit_of_work_factory

    def handle(self, payment_id: UUID) -> PaymentReadDTO:
        with self._unit_of_work_factory() as unit_of_work:
            payment = unit_of_work.payments.get_by_id(payment_id)
            if payment is None:
                raise PaymentNotFoundError(payment_id)
            return to_read_dto(payment)

    def handle_by_order_id(self, order_id: UUID) -> PaymentReadDTO:
        """Return the Payment owned by this service for one Order identifier."""
        with self._unit_of_work_factory() as unit_of_work:
            payment = unit_of_work.payments.get_by_order_id(order_id)
            if payment is None:
                raise PaymentNotFoundError(order_id)
            return to_read_dto(payment)
