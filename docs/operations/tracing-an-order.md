# Trace an order end to end

1. Start the local services from the repository root:

   ```powershell
   docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
   ```

2. Sign in to the frontend at `http://localhost:5173`, create an order, add an item, and submit it. For API callers, preserve the response `X-Correlation-ID`; the frontend propagates it on subsequent calls.
3. Open Jaeger at `http://localhost:16686`, choose service `quickship-ordering` or `quickship-ordering-outbox`, and search by the order submission time. Open the trace and follow HTTP server, database, outbox producer, workflow consumer, Payment HTTP/database/provider, and subsequent workflow consumer spans.
4. Search service logs by the JSON `correlation_id`, then narrow to `order_id` and `event_id`. The same correlation ID is copied into outgoing event envelopes; `causation_id` identifies the immediately preceding event or command.
5. If processing stalls, open Prometheus/Grafana and check outbox oldest age, queue depth/age, DLQ count, Payment event p95, provider error rate, and saga failure counters. For messages in a DLQ, use the secured operations redrive endpoint with an authorized scope and reason; do not manually edit SQLite or PostgreSQL rows.

The local system uses a durable SQLite queue adapter in place of EventBridge/SQS/SNS. A trace can cross service HTTP calls and envelope-carried W3C context, but local spans are not evidence about AWS service latency or delivery guarantees.

