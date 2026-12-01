"""Order lookup failure exposed by application use cases."""

from uuid import UUID

from .application_error import ApplicationError


class OrderNotFoundError(ApplicationError):
    """Raised when an order UUID is not present in the repository port."""

    def __init__(self, order_id: UUID) -> None:
        super().__init__(f"Order {order_id} was not found")
        self.order_id = order_id
