"""Logging filters that redact bearer tokens and common secret assignments."""

from __future__ import annotations

import logging
import re

_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_SECRET = re.compile(
    r"(?i)\b(access_token|refresh_token|client_secret|password|secret_key)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
_CARD_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_CVV = re.compile(r"(?i)\b(?:cvv|cvc|security\s+code)\b\D{0,6}\d{3,4}\b")


def contains_payment_card_data(value: str) -> bool:
    """Detect a Luhn-valid PAN or a labeled CVV/CVC value in user-supplied text."""
    if _CVV.search(value):
        return True
    return any(_passes_luhn(match.group(0)) for match in _CARD_NUMBER.finditer(value))


def _passes_luhn(candidate: str) -> bool:
    digits = [int(character) for character in candidate if character.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def redact_sensitive_text(value: str) -> str:
    """Remove bearer credentials and secret assignments from a log string."""
    result = _BEARER.sub("Bearer [REDACTED]", value)
    result = _JWT.sub("[REDACTED_JWT]", result)
    result = _SECRET.sub(r"\1\2[REDACTED]", result)
    result = _CVV.sub("[REDACTED_CVV]", result)
    return _CARD_NUMBER.sub(
        lambda match: "[REDACTED_PAN]" if _passes_luhn(match.group(0)) else match.group(0),
        result,
    )


class SecretRedactionFilter(logging.Filter):
    """Scrub message, interpolation arguments and formatted exception details."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact_sensitive_text(record.getMessage())
            record.args = ()
            if record.exc_info:
                formatted = logging.Formatter().formatException(record.exc_info)
                record.exc_text = redact_sensitive_text(formatted)
                record.exc_info = None
        except Exception:
            record.msg = "[log record redacted after formatting error]"
            record.args = ()
            record.exc_info = None
        return True


def install_secret_redaction() -> None:
    """Attach redaction to root and named logger handlers already configured in-process."""
    loggers: list[logging.Logger] = [logging.getLogger()]
    loggers.extend(
        value
        for value in logging.root.manager.loggerDict.values()
        if isinstance(value, logging.Logger)
    )
    for logger in loggers:
        for handler in logger.handlers:
            if not any(isinstance(item, SecretRedactionFilter) for item in handler.filters):
                handler.addFilter(SecretRedactionFilter())
