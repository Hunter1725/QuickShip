"""Refund Payment use case."""

from collections.abc import Callable
from uuid import UUID

from quickship_security.logging import contains_payment_card_data
from quickship_security.observability import observe_provider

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

    def handle(
        self,
        payment_id: UUID,
        *,
        actor_id: str,
        reason: str,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> PaymentReadDTO:
        if not actor_id.strip() or not reason.strip():
            raise ValueError("Refund actor and reason are required")
        if contains_payment_card_data(reason):
            raise ValueError("Do not include card numbers or security codes in a refund reason")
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
        with observe_provider("refund"):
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
            unit_of_work.outgoing_events.add(
                current.pull_domain_events(),
                correlation_id=correlation_id or current.order_id,
                causation_id=causation_id,
                traceparent=traceparent,
            )
            unit_of_work.audit_records.record_refund(payment_id, actor_id, reason.strip())
            unit_of_work.commit()
            return to_read_dto(current)

    def handle_order(
        self,
        order_id: UUID,
        *,
        actor_id: str,
        reason: str,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> PaymentReadDTO:
        """Refund the payment belonging to an Order; repeats remain idempotent."""
        if not actor_id.strip() or not reason.strip():
            raise ValueError("Refund actor and reason are required")
        if contains_payment_card_data(reason):
            raise ValueError("Do not include card numbers or security codes in a refund reason")
        with self._unit_of_work_factory() as unit_of_work:
            payment = unit_of_work.payments.get_by_order_id(order_id)
            if payment is None:
                raise PaymentNotFoundError(order_id)
            payment_id = payment.id
        return self.handle(
            payment_id,
            actor_id=actor_id,
            reason=reason,
            correlation_id=correlation_id or order_id,
            causation_id=causation_id,
            traceparent=traceparent,
        )
