# ADR-002: Persist domain events with a transactional outbox

- **Status:** Accepted
- **Date:** 2026-12-02
- **Decision owners:** QuickShip learning project

## Context

Ordering commands change a PostgreSQL aggregate and may raise a domain event. Writing the Order and publishing an event through an external broker are separate operations. Without a distributed transaction, either the order could commit without an event or a publication could happen for a transaction that later rolls back. Exactly-once delivery cannot be assumed.

## Decision

Persist each pending event as an `outbox_messages` row in the same PostgreSQL transaction as its Order aggregate change. The application continues to depend on its `EventCollector` port. The infrastructure adapter serializes only the supported Ordering event types into a versioned JSON envelope; the domain remains unaware of JSON, Django, and PostgreSQL.

Use the event UUID as the outbox primary key, persist aggregate ID, event type, UTC occurrence time, payload, publication time, attempt count, and last error. Workers claim rows using `SELECT FOR UPDATE SKIP LOCKED` while holding a transaction. The event row is not deleted after publication.

## Consequences

- A committed aggregate write and all events staged by the same UnitOfWork are atomic.
- A failed aggregate or outbox write rolls back both sides.
- Event delivery remains a later concern. The outbox table is not yet polled by a publisher and no cloud broker integration is present.
- A future publisher can retry or reclaim pending rows, so delivery is at least once. Downstream consumers need idempotency; this decision does not claim exactly-once effects.
- `publish_attempts` and `last_error` provide storage for later retry diagnostics, but bounded retry and dead-letter behavior are deferred.
- PostgreSQL is required for the row-claiming implementation and its concurrent integration test.

## Alternatives considered

- **Publish synchronously during the command:** rejected because broker publication cannot participate in the PostgreSQL transaction.
- **Use a distributed transaction across PostgreSQL and a broker:** rejected because it adds coupling and does not match the intended outbox-based reliability model.
- **Assume exactly-once event delivery:** rejected because transport retries and ambiguous acknowledgements can produce duplicate deliveries.
- **Store core Order data as JSON:** rejected because aggregate fields need relational constraints, indexes, and explicit optimistic-lock updates. JSON is limited to the event payload boundary.
