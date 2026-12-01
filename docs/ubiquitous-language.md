# QuickShip ubiquitous language

| Term | Meaning in this project |
| --- | --- |
| **Ordering** | The bounded context that owns the customer order, its product-line snapshots, and its order lifecycle. |
| **Order** | A customer request for products to be fulfilled. It is the aggregate root and owns all order lines. |
| **Order ID** | The UUID aggregate identifier used internally and as the `aggregate_id` on domain events. |
| **Order number** | A printable `QS-` identifier backed by a UUID and distinct from the aggregate ID. |
| **Order item** | An entity within an order containing a product UUID, captured name and unit price, and quantity. |
| **Product snapshot** | The name and unit price captured when the product is added. It is not a live Catalog product record. |
| **Money** | A non-negative `Decimal` amount paired with a normalized currency code. Arithmetic requires matching currencies. |
| **Quantity** | A strictly positive integer count of indivisible units. An empty order has zero total quantity, but no `Quantity(0)` value object. |
| **Address** | An immutable, normalized delivery-address snapshot with recipient, street, city, postal code, and two-letter country code. |
| **Draft** | An order that may have items added or removed. |
| **Pending payment** | A submitted non-empty order awaiting payment authorization. |
| **Payment authorized** | An order whose payment authorization has been recorded by the aggregate. |
| **Inventory reserved** | An order whose inventory reservation has been recorded by the aggregate. |
| **Confirmed** | An order confirmed after inventory is reserved. Normal cancellation is no longer allowed. |
| **Cancelled** | A pre-confirmation order stopped with a required reason. |
| **Domain event** | An immutable record of a meaningful aggregate transition, carrying event ID, aggregate ID, and UTC occurrence time. |
| **Shipping fee** | An order-quote estimate calculated from a configured base fee and per-unit rate; it is not a carrier shipment quote. |
| **Application handler** | A use-case coordinator that loads or creates aggregates, invokes domain behavior, and uses ports within a transaction boundary. |
| **Command** | An immutable request to change application state, such as `SubmitOrderCommand`. |
| **Query** | An immutable request for read data that does not mutate domain state. |
| **Port** | An application-owned protocol for a capability supplied by an adapter, such as `OrderRepository` or `CatalogReader`. |
| **Unit of Work** | The transaction boundary that commits repository changes and staged events together or rolls them back. |
| **Read DTO** | An immutable application result mapped from a read projection; it does not expose an Order aggregate. |

## Order state names

The code uses `OrderStatus.DRAFT`, `PENDING_PAYMENT`, `PAYMENT_AUTHORIZED`, `INVENTORY_RESERVED`, `CONFIRMED`, and `CANCELLED`. State changes are performed through aggregate methods rather than a public status setter.
