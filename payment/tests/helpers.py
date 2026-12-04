"""Common Payment test fixtures."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from payment_service.application.dto.order_submitted import OrderSubmittedMessage
from payment_service.domain.value_objects.payment_amount import PaymentAmount


def order_submitted(
    *,
    order_id: UUID | None = None,
    event_id: UUID | None = None,
    amount: Decimal = Decimal("29.95"),
    currency: str = "USD",
) -> OrderSubmittedMessage:
    selected_order_id = order_id or uuid4()
    return OrderSubmittedMessage(
        event_id=event_id or uuid4(),
        aggregate_id=selected_order_id,
        occurred_at=datetime.now(UTC),
        order_number=f"QS-{selected_order_id.hex.upper()}",
        amount=PaymentAmount(amount, currency),
    )


SAMPLE_ORDER_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
