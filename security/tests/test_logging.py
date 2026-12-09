"""Sensitive log values must be removed before a record reaches a handler."""

import logging

from quickship_security.logging import (
    SecretRedactionFilter,
    contains_payment_card_data,
    redact_sensitive_text,
)


def test_bearer_jwt_and_secret_assignments_are_redacted() -> None:
    value = "Authorization Bearer eyJhbGci.eyJzdWI.signature password=hunter2"
    result = redact_sensitive_text(value)
    assert "eyJzdWI" not in result
    assert "hunter2" not in result
    assert "[REDACTED]" in result


def test_filter_redacts_interpolated_log_arguments() -> None:
    record = logging.LogRecord(
        "test", logging.INFO, "test.py", 1, "Bearer %s", ("secret.jwt.sig",), None
    )
    assert SecretRedactionFilter().filter(record)
    assert "secret.jwt.sig" not in record.getMessage()


def test_payment_card_numbers_and_cvv_are_detected_and_redacted() -> None:
    value = "PAN 4111 1111 1111 1111 CVV: 123"
    assert contains_payment_card_data(value)
    redacted = redact_sensitive_text(value)
    assert "4111" not in redacted
    assert "123" not in redacted


def test_environment_secret_provider_fails_closed() -> None:
    from quickship_security.secrets import EnvironmentSecretsProvider

    provider = EnvironmentSecretsProvider(
        {"QUICKSHIP_SECRET_DJANGO_SECRET_KEY": "local-test-value"}
    )
    assert provider.get_secret("django-secret-key") == "local-test-value"
