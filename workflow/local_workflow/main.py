"""HTTP ingress and local development controls for the workflow adapter."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, field_validator
from quickship_security.logging import contains_payment_card_data, install_secret_redaction
from quickship_security.observability import (
    causation_id_var,
    configure_logging,
    configure_telemetry,
    correlation_id_var,
    event_id_var,
    order_id_var,
    record_http,
    render_metrics,
    start_server_span,
)
from quickship_security.oidc import OIDCPrincipal

from .engine import WORK_QUEUES, WorkflowEngine
from .envelope import InvalidEnvelope, validate_envelope
from .resources import DLQ_SOURCES, RESOURCE_DESCRIPTION
from .security import require_scope
from .store import LocalStore


class ControlRequest(BaseModel):
    scenario: str


class DuplicateRequest(BaseModel):
    queue: str
    event_id: str


class RedriveRequest(BaseModel):
    """Reason required before a privileged message redrive is executed."""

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


def require_internal_token(request: Request) -> None:
    """Authorize only internal outbox publishers using a runtime-supplied credential."""
    import hmac

    expected = os.environ.get("WORKFLOW_INTERNAL_TOKEN", "")
    supplied = request.headers.get("X-QuickShip-Workflow-Token", "")
    if not expected or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=403, detail="Workflow publisher is unauthorized")


def create_app(
    database_path: str | None = None,
    *,
    run_worker: bool = True,
    engine: WorkflowEngine | None = None,
) -> FastAPI:
    """Create the replaceable local adapter and optionally start its polling worker."""
    store = (
        engine.store
        if engine
        else LocalStore(
            database_path or os.environ.get("LOCAL_WORKFLOW_DB", "/data/local-workflow.sqlite3"),
            max_attempts=int(os.environ.get("LOCAL_MAX_ATTEMPTS", "3")),
        )
    )
    workflow = engine or WorkflowEngine(
        store,
        saga_timeout_seconds=int(os.environ.get("SAGA_TIMEOUT_SECONDS", "300")),
    )
    stopped = threading.Event()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        worker: threading.Thread | None = None
        if run_worker:

            def run() -> None:
                while not stopped.is_set():
                    workflow.tick(limit=100)
                    workflow.expire_sagas()
                    stopped.wait(0.25)

            worker = threading.Thread(target=run, name="quickship-local-consumers", daemon=True)
            worker.start()
        try:
            yield
        finally:
            stopped.set()
            if worker:
                worker.join(timeout=2)

    app = FastAPI(
        title="QuickShip Local Workflow Adapter",
        version="1.0.0",
        description="Local EventBridge, SQS, SNS, consumers, and Order saga adapter.",
        lifespan=lifespan,
    )
    app.state.local_store = store
    app.state.workflow_engine = workflow
    configure_telemetry("quickship-local-workflow")
    configure_logging("quickship-local-workflow")

    @app.middleware("http")
    async def observe_requests(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        correlation_id = request.headers.get("x-correlation-id", "") or str(uuid4())
        correlation_token = correlation_id_var.set(correlation_id[:128])
        causation_token = causation_id_var.set(request.headers.get("x-causation-id", ""))
        order_token = order_id_var.set(request.path_params.get("order_id", ""))
        started = time.perf_counter()
        status = 500
        route = request.url.path
        try:
            with start_server_span(f"{request.method} {route}", request.headers) as span:
                response = await call_next(request)
                status = response.status_code
                route_template = request.scope.get("route")
                route = getattr(route_template, "path", route)
                order_id_var.set(request.path_params.get("order_id", ""))
                span.set_attribute("http.request.method", request.method)
                span.set_attribute("http.route", route)
                span.set_attribute("http.response.status_code", status)
                span.set_attribute("quickship.correlation_id", correlation_id[:128])
                causation_id = causation_id_var.get()
                if causation_id:
                    span.set_attribute("quickship.causation_id", causation_id)
                order_id = order_id_var.get()
                if order_id:
                    span.set_attribute("quickship.order_id", order_id)
                event_id = event_id_var.get()
                if event_id:
                    span.set_attribute("quickship.event_id", event_id)
            response.headers["x-correlation-id"] = correlation_id[:128]
            return response
        finally:
            record_http("workflow", request.method, route, status, time.perf_counter() - started)
            correlation_id_var.reset(correlation_token)
            causation_id_var.reset(causation_token)
            order_id_var.reset(order_token)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": "The request is invalid or contains unsupported sensitive data."},
        )

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        store.update_metrics()
        body, content_type = render_metrics()
        return Response(body, media_type=content_type)

    @app.get("/health/ready")
    def ready() -> dict[str, str]:
        with store.connect() as db:
            db.execute("SELECT 1")
        return {"status": "ready"}

    @app.get("/resources")
    def resources(
        _principal: OIDCPrincipal = Depends(require_scope("orders:read")),
    ) -> dict[str, Any]:
        return {"description": RESOURCE_DESCRIPTION, "resources": store.resources()}

    @app.post("/events", status_code=202)
    def publish_event(request: Request, envelope: dict[str, Any]) -> dict[str, Any]:
        require_internal_token(request)
        try:
            validate_envelope(envelope)
            inserted = store.publish(envelope)
        except InvalidEnvelope as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"accepted": inserted, "duplicate": not inserted, "event_id": envelope["event_id"]}

    @app.get("/queues/{queue_name}")
    def get_queue(
        queue_name: str,
        _principal: OIDCPrincipal = Depends(require_scope("orders:read")),
    ) -> dict[str, Any]:
        if queue_name not in (*WORK_QUEUES, *DLQ_SOURCES):
            raise HTTPException(status_code=404, detail="Queue not found")
        return {"queue": queue_name, "messages": store.queue_messages(queue_name)}

    @app.get("/sagas/{order_id}")
    def get_saga(
        order_id: UUID,
        _principal: OIDCPrincipal = Depends(require_scope("orders:read")),
    ) -> dict[str, Any]:
        saga = store.get_saga(str(order_id))
        if saga is None:
            raise HTTPException(status_code=404, detail="Saga not found")
        return saga

    @app.post("/dlq/{dlq_name}/redrive")
    def redrive(
        dlq_name: str,
        command: RedriveRequest,
        event_id: str | None = None,
        principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, Any]:
        try:
            count = store.redrive(
                dlq_name,
                event_id,
                actor_id=principal.actor_id,
                reason=command.reason,
            )
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return {"redriven": count, "dlq": dlq_name}

    @app.post("/dev/tick")
    def tick(
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, int]:
        return {"processed": workflow.tick(), "expired_sagas": workflow.expire_sagas()}

    @app.post("/dev/payment/{order_id}")
    def payment_control(
        order_id: UUID,
        request: ControlRequest,
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, str]:
        if request.scenario not in {
            "approve",
            "reject",
            "timeout",
            "temporary_failure",
            "duplicate_idempotency_key",
        }:
            raise HTTPException(status_code=400, detail="Unsupported payment scenario")
        store.set_control("payment", str(order_id), request.scenario)
        return {"order_id": str(order_id), "payment_scenario": request.scenario}

    @app.post("/dev/inventory/{order_id}")
    def inventory_control(
        order_id: UUID,
        request: ControlRequest,
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, str]:
        if request.scenario not in {"fail", "fail_once", "approve"}:
            raise HTTPException(
                status_code=400, detail="Inventory scenario must be fail, fail_once, or approve"
            )
        store.set_control("inventory", str(order_id), request.scenario)
        return {"order_id": str(order_id), "inventory_scenario": request.scenario}

    @app.post("/dev/shipping/{order_id}")
    def shipping_control(
        order_id: UUID,
        request: ControlRequest,
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, str]:
        if request.scenario not in {"fail", "fail_once", "approve"}:
            raise HTTPException(
                status_code=400, detail="Shipping scenario must be fail, fail_once, or approve"
            )
        store.set_control("shipping", str(order_id), request.scenario)
        return {"order_id": str(order_id), "shipping_scenario": request.scenario}

    @app.post("/dev/invalid-event", status_code=202)
    def invalid_event(
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, str]:
        envelope = {
            "specversion": "1.0",
            "schema_version": 1,
            "event_id": "8f58d8d6-0f80-4677-b739-242a873b7201",
            "event_type": "OrderSubmitted",
            "aggregate_id": "7d906bbe-126a-4e78-a106-77a4d6234d18",
            "occurred_at": "2026-01-01T00:00:00+00:00",
            "correlation_id": "7d906bbe-126a-4e78-a106-77a4d6234d18",
            "causation_id": None,
            "traceparent": "00-00000000000000000000000000000001-0000000000000001-01",
            "data": {
                "order_number": "POISON",
                "subtotal": {"amount": "not-money", "currency": "USD"},
            },
        }
        store.publish(envelope, validate=False)
        return {"event_id": str(envelope["event_id"]), "queue": "payment-order-submitted"}

    @app.post("/dev/duplicate-event")
    def duplicate_event(
        request: DuplicateRequest,
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, Any]:
        if request.queue not in WORK_QUEUES:
            raise HTTPException(status_code=404, detail="Queue not found")
        duplicated = store.duplicate(request.queue, request.event_id)
        return {"duplicated": duplicated, "queue": request.queue, "event_id": request.event_id}

    @app.post("/dev/sagas/{order_id}/expire")
    def expire_saga(
        order_id: UUID,
        _principal: OIDCPrincipal = Depends(require_scope("operations:redrive")),
    ) -> dict[str, Any]:
        with store.connect() as db:
            cursor = db.execute(
                "UPDATE sagas SET deadline_at=? WHERE order_id=?",
                ("2000-01-01T00:00:00+00:00", str(order_id)),
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Saga not found")
        return {"expired": workflow.expire_sagas()}

    @app.get("/health/details", include_in_schema=False)
    def health_details(
        _principal: OIDCPrincipal = Depends(require_scope("orders:read")),
    ) -> dict[str, Any]:
        return {"worker_enabled": run_worker, "queues": list(WORK_QUEUES)}

    install_secret_redaction()
    return app


app = create_app()
