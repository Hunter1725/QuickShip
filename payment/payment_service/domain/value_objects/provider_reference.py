"""Opaque provider-side payment or refund reference."""

from dataclasses import dataclass

from payment_service.domain.errors import InvalidProviderReferenceError


@dataclass(frozen=True, slots=True)
class ProviderReference:
    """A non-empty identifier returned by the payment provider."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("Provider reference must be a string")
        normalized = self.value.strip()
        if not normalized or len(normalized) > 200:
            raise InvalidProviderReferenceError(
                "Provider reference must contain between 1 and 200 characters"
            )
        object.__setattr__(self, "value", normalized)
