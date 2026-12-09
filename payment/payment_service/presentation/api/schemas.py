"""Pydantic schemas for Payment API responses."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from quickship_security.logging import contains_payment_card_data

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
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )


class RefundRequest(BaseModel):
    """Refund justification required for a privileged financial operation."""

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Reason must contain non-whitespace text")
        if contains_payment_card_data(normalized):
            raise ValueError("Do not include card numbers or security codes in a reason")
        return normalized
