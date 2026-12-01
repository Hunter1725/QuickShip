"""Read port for product snapshots owned by the Catalog context."""

from typing import Protocol
from uuid import UUID

from ..dto.catalog_product_snapshot import CatalogProductSnapshot


class CatalogReader(Protocol):
    """Return the current product data needed to add an order line."""

    def get_product(self, product_id: UUID) -> CatalogProductSnapshot | None:
        """Return a product snapshot, or None when it is absent."""
        ...
