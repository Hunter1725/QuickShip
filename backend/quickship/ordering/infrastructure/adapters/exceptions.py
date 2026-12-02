"""Infrastructure errors surfaced by Ordering persistence adapters."""

from uuid import UUID


class PersistenceError(RuntimeError):
    """Base error for persistence adapter contract failures."""


class OptimisticLockError(PersistenceError):
    """Raised when an Order was changed after the current version was loaded."""

    def __init__(self, order_id: UUID) -> None:
        self.order_id = order_id
        super().__init__(f"Order {order_id} was modified by another transaction")


class RepositoryUsageError(PersistenceError):
    """Raised when a repository is used outside its UnitOfWork transaction."""


class UnsupportedDomainEventError(PersistenceError):
    """Raised when an event has no stable outbox serialization contract."""


class OutboxMessageNotFoundError(PersistenceError):
    """Raised when an outbox update targets an unknown message ID."""
