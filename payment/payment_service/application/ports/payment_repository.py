"""Payment repository port."""

from typing import Protocol
from uuid import UUID

from payment_service.domain.entities.payment import Payment


class PaymentRepository(Protocol):
    """Persistence contract for the Payment aggregate."""

    def get_by_id(self, payment_id: UUID) -> Payment | None: ...

    def get_by_order_id(self, order_id: UUID) -> Payment | None: ...

    def add(self, payment: Payment) -> None: ...

    def save(self, payment: Payment) -> None: ...
