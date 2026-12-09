# Phase 7: local event-driven workflow

## Local adapter boundary

`workflow/local_workflow` is the transport adapter. It owns the local EventBridge-like bus, durable SQS-like queue records, DLQs, SNS-like notification fanout, and saga state. Its SQLite file lives in the `quickship-local-workflow-data` volume. Ordering and Payment retain ownership of their existing PostgreSQL databases and transactional outboxes. Outbox publishers call the local adapter's HTTP publish port; consumers call internal application-facing endpoints on Ordering and Payment.

This adapter uses no AWS SDK and can be replaced by AWS EventBridge/SQS/SNS adapters later. The local SQLite adapter is a single-host development transport, not an AWS emulator.

## Resources

| Resource | Local name |
| --- | --- |
| Event bus | `quickship-event-bus` |
| Payment OrderSubmitted queue | `payment-order-submitted` |
| Payment dead-letter queue | `payment-dlq` |
| Inventory command queue | `inventory-command` |
| Inventory dead-letter queue | `inventory-dlq` |
| Shipping command queue | `shipping-command` |
| Shipping dead-letter queue | `shipping-dlq` |
| Notification SNS topic | `quickship-notifications` |
| Email notification queue | `email-notifications` |
| Audit notification queue | `audit-notifications` |

Saga and notification processing queues also have their own DLQs. `GET /resources` returns the registered resources and topic subscriptions.

## Event contract

All bus events use schema version 1. The JSON Schema lives at `workflow/schemas/event-envelope.schema.json`. The envelope contains `specversion`, `schema_version`, `event_id`, `event_type`, `aggregate_id`, UTC `occurred_at`, `correlation_id`, nullable `causation_id`, W3C `traceparent`, and an event-specific `data` object. Producers and consumers validate the envelope. Event IDs are unique on the bus and per queue; replaying an event ID does not enqueue a second copy.

Ordering's `OrderSubmitted` data includes the immutable item snapshots needed by Inventory, plus the subtotal snapshot used by Payment. Payment's outgoing event payload retains correlation, causation, and trace metadata from the consumed message. Saga-generated commands and consumer-generated events use the same correlation ID and point their causation ID at the message that caused them. When the saga confirms or cancels an Order, that metadata is staged with the domain event in Ordering's outbox transaction.

## Processing and recovery

Each consumer stores a durable `(consumer_name, event_id)` idempotency key. Inventory and Shipping commit that key, their local side effect, and their resulting event in one SQLite transaction. Notification records, topic publication, and fanout also commit together. Payment uses its PostgreSQL `processed_messages` unique constraint and provider idempotency key. Ordering transitions use its aggregate and UnitOfWork; a repeated transition is safe.

Queue consumers wait 1 second after the first failure and 2 seconds after the second, then send the message to its dedicated DLQ after the third failed receive by default. A worker holds a short queue lease; a restarted worker reclaims an expired lease. Outbox publishers use PostgreSQL `SKIP LOCKED`, keep publication state in their owning service database, and stop retrying a row after eight attempts. Publishing is at least once: the bus deduplicates by event ID to cover a publish-success/mark-published crash window.

Redrive moves a DLQ message back to its source queue with the same event ID and resets its receive count. Processed-message records remain in place, so a redrive cannot repeat a completed local side effect. Redrive a message only after addressing its cause; a poison message will return to the DLQ.

The persisted saga has deadlines for payment, inventory, and shipping steps. The worker detects expired deadlines. Payment timeout cancels the Order; inventory timeout requests a refund; shipping timeout requests inventory release, followed by refund and cancellation. A late PaymentAuthorized event after timeout also triggers a refund.

## Start the local stack

From the repository root:

~~~sh
cp backend/.env.example backend/.env
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
~~~

Windows PowerShell:

~~~powershell
Copy-Item backend/.env.example backend/.env
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
~~~

The Ordering API listens on port 8000, Payment on 8001, and the local workflow controls on 8020. Check the resources and readiness:

~~~sh
curl --fail http://127.0.0.1:8020/health/ready
curl --fail http://127.0.0.1:8020/resources
~~~

~~~powershell
(Invoke-WebRequest -Uri http://127.0.0.1:8020/health/ready).StatusCode
Invoke-RestMethod -Uri http://127.0.0.1:8020/resources
~~~

## Exercise the workflow

Create an order, add the configured development catalog product, set an optional failure control, then submit. Set the control after creating the order and before submitting it.

~~~sh
ORDER=$(curl --silent --fail -H 'Content-Type: application/json' -d '{"customer_id":"11111111-1111-4111-8111-111111111111","currency":"USD","shipping_address":{"recipient_name":"Ada Lovelace","line1":"1 Main Street","city":"London","postal_code":"SW1A 1AA","country_code":"GB"}}' http://127.0.0.1:8000/api/v1/orders | python -c 'import json,sys; print(json.load(sys.stdin)["order_id"])')
curl --fail -H 'Content-Type: application/json' -d '{"product_id":"00000000-0000-4000-8000-000000000001","quantity":2}' "http://127.0.0.1:8000/api/v1/orders/$ORDER/items"
curl --fail -X POST "http://127.0.0.1:8000/api/v1/orders/$ORDER/submit"
~~~

PowerShell:

~~~powershell
$body = '{"customer_id":"11111111-1111-4111-8111-111111111111","currency":"USD","shipping_address":{"recipient_name":"Ada Lovelace","line1":"1 Main Street","city":"London","postal_code":"SW1A 1AA","country_code":"GB"}}'
$order = Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/orders -Method Post -ContentType 'application/json' -Body $body
$orderId = $order.order_id
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/orders/$orderId/items" -Method Post -ContentType 'application/json' -Body '{"product_id":"00000000-0000-4000-8000-000000000001","quantity":2}'
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/orders/$orderId/submit" -Method Post
~~~

Set a failure control before submitting:

~~~sh
curl --fail -H 'Content-Type: application/json' -d '{"scenario":"reject"}' "http://127.0.0.1:8020/dev/payment/$ORDER"
curl --fail -H 'Content-Type: application/json' -d '{"scenario":"fail"}' "http://127.0.0.1:8020/dev/inventory/$ORDER"
curl --fail -H 'Content-Type: application/json' -d '{"scenario":"fail"}' "http://127.0.0.1:8020/dev/shipping/$ORDER"
~~~

PowerShell uses the same JSON bodies with `Invoke-RestMethod -Method Post -ContentType 'application/json' -Body ...`. Choose one scenario per Order. `reject` cancels after Payment rejection; Inventory `fail` causes refund then cancellation; Shipping `fail` causes inventory release, refund, then cancellation. The default path authorizes, reserves, creates a shipment, confirms the Order, and fans the confirmation event out to the email and audit queues. Notification queues are local sinks; no email is sent.

Inspect an Order saga, a queue, or a DLQ:

~~~sh
curl --fail "http://127.0.0.1:8020/sagas/$ORDER"
curl --fail http://127.0.0.1:8020/queues/payment-dlq
~~~

For a schema-invalid poison event, call `POST /dev/invalid-event`; after its bounded retries it appears in `payment-dlq`. Redrive it with:

~~~sh
curl --fail -X POST http://127.0.0.1:8020/dlq/payment-dlq/redrive
~~~

Development controls require an OIDC access token with the `operations:redrive` scope and should only be enabled in a local environment. Payment and Ordering internal callback routes require the local shared workflow token and should not be published as public production endpoints.

## Validation

Run all local event flow tests in a disposable test container:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --build --rm workflow-test
~~~

Run the non-PostgreSQL Ordering and Payment suites as well:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm ordering python -m pytest
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pyproject.toml
~~~

PowerShell uses the same Docker commands. The workflow tests require no network or database server: they use a temporary SQLite file and in-memory HTTP service boundaries.

## Limitations

- The local bus, queue leases, DLQs, and saga store use one SQLite file and are intended for single-host development. They do not reproduce AWS service guarantees or throughput.
- Inventory and Shipping are local simulated consumers, not independently deployed services and not backed by stock/fulfillment databases.
- Notification fanout records local email/audit queue deliveries; there is no SMTP, SNS service, or customer notification provider.
- The internal callback token is a development boundary, not a full identity or authorization design.
- There is no frontend, AWS deployment, Kubernetes, CI/CD, or cloud observability in this phase.
