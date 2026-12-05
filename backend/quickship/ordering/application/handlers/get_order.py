"""Handler for mapping an order projection to a read DTO."""

from ..dto.order_read_dto import OrderReadDTO
from ..exceptions.order_not_found import OrderNotFoundError
from ..ports.order_read_repository import OrderReadRepository
from ..queries.get_order import GetOrderQuery
from .order_read_mapping import map_order_read_record


class GetOrderHandler:
    """Read an order projection and return a transport-neutral DTO."""

    def __init__(self, order_read_repository: OrderReadRepository) -> None:
        self._order_read_repository = order_read_repository

    def handle(self, query: GetOrderQuery) -> OrderReadDTO:
        record = self._order_read_repository.get_by_id(query.order_id)
        if record is None:
            raise OrderNotFoundError(query.order_id)

        return map_order_read_record(record)
