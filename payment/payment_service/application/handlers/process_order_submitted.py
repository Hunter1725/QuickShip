"""Consumer-facing OrderSubmitted use case."""

from collections.abc import Callable

from quickship_security.observability import PAYMENT_REJECTIONS, observe_provider

from payment_service.application.dto.order_submitted import OrderSubmittedMessage
from payment_service.application.dto.payment_read_dto import PaymentReadDTO
from payment_service.application.exceptions import ConcurrentPaymentWriteError
from payment_service.application.ports.payment_provider import PaymentProvider
from payment_service.application.ports.unit_of_work import PaymentUnitOfWork
from payment_service.domain.entities.payment import Payment, PaymentStatus
from payment_service.domain.errors import PaymentSnapshotConflictError

from .mapping import to_read_dto

CONSUMER_NAME = "payment.order_submitted.v1"


class ProcessOrderSubmitted:
    """Authorize a submitted Order and atomically store local effects."""

    def __init__(
        self,
        unit_of_work_factory: Callable[[], PaymentUnitOfWork],
        provider: PaymentProvider,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._provider = provider

    def handle(self, message: OrderSubmittedMessage) -> PaymentReadDTO:
        with self._unit_of_work_factory() as unit_of_work:
            existing = unit_of_work.payments.get_by_order_id(message.aggregate_id)
            if unit_of_work.processed_messages.contains(CONSUMER_NAME, message.event_id):
                if existing is None:
                    raise RuntimeError("Processed OrderSubmitted has no corresponding Payment")
                return to_read_dto(existing)
            if existing is not None:
                self._validate_snapshot(existing, message)
                if existing.status is not PaymentStatus.PENDING:
                    unit_of_work.processed_messages.add(
                        CONSUMER_NAME, message.event_id, message.aggregate_id
                    )
                    unit_of_work.commit()
                    return to_read_dto(existing)
                payment = existing
            else:
                payment = Payment.create(
                    order_id=message.aggregate_id,
                    order_number=message.order_number,
                    amount=message.amount,
                )

        with observe_provider("authorize"):
            provider_result = self._provider.authorize(
                payment.amount,
                payment.provider_idempotency_key,
            )
        if not provider_result.approved:
            PAYMENT_REJECTIONS.inc()

        try:
            with self._unit_of_work_factory() as unit_of_work:
                current = unit_of_work.payments.get_by_order_id(message.aggregate_id)
                if unit_of_work.processed_messages.contains(CONSUMER_NAME, message.event_id):
                    if current is None:
                        raise RuntimeError("Processed OrderSubmitted has no corresponding Payment")
                    return to_read_dto(current)
                if current is not None:
                    self._validate_snapshot(current, message)
                    if current.status is not PaymentStatus.PENDING:
                        unit_of_work.processed_messages.add(
                            CONSUMER_NAME, message.event_id, message.aggregate_id
                        )
                        unit_of_work.commit()
                        return to_read_dto(current)
                    payment = current
                is_new_payment = current is None

                if provider_result.approved:
                    payment.authorize(provider_result.reference)
                else:
                    payment.reject(
                        provider_result.reference,
                        provider_result.rejection_reason or "Payment was rejected",
                    )
                if is_new_payment:
                    unit_of_work.payments.add(payment)
                else:
                    unit_of_work.payments.save(payment)
                unit_of_work.processed_messages.add(
                    CONSUMER_NAME, message.event_id, message.aggregate_id
                )
                unit_of_work.outgoing_events.add(
                    payment.pull_domain_events(),
                    correlation_id=message.correlation_id,
                    causation_id=message.event_id,
                    traceparent=message.traceparent,
                )
                unit_of_work.commit()
                return to_read_dto(payment)
        except ConcurrentPaymentWriteError:
            with self._unit_of_work_factory() as unit_of_work:
                current = unit_of_work.payments.get_by_order_id(message.aggregate_id)
                if current is None:
                    raise
                if not unit_of_work.processed_messages.contains(CONSUMER_NAME, message.event_id):
                    unit_of_work.processed_messages.add(
                        CONSUMER_NAME, message.event_id, message.aggregate_id
                    )
                    unit_of_work.commit()
                return to_read_dto(current)

    @staticmethod
    def _validate_snapshot(payment: Payment, message: OrderSubmittedMessage) -> None:
        if payment.order_number != message.order_number or payment.amount != message.amount:
            raise PaymentSnapshotConflictError(
                "An Order ID was submitted with payment details that differ from its first event"
            )
