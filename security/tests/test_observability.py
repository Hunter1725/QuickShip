"""Tests for structured security-safe logs, W3C tracing and Prometheus measurements."""

import json
import logging

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from quickship_security.logging import SecretRedactionFilter
from quickship_security.observability import (
    PAYMENT_EVENT_LATENCY,
    PROVIDER_ERRORS,
    StructuredLogFormatter,
    current_traceparent,
    record_http,
    render_metrics,
    start_consumer_span,
)


def test_w3c_trace_context_is_parented_for_event_consumer() -> None:
    if isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider):
        trace.set_tracer_provider(TracerProvider())
    traceparent = "00-0123456789abcdef0123456789abcdef-0123456789abcdef-01"

    with start_consumer_span("payment consume", traceparent):
        context = trace.get_current_span().get_span_context()

    assert context.trace_id == int("0123456789abcdef0123456789abcdef", 16)
    assert context.is_valid


def test_active_trace_context_is_injected_for_outbox_events() -> None:
    if isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider):
        trace.set_tracer_provider(TracerProvider())
    traceparent = "00-abcdef0123456789abcdef0123456789-abcdef0123456789-01"

    with start_consumer_span("ordering consume", traceparent):
        current = current_traceparent()

    assert current is not None
    assert current.startswith("00-abcdef0123456789abcdef0123456789-")
    assert current != traceparent


def test_http_and_provider_metrics_are_emitted() -> None:
    service = "observability-unit-test"
    record_http(service, "GET", "/health/live", 200, 0.012)
    PAYMENT_EVENT_LATENCY.observe(0.2)
    PROVIDER_ERRORS.labels("authorize", "TimeoutError").inc()

    body, content_type = render_metrics()
    text = body.decode()
    assert content_type.startswith("text/plain")
    assert (
        'quickship_http_requests_total{method="GET",service="observability-unit-test",status="200"}'
        in text
    )
    assert "quickship_payment_event_processing_duration_seconds_bucket" in text
    assert (
        'quickship_provider_errors_total{error_type="TimeoutError",operation="authorize"}' in text
    )


def test_structured_log_has_required_context_and_redacts_credentials() -> None:
    record = logging.LogRecord(
        "test",
        logging.INFO,
        __file__,
        1,
        "Authorization Bearer eyJhbGci.eyJzdWI.signature password=do-not-log",
        (),
        None,
    )
    SecretRedactionFilter().filter(record)
    output = StructuredLogFormatter("quickship-test").format(record)
    decoded = json.loads(output)

    assert {
        "timestamp",
        "level",
        "service",
        "environment",
        "message",
        "trace_id",
        "span_id",
        "correlation_id",
        "causation_id",
        "order_id",
        "event_id",
        "error_code",
    }.issubset(decoded)
    assert "do-not-log" not in output
    assert "eyJhbGci" not in output
