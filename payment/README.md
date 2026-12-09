# QuickShip Payment service

Payment is an independently deployable Python 3.12 service. It owns its domain model, application handlers, FastAPI API, SQLAlchemy adapters, PostgreSQL database, container, and tests. It does not import Django or access Ordering persistence.

## Prerequisites and environment

For local Python development, install Python 3.12 and PostgreSQL 16. Copy the sample settings:

~~~sh
cp payment/.env.example payment/.env
python3.12 -m venv .venv-payment
source .venv-payment/bin/activate
python -m pip install -e "./payment[dev]"
~~~

Windows PowerShell:

~~~powershell
Copy-Item payment/.env.example payment/.env
py -3.12 -m venv .venv-payment
.\.venv-payment\Scripts\Activate.ps1
python -m pip install -e "./payment[dev]"
~~~

The example database URL targets the Payment PostgreSQL container published by Compose on port 5433. For host-based development, start the stack with docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d payment-db keycloak. Payment API endpoints require OIDC bearer tokens with `orders:read`; the refund endpoint also requires `payments:refund` and a nonblank JSON reason. The Payment database credentials and volume are separate from Ordering.

## Start Payment

From the repository root, initialize the Payment-owned tables and run the API:

~~~sh
python -m payment_service.infrastructure.persistence.initialize
python -m uvicorn payment_service.main:app --reload --port 8001
~~~

The editable install makes the package importable from the repository root. The Payment adapter reads payment/.env for host-based startup.

The main Compose workflow builds and starts Ordering, Ordering PostgreSQL, Payment, and Payment PostgreSQL:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build
~~~

Payment listens on http://127.0.0.1:8001. Its API docs are at /api/v1/docs, and OpenAPI is at /api/v1/openapi.json. Health checks are available at /health/live and /health/ready.

## API

| Method | Path | Result |
| --- | --- | --- |
| GET | /api/v1/payments/{payment_id} | Return the Payment read model; requires `orders:read`. |
| POST | /api/v1/payments/{payment_id}/refund | Refund an authorized payment; requires `payments:refund` and a nonblank reason. |

Amounts are returned as decimal strings, for example { "amount": "29.95", "currency": "USD" }. Provider and refund references are not exposed by the API. API errors use Problem Details and include correlation_id; every response includes X-Correlation-ID. A successful refund audit record stores the authenticated actor subject and caller reason with the Payment/outgoing-event transaction.

## OrderSubmitted consumer contract

The consumer-facing application entry point is ProcessOrderSubmitted.handle(OrderSubmittedMessage(...)). The local workflow adapter calls the internal `/internal/events` endpoint, which maps the versioned envelope into that application DTO. The Payment API and Payment outbox publisher remain separate processes and only access Payment-owned persistence.

The stable provider authorization key is derived from the Order UUID. processed_messages deduplicates (consumer_name, event_id), and its row, the resulting Payment write, and all outgoing event rows commit in one local PostgreSQL transaction. The database uniqueness constraint also prevents more than one Payment for an Order. Provider calls are idempotent so a timeout followed by message redelivery cannot create a second authorization.

The transactional outgoing-event table stores PaymentAuthorized, PaymentRejected, and PaymentRefunded events with UUID event metadata, decimal-string amounts, and publication retry state. A separate publisher forwards those records to the local bus using event IDs for deduplication.

## Fake provider scenarios

FakePaymentProvider supports approve, reject, timeout, temporary_failure, and duplicate_idempotency_key scenarios. Tests configure deterministic per-Order outcome sequences. Timeout simulates an authorization accepted by the provider whose response was lost; retry with the same key returns the cached reference. Temporary failure does not create a provider operation and can be retried. Reusing a key and amount returns the original result; reusing it with a different amount raises an idempotency conflict.

The local container defaults to PAYMENT_PROVIDER_SCENARIO=approve. Workflow development controls can inject approve or reject for an Order; tests can inject the full provider scenario sequence. The fake provider is not a production payment integration.

## Tests and validation

Run isolated service tests:

~~~sh
python -m pytest -c payment/pyproject.toml payment/tests
python -m ruff check payment
python -m ruff format --check payment
~~~

Run PostgreSQL integration tests through Compose:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pytest-postgres.ini
~~~

The PostgreSQL integration tests require the Payment database. They check independent database ownership, duplicate event processing, and rollback of Payment, processed-message, and outgoing-event writes.

## Known limitations

- The fake provider is deterministic test infrastructure; no real provider SDK or secrets are configured.
- The local workflow adapter, not the Payment service, owns message queues and saga progression.
- Schema creation currently uses SQLAlchemy metadata at startup. Versioned schema migrations are deferred.
- Refund and authorization provider operations are not distributed transactions. Provider idempotency keys protect retries around local database failures.
- The internal workflow routes use a shared local token and are not a production authentication design.
- Real AWS deployment, cloud queue policy, and operational telemetry are deferred.
