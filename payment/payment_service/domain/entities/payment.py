"""Payment aggregate root and guarded state transitions."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from payment_service.domain.errors import InvalidPaymentStateError
from payment_service.domain.events import (
    PaymentAuthorized,
    PaymentDomainEvent,
    PaymentRefunded,
    PaymentRejected,
)
from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_idempotency_key import ProviderIdempotencyKey
from payment_service.domain.value_objects.provider_reference import ProviderReference


class PaymentStatus(StrEnum):
    """Payment lifecycle states owned by the aggregate."""

    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    REJECTED = "REJECTED"
    REFUNDED = "REFUNDED"


class Payment:
    """Aggregate root for a single Order payment."""

    __slots__ = (
        "_id",
        "_order_id",
        "_order_number",
        "_amount",
        "_status",
        "_provider_idempotency_key",
        "_provider_reference",
        "_refund_reference",
        "_events",
        "_created_at",
        "_updated_at",
    )

    def __init__(
        self,
        payment_id: UUID,
        order_id: UUID,
        order_number: str,
        amount: PaymentAmount,
        provider_idempotency_key: ProviderIdempotencyKey,
        status: PaymentStatus = PaymentStatus.PENDING,
        provider_reference: ProviderReference | None = None,
        refund_reference: ProviderReference | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> None:
        if not isinstance(payment_id, UUID) or not isinstance(order_id, UUID):
            raise TypeError("Payment and Order identifiers must be UUIDs")
        if not isinstance(order_number, str) or not order_number.strip():
            raise ValueError("order_number must be a non-empty string")
        if not isinstance(amount, PaymentAmount):
            raise TypeError("amount must be a PaymentAmount")
        if not isinstance(provider_idempotency_key, ProviderIdempotencyKey):
            raise TypeError("provider_idempotency_key must be a ProviderIdempotencyKey")
        if not isinstance(status, PaymentStatus):
            raise TypeError("status must be a PaymentStatus")
        self._id = payment_id
        self._order_id = order_id
        self._order_number = order_number.strip()
        self._amount = amount
        self._status = status
        self._provider_idempotency_key = provider_idempotency_key
        self._provider_reference = provider_reference
        self._refund_reference = refund_reference
        self._events: list[PaymentDomainEvent] = []
        self._created_at = created_at or datetime.now(UTC)
        self._updated_at = updated_at or self._created_at
        if self._created_at.tzinfo is None or self._created_at.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")
        if self._updated_at.tzinfo is None or self._updated_at.utcoffset() is None:
            raise ValueError("updated_at must be timezone-aware")
        self._created_at = self._created_at.astimezone(UTC)
        self._updated_at = self._updated_at.astimezone(UTC)
        if status in (PaymentStatus.AUTHORIZED, PaymentStatus.REJECTED, PaymentStatus.REFUNDED):
            if provider_reference is None:
                raise ValueError("A completed authorization must retain its provider reference")
        if status is PaymentStatus.REFUNDED and refund_reference is None:
            raise ValueError("A refunded payment must retain its refund reference")

    @classmethod
    def create(
        cls,
        order_id: UUID,
        order_number: str,
        amount: PaymentAmount,
    ) -> Payment:
        """Create one pending payment with a stable provider authorization key."""
        if not isinstance(order_id, UUID):
            raise TypeError("order_id must be a UUID")
        return cls(
            payment_id=uuid4(),
            order_id=order_id,
            order_number=order_number,
            amount=amount,
            provider_idempotency_key=ProviderIdempotencyKey(
                f"quickship:order:{order_id}:authorize:v1"
            ),
        )

    @property
    def id(self) -> UUID:
        """Payment identifier."""
        return self._id

    @property
    def order_id(self) -> UUID:
        """Identifier of the Order that owns this payment."""
        return self._order_id

    @property
    def order_number(self) -> str:
        """Public Order number snapshot."""
        return self._order_number

    @property
    def amount(self) -> PaymentAmount:
        """Amount authorized by the provider."""
        return self._amount

    @property
    def status(self) -> PaymentStatus:
        """Current payment status."""
        return self._status

    @property
    def provider_idempotency_key(self) -> ProviderIdempotencyKey:
        """Stable authorization key passed to the provider."""
        return self._provider_idempotency_key

    @property
    def refund_idempotency_key(self) -> ProviderIdempotencyKey:
        """Stable refund key passed to the provider."""
        return ProviderIdempotencyKey(f"quickship:payment:{self._id}:refund:v1")

    @property
    def provider_reference(self) -> ProviderReference | None:
        """Provider-side authorization reference, when available."""
        return self._provider_reference

    @property
    def refund_reference(self) -> ProviderReference | None:
        """Provider-side refund reference, when available."""
        return self._refund_reference

    @property
    def created_at(self) -> datetime:
        """UTC creation time."""
        return self._created_at

    @property
    def updated_at(self) -> datetime:
        """UTC last-transition time."""
        return self._updated_at

    @property
    def domain_events(self) -> tuple[PaymentDomainEvent, ...]:
        """Pending event snapshot."""
        return tuple(self._events)

    def authorize(self, provider_reference: ProviderReference) -> None:
        """Mark a pending payment authorized and record its outgoing event."""
        self._ensure_pending("authorize")
        if not isinstance(provider_reference, ProviderReference):
            raise TypeError("provider_reference must be a ProviderReference")
        self._provider_reference = provider_reference
        self._status = PaymentStatus.AUTHORIZED
        self._record_transition()
        self._events.append(
            PaymentAuthorized(
                event_id=uuid4(),
                aggregate_id=self._id,
                occurred_at=self._updated_at,
                payment_id=self._id,
                order_id=self._order_id,
                amount=self._amount,
                provider_reference=provider_reference,
            )
        )

    def reject(self, provider_reference: ProviderReference, reason: str) -> None:
        """Mark a pending payment rejected and record its outgoing event."""
        self._ensure_pending("reject")
        if not isinstance(provider_reference, ProviderReference):
            raise TypeError("provider_reference must be a ProviderReference")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("rejection reason must be non-empty")
        self._provider_reference = provider_reference
        self._status = PaymentStatus.REJECTED
        self._record_transition()
        self._events.append(
            PaymentRejected(
                event_id=uuid4(),
                aggregate_id=self._id,
                occurred_at=self._updated_at,
                payment_id=self._id,
                order_id=self._order_id,
                amount=self._amount,
                provider_reference=provider_reference,
                reason=reason.strip(),
            )
        )

    def refund(self, refund_reference: ProviderReference) -> None:
        """Mark an authorized payment refunded and record its outgoing event."""
        if self._status is not PaymentStatus.AUTHORIZED:
            raise InvalidPaymentStateError(
                f"Only an authorized payment can be refunded; current state is {self._status}"
            )
        if not isinstance(refund_reference, ProviderReference):
            raise TypeError("refund_reference must be a ProviderReference")
        if self._provider_reference is None:
            raise ValueError("An authorized payment must retain a provider reference")
        self._refund_reference = refund_reference
        self._status = PaymentStatus.REFUNDED
        self._record_transition()
        self._events.append(
            PaymentRefunded(
                event_id=uuid4(),
                aggregate_id=self._id,
                occurred_at=self._updated_at,
                payment_id=self._id,
                order_id=self._order_id,
                amount=self._amount,
                provider_reference=self._provider_reference,
                refund_reference=refund_reference,
            )
        )

    def pull_domain_events(self) -> tuple[PaymentDomainEvent, ...]:
        """Return and clear events raised since the last persistence boundary."""
        events = tuple(self._events)
        self._events.clear()
        return events

    def _ensure_pending(self, operation: str) -> None:
        if self._status is not PaymentStatus.PENDING:
            raise InvalidPaymentStateError(f"Cannot {operation} a payment in state {self._status}")

    def _record_transition(self) -> None:
        self._updated_at = datetime.now(UTC)
