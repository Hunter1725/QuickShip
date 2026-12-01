"""Read-only product information supplied by the Catalog port."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CatalogProductSnapshot:
    """Minimal Catalog data captured on an order line."""

    product_id: UUID
    name: str
    unit_price: Decimal
    currency: str
