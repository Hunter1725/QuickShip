"""Versioned integration-event envelopes and JSON Schema validation."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from jsonschema import Draft202012Validator, FormatChecker  # type: ignore[import-untyped]

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "event-envelope.schema.json"
_VALIDATOR = Draft202012Validator(
    json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()
)


class InvalidEnvelope(ValueError):
    """An event does not satisfy the versioned integration contract."""


def validate_envelope(envelope: dict[str, Any]) -> None:
    """Validate envelope metadata and event-specific payload constraints."""
    errors = sorted(_VALIDATOR.iter_errors(envelope), key=lambda error: list(error.path))
    if errors:
        error = errors[0]
        location = ".".join(str(part) for part in error.path) or "envelope"
        raise InvalidEnvelope(f"{location}: {error.message}")
    try:
        UUID(envelope["event_id"])
        UUID(envelope["aggregate_id"])
        if envelope["correlation_id"]:
            UUID(envelope["correlation_id"])
        if envelope["causation_id"]:
            UUID(envelope["causation_id"])
        datetime.fromisoformat(envelope["occurred_at"].replace("Z", "+00:00"))
    except (ValueError, TypeError) as error:
        raise InvalidEnvelope(
            "Identifiers and occurred_at must use valid UUID/UTC formats"
        ) from error


def make_envelope(
    event_type: str,
    aggregate_id: UUID,
    data: dict[str, Any],
    *,
    event_id: UUID | None = None,
    correlation_id: UUID | None = None,
    causation_id: UUID | None = None,
    traceparent: str | None = None,
) -> dict[str, Any]:
    """Build a version 1 event with stable metadata suitable for durable publish."""
    envelope: dict[str, Any] = {
        "specversion": "1.0",
        "schema_version": 1,
        "event_id": str(event_id or uuid4()),
        "event_type": event_type,
        "aggregate_id": str(aggregate_id),
        "occurred_at": datetime.now(UTC).isoformat(),
        "correlation_id": str(correlation_id or aggregate_id),
        "causation_id": str(causation_id) if causation_id else None,
        "traceparent": traceparent or f"00-{uuid4().hex}-{uuid4().hex[:16]}-01",
        "data": data,
    }
    validate_envelope(envelope)
    return envelope
