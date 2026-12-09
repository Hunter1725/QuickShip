"""SQLAlchemy implementations for Payment ports."""

from datetime import UTC
from uuid import UUID, uuid4

from quickship_security.logging import redact_sensitive_text
from quickship_security.observability import current_traceparent
from sqlalchemy import select
from sqlalchemy.orm import Session

from payment_service.domain.entities.payment import Payment, PaymentStatus
from payment_service.domain.events import (
    PaymentAuthorized,
    PaymentDomainEvent,
    PaymentRefunded,
    PaymentRejected,
)
from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_idempotency_key import ProviderIdempotencyKey
from payment_service.domain.value_objects.provider_reference import ProviderReference

from .models import OutgoingEventRecord, PaymentAuditRecord, PaymentRecord, ProcessedMessageRecord


class SqlAlchemyPaymentRepository:
    """Map Payment domain objects to Payment-owned relational rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, payment_id: UUID) -> Payment | None:
        record = self._session.scalar(
            select(PaymentRecord).where(PaymentRecord.payment_id == payment_id).with_for_update()
        )
        return self._to_domain(record) if record is not None else None

    def get_by_order_id(self, order_id: UUID) -> Payment | None:
        record = self._session.scalar(
            select(PaymentRecord).where(PaymentRecord.order_id == order_id).with_for_update()
        )
        return self._to_domain(record) if record is not None else None

    def add(self, payment: Payment) -> None:
        self._session.add(self._to_record(payment))

    def save(self, payment: Payment) -> None:
        record = self._session.get(PaymentRecord, payment.id)
        if record is None:
            raise ValueError(f"Payment {payment.id} must be added before it can be saved")
        self._update_record(record, payment)

    @staticmethod
    def _to_domain(record: PaymentRecord) -> Payment:
        return Payment(
            payment_id=record.payment_id,
            order_id=record.order_id,
            order_number=record.order_number,
            amount=PaymentAmount(record.amount, record.currency),
            provider_idempotency_key=ProviderIdempotencyKey(record.provider_idempotency_key),
            status=PaymentStatus(record.status),
            provider_reference=(
                ProviderReference(record.provider_reference)
                if record.provider_reference is not None
                else None
            ),
            refund_reference=(
                ProviderReference(record.refund_reference)
                if record.refund_reference is not None
                else None
            ),
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    @staticmethod
    def _to_record(payment: Payment) -> PaymentRecord:
        return PaymentRecord(
            payment_id=payment.id,
            order_id=payment.order_id,
            order_number=payment.order_number,
            amount=payment.amount.amount,
            currency=payment.amount.currency,
            status=payment.status.value,
            provider_idempotency_key=payment.provider_idempotency_key.value,
            provider_reference=(
                payment.provider_reference.value if payment.provider_reference is not None else None
            ),
            refund_reference=(
                payment.refund_reference.value if payment.refund_reference is not None else None
            ),
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )

    @staticmethod
    def _update_record(record: PaymentRecord, payment: Payment) -> None:
        record.order_id = payment.order_id
        record.order_number = payment.order_number
        record.amount = payment.amount.amount
        record.currency = payment.amount.currency
        record.status = payment.status.value
        record.provider_idempotency_key = payment.provider_idempotency_key.value
        record.provider_reference = (
            payment.provider_reference.value if payment.provider_reference is not None else None
        )
        record.refund_reference = (
            payment.refund_reference.value if payment.refund_reference is not None else None
        )
        record.updated_at = payment.updated_at


class SqlAlchemyProcessedMessageRepository:
    """Persist consumer/event keys under a database uniqueness constraint."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def contains(self, consumer_name: str, event_id: UUID) -> bool:
        statement = select(ProcessedMessageRecord.id).where(
            ProcessedMessageRecord.consumer_name == consumer_name,
            ProcessedMessageRecord.event_id == event_id,
        )
        return self._session.scalar(statement) is not None

    def add(self, consumer_name: str, event_id: UUID, aggregate_id: UUID) -> None:
        self._session.add(
            ProcessedMessageRecord(
                id=uuid4(),
                consumer_name=consumer_name,
                event_id=event_id,
                aggregate_id=aggregate_id,
            )
        )


class SqlAlchemyOutgoingEventRepository:
    """Serialize domain events into the Payment transactional outbox."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        events: tuple[PaymentDomainEvent, ...],
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        traceparent: str | None = None,
    ) -> None:
        for event in events:
            event_type, data = self._serialize(event)
            self._session.add(
                OutgoingEventRecord(
                    event_id=event.event_id,
                    aggregate_id=event.aggregate_id,
                    event_type=event_type,
                    occurred_at=event.occurred_at.astimezone(UTC),
                    payload={
                        "event_id": str(event.event_id),
                        "aggregate_id": str(event.aggregate_id),
                        "occurred_at": event.occurred_at.astimezone(UTC).isoformat(),
                        "data": data,
                        "correlation_id": str(correlation_id or event.aggregate_id),
                        "causation_id": str(causation_id) if causation_id else None,
                        "traceparent": current_traceparent(traceparent),
                    },
                )
            )

    @staticmethod
    def _serialize(event: PaymentDomainEvent) -> tuple[str, dict[str, str]]:
        if isinstance(event, PaymentAuthorized):
            return "payment.authorized.v1", {
                "payment_id": str(event.payment_id),
                "order_id": str(event.order_id),
                "amount": f"{event.amount.amount:f}",
                "currency": event.amount.currency,
                "provider_reference": event.provider_reference.value,
            }
        if isinstance(event, PaymentRejected):
            return "payment.rejected.v1", {
                "payment_id": str(event.payment_id),
                "order_id": str(event.order_id),
                "amount": f"{event.amount.amount:f}",
                "currency": event.amount.currency,
                "provider_reference": event.provider_reference.value,
                "reason": redact_sensitive_text(event.reason),
            }
        if isinstance(event, PaymentRefunded):
            return "payment.refunded.v1", {
                "payment_id": str(event.payment_id),
                "order_id": str(event.order_id),
                "amount": f"{event.amount.amount:f}",
                "currency": event.amount.currency,
                "provider_reference": event.provider_reference.value,
                "refund_reference": event.refund_reference.value,
            }
        raise TypeError(f"Unsupported Payment event: {type(event).__name__}")


class SqlAlchemyPaymentAuditRepository:
    """Write audit facts without retaining tokens or payment card data."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record_refund(self, payment_id: UUID, actor_id: str, reason: str) -> None:
        self._session.add(
            PaymentAuditRecord(
                id=uuid4(),
                payment_id=payment_id,
                actor_id=actor_id,
                action="payment.refund",
                reason=reason,
            )
        )
