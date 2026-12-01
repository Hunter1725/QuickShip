"""Errors raised when Ordering domain invariants are violated."""


class DomainError(Exception):
    """Base class for errors that represent invalid domain operations."""


class InvalidMoneyError(DomainError, ValueError):
    """Raised when a monetary value is invalid."""


class CurrencyMismatchError(DomainError, ValueError):
    """Raised when monetary values use different currencies."""


class InvalidAddressError(DomainError, ValueError):
    """Raised when a shipping address is incomplete or malformed."""


class InvalidQuantityError(DomainError, ValueError):
    """Raised when a quantity is not a positive integer."""


class InvalidOrderStateError(DomainError):
    """Raised when an operation is not allowed in the current order state."""


class EmptyOrderError(DomainError):
    """Raised when an empty order is submitted."""


class OrderItemNotFoundError(DomainError, LookupError):
    """Raised when an order item cannot be found by product identifier."""


class InvalidOrderItemError(DomainError, ValueError):
    """Raised when an order item has invalid product data."""


class OrderItemConflictError(DomainError):
    """Raised when one product is added with conflicting snapshot data."""


class InvalidCancellationReasonError(DomainError, ValueError):
    """Raised when an order cancellation has no meaningful reason."""
