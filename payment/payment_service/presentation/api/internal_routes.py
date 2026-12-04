"""Private local-workflow endpoints; exposed only on the local messaging network."""

import hmac
import os
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from payment_service.application.dto.order_submitted import OrderSubmittedMessage
from payment_service.application.handlers.process_order_submitted import ProcessOrderSubmitted
from payment_service.application.handlers.refund_payment import RefundPayment
from payment_service.domain.value_objects.payment_amount import PaymentAmount
from payment_service.infrastructure.providers.fake_provider import (
    FakePaymentProvider,
    ProviderScenario,
)
from payment_service.presentation.api.dependencies import (
    get_process_order_submitted,
    get_provider,
    get_refund_payment,
)
from payment_service.presentation.api.schemas import PaymentResponse

router = APIRouter(prefix="/internal", tags=["local-workflow"])


def require_workflow_token(request: Request) -> None:
    expected = os.environ.get("WORKFLOW_INTERNAL_TOKEN", "quickship-workflow-local")
    supplied = request.headers.get("X-QuickShip-Workflow-Token", "")
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=403, detail="Workflow callback is unauthorized")


class ScenarioRequest(BaseModel):
    scenario: ProviderScenario


class RefundCommand(BaseModel):
    event_id: UUID
    correlation_id: UUID
    traceparent: str | None = None


@router.post("/events")
def consume_event(
    request: Request,
    envelope: dict[str, Any],
    handler: Annotated[ProcessOrderSubmitted, Depends(get_process_order_submitted)],
) -> dict[str, str]:
    """Consume one OrderSubmitted event through the Payment application layer."""
    require_workflow_token(request)
    if envelope.get("event_type") != "OrderSubmitted":
        raise HTTPException(
            status_code=400, detail="Payment accepts OrderSubmitted on this endpoint"
        )
    data = envelope.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("subtotal"), dict):
        raise HTTPException(status_code=400, detail="OrderSubmitted data is invalid")
    try:
        message = OrderSubmittedMessage(
            event_id=UUID(envelope["event_id"]),
            aggregate_id=UUID(envelope["aggregate_id"]),
            occurred_at=datetime.fromisoformat(str(envelope["occurred_at"]).replace("Z", "+00:00")),
            order_number=str(data["order_number"]),
            amount=PaymentAmount(
                Decimal(str(data["subtotal"]["amount"])),
                str(data["subtotal"]["currency"]),
            ),
            correlation_id=UUID(envelope.get("correlation_id", envelope["aggregate_id"])),
            traceparent=envelope.get("traceparent"),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail="OrderSubmitted data is invalid") from error
    payment = handler.handle(message)
    return {
        "payment_id": str(payment.payment_id),
        "order_id": str(payment.order_id),
        "status": payment.status,
    }


@router.post("/orders/{order_id}/refund", response_model=PaymentResponse)
def refund_order(
    request: Request,
    order_id: UUID,
    command: RefundCommand,
    handler: Annotated[RefundPayment, Depends(get_refund_payment)],
) -> PaymentResponse:
    require_workflow_token(request)
    payment = handler.handle_order(
        order_id,
        correlation_id=command.correlation_id,
        causation_id=command.event_id,
        traceparent=command.traceparent,
    )
    return PaymentResponse.from_dto(payment)


@router.post("/dev/orders/{order_id}/scenario")
def set_scenario(
    request: Request,
    order_id: UUID,
    command: ScenarioRequest,
) -> dict[str, str]:
    require_workflow_token(request)
    provider = get_provider()
    if not isinstance(provider, FakePaymentProvider):
        raise HTTPException(
            status_code=409, detail="Development scenarios require the fake provider"
        )
    provider.set_authorization_scenarios(order_id, command.scenario)
    return {"order_id": str(order_id), "scenario": command.scenario.value}
