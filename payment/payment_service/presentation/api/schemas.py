"""Pydantic schemas for Payment API responses."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from payment_service.application.dto.payment_read_dto import PaymentReadDTO


class PaymentAmountResponse(BaseModel):
    """Decimal-compatible amount representation."""

    amount: str
    currency: str


class PaymentResponse(BaseModel):
    """Public Payment API representation."""

    model_config = ConfigDict(from_attributes=True)

    payment_id: UUID
    order_id: UUID
    order_number: str
    amount: PaymentAmountResponse
    status: str
    provider_reference: str | None
    refund_reference: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_dto(cls, payment: PaymentReadDTO) -> PaymentResponse:
        """Map an application DTO to a response without converting Decimal to float."""
        return cls(
            payment_id=payment.payment_id,
            order_id=payment.order_id,
            order_number=payment.order_number,
            amount=PaymentAmountResponse(
                amount=format(payment.amount, "f"),
                currency=payment.currency,
            ),
            status=payment.status,
            provider_reference=payment.provider_reference,
            refund_reference=payment.refund_reference,
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )
