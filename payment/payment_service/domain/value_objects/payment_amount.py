"""A positive Decimal amount in a normalized currency."""

from dataclasses import dataclass
from decimal import Decimal

from payment_service.domain.errors import InvalidPaymentAmountError


@dataclass(frozen=True, slots=True)
class PaymentAmount:
    """The amount authorized or refunded by a payment provider."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Payment amounts must use Decimal")
        if not self.amount.is_finite() or self.amount <= 0:
            raise InvalidPaymentAmountError("Payment amount must be positive and finite")
        if not isinstance(self.currency, str):
            raise TypeError("Currency must be a string")
        currency = self.currency.strip().upper()
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            raise InvalidPaymentAmountError("Currency must be a three-letter alphabetic code")
        object.__setattr__(self, "currency", currency)
