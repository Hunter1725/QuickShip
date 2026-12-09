"""FastAPI application entry point for the Payment service."""

import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from quickship_security.observability import (
    DB_CONNECTION_LIMIT,
    DB_CONNECTIONS,
    OUTBOX_OLDEST_AGE,
    OUTBOX_UNPUBLISHED,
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
from sqlalchemy import text
from sqlalchemy.engine import Engine

from payment_service.infrastructure.persistence.session import get_engine
from payment_service.presentation.api.errors import install_error_handling
from payment_service.presentation.api.internal_routes import router as internal_router
from payment_service.presentation.api.routes import router


def _record_payment_pool(engine: Engine) -> None:
    """Publish SQLAlchemy pool occupancy without assuming a concrete pool implementation."""
    pool = engine.pool
    checked_out = int(getattr(pool, "checkedout", lambda: 0)())
    capacity = int(getattr(pool, "size", lambda: 1)()) + int(getattr(pool, "_max_overflow", 0))
    DB_CONNECTIONS.labels("payment").set(float(checked_out))
    DB_CONNECTION_LIMIT.labels("payment").set(float(capacity))


def create_app() -> FastAPI:
    """Create the Payment API with versioned routes and OpenAPI docs."""
    app = FastAPI(
        title="QuickShip Payment API",
        version="1.0.0",
        description="Independent Payment service API.",
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    configure_telemetry("quickship-payment")
    configure_logging("quickship-payment")
    app.include_router(router, prefix="/api/v1")
    app.include_router(internal_router)
    install_error_handling(app)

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
            record_http("payment", request.method, route, status, time.perf_counter() - started)
            correlation_id_var.reset(correlation_token)
            causation_id_var.reset(causation_token)
            order_id_var.reset(order_token)

    @app.get("/health/live", include_in_schema=False)
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        try:
            engine = get_engine()
            _record_payment_pool(engine)
            with engine.connect() as connection:
                row = connection.execute(
                    text(
                        "SELECT COUNT(*), MIN(occurred_at) FROM outgoing_events "
                        "WHERE published_at IS NULL"
                    )
                ).one()
                pending_count = int(row[0] or 0)
                oldest = row[1]
            OUTBOX_UNPUBLISHED.labels("payment").set(float(pending_count))
            age = (
                (datetime.now(UTC) - oldest).total_seconds()
                if isinstance(oldest, datetime)
                else 0.0
            )
            OUTBOX_OLDEST_AGE.labels("payment").set(max(0.0, age))
        except Exception:
            OUTBOX_UNPUBLISHED.labels("payment").set(0)
            OUTBOX_OLDEST_AGE.labels("payment").set(0)
            DB_CONNECTIONS.labels("payment").set(0)
            DB_CONNECTION_LIMIT.labels("payment").set(1)
        body, content_type = render_metrics()
        return Response(body, media_type=content_type)

    @app.get("/health/ready", include_in_schema=False)
    def ready() -> dict[str, str]:
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
            _record_payment_pool(get_engine())
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Payment database unavailable") from exc
        return {"status": "ready"}

    return app


app = create_app()
