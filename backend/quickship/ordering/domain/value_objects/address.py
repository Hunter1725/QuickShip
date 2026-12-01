"""Validated delivery-address value object."""

from dataclasses import dataclass

from ..errors import InvalidAddressError


@dataclass(frozen=True, slots=True)
class Address:
    """A normalized postal address captured when an order is created."""

    recipient_name: str
    line1: str
    city: str
    postal_code: str
    country_code: str
    line2: str = ""
    region: str = ""

    def __post_init__(self) -> None:
        for field_name in ("recipient_name", "line1", "city", "postal_code"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise InvalidAddressError(f"{field_name} must be a string")
            normalized_value = value.strip()
            if not normalized_value:
                raise InvalidAddressError(f"{field_name} cannot be blank")
            object.__setattr__(self, field_name, normalized_value)

        for field_name in ("line2", "region"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise InvalidAddressError(f"{field_name} must be a string")
            object.__setattr__(self, field_name, value.strip())

        if not isinstance(self.country_code, str):
            raise InvalidAddressError("country_code must be a two-letter string")
        normalized_country = self.country_code.strip().upper()
        if (
            len(normalized_country) != 2
            or not normalized_country.isascii()
            or not normalized_country.isalpha()
        ):
            raise InvalidAddressError("country_code must be a two-letter alphabetic code")
        object.__setattr__(self, "country_code", normalized_country)
