"""Explicit payment read DTO returned by queries and use cases."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PaymentReadDTO:
    """Persistence-neutral view of one Payment."""

    payment_id: UUID
    order_id: UUID
    order_number: str
    amount: Decimal
    currency: str
    status: str
    provider_reference: str | None
    refund_reference: str | None
    created_at: datetime
    updated_at: datetime
