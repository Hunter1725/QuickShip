"""Security tests for signature and claim validation without an identity server."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from quickship_security.oidc import TokenValidationError, verify_access_token

ISSUER = "https://identity.example.test/realms/quickship"
AUDIENCE = "quickship-api"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(
    *,
    key: Any = PRIVATE_KEY,
    exp: datetime | None = None,
    aud: str | None = AUDIENCE,
    scope: str = "orders:read orders:write",
) -> str:
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "sub": "operator-123",
        "iat": now,
        "exp": exp or now + timedelta(minutes=5),
        "scope": scope,
    }
    if aud is not None:
        claims["aud"] = aud
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})


def _verify(token: str, *, key: Any = PRIVATE_KEY, audience: str = AUDIENCE):
    return verify_access_token(
        token,
        issuer=ISSUER,
        audience=audience,
        jwks_url="unused-in-test",
        key_resolver=lambda _token: key.public_key(),
    )


def test_signature_issuer_audience_expiry_and_scopes_are_validated() -> None:
    principal = _verify(_token())
    assert principal.actor_id == "operator-123"
    assert principal.scopes == frozenset({"orders:read", "orders:write"})


def test_invalid_signature_is_rejected() -> None:
    with pytest.raises(TokenValidationError):
        _verify(_token(key=OTHER_KEY))


def test_expired_token_is_rejected() -> None:
    with pytest.raises(TokenValidationError):
        _verify(_token(exp=datetime.now(UTC) - timedelta(seconds=1)))


def test_wrong_audience_is_rejected() -> None:
    with pytest.raises(TokenValidationError):
        _verify(_token(aud="another-api"))


def test_wrong_issuer_is_rejected() -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iss": "https://attacker.example.test/realms/quickship",
            "sub": "operator-123",
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "aud": AUDIENCE,
        },
        PRIVATE_KEY,
        algorithm="RS256",
    )
    with pytest.raises(TokenValidationError):
        _verify(token)


def test_cognito_client_id_is_validated_as_audience_when_aud_is_absent() -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": "cognito-user",
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "client_id": AUDIENCE,
        },
        PRIVATE_KEY,
        algorithm="RS256",
    )
    assert _verify(token).actor_id == "cognito-user"


def test_unsupported_algorithm_is_rejected() -> None:
    token = jwt.encode(
        {"iss": ISSUER, "sub": "user", "iat": 1, "exp": 4102444800},
        "test-only-key-material-long-enough-for-hmac-validation",
        algorithm="HS256",
    )
    with pytest.raises(TokenValidationError):
        _verify(token)
