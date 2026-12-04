"""Application read mapping."""

from payment_service.application.dto.payment_read_dto import PaymentReadDTO
from payment_service.domain.entities.payment import Payment


def to_read_dto(payment: Payment) -> PaymentReadDTO:
    """Map a domain aggregate into its explicit read DTO."""
    return PaymentReadDTO(
        payment_id=payment.id,
        order_id=payment.order_id,
        order_number=payment.order_number,
        amount=payment.amount.amount,
        currency=payment.amount.currency,
        status=payment.status.value,
        provider_reference=(
            payment.provider_reference.value if payment.provider_reference is not None else None
        ),
        refund_reference=(
            payment.refund_reference.value if payment.refund_reference is not None else None
        ),
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )
