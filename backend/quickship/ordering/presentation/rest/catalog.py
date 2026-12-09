"""Configured development-only CatalogReader for the Ordering API."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from quickship.ordering.application.dto.catalog_product_snapshot import CatalogProductSnapshot
from quickship.ordering.application.ports.catalog_reader import CatalogReader


class DevelopmentCatalogReader(CatalogReader):
    """Read immutable sample product snapshots from local development settings."""

    def __init__(self, products: Mapping[str, Mapping[str, str]]) -> None:
        self._products: dict[UUID, CatalogProductSnapshot] = {}
        for product_id, product in products.items():
            try:
                parsed_id = UUID(product_id)
                snapshot = CatalogProductSnapshot(
                    product_id=parsed_id,
                    name=product["name"],
                    unit_price=Decimal(product["unit_price"]),
                    currency=product["currency"],
                )
            except (InvalidOperation, KeyError, TypeError, ValueError) as error:
                raise ImproperlyConfigured(
                    "QUICKSHIP_DEVELOPMENT_CATALOG must map UUIDs to name, unit_price, and currency"
                ) from error
            self._products[parsed_id] = snapshot

    @classmethod
    def from_settings(cls) -> DevelopmentCatalogReader:
        """Build the adapter from the explicitly configured sample catalog."""
        if not getattr(settings, "QUICKSHIP_DEVELOPMENT_CATALOG_ENABLED", False):
            raise ImproperlyConfigured(
                "Configure a CatalogReader before using the API outside development"
            )
        products = settings.QUICKSHIP_DEVELOPMENT_CATALOG
        return cls(products)

    def get_product(self, product_id: UUID) -> CatalogProductSnapshot | None:
        return self._products.get(product_id)
