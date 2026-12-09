"""Private local-workflow callback endpoints for the Ordering service."""

import hmac
import os
from uuid import UUID

from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from quickship.ordering.application.commands.apply_workflow_transition import (
    ApplyWorkflowTransitionCommand,
)
from quickship.ordering.application.handlers.apply_workflow_transition import (
    ApplyWorkflowTransitionHandler,
)
from quickship.ordering.infrastructure.adapters.unit_of_work import PostgresUnitOfWork


class WorkflowOrderTransitionView(APIView):
    """Apply a local saga transition through the Order aggregate and UnitOfWork."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    def post(self, request: Request, order_id: UUID, action: str) -> Response:
        expected = os.environ.get("WORKFLOW_INTERNAL_TOKEN", "")
        supplied = request.headers.get("X-QuickShip-Workflow-Token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            return Response({"detail": "Workflow callback is unauthorized"}, status=403)
        payload = request.data if isinstance(request.data, dict) else {}
        status = ApplyWorkflowTransitionHandler(PostgresUnitOfWork()).handle(
            ApplyWorkflowTransitionCommand(
                order_id=order_id,
                action=action,
                reason=str(payload.get("reason", "Workflow compensation")),
                correlation_id=(
                    UUID(str(payload["correlation_id"])) if payload.get("correlation_id") else None
                ),
                causation_id=(
                    UUID(str(payload["causation_id"])) if payload.get("causation_id") else None
                ),
                traceparent=(str(payload["traceparent"]) if payload.get("traceparent") else None),
            )
        )
        return Response({"order_id": str(order_id), "status": status.value})
