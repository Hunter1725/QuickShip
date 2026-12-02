# QuickShip domain model

## Scope

Phase 2 adds pure Python domain packages under `backend/quickship`; Phase 3 adds Ordering application handlers and ports. The Ordering bounded context is the only implemented business context. Catalog, Inventory, Shipping execution, and Notification contain package boundaries only. Domain and application packages do not import Django, persistence frameworks, AWS SDKs, Redis, or HTTP clients.

## Domain and application layers

The **domain layer** owns business concepts and invariants: value objects, entities, the Order aggregate, state transitions, domain events, and the shipping-fee policy. It has no knowledge of persistence, transport, or deployment.

The **application layer** coordinates use cases. Immutable commands and queries carry input data; handlers load aggregates, call domain methods, stage changes through ports, and return IDs or explicit read DTOs. Application handlers translate domain-rule failures into `ApplicationRuleViolationError`; the original domain exception remains available as the cause.

## Ports and dependency direction

`OrderRepository`, `CatalogReader`, `UnitOfWork`, `EventCollector`, and `OrderReadRepository` are protocols. They describe capabilities the application needs, not concrete adapters. In-memory implementations exist only in application tests. Phase 4 implements the persistence-related ports with Django and PostgreSQL adapters.

Dependencies point inward: handlers depend on Ordering domain types and application ports; domain code has no import of application code. Infrastructure implements repository, read repository, UnitOfWork, and event-collector ports outside the domain and application packages. Query handlers consume persistence-neutral read records and map them to immutable `OrderReadDTO` values rather than returning aggregates.

## Transaction boundary

Each write handler executes inside `UnitOfWork`. The PostgreSQL implementation uses `transaction.atomic()` and exposes repositories scoped to that transaction. Domain events are pulled from the aggregate and inserted into `outbox_messages` before commit. If aggregate persistence or outbox staging fails, the order and event rows roll back together. The outbox is durable storage only in this phase; publication, retry scheduling, and dead-letter handling are deferred.

## Ordering aggregate

`Order` is the aggregate root. It owns its immutable `OrderItem` entities and enforces when lines can be added or removed. Callers receive an immutable tuple from `Order.items`; status is read through a property and changes through named aggregate operations.

An order is created with a customer UUID, an immutable delivery address, and one currency. Each order line stores a product UUID, product-name snapshot, unit price, and positive whole-unit quantity. Re-adding the same product increases its quantity while retaining the original line identity. A conflicting name or price snapshot is rejected.

The subtotal is the sum of line amounts. Monetary amounts use `Decimal`, are non-negative, and can only be added or subtracted when currencies match. Currency codes are normalized to three uppercase ASCII letters. The model validates the code shape; it does not maintain a list of currently supported currencies.

## Lifecycle

| Current state | Operation | Result |
| --- | --- | --- |
| DRAFT | `submit()` with one or more items | PENDING_PAYMENT |
| PENDING_PAYMENT | `mark_payment_authorized()` | PAYMENT_AUTHORIZED |
| PAYMENT_AUTHORIZED | `mark_inventory_reserved()` | INVENTORY_RESERVED |
| INVENTORY_RESERVED | `confirm()` | CONFIRMED |
| Any state before CONFIRMED or CANCELLED | `cancel(reason)` | CANCELLED |

Items can only change while the order is DRAFT. Empty orders cannot be submitted. Confirmation before inventory reservation is rejected. Cancellation requires a non-blank reason and cannot be used after confirmation or a prior cancellation.

## Events

The aggregate records immutable `OrderSubmitted`, `OrderConfirmed`, and `OrderCancelled` events. Each event has a UUID `event_id`, the aggregate UUID as `aggregate_id`, and a timezone-aware UTC `occurred_at`. `domain_events` exposes a tuple snapshot; `pull_domain_events()` returns and clears the in-memory queue.

The domain event queue remains an in-memory aggregate behavior. During an application command, the event collector serializes supported events into the transactional outbox in the same PostgreSQL transaction as the Order. This prevents a committed order write from losing its event record. It does not provide exactly-once delivery, and no external event publication occurs yet.

## Shipping fee policy

`ShippingFeeCalculator` lives in Ordering because this phase treats the fee as part of preparing an order quote. It calculates `base fee + per-unit fee × total quantity`; an empty order has a zero fee. Both configured rates and the order must use the same currency. This intentionally simple rate is configurable and is not a carrier quote, distance estimate, tax calculation, or shipment implementation.

## Running domain tests without Django

From the repository root:

```sh
python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests
```

The domain and application pytest configurations each disable pytest-django and do not configure a Django settings module. Architecture tests enforce framework isolation and dependency direction. Run them with `python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests` and `python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests`. Run the complete backend suite separately with `python -m pytest backend`.
