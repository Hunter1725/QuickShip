# Ordering PostgreSQL design

## Scope and ownership

Phase 4 stores the Ordering aggregate in PostgreSQL 16 through Django models in `quickship.ordering.infrastructure.django`. The domain and application layers return only domain objects and explicit read records; ORM records stay inside infrastructure. The database contains the Ordering context only. No Payment, Inventory, Shipping, or Notification tables are introduced.

## Tables

### `orders`

One row represents the aggregate root. Its UUID primary key is the domain Order ID. `order_number` is the UUID inside the `OrderNumber` value object and is unique. `customer_id`, status, currency, subtotal, address snapshot, version, and timestamps are relational columns. Address data is stored in structured columns, not JSON.

`total_amount` stores the domain Order subtotal in the order currency. Phase 4 has no separate persisted shipping-fee or tax amount. Monetary columns use PostgreSQL `numeric(38, 12)` through Django `DecimalField(max_digits=38, decimal_places=12)`. This is an explicit storage bound; values requiring more than 12 fractional digits or 26 integer digits fail at persistence time.

Address columns have explicit storage limits: recipient 200 characters, each street line 250, city and region 120, postal code 32, and country code 2. The current domain validates presence and country-code shape but does not cap the other fields, so oversized values fail the database write and roll back the UnitOfWork.

Indexes:

- `ordering_ord_status_idx` on `status`.
- `ordering_ord_customer_idx` on `customer_id`.

### `order_items`

Each row is an `OrderItem` entity belonging to one Order. The foreign key cascades on order deletion. Product ID, product-name snapshot, unit price, and positive integer quantity are relational columns. A unique constraint on `(order_id, product_id)` maintains the aggregate's one-line-per-product rule; a database check constraint rejects zero quantity. Monetary precision matches `orders.total_amount`.

### `outbox_messages`

Each row is an immutable event envelope keyed by its event UUID. The row stores aggregate ID, versioned event type, JSON payload, UTC occurrence time, nullable publication time, attempt count, and the latest error text. Only this integration boundary uses JSON. Event identifiers and timestamps are also stored in typed columns for lookup and indexing.

The payload envelope contains string forms of `event_id`, `aggregate_id`, and `occurred_at`, plus event-specific `data`. Decimal values are strings to avoid JSON floating-point conversion. Event type names are stable versioned identifiers such as `ordering.order_submitted.v1`.

Indexes:

- `ordering_outbox_pending_idx`, a partial index on `(occurred_at, id)` where `published_at IS NULL`, supporting the unpublished scan.
- `ordering_outbox_occurred_idx` on `occurred_at` for time-based inspection.

## Transaction and concurrency

`PostgresUnitOfWork` opens one Django `transaction.atomic()` block. Its aggregate repository and event collector use the same database alias and connection. The application writes the Order and stages each outbox row before calling `commit()`. An exception, or a normal context exit without `commit()`, rolls back the whole transaction. Thus an order state cannot commit without its corresponding event row when the application stages its pending domain events.

The repository tracks the loaded row's `version` for the duration of the UnitOfWork. A save uses `UPDATE ... WHERE id = ? AND version = ?`, increments the version in SQL, and replaces the item snapshot inside the same transaction. A zero-row update raises `OptimisticLockError`; the transaction must be rolled back. A new order starts at version zero.

Outbox claimers call `get_unpublished_batch(batch_size)` inside a transaction. PostgreSQL `SELECT FOR UPDATE SKIP LOCKED` lets concurrent workers claim disjoint pending rows without waiting on one another. The row locks are held until the caller commits or rolls back. This phase supplies the storage primitive only; there is no publisher, delivery retry policy, poison-message threshold, or dead-letter queue yet. Delivery will be at least once and consumers must be idempotent in a later phase.

## Migrations and validation

The initial migration is `backend/quickship/ordering/infrastructure/django/migrations/0001_initial.py`. Apply it with `python backend/manage.py migrate` or let the Compose backend apply migrations on startup.

Fast backend tests continue using isolated SQLite test settings. The adapter integration suite is intentionally separate and requires PostgreSQL:

```sh
python -m pytest -c backend/pytest-postgres.ini backend/quickship/ordering/infrastructure/tests
```

For the Compose database, use `make docker-test-postgres` or run the corresponding Compose command documented in the repository README. PostgreSQL's test user must be able to create and drop the temporary Django test database.
