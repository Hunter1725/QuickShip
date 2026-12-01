"""Catalog lookup failure exposed by the add-item use case."""

from uuid import UUID

from .application_error import ApplicationError


class CatalogProductNotFoundError(ApplicationError):
    """Raised when the requested product is absent from the Catalog port."""

    def __init__(self, product_id: UUID) -> None:
        super().__init__(f"Catalog product {product_id} was not found")
        self.product_id = product_id
