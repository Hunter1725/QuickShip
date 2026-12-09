"""Secret-source port and local environment-backed adapter."""

from __future__ import annotations

import os
import re
from typing import Protocol


class SecretsProvider(Protocol):
    """Port for runtime secret retrieval; production adapters can implement this interface."""

    def get_secret(self, name: str) -> str: ...


class EnvironmentSecretsProvider:
    """Resolve a local secret from ``QUICKSHIP_SECRET_<NAME>`` environment variables."""

    def __init__(self, environ: dict[str, str] | None = None) -> None:
        self._environ = os.environ if environ is None else environ

    def get_secret(self, name: str) -> str:
        variable = "QUICKSHIP_SECRET_" + re.sub(r"[^A-Za-z0-9]", "_", name).upper()
        value = self._environ.get(variable)
        if not value:
            raise KeyError(f"Secret {name!r} is not configured")
        return value
