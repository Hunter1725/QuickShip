"""Application errors presented to adapters and consumers."""

from uuid import UUID


class PaymentNotFoundError(LookupError):
    """Raised when a payment cannot be located."""

    def __init__(self, payment_id: UUID) -> None:
        self.payment_id = payment_id
        super().__init__(f"Payment {payment_id} was not found")


class PaymentOrderNotFoundError(LookupError):
    """Raised when a payment for an Order cannot be located."""


class ConcurrentPaymentWriteError(RuntimeError):
    """Raised when a uniqueness constraint wins a concurrent processing race."""
