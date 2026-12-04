"""Stable key used to make provider retries safe."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProviderIdempotencyKey:
    """An opaque deterministic key scoped to one provider-side operation."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("Provider idempotency key must be a string")
        normalized = self.value.strip()
        if not normalized or len(normalized) > 255:
            raise ValueError("Provider idempotency key must contain between 1 and 255 characters")
        object.__setattr__(self, "value", normalized)
