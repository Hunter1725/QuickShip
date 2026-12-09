"""Small OpenTelemetry, Prometheus, and structured logging helpers shared by services."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")
causation_id_var: ContextVar[str] = ContextVar("causation_id", default="")
order_id_var: ContextVar[str] = ContextVar("order_id", default="")
event_id_var: ContextVar[str] = ContextVar("event_id", default="")

HTTP_REQUESTS = Counter(
    "quickship_http_requests_total", "HTTP requests received", ["service", "method", "status"]
)
HTTP_ERRORS = Counter("quickship_http_errors_total", "HTTP 5xx responses", ["service", "method"])
HTTP_LATENCY = Histogram(
    "quickship_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2.5, 5, 10),
)
OUTBOX_UNPUBLISHED = Gauge(
    "quickship_outbox_unpublished", "Unpublished outbox records", ["service"]
)
OUTBOX_OLDEST_AGE = Gauge(
    "quickship_outbox_oldest_unpublished_age_seconds", "Oldest unpublished event age", ["service"]
)
OUTBOX_PUBLISH_DELAY = Histogram(
    "quickship_outbox_publish_delay_seconds",
    "Time from event creation to successful outbox publication",
    ["service"],
    buckets=(1, 5, 10, 30, 60, 120, 300, 900, 3600),
)
QUEUE_DEPTH = Gauge("quickship_queue_depth", "Pending queue messages", ["queue"])
QUEUE_OLDEST_AGE = Gauge(
    "quickship_queue_oldest_message_age_seconds", "Age of oldest pending queue message", ["queue"]
)
DLQ_COUNT = Gauge("quickship_dlq_messages", "Messages currently in a dead-letter queue", ["queue"])
SAGA_COMPLETIONS = Counter("quickship_saga_completions_total", "Completed order sagas")
SAGA_FAILURES = Counter(
    "quickship_saga_failures_total", "Failed or timed out order sagas", ["reason"]
)
PAYMENT_REJECTIONS = Counter(
    "quickship_payment_rejections_total", "Rejected payment authorizations"
)
REDIS_REQUESTS = Counter(
    "quickship_redis_requests_total", "Order read cache operations", ["result"]
)
DB_CONNECTIONS = Gauge("quickship_db_connections", "Current database connection usage", ["service"])
DB_CONNECTION_LIMIT = Gauge(
    "quickship_db_connection_limit", "Configured DB pool capacity", ["service"]
)
PROVIDER_LATENCY = Histogram(
    "quickship_provider_request_duration_seconds",
    "Payment provider latency",
    ["operation", "result"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
PROVIDER_ERRORS = Counter(
    "quickship_provider_errors_total", "Payment provider errors", ["operation", "error_type"]
)
PAYMENT_EVENT_LATENCY = Histogram(
    "quickship_payment_event_processing_duration_seconds",
    "OrderSubmitted processing latency",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 60),
)


def configure_telemetry(service: str) -> None:
    """Install an OTLP trace exporter when configured and attach standard resource attributes."""
    if getattr(configure_telemetry, "_configured", False):
        return
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
    provider = TracerProvider(
        resource=Resource.create(
            {
                SERVICE_NAME: service,
                "deployment.environment": os.environ.get("APP_ENVIRONMENT", "local"),
            }
        )
    )
    if endpoint:
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, timeout=3))
        )
    trace.set_tracer_provider(provider)
    configure_telemetry._configured = True  # type: ignore[attr-defined]


class StructuredLogFormatter(logging.Formatter):
    """Emit a stable JSON record and never serialize arbitrary extra fields."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service
        self.environment = os.environ.get("APP_ENVIRONMENT", "local")

    def format(self, record: logging.LogRecord) -> str:
        span_context = trace.get_current_span().get_span_context()
        fields: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": self.service,
            "environment": self.environment,
            "message": record.getMessage(),
            "trace_id": f"{span_context.trace_id:032x}" if span_context.is_valid else "",
            "span_id": f"{span_context.span_id:016x}" if span_context.is_valid else "",
            "correlation_id": correlation_id_var.get(),
            "causation_id": causation_id_var.get(),
            "order_id": order_id_var.get(),
            "event_id": event_id_var.get(),
            "error_code": getattr(record, "error_code", ""),
        }
        return json.dumps(fields, separators=(",", ":"), ensure_ascii=False)


def configure_logging(service: str, level: str | None = None) -> None:
    """Configure JSON logs and retain the existing secret-redaction filter."""
    from quickship_security.logging import SecretRedactionFilter

    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(logging.StreamHandler())
    for handler in root.handlers:
        handler.setFormatter(StructuredLogFormatter(service))
        if not any(isinstance(item, SecretRedactionFilter) for item in handler.filters):
            handler.addFilter(SecretRedactionFilter())
    root.setLevel(level or os.environ.get("LOG_LEVEL", "INFO"))
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        service_logger = logging.getLogger(name)
        service_logger.handlers[:] = root.handlers
        service_logger.setLevel(root.level)
        service_logger.propagate = False


def render_metrics() -> tuple[bytes, str]:
    """Return the default Prometheus registry in exposition format."""
    return generate_latest(), CONTENT_TYPE_LATEST


@contextmanager
def observe_provider(operation: str) -> Iterator[None]:
    """Context manager recording provider duration and an error class without sensitive data."""
    started = time.perf_counter()
    result = "success"
    try:
        with trace.get_tracer("quickship.provider").start_as_current_span(
            f"provider.{operation}"
        ) as span:
            try:
                yield
            except Exception as error:
                result = "error"
                span.set_attribute("error.type", type(error).__name__)
                PROVIDER_ERRORS.labels(operation, type(error).__name__).inc()
                raise
    finally:
        PROVIDER_LATENCY.labels(operation, result).observe(time.perf_counter() - started)


def start_server_span(name: str, headers: Mapping[str, str]) -> Any:
    """Create a server span using incoming W3C traceparent/tracestate headers."""
    parent = propagate.extract({key.lower(): value for key, value in headers.items()})
    return trace.get_tracer("quickship.http").start_as_current_span(
        name, context=parent, kind=SpanKind.SERVER
    )


def start_consumer_span(name: str, traceparent: str | None) -> Any:
    """Create an event consumer span parented by the event's W3C trace context."""
    parent = propagate.extract({"traceparent": traceparent or ""})
    return trace.get_tracer("quickship.messaging").start_as_current_span(
        name, context=parent, kind=SpanKind.CONSUMER
    )


def start_producer_span(name: str, traceparent: str | None) -> Any:
    """Create a producer span parented by the originating request or event."""
    parent = propagate.extract({"traceparent": traceparent or ""})
    return trace.get_tracer("quickship.messaging").start_as_current_span(
        name, context=parent, kind=SpanKind.PRODUCER
    )


def current_traceparent(fallback: str | None = None) -> str | None:
    """Serialize the active span as W3C context, preserving an inbound value if absent."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier.get("traceparent", fallback)


def record_http(service: str, method: str, route: str, status: int, elapsed: float) -> None:
    """Record bounded-label HTTP counters and latency histogram."""
    status_text = str(status)
    HTTP_REQUESTS.labels(service, method, status_text).inc()
    if status >= 500:
        HTTP_ERRORS.labels(service, method).inc()
    HTTP_LATENCY.labels(service, method, route).observe(elapsed)
