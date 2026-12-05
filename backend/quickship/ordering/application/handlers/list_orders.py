"""Handler for the bounded Order list query."""

from quickship.ordering.application.dto.order_read_dto import OrderReadDTO
from quickship.ordering.application.handlers.order_read_mapping import map_order_read_record
from quickship.ordering.application.ports.order_read_repository import OrderReadRepository
from quickship.ordering.application.queries.list_orders import ListOrdersQuery


class ListOrdersHandler:
    """Return persistence-independent Order DTOs for the list screen."""

    def __init__(self, order_read_repository: OrderReadRepository) -> None:
        self._order_read_repository = order_read_repository

    def handle(self, query: ListOrdersQuery) -> tuple[OrderReadDTO, ...]:
        if not 1 <= query.limit <= 100:
            raise ValueError("Order list limit must be between 1 and 100")
        records = self._order_read_repository.list_recent(limit=query.limit)
        return tuple(map_order_read_record(record) for record in records)
