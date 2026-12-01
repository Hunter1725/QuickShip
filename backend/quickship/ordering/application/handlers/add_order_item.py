"""Handler for adding a product snapshot to an order."""

from ...domain.value_objects.money import Money
from ...domain.value_objects.quantity import Quantity
from ..commands.add_order_item import AddOrderItemCommand
from ..exceptions.catalog_product_not_found import CatalogProductNotFoundError
from ..ports.catalog_reader import CatalogReader
from ..ports.unit_of_work import UnitOfWork
from .base import TransactionalHandler, collect_domain_events, require_order


class AddOrderItemHandler(TransactionalHandler):
    """Read product data, then mutate and save the order within a UnitOfWork."""

    def __init__(self, unit_of_work: UnitOfWork, catalog_reader: CatalogReader) -> None:
        super().__init__(unit_of_work)
        self._catalog_reader = catalog_reader

    def handle(self, command: AddOrderItemCommand) -> None:
        product = self._catalog_reader.get_product(command.product_id)
        if product is None:
            raise CatalogProductNotFoundError(command.product_id)

        def add_item(unit_of_work: UnitOfWork) -> None:
            order = require_order(unit_of_work, command.order_id)
            order.add_item(
                product_id=product.product_id,
                product_name=product.name,
                unit_price=Money(product.unit_price, product.currency),
                quantity=Quantity(command.quantity),
            )
            unit_of_work.orders.save(order)
            collect_domain_events(unit_of_work, order)

        self._execute(add_item)
