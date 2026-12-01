"""Currency-aware monetary values backed by Decimal."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..errors import CurrencyMismatchError, InvalidMoneyError


@dataclass(frozen=True, slots=True)
class Money:
    """A non-negative amount in one three-letter currency."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Money amounts must be Decimal instances")
        if not self.amount.is_finite():
            raise InvalidMoneyError("Money amounts must be finite")
        if self.amount < 0:
            raise InvalidMoneyError("Money amounts cannot be negative")
        if not isinstance(self.currency, str):
            raise TypeError("Currency must be a three-letter string")

        normalized_currency = self.currency.strip().upper()
        if (
            len(normalized_currency) != 3
            or not normalized_currency.isascii()
            or not normalized_currency.isalpha()
        ):
            raise InvalidMoneyError("Currency must be a three-letter alphabetic code")
        object.__setattr__(self, "currency", normalized_currency)

    @classmethod
    def zero(cls, currency: str) -> Money:
        """Create zero money in the requested currency."""
        return cls(Decimal("0"), currency)

    def __add__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            raise TypeError("Money can only be added to Money")
        self._require_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            raise TypeError("Money can only be subtracted from Money")
        self._require_same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor: Decimal | int) -> Money:
        if isinstance(factor, bool) or not isinstance(factor, (Decimal, int)):
            raise TypeError("Money can only be multiplied by an integer or Decimal")
        decimal_factor = Decimal(factor) if isinstance(factor, int) else factor
        if not decimal_factor.is_finite() or decimal_factor < 0:
            raise InvalidMoneyError("Money multiplier must be finite and non-negative")
        return Money(self.amount * decimal_factor, self.currency)

    def __rmul__(self, factor: Decimal | int) -> Money:
        return self * factor

    def _require_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(f"Cannot combine {self.currency} with {other.currency}")

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"
