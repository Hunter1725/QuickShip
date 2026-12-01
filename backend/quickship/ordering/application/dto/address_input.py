"""Immutable postal-address input for the create-order use case."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AddressInput:
    """Transport-neutral address fields mapped to the domain Address value object."""

    recipient_name: str
    line1: str
    city: str
    postal_code: str
    country_code: str
    line2: str = ""
    region: str = ""
