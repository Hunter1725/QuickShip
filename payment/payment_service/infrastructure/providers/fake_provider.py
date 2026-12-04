"""Deterministic fake payment provider with realistic idempotency behavior."""

from collections import defaultdict, deque
from enum import StrEnum
from hashlib import sha256
from threading import RLock
from uuid import UUID

from payment_service.application.ports.payment_provider import ProviderAuthorization
from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_idempotency_key import ProviderIdempotencyKey
from payment_service.domain.value_objects.provider_reference import ProviderReference


class ProviderScenario(StrEnum):
    """Supported deterministic scenarios for local development and tests."""

    APPROVE = "approve"
    REJECT = "reject"
    TIMEOUT = "timeout"
    TEMPORARY_FAILURE = "temporary_failure"
    DUPLICATE_IDEMPOTENCY_KEY = "duplicate_idempotency_key"


class PaymentProviderError(RuntimeError):
    """Base error raised by provider adapters."""


class PaymentProviderTimeoutError(PaymentProviderError):
    """Provider outcome was ambiguous because the request timed out."""


class PaymentProviderTemporaryFailure(PaymentProviderError):
    """Provider returned a transient error before processing the request."""


class DuplicateProviderIdempotencyKeyError(PaymentProviderError):
    """A provider key was reused with request parameters that do not match."""


class FakePaymentProvider:
    """In-memory fake with stable results and one side effect per idempotency key."""

    def __init__(self, default_scenario: ProviderScenario = ProviderScenario.APPROVE) -> None:
        self._default_scenario = default_scenario
        self._authorization_scenarios: dict[str, deque[ProviderScenario]] = defaultdict(deque)
        self._refund_scenarios: dict[str, deque[ProviderScenario]] = defaultdict(deque)
        self._authorization_results: dict[str, tuple[PaymentAmount, ProviderAuthorization]] = {}
        self._refund_results: dict[str, tuple[str, ProviderReference]] = {}
        self._authorization_attempts = 0
        self._refund_attempts = 0
        self._idempotency_replays = 0
        self._lock = RLock()

    @staticmethod
    def authorization_key(order_id: UUID) -> ProviderIdempotencyKey:
        """Return the stable key used by the Payment aggregate for one Order."""
        return ProviderIdempotencyKey(f"quickship:order:{order_id}:authorize:v1")

    def set_authorization_scenarios(
        self,
        order_id: UUID,
        *scenarios: ProviderScenario,
    ) -> None:
        """Queue outcomes for successive requests for the Order's authorization key."""
        key = self.authorization_key(order_id).value
        with self._lock:
            self._authorization_scenarios[key].extend(scenarios)

    def set_refund_scenarios(
        self,
        idempotency_key: ProviderIdempotencyKey,
        *scenarios: ProviderScenario,
    ) -> None:
        """Queue outcomes for successive requests for one refund key."""
        with self._lock:
            self._refund_scenarios[idempotency_key.value].extend(scenarios)

    @property
    def authorization_attempts(self) -> int:
        """Number of unique provider authorization operations."""
        return self._authorization_attempts

    @property
    def refund_attempts(self) -> int:
        """Number of unique provider refund operations."""
        return self._refund_attempts

    @property
    def idempotency_replays(self) -> int:
        """Number of safe retries served from the provider's idempotency cache."""
        return self._idempotency_replays

    def authorize(
        self,
        amount: PaymentAmount,
        idempotency_key: ProviderIdempotencyKey,
    ) -> ProviderAuthorization:
        with self._lock:
            cached = self._authorization_results.get(idempotency_key.value)
            if cached is not None:
                if cached[0] != amount:
                    raise DuplicateProviderIdempotencyKeyError(
                        "Provider idempotency key was reused with a different amount"
                    )
                self._idempotency_replays += 1
                return cached[1]

            scenario = self._next_authorization_scenario(idempotency_key.value)
            if scenario is ProviderScenario.TEMPORARY_FAILURE:
                raise PaymentProviderTemporaryFailure("Fake provider temporary failure")

            approved = scenario is not ProviderScenario.REJECT
            reference = ProviderReference(
                f"fake_auth_{sha256(idempotency_key.value.encode()).hexdigest()[:24]}"
            )
            result = ProviderAuthorization(
                approved=approved,
                reference=reference,
                rejection_reason="Fake provider rejected authorization" if not approved else "",
            )
            self._authorization_results[idempotency_key.value] = (amount, result)
            self._authorization_attempts += 1

            if scenario is ProviderScenario.TIMEOUT:
                raise PaymentProviderTimeoutError(
                    "Fake provider timed out after accepting the authorization"
                )
            if scenario is ProviderScenario.DUPLICATE_IDEMPOTENCY_KEY:
                self._idempotency_replays += 1
            return result

    def refund(
        self,
        provider_reference: ProviderReference,
        idempotency_key: ProviderIdempotencyKey,
    ) -> ProviderReference:
        with self._lock:
            cached = self._refund_results.get(idempotency_key.value)
            if cached is not None:
                if cached[0] != provider_reference.value:
                    raise DuplicateProviderIdempotencyKeyError(
                        "Refund idempotency key was reused with a different reference"
                    )
                self._idempotency_replays += 1
                return cached[1]

            scenario = (
                self._refund_scenarios[idempotency_key.value].popleft()
                if self._refund_scenarios[idempotency_key.value]
                else ProviderScenario.APPROVE
            )
            if scenario is ProviderScenario.TEMPORARY_FAILURE:
                raise PaymentProviderTemporaryFailure("Fake provider temporary refund failure")

            refund_reference = ProviderReference(
                f"fake_refund_{sha256(idempotency_key.value.encode()).hexdigest()[:24]}"
            )
            self._refund_results[idempotency_key.value] = (
                provider_reference.value,
                refund_reference,
            )
            self._refund_attempts += 1
            if scenario is ProviderScenario.TIMEOUT:
                raise PaymentProviderTimeoutError(
                    "Fake provider timed out after accepting the refund"
                )
            if scenario is ProviderScenario.DUPLICATE_IDEMPOTENCY_KEY:
                self._idempotency_replays += 1
            return refund_reference

    def _next_authorization_scenario(self, key: str) -> ProviderScenario:
        queued = self._authorization_scenarios[key]
        if queued:
            return queued.popleft()
        return self._default_scenario
