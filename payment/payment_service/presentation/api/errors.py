"""Problem Details error responses and correlation IDs."""

from __future__ import annotations

import logging
import re
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from payment_service.application.exceptions import PaymentNotFoundError
from payment_service.domain.errors import InvalidPaymentStateError, PaymentSnapshotConflictError
from payment_service.infrastructure.providers.fake_provider import (
    DuplicateProviderIdempotencyKeyError,
    PaymentProviderError,
)

logger = logging.getLogger(__name__)
_CORRELATION_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_TITLES = {
    401: "Unauthorized",
    403: "Forbidden",
    400: "Bad Request",
    404: "Not Found",
    409: "Conflict",
    422: "Unprocessable Content",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


def install_error_handling(app: FastAPI) -> None:
    """Install Problem Details handlers and the request correlation middleware."""

    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next: Any) -> Any:
        candidate = request.headers.get("X-Correlation-ID", "")
        correlation_id = candidate if _CORRELATION_ID.fullmatch(candidate) else str(uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    @app.exception_handler(PaymentNotFoundError)
    async def payment_not_found(request: Request, exc: PaymentNotFoundError) -> JSONResponse:
        return _problem(request, 404, str(exc))

    async def payment_conflict(request: Request, exc: Exception) -> JSONResponse:
        return _problem(request, 409, str(exc))

    app.add_exception_handler(InvalidPaymentStateError, payment_conflict)
    app.add_exception_handler(PaymentSnapshotConflictError, payment_conflict)

    @app.exception_handler(DuplicateProviderIdempotencyKeyError)
    async def duplicate_provider_key(
        request: Request, exc: DuplicateProviderIdempotencyKeyError
    ) -> JSONResponse:
        return _problem(request, 409, str(exc))

    @app.exception_handler(PaymentProviderError)
    async def provider_unavailable(request: Request, exc: PaymentProviderError) -> JSONResponse:
        return _problem(request, 503, "Payment provider is temporarily unavailable")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(part) for part in item["loc"]),
                "message": item["msg"],
                "code": item["type"],
            }
            for item in exc.errors()
        ]
        return _problem(request, 400, "The request is invalid.", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = exc.status_code if exc.status_code in _TITLES else 500
        detail = str(exc.detail) if status < 500 else "An unexpected error occurred."
        return _problem(request, status, detail)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = _correlation_id(request)
        logger.exception(
            "Unhandled Payment API exception; correlation_id=%s",
            correlation_id,
            exc_info=exc,
        )
        return _problem(
            request,
            500,
            "An unexpected error occurred. Contact support with the correlation ID.",
        )


def _problem(
    request: Request,
    status: int,
    detail: str,
    *,
    errors: list[dict[str, str]] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": _TITLES.get(status, "Request Failed"),
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "correlation_id": _correlation_id(request),
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        body,
        status_code=status,
        media_type="application/problem+json",
        headers={"X-Correlation-ID": body["correlation_id"]},
    )


def _correlation_id(request: Request) -> str:
    value = getattr(request.state, "correlation_id", None)
    return str(value or uuid4())
