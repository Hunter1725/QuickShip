"""Payment use-case tests with in-memory persistence."""

from decimal import Decimal
from uuid import uuid4

import pytest

from payment_service.application.exceptions import PaymentNotFoundError
from payment_service.application.handlers.get_payment import GetPayment
from payment_service.application.handlers.process_order_submitted import ProcessOrderSubmitted
from payment_service.application.handlers.refund_payment import RefundPayment
from payment_service.domain.entities.payment import PaymentStatus
from payment_service.domain.errors import InvalidPaymentStateError
from payment_service.infrastructure.providers.fake_provider import (
    DuplicateProviderIdempotencyKeyError,
    FakePaymentProvider,
    PaymentProviderTemporaryFailure,
    PaymentProviderTimeoutError,
    ProviderScenario,
)
from tests.fakes import MemoryStore, MemoryUnitOfWorkFactory
from tests.helpers import order_submitted


def _process(store: MemoryStore, provider: FakePaymentProvider) -> ProcessOrderSubmitted:
    return ProcessOrderSubmitted(MemoryUnitOfWorkFactory(store), provider)


def test_successful_order_submission_authorizes_and_records_outgoing_event() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()

    result = _process(store, provider).handle(message)

    assert result.status == PaymentStatus.AUTHORIZED
    assert len(store.payments) == 1
    assert len(store.processed) == 1
    assert len(store.events) == 1
    assert store.events[0].__class__.__name__ == "PaymentAuthorized"


def test_rejected_authorization_creates_rejected_payment_event() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()
    provider.set_authorization_scenarios(message.aggregate_id, ProviderScenario.REJECT)

    result = _process(store, provider).handle(message)

    assert result.status == PaymentStatus.REJECTED
    assert len(store.events) == 1
    assert store.events[0].__class__.__name__ == "PaymentRejected"


def test_provider_timeout_can_retry_using_same_idempotency_key() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()
    provider.set_authorization_scenarios(message.aggregate_id, ProviderScenario.TIMEOUT)

    with pytest.raises(PaymentProviderTimeoutError):
        _process(store, provider).handle(message)
    assert store.payments == {}
    result = _process(store, provider).handle(message)

    assert result.status == PaymentStatus.AUTHORIZED
    assert provider.authorization_attempts == 1
    assert provider.idempotency_replays == 1


def test_temporary_failure_does_not_commit_and_retry_can_authorize() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()
    provider.set_authorization_scenarios(
        message.aggregate_id,
        ProviderScenario.TEMPORARY_FAILURE,
        ProviderScenario.APPROVE,
    )

    with pytest.raises(PaymentProviderTemporaryFailure):
        _process(store, provider).handle(message)
    assert store.payments == {}
    result = _process(store, provider).handle(message)

    assert result.status == PaymentStatus.AUTHORIZED
    assert len(store.events) == 1


def test_duplicate_order_submitted_event_creates_one_payment_and_event() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()
    handler = _process(store, provider)

    first = handler.handle(message)
    second = handler.handle(message)

    assert first.payment_id == second.payment_id
    assert len(store.payments) == 1
    assert len(store.processed) == 1
    assert len(store.events) == 1
    assert provider.authorization_attempts == 1


def test_duplicate_provider_idempotency_key_replays_without_second_charge() -> None:
    provider = FakePaymentProvider()
    message = order_submitted()
    payment_amount = message.amount
    key = provider.authorization_key(message.aggregate_id)
    provider.set_authorization_scenarios(
        message.aggregate_id,
        ProviderScenario.DUPLICATE_IDEMPOTENCY_KEY,
    )

    first = provider.authorize(payment_amount, key)
    second = provider.authorize(payment_amount, key)

    assert first == second
    assert provider.authorization_attempts == 1
    assert provider.idempotency_replays == 2
    with pytest.raises(DuplicateProviderIdempotencyKeyError, match="different amount"):
        provider.authorize(
            type(payment_amount)(Decimal("30.00"), "USD"),
            key,
        )


def test_successful_refund_and_duplicate_refund_have_one_side_effect() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    submitted = order_submitted()
    payment = _process(store, provider).handle(submitted)
    refund_handler = RefundPayment(MemoryUnitOfWorkFactory(store), provider)

    first = refund_handler.handle(
        payment.payment_id, actor_id="test-operator", reason="Customer requested refund"
    )
    second = refund_handler.handle(
        payment.payment_id, actor_id="test-operator", reason="Duplicate request"
    )

    assert first.status == PaymentStatus.REFUNDED
    assert first.refund_reference == second.refund_reference
    assert provider.refund_attempts == 1
    assert store.audit_records == [
        (payment.payment_id, "test-operator", "Customer requested refund")
    ]
    assert [event.__class__.__name__ for event in store.events] == [
        "PaymentAuthorized",
        "PaymentRefunded",
    ]


def test_invalid_refund_state_is_rejected() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    message = order_submitted()
    provider.set_authorization_scenarios(message.aggregate_id, ProviderScenario.REJECT)
    payment = _process(store, provider).handle(message)

    with pytest.raises(InvalidPaymentStateError):
        RefundPayment(MemoryUnitOfWorkFactory(store), provider).handle(
            payment.payment_id, actor_id="test-operator", reason="Customer request"
        )


def test_refund_reason_rejects_card_data_before_provider_call() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    submitted = order_submitted()
    payment = _process(store, provider).handle(submitted)

    with pytest.raises(ValueError, match="Do not include card numbers"):
        RefundPayment(MemoryUnitOfWorkFactory(store), provider).handle(
            payment.payment_id,
            actor_id="test-operator",
            reason="Customer card 4111 1111 1111 1111 cvv 123",
        )

    assert provider.refund_attempts == 0
    assert store.audit_records == []


def test_get_payment_returns_dto_and_not_found_is_explicit() -> None:
    store = MemoryStore()
    provider = FakePaymentProvider()
    payment = _process(store, provider).handle(order_submitted())
    handler = GetPayment(MemoryUnitOfWorkFactory(store))

    assert handler.handle(payment.payment_id).payment_id == payment.payment_id
    assert handler.handle_by_order_id(payment.order_id).payment_id == payment.payment_id
    with pytest.raises(PaymentNotFoundError):
        handler.handle(uuid4())
    with pytest.raises(PaymentNotFoundError):
        handler.handle_by_order_id(uuid4())


def test_outbox_failure_rolls_back_payment_and_processed_key() -> None:
    store = MemoryStore()
    store.fail_outbox = True
    provider = FakePaymentProvider()
    with pytest.raises(RuntimeError, match="Injected outgoing event"):
        _process(store, provider).handle(order_submitted())

    assert store.payments == {}
    assert store.processed == set()
    assert store.events == []
