"""Read-side records and explicit DTOs returned to application callers."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AddressReadRecord:
    """Address projection fields returned by an OrderReadRepository."""

    recipient_name: str
    line1: str
    city: str
    postal_code: str
    country_code: str
    line2: str = ""
    region: str = ""


@dataclass(frozen=True, slots=True)
class OrderItemReadRecord:
    """Primitive order-line projection returned by a read port."""

    item_id: UUID
    product_id: UUID
    product_name: str
    unit_price: Decimal
    quantity: int


@dataclass(frozen=True, slots=True)
class OrderReadRecord:
    """Persistence-neutral projection consumed by GetOrderHandler."""

    order_id: UUID
    order_number: str
    customer_id: UUID
    shipping_address: AddressReadRecord
    currency: str
    status: str
    items: tuple[OrderItemReadRecord, ...]
    subtotal: Decimal


@dataclass(frozen=True, slots=True)
class AddressDTO:
    """Address returned in an order query result."""

    recipient_name: str
    line1: str
    city: str
    postal_code: str
    country_code: str
    line2: str
    region: str


@dataclass(frozen=True, slots=True)
class MoneyDTO:
    """Amount and currency in a query result."""

    amount: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class OrderItemReadDTO:
    """Explicit query result for one order line."""

    item_id: UUID
    product_id: UUID
    product_name: str
    unit_price: MoneyDTO
    quantity: int
    subtotal: MoneyDTO


@dataclass(frozen=True, slots=True)
class OrderReadDTO:
    """Explicit read result; callers never receive an Order aggregate."""

    order_id: UUID
    order_number: str
    customer_id: UUID
    shipping_address: AddressDTO
    currency: str
    status: str
    items: tuple[OrderItemReadDTO, ...]
    subtotal: MoneyDTO
