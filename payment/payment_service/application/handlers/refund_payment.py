"""Refund Payment use case."""

from collections.abc import Callable
from uuid import UUID

from payment_service.application.dto.payment_read_dto import PaymentReadDTO
from payment_service.application.exceptions import PaymentNotFoundError
from payment_service.application.ports.payment_provider import PaymentProvider
from payment_service.application.ports.unit_of_work import PaymentUnitOfWork
from payment_service.domain.entities.payment import PaymentStatus
from payment_service.domain.errors import InvalidPaymentStateError

from .mapping import to_read_dto


class RefundPayment:
    """Refund an authorized payment with provider and local idempotency."""

    def __init__(
        self,
        unit_of_work_factory: Callable[[], PaymentUnitOfWork],
        provider: PaymentProvider,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._provider = provider

    def handle(self, payment_id: UUID) -> PaymentReadDTO:
        with self._unit_of_work_factory() as unit_of_work:
            payment = unit_of_work.payments.get_by_id(payment_id)
            if payment is None:
                raise PaymentNotFoundError(payment_id)
            if payment.status is PaymentStatus.REFUNDED:
                return to_read_dto(payment)
            if payment.status is not PaymentStatus.AUTHORIZED:
                raise InvalidPaymentStateError(
                    f"Only an authorized payment can be refunded; current state is {payment.status}"
                )
            provider_reference = payment.provider_reference
            idempotency_key = payment.refund_idempotency_key

        if provider_reference is None:
            raise RuntimeError("Authorized Payment has no provider reference")
        refund_reference = self._provider.refund(provider_reference, idempotency_key)

        with self._unit_of_work_factory() as unit_of_work:
            current = unit_of_work.payments.get_by_id(payment_id)
            if current is None:
                raise PaymentNotFoundError(payment_id)
            if current.status is PaymentStatus.REFUNDED:
                return to_read_dto(current)
            if current.status is not PaymentStatus.AUTHORIZED:
                raise InvalidPaymentStateError(
                    f"Only an authorized payment can be refunded; current state is {current.status}"
                )
            current.refund(refund_reference)
            unit_of_work.payments.save(current)
            unit_of_work.outgoing_events.add(current.pull_domain_events())
            unit_of_work.commit()
            return to_read_dto(current)
