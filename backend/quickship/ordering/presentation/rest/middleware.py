"""Attach a caller-provided or generated correlation identifier to requests."""

import re
import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.urls import ResolverMatch
from opentelemetry import trace
from quickship_security.observability import (
    causation_id_var,
    configure_telemetry,
    correlation_id_var,
    order_id_var,
    record_http,
    start_server_span,
)

_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _trace_database_execute(
    execute: Callable[..., Any],
    sql: str,
    params: Any,
    many: bool,
    context: Any,
) -> Any:
    """Trace one SQL operation without recording statement text or bound values."""
    operation = sql.lstrip().split(maxsplit=1)[0].upper() if sql.strip() else "UNKNOWN"
    with trace.get_tracer("quickship.database").start_as_current_span(
        f"{connection.vendor}.{operation.lower()}"
    ) as span:
        span.set_attribute("db.system.name", connection.vendor)
        span.set_attribute("db.operation.name", operation)
        try:
            return execute(sql, params, many, context)
        except Exception as error:
            span.set_attribute("error.type", type(error).__name__)
            raise


class CorrelationIdMiddleware:
    """Return an X-Correlation-ID on every response and attach it to the request."""

    def __init__(self, get_response: object) -> None:
        self._get_response = get_response
        configure_telemetry("quickship-ordering")

    def process_view(
        self,
        request: HttpRequest,
        view_func: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> None:
        del view_func, args
        match = request.resolver_match
        if isinstance(match, ResolverMatch):
            order_id = kwargs.get("order_id", "")
            order_id_var.set(str(order_id) if order_id else "")
        return None

    def __call__(self, request: HttpRequest) -> HttpResponse:
        candidate = request.headers.get("X-Correlation-ID", "")
        method = request.method or "UNKNOWN"
        correlation_id = candidate if _CORRELATION_ID_PATTERN.fullmatch(candidate) else str(uuid4())
        request.__dict__["correlation_id"] = correlation_id
        correlation_token = correlation_id_var.set(correlation_id)
        causation_token = causation_id_var.set(request.headers.get("X-Causation-ID", ""))
        order_token = order_id_var.set("")
        started = time.perf_counter()
        status = 500
        route = request.resolver_match.route if request.resolver_match else "unmatched"
        try:
            with start_server_span(f"{method} {route}", dict(request.headers)) as span:
                with connection.execute_wrapper(_trace_database_execute):
                    response = self._get_response(request)  # type: ignore[operator]
                status = response.status_code
                if request.resolver_match is not None:
                    route = "/" + request.resolver_match.route.lstrip("/")
                    route = re.sub(r"<(?:uuid|str|int):([^>]+)>", r"{\1}", route)
                    order_id = request.resolver_match.kwargs.get("order_id", "")
                    if order_id:
                        order_id_var.set(str(order_id))
                span.set_attribute("http.request.method", method)
                span.set_attribute("http.route", route)
                span.set_attribute("http.response.status_code", status)
                span.set_attribute("quickship.correlation_id", correlation_id)
                causation_id = causation_id_var.get()
                if causation_id:
                    span.set_attribute("quickship.causation_id", causation_id)
                order_id = order_id_var.get()
                if order_id:
                    span.set_attribute("quickship.order_id", order_id)
            response["X-Correlation-ID"] = correlation_id
            return response
        finally:
            record_http("ordering", method, route, status, time.perf_counter() - started)
            correlation_id_var.reset(correlation_token)
            causation_id_var.reset(causation_token)
            order_id_var.reset(order_token)
