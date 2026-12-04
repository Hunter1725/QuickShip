"""Provider authorization and refund port."""

from dataclasses import dataclass
from typing import Protocol

from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.domain.value_objects.provider_idempotency_key import ProviderIdempotencyKey
from payment_service.domain.value_objects.provider_reference import ProviderReference


@dataclass(frozen=True, slots=True)
class ProviderAuthorization:
    """Provider result for an authorization attempt."""

    approved: bool
    reference: ProviderReference
    rejection_reason: str = ""


class PaymentProvider(Protocol):
    """External provider operations required by Payment use cases."""

    def authorize(
        self,
        amount: PaymentAmount,
        idempotency_key: ProviderIdempotencyKey,
    ) -> ProviderAuthorization: ...

    def refund(
        self,
        provider_reference: ProviderReference,
        idempotency_key: ProviderIdempotencyKey,
    ) -> ProviderReference: ...
