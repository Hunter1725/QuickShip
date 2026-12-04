"""FastAPI dependencies for Payment use cases."""

import os
from functools import lru_cache

from payment_service.application.handlers.get_payment import GetPayment
from payment_service.application.handlers.refund_payment import RefundPayment
from payment_service.application.ports.payment_provider import PaymentProvider
from payment_service.infrastructure.persistence.unit_of_work import unit_of_work_factory
from payment_service.infrastructure.providers.fake_provider import (
    FakePaymentProvider,
    ProviderScenario,
)


@lru_cache(maxsize=1)
def get_provider() -> PaymentProvider:
    """Return the configured fake provider used by the standalone service."""
    scenario = ProviderScenario(os.environ.get("PAYMENT_PROVIDER_SCENARIO", "approve"))
    return FakePaymentProvider(default_scenario=scenario)


def get_get_payment() -> GetPayment:
    """Build the GetPayment handler for one request."""
    return GetPayment(unit_of_work_factory)


def get_refund_payment() -> RefundPayment:
    """Build the RefundPayment handler for one request."""
    return RefundPayment(unit_of_work_factory, get_provider())
