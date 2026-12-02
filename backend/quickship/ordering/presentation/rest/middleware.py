"""Attach a caller-provided or generated correlation identifier to requests."""

import re
from uuid import uuid4

from django.http import HttpRequest, HttpResponse

_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class CorrelationIdMiddleware:
    """Return an X-Correlation-ID on every response and attach it to the request."""

    def __init__(self, get_response: object) -> None:
        self._get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        candidate = request.headers.get("X-Correlation-ID", "")
        correlation_id = candidate if _CORRELATION_ID_PATTERN.fullmatch(candidate) else str(uuid4())
        request.__dict__["correlation_id"] = correlation_id
        response = self._get_response(request)  # type: ignore[operator]
        response["X-Correlation-ID"] = correlation_id
        return response
