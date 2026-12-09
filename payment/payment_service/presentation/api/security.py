"""FastAPI adapter for OIDC bearer authentication and OAuth scope checks."""

from __future__ import annotations

import os
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from quickship_security.oidc import OIDCPrincipal, TokenValidationError, verify_access_token

_bearer = HTTPBearer(auto_error=False)


def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> OIDCPrincipal:
    """Validate the request bearer token and return its minimal actor and scope set."""
    if credentials is None or not credentials.credentials.strip():
        raise HTTPException(
            status_code=401,
            detail="A bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        principal = verify_access_token(
            credentials.credentials.strip(),
            issuer=os.environ.get("OIDC_ISSUER", ""),
            audience=os.environ.get("OIDC_AUDIENCE", "quickship-api"),
            jwks_url=os.environ.get("OIDC_JWKS_URL", ""),
            allowed_algorithms=tuple(
                part.strip()
                for part in os.environ.get("OIDC_ALLOWED_ALGORITHMS", "RS256").split(",")
                if part.strip()
            ),
        )
    except TokenValidationError:
        raise HTTPException(
            status_code=401,
            detail="The bearer access token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    request.state.actor_id = principal.actor_id
    return principal


def require_scope(scope: str) -> Callable[..., OIDCPrincipal]:
    """Create a dependency requiring one OAuth scope and preserving a 403 response."""

    def check(principal: OIDCPrincipal = Depends(get_current_principal)) -> OIDCPrincipal:
        if not principal.has_scope(scope):
            raise HTTPException(status_code=403, detail="The required permission is missing.")
        return principal

    return check
