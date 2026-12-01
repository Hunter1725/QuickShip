# QuickShip domain model

## Scope

Phase 2 adds pure Python domain packages under `backend/quickship`. The Ordering bounded context is the only implemented business context in this phase. Catalog, Inventory, Shipping execution, and Notification contain package boundaries only. Domain packages do not import Django, persistence frameworks, AWS SDKs, Redis, or HTTP clients.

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

Events are not persisted in this phase. The in-memory queue is a domain behavior only and does not provide durable delivery. Persistence and a transactional outbox belong to later phases.

## Shipping fee policy

`ShippingFeeCalculator` lives in Ordering because this phase treats the fee as part of preparing an order quote. It calculates `base fee + per-unit fee × total quantity`; an empty order has a zero fee. Both configured rates and the order must use the same currency. This intentionally simple rate is configurable and is not a carrier quote, distance estimate, tax calculation, or shipment implementation.

## Running domain tests without Django

From the repository root:

```sh
python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests
```

The dedicated pytest configuration disables pytest-django and does not configure a Django settings module. The architecture test scans all bounded-context domain packages for forbidden framework and I/O-client imports. Run the complete backend suite separately with `python -m pytest backend`.
