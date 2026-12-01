"""Command for creating a draft order."""

from dataclasses import dataclass
from uuid import UUID

from ..dto.address_input import AddressInput


@dataclass(frozen=True, slots=True)
class CreateOrderCommand:
    """Immutable data required to create a draft order."""

    customer_id: UUID
    shipping_address: AddressInput
    currency: str
