# Metrics and logs

## Local endpoints

- Ordering: `http://localhost:8000/metrics`
- Payment: `http://localhost:8001/metrics`
- Local workflow: `http://localhost:8020/metrics`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000` (credentials from `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` in `backend/.env`)
- Jaeger traces: `http://localhost:16686`

The three APIs expose Prometheus text exposition. Histogram buckets support p50/p95/p99 via `histogram_quantile`. Labels are deliberately bounded to service, method, route template, result, operation, and queue. Do not add IDs, customer data, or arbitrary exception text as labels.

| Signal | Metric |
|---|---|
| HTTP request count and 5xx count | `quickship_http_requests_total`, `quickship_http_errors_total` |
| p50/p95/p99 request latency | `quickship_http_request_duration_seconds_bucket` |
| Outbox pending count, oldest age, publication delay | `quickship_outbox_unpublished`, `quickship_outbox_oldest_unpublished_age_seconds`, `quickship_outbox_publish_delay_seconds_bucket` |
| Queue depth and oldest event age | `quickship_queue_depth`, `quickship_queue_oldest_message_age_seconds` |
| Dead-letter queue count | `quickship_dlq_messages` |
| Saga completion/failure | `quickship_saga_completions_total`, `quickship_saga_failures_total` |
| Payment rejection and event duration | `quickship_payment_rejections_total`, `quickship_payment_event_processing_duration_seconds_bucket` |
| Redis cache hit ratio inputs | `quickship_redis_requests_total{result=...}` |
| Database pool usage | `quickship_db_connections`, `quickship_db_connection_limit` |
| Provider latency/errors | `quickship_provider_request_duration_seconds_bucket`, `quickship_provider_errors_total` |

## Structured logs

Service log output is one JSON object per line and includes timestamp, level, service, environment, message, trace_id, span_id, correlation_id, causation_id, order_id, event_id, and error_code. The shared secret redaction filter scrubs bearer tokens, JWTs, common credential assignments, PANs, and CVVs before formatting. Log only safe error classes/codes for worker/provider failures; never log HTTP request bodies, authorization headers, provider requests, or raw exception text from remote services.

Trace context uses W3C `traceparent`/`tracestate`. Incoming HTTP server spans parent from W3C headers; Django database instrumentation creates database spans. Outbox publishers create producer spans and put the resulting context into HTTP headers and the versioned event envelope. Workflow queue consumers create consumer spans from the envelope. Payment SQLAlchemy instrumentation creates PostgreSQL client spans, and provider calls create child spans. The local Jaeger collector receives OTLP/HTTP on port 4318.

