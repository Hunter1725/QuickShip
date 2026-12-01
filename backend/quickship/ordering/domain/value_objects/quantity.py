"""Positive whole-unit quantities."""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import InvalidQuantityError


@dataclass(frozen=True, slots=True)
class Quantity:
    """A strictly positive count of indivisible product units."""

    value: int

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise InvalidQuantityError("Quantity must be a whole number")
        if self.value <= 0:
            raise InvalidQuantityError("Quantity must be greater than zero")

    def __add__(self, other: Quantity) -> Quantity:
        if not isinstance(other, Quantity):
            raise TypeError("Quantity can only be added to Quantity")
        return Quantity(self.value + other.value)
