# QuickShip local SLOs

These are initial service objectives and operational targets. Local Compose demonstrates the signals; it is not a production availability commitment. Evaluate availability and error budget over a rolling 30-day window once production traffic exists.

| Objective | Target | Measurement |
|---|---:|---|
| Ordering API availability | 99.9% | Successful HTTP responses / total requests, excluding health and metrics scrapes in the production query |
| GET order latency | p95 < 300 ms | `quickship_http_request_duration_seconds`, GET route `/api/v1/orders/{order_id}` |
| Submit order latency | p95 < 500 ms | Same histogram, POST route `/api/v1/orders/{order_id}/submit` |
| API error rate | < 1% | HTTP 5xx / all HTTP requests |
| Payment event processing | p95 < 10 s | `quickship_payment_event_processing_duration_seconds` |
| Outbox publication | 99% < 60 s | `quickship_outbox_publish_delay_seconds` |
| Duplicate external charges | 0 | Provider idempotency-key invariant; verify with provider reconciliation evidence |

The dashboard reports local values without filtering health/metrics traffic. Alert rules use the explicit operational thresholds requested for this phase (2% API 5xx for five minutes) and the latency SLO thresholds for ten minutes. They are early-warning rules, not a replacement for burn-rate alerting.

## Local assumptions

- One Ordering and one Payment container are scraped; the local worker uses SQLite queue state.
- Ordering reports current connections for its PostgreSQL database from `pg_stat_activity` and the configured server limit from `SHOW max_connections`. SQLite tests use a process-local fallback. Payment reports checked-out SQLAlchemy connections against its client-pool capacity.
- Saga outcome and queue gauges are in-memory Prometheus measurements refreshed by queue scrape; restarting a service resets counters while durable queue and saga rows remain intact.
- Outbox publication delay is recorded by the outbox process after successful delivery to the local event bus; it is not a proof of customer-visible completion.

