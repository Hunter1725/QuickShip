"""Payment domain value and transition tests."""

from decimal import Decimal
from uuid import uuid4

import pytest

from payment_service.domain.entities.payment import Payment, PaymentStatus
from payment_service.domain.errors import InvalidPaymentAmountError, InvalidPaymentStateError
from payment_service.domain.events import PaymentAuthorized, PaymentRefunded, PaymentRejected
from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_reference import ProviderReference


def test_payment_amount_normalizes_currency_and_rejects_nonpositive_amounts() -> None:
    assert PaymentAmount(Decimal("12.50"), " usd ").currency == "USD"
    with pytest.raises(InvalidPaymentAmountError):
        PaymentAmount(Decimal("0"), "USD")
    with pytest.raises(InvalidPaymentAmountError):
        PaymentAmount(Decimal("-1"), "USD")


def test_authorize_and_reject_are_pending_only_and_emit_distinct_events() -> None:
    authorized = Payment.create(uuid4(), "QS-AUTH", PaymentAmount(Decimal("8.25"), "USD"))
    authorized.authorize(ProviderReference("auth_123"))
    assert authorized.status is PaymentStatus.AUTHORIZED
    assert isinstance(authorized.domain_events[0], PaymentAuthorized)
    with pytest.raises(InvalidPaymentStateError):
        authorized.reject(ProviderReference("auth_123"), "declined")

    rejected = Payment.create(uuid4(), "QS-REJECT", PaymentAmount(Decimal("8.25"), "USD"))
    rejected.reject(ProviderReference("rejected_123"), "declined")
    assert rejected.status is PaymentStatus.REJECTED
    assert isinstance(rejected.domain_events[0], PaymentRejected)


def test_refund_requires_authorization_and_emits_event() -> None:
    payment = Payment.create(uuid4(), "QS-REFUND", PaymentAmount(Decimal("8.25"), "USD"))
    with pytest.raises(InvalidPaymentStateError):
        payment.refund(ProviderReference("refund_123"))

    payment.authorize(ProviderReference("auth_123"))
    payment.pull_domain_events()
    payment.refund(ProviderReference("refund_123"))
    assert payment.status is PaymentStatus.REFUNDED
    assert isinstance(payment.domain_events[0], PaymentRefunded)
