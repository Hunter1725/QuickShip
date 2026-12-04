"""Domain errors for Payment lifecycle rules."""


class PaymentDomainError(ValueError):
    """Base class for invalid Payment values and transitions."""


class InvalidPaymentStateError(PaymentDomainError):
    """Raised when an operation is invalid in the current Payment state."""


class InvalidPaymentAmountError(PaymentDomainError):
    """Raised when a payment amount is not a positive finite value."""


class InvalidProviderReferenceError(PaymentDomainError):
    """Raised when a provider reference is blank or too long."""


class PaymentSnapshotConflictError(PaymentDomainError):
    """Raised when one Order ID is replayed with different payment details."""
