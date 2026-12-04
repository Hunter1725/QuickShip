"""Internal command raised by the workflow adapter for Order state transitions."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ApplyWorkflowTransitionCommand:
    """Request a workflow-owned transition through the Order aggregate."""

    order_id: UUID
    action: str
    reason: str = ""
    correlation_id: UUID | None = None
    causation_id: UUID | None = None
    traceparent: str | None = None
