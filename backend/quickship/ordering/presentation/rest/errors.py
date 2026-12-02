"""Problem Details responses for REST API failures."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

from django.http import HttpRequest, JsonResponse
from rest_framework.exceptions import (
    APIException,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from quickship.ordering.application.exceptions.application_error import (
    ApplicationRuleViolationError,
)
from quickship.ordering.application.exceptions.catalog_product_not_found import (
    CatalogProductNotFoundError,
)
from quickship.ordering.application.exceptions.order_not_found import OrderNotFoundError
from quickship.ordering.domain.errors import (
    CurrencyMismatchError,
    EmptyOrderError,
    InvalidOrderStateError,
    OrderItemConflictError,
    OrderItemNotFoundError,
)
from quickship.ordering.infrastructure.adapters.exceptions import OptimisticLockError

logger = logging.getLogger(__name__)

_TITLES = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    409: "Conflict",
    500: "Internal Server Error",
}


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Map application and DRF errors to a consistent Problem Details document."""
    request = context.get("request")
    correlation_id = _correlation_id(request)
    status_code: int
    detail: str
    errors: Any | None = None
    response_headers: Mapping[str, str] = {}

    if isinstance(exc, (OrderNotFoundError, CatalogProductNotFoundError, NotFound)):
        status_code = 404
        detail = (
            str(exc)
            if isinstance(exc, (OrderNotFoundError, CatalogProductNotFoundError))
            else _detail(exc.detail)
        )
    elif isinstance(exc, OptimisticLockError):
        status_code = 409
        detail = "The order changed while this request was being processed. Reload and retry."
    elif isinstance(exc, ApplicationRuleViolationError):
        domain_error = exc.domain_error
        if isinstance(domain_error, OrderItemNotFoundError):
            status_code = 404
        elif isinstance(
            domain_error,
            (
                InvalidOrderStateError,
                EmptyOrderError,
                OrderItemConflictError,
                CurrencyMismatchError,
            ),
        ):
            status_code = 409
        else:
            status_code = 400
        detail = str(domain_error)
    else:
        drf_response = drf_exception_handler(exc, context)
        if drf_response is not None:
            status_code = drf_response.status_code
            response_headers = drf_response.headers
            if isinstance(exc, APIException):
                detail = (
                    "The request payload is invalid."
                    if isinstance(exc, ValidationError)
                    else _detail(exc.detail)
                )
            else:
                detail = _detail(drf_response.data)
            if isinstance(exc, ValidationError):
                errors = _plain_value(drf_response.data)
        else:
            status_code = 500
            detail = "An unexpected error occurred. Contact support with the correlation ID."
            logger.exception("Unhandled Ordering API exception; correlation_id=%s", correlation_id)

    if isinstance(exc, (NotAuthenticated,)):
        status_code = 401
        detail = _detail(exc.detail)
    elif isinstance(exc, PermissionDenied):
        status_code = 403
        detail = _detail(exc.detail)

    body: dict[str, Any] = {
        "type": "about:blank",
        "title": _TITLES.get(status_code, "Request Failed"),
        "status": status_code,
        "detail": detail,
        "instance": getattr(request, "path", ""),
        "correlation_id": correlation_id,
    }
    if errors is not None:
        body["errors"] = errors
    return Response(
        body,
        status=status_code,
        headers=response_headers,
        content_type="application/problem+json",
    )


def api_not_found(request: HttpRequest, unmatched: str = "") -> JsonResponse:
    """Return Problem Details for unknown API paths, including malformed UUID paths."""
    body = _problem_body(
        request,
        status_code=404,
        detail="The requested API resource does not exist.",
    )
    return JsonResponse(body, status=404, content_type="application/problem+json")


def _problem_body(request: HttpRequest, *, status_code: int, detail: str) -> dict[str, Any]:
    return {
        "type": "about:blank",
        "title": _TITLES[status_code],
        "status": status_code,
        "detail": detail,
        "instance": request.path,
        "correlation_id": _correlation_id(request),
    }


def _correlation_id(request: Any) -> str:
    return str(getattr(request, "correlation_id", uuid4()))


def _detail(value: Any) -> str:
    if isinstance(value, Mapping) and "detail" in value:
        return str(value["detail"])
    return str(value)


def _plain_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _plain_value(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain_value(child) for child in value]
    return str(value)
