"""Public order-number value object with UUID-backed uniqueness."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class OrderNumber:
    """A stable, printable identifier distinct from an order's aggregate ID."""

    value: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.value, UUID):
            raise TypeError("OrderNumber value must be a UUID")

    @classmethod
    def generate(cls) -> OrderNumber:
        """Generate a UUID-backed order number without external infrastructure."""
        return cls(uuid4())

    def __str__(self) -> str:
        return f"QS-{self.value.hex.upper()}"
