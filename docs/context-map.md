# QuickShip context map

## Current boundaries

```mermaid
flowchart LR
    Catalog[Catalog context]
    Ordering[Ordering context<br/>implemented in Phase 2]
    Inventory[Inventory context]
    Payment[Payment context]
    Shipping[Shipping context]
    Notification[Notification context]

    Catalog -. product name and price snapshot .-> Ordering
    Ordering -. payment authorization request and result .-> Payment
    Ordering -. reservation request and result .-> Inventory
    Ordering -. shipment details after reservation .-> Shipping
    Ordering -. confirmed or cancelled outcome .-> Notification
```

Only Ordering business rules are implemented. Other contexts are empty domain package boundaries. The arrows describe expected business information flow, not code-level integrations, APIs, event consumers, or deployment topology.

## Relationship notes

- **Catalog → Ordering:** Ordering captures a product UUID, name, and unit-price snapshot when an item is added. This phase passes that data directly to `Order.add_item`; Catalog does not yet have a model or adapter.
- **Ordering → Payment:** Payment authorization is represented by `mark_payment_authorized()`. No payment API or payment context implementation exists.
- **Ordering → Inventory:** Reservation is represented by `mark_inventory_reserved()`. Inventory commands, availability rules, and reservation identifiers are deferred.
- **Ordering → Shipping:** The order retains its delivery address and item snapshots. Shipment creation is deferred. `ShippingFeeCalculator` is an Ordering quote policy in this phase, not a dependency on the empty Shipping execution context.
- **Ordering → Notification:** `OrderConfirmed` and `OrderCancelled` are domain events. There is no event bus, durable publisher, or notification consumer yet.

## Dependency direction

Within Ordering, application handlers depend on the domain and on application-owned ports. Domain code does not import the application layer. The ports describe persistence, Catalog lookup, event staging, and read projections without binding to adapters. A UnitOfWork owns the write transaction, including event staging.

The implemented domain and application code have no dependency on Django, an ORM, cloud SDKs, Redis, or HTTP clients. Catalog, Inventory, Shipping, and Notification do not import Ordering or one another in this phase. Future cross-context communication should use explicit application contracts or integration events rather than sharing aggregate internals.
