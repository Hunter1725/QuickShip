# ADR-003: Use a replaceable local messaging adapter for Phase 7

## Status

Accepted

## Context

The workflow needs to be exercised before an AWS account and AWS infrastructure are introduced. The Ordering and Payment services must retain separate persistence ownership, while local testing needs durable event delivery, retries, dead-letter queues, fanout, and saga recovery across process restarts.

## Decision

Implement an isolated `workflow/local_workflow` adapter that stores its bus ledger, queue messages, processed-message keys, simulated Inventory/Shipping effects, notification fanout, and saga records in its own SQLite database. Ordering and Payment publish their transactional outboxes over an HTTP port and expose narrow internal application callbacks. Producers and consumers validate a versioned JSON Schema envelope with correlation ID, causation ID, and W3C trace context. Queue delivery is at least once; deduplication is by event ID and consumer name.

Keep the adapter's resource naming and producer/consumer ports independent of AWS SDKs so AWS EventBridge, SQS, and SNS adapters can replace it in a later phase.

## Consequences

- The workflow runs locally without an AWS account and survives adapter/container restarts when its named volume is retained.
- Its SQLite queue semantics are suitable for single-host learning and integration tests, not as a production broker or a guarantee of AWS equivalence.
- Inventory, Shipping, email, and audit are local demonstration consumers. Their durable business systems and real notification providers remain future work.
- Service outboxes remain the source of truth for committed events; the local bus deduplicates the crash window between publish and marking an outbox row published.
