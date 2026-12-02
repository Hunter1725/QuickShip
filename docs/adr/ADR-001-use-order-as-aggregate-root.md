# ADR-001: Use Order as the aggregate root

- **Status:** Accepted
- **Date:** 2026-12-01
- **Decision owners:** QuickShip learning project

## Context

An order contains mutable line membership and has a lifecycle that coordinates payment authorization, inventory reservation, shipment creation, confirmation, and cancellation. Letting callers mutate order lines or status directly would make it possible to submit empty orders, alter submitted totals, or confirm before inventory is reserved.

## Decision

`Order` is the Ordering aggregate root. `OrderItem` is an entity owned by that aggregate. All line changes and lifecycle transitions are methods on `Order`. The aggregate exposes item lines as an immutable tuple and status as a read-only property. Product details are snapshots, not references to mutable Catalog objects.

`Order` generates domain events for submission, confirmation, and cancellation. Events contain independent event UUIDs, the aggregate UUID, and UTC-aware occurrence times. The aggregate holds pending events in memory; application infrastructure persists them in the outbox.

## Consequences

- Order invariants are checked in one place and can be tested without Django or a database.
- A submitted order's item set and subtotal cannot be changed through public aggregate operations.
- Payment and inventory progress is represented by explicit state-transition methods.
- Application handlers orchestrate the use cases through ports and a UnitOfWork; they do not contain persistence or transport code.
- Django persistence is implemented in a separate infrastructure package. Its PostgreSQL UnitOfWork atomically writes the aggregate and outbox rows; publication and delivery semantics remain open for later phases.
- The simple base-plus-per-unit shipping fee is an Ordering quote rule for this phase; carrier selection and shipment execution remain in Shipping.

## Alternatives considered

- **Make each order item an independent aggregate:** rejected because item edits could race with order submission and state transitions.
- **Expose mutable status and item collections:** rejected because callers could bypass business rules.
- **Persist events directly from the aggregate:** rejected because the domain model must remain independent of persistence. An application-owned event-collector port is implemented by the infrastructure outbox adapter.
