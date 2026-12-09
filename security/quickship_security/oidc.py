"""Strict validation for signed OAuth2/OIDC access tokens."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

DEFAULT_ALLOWED_ALGORITHMS = ("RS256",)
SAFE_ALLOWED_ALGORITHMS = frozenset({"RS256", "ES256", "PS256"})


class TokenValidationError(ValueError):
    """The bearer token is missing valid signature or required identity claims."""


@dataclass(frozen=True, slots=True)
class OIDCPrincipal:
    """Minimal authenticated identity and grants; raw token claims are not retained."""

    actor_id: str
    scopes: frozenset[str]

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


def verify_access_token(
    token: str,
    *,
    issuer: str,
    audience: str,
    jwks_url: str,
    allowed_algorithms: tuple[str, ...] = DEFAULT_ALLOWED_ALGORITHMS,
    key_resolver: Callable[[str], Any] | None = None,
) -> OIDCPrincipal:
    """Verify a compact JWT using a pinned algorithm, issuer and audience.

    Cognito access tokens commonly use ``client_id`` instead of an ``aud`` claim. In that
    case the configured audience must exactly match ``client_id``. All providers still
    require a valid signature, issuer, expiration, issued-at time and subject.
    """
    if not issuer or not audience or (key_resolver is None and not jwks_url):
        raise TokenValidationError("OIDC issuer, audience and JWKS URL must be configured")
    if not allowed_algorithms or not set(allowed_algorithms).issubset(SAFE_ALLOWED_ALGORITHMS):
        raise TokenValidationError("The configured token algorithms are not allowed")
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in allowed_algorithms:
            raise TokenValidationError("The token algorithm is not allowed")
        resolver = key_resolver or _jwks_key_resolver(jwks_url)
        signing_key = resolver(token)
        claims = jwt.decode(
            token,
            key=signing_key,
            algorithms=list(allowed_algorithms),
            issuer=issuer,
            options={
                "require": ["iss", "sub", "iat", "exp"],
                "verify_aud": False,
            },
        )
    except TokenValidationError:
        raise
    except (jwt.PyJWTError, OSError, ValueError) as error:
        raise TokenValidationError("The bearer token is invalid or expired") from error

    if not _audience_matches(claims, audience):
        raise TokenValidationError("The token audience is invalid")
    actor_id = claims.get("sub")
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise TokenValidationError("The token subject is missing")
    return OIDCPrincipal(actor_id=actor_id, scopes=_extract_scopes(claims))


def _jwks_key_resolver(jwks_url: str) -> Callable[[str], Any]:
    client = _jwks_client(jwks_url)
    return lambda token: client.get_signing_key_from_jwt(token).key


@lru_cache(maxsize=8)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    """Reuse a bounded JWKS cache across requests for each configured provider."""
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=3)


def _audience_matches(claims: Mapping[str, Any], expected: str) -> bool:
    actual = claims.get("aud")
    if isinstance(actual, str) and actual == expected:
        return True
    if isinstance(actual, list) and expected in actual:
        return True
    return actual is None and claims.get("client_id") == expected


def _extract_scopes(claims: Mapping[str, Any]) -> frozenset[str]:
    scopes: set[str] = set()
    value = claims.get("scope")
    if isinstance(value, str):
        scopes.update(part for part in value.split() if part)
    delegated = claims.get("scp")
    if isinstance(delegated, list):
        scopes.update(part for part in delegated if isinstance(part, str))
    realm_access = claims.get("realm_access")
    if isinstance(realm_access, dict) and isinstance(realm_access.get("roles"), list):
        scopes.update(
            role for role in realm_access["roles"] if isinstance(role, str)
        )
    return frozenset(scopes)
