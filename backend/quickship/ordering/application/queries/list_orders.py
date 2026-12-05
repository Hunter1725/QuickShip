"""Query for a bounded page of recently updated orders."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ListOrdersQuery:
    """Immutable page size for the Order list read model."""

    limit: int = 50
