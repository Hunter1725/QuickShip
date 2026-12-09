"""Versioned Payment HTTP endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from quickship_security.oidc import OIDCPrincipal

from payment_service.application.dto.payment_read_dto import PaymentReadDTO
from payment_service.application.handlers.get_payment import GetPayment
from payment_service.application.handlers.refund_payment import RefundPayment
from payment_service.presentation.api.dependencies import get_get_payment, get_refund_payment
from payment_service.presentation.api.schemas import PaymentResponse, RefundRequest
from payment_service.presentation.api.security import require_scope

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("/by-order/{order_id}", response_model=PaymentResponse)
def get_payment_by_order(
    order_id: UUID,
    handler: Annotated[GetPayment, Depends(get_get_payment)],
    _principal: Annotated[OIDCPrincipal, Depends(require_scope("orders:read"))],
) -> PaymentResponse:
    """Return a Payment using its associated Order identifier."""
    payment: PaymentReadDTO = handler.handle_by_order_id(order_id)
    return PaymentResponse.from_dto(payment)


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(
    payment_id: UUID,
    handler: Annotated[GetPayment, Depends(get_get_payment)],
    _principal: Annotated[OIDCPrincipal, Depends(require_scope("orders:read"))],
) -> PaymentResponse:
    """Return a payment owned by this service."""
    payment: PaymentReadDTO = handler.handle(payment_id)
    return PaymentResponse.from_dto(payment)


@router.post("/{payment_id}/refund", response_model=PaymentResponse)
def refund_payment(
    payment_id: UUID,
    command: RefundRequest,
    handler: Annotated[RefundPayment, Depends(get_refund_payment)],
    principal: Annotated[OIDCPrincipal, Depends(require_scope("payments:refund"))],
    request: Request,
) -> PaymentResponse:
    """Refund an authorized payment; repeat calls return the existing result."""
    payment: PaymentReadDTO = handler.handle(
        payment_id,
        actor_id=principal.actor_id,
        reason=command.reason,
        correlation_id=_correlation_uuid(request),
    )
    return PaymentResponse.from_dto(payment)


def _correlation_uuid(request: Request) -> UUID | None:
    """Return a UUID correlation id when one was supplied by the caller."""
    value = request.headers.get("X-Correlation-ID")
    try:
        return UUID(value) if value else None
    except ValueError:
        return None
