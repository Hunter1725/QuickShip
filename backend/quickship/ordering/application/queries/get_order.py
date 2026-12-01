"""Query for retrieving an order read model."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetOrderQuery:
    """Immutable identifier for an order lookup."""

    order_id: UUID
