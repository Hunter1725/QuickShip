"""DRF adapter for the shared strict OIDC access-token validator."""

from __future__ import annotations

import logging
from functools import lru_cache

import jwt
from django.conf import settings
from jwt import PyJWKClient
from quickship_security.oidc import OIDCPrincipal, verify_access_token
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

logger = logging.getLogger(__name__)


class OIDCUser:
    """Small authenticated principal compatible with DRF request.user."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, principal: OIDCPrincipal) -> None:
        self.actor_id = principal.actor_id
        self.scopes = principal.scopes

    @property
    def pk(self) -> str:
        return self.actor_id

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


@lru_cache(maxsize=4)
def _key_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(
        jwks_url,
        cache_keys=True,
        lifespan=300,
        timeout=3,
    )


def validate_token(token: str) -> OIDCPrincipal:
    """Validate a bearer token against environment-backed OIDC settings."""
    client = _key_client(settings.OIDC_JWKS_URL)
    return verify_access_token(
        token,
        issuer=settings.OIDC_ISSUER,
        audience=settings.OIDC_AUDIENCE,
        jwks_url=settings.OIDC_JWKS_URL,
        allowed_algorithms=tuple(settings.OIDC_ALLOWED_ALGORITHMS),
        key_resolver=lambda raw: client.get_signing_key_from_jwt(raw).key,
    )


class OIDCJWTAuthentication(BaseAuthentication):
    """Authenticate API requests with a validated signed bearer access token."""

    def authenticate(self, request: Request) -> tuple[OIDCUser, None] | None:
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            raise AuthenticationFailed("A valid bearer access token is required.")
        try:
            token = parts[1].decode("ascii")
            principal = validate_token(token)
        except (jwt.PyJWTError, OSError, ValueError) as error:
            # Authentication errors are deliberately generic and never echo the token.
            cause = error.__cause__ or error
            missing_claim = getattr(cause, "claim_name", "")
            logger.info(
                "OIDC access token rejected; validation_error=%s missing_claim=%s",
                type(cause).__name__,
                missing_claim,
            )
            raise AuthenticationFailed("The bearer access token is invalid or expired.") from None
        return OIDCUser(principal), None

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"


class HasRequiredScope(BasePermission):
    """Require the OAuth scope named by ``view.required_scope``."""

    message = "The access token does not grant the required scope."

    def has_permission(self, request: Request, view: object) -> bool:
        scope_for_method = getattr(view, "get_required_scope", None)
        required_scope = (
            scope_for_method(request) if scope_for_method else getattr(view, "required_scope", None)
        )
        user = request.user
        return bool(
            required_scope and hasattr(user, "has_scope") and user.has_scope(required_scope)
        )
