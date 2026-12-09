# QuickShip

QuickShip is a phased learning project for a resilient order fulfillment platform. The Ordering Django API and independently deployable Payment FastAPI service each own a PostgreSQL database. Phase 7 adds a replaceable local messaging adapter with durable queues, dead-letter queues, Inventory and Shipping simulations, notifications, and a persisted Order saga. AWS deployment remains deferred.

## Prerequisites

- Python 3.12
- Node.js 22
- PostgreSQL 16 (for host-based startup and integration tests)
- Docker Engine with Docker Compose v2 (for the container workflow)
- `make` (optional; the same commands are provided for PowerShell)

## Environment setup

From the repository root, create the backend environment file:

### Linux/macOS

```sh
cp backend/.env.example backend/.env
cp payment/.env.example payment/.env
cp frontend/.env.example frontend/.env
python3.12 -m venv .venv
source .venv/bin/activate
```

### Windows PowerShell

```powershell
Copy-Item backend/.env.example backend/.env
Copy-Item payment/.env.example payment/.env
Copy-Item frontend/.env.example frontend/.env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the backend and development tools:

```sh
python -m pip install --upgrade pip
python -m pip install -e "./security[dev]"
python -m pip install -e "./backend[dev]"
python -m pip install -e "./payment[dev]"
python -m pip install -e "./workflow[dev]"
```

On Windows, use the same pip commands after activating the virtual environment. The committed `.env.example` files contain placeholders only. The ignored `backend/.env` stores local-only database passwords, the Django signing key, a generated workflow service token, and local Keycloak bootstrap/demo passwords. Never commit `.env` files.

The Ordering development environment uses PostgreSQL on its private Compose network. Payment has a separate PostgreSQL database, published on host port 5433 for local Payment development. Service-specific environment settings are documented in `backend/.env.example` and `payment/.env.example`.

For Phase 11 dashboards, make sure `backend/.env` contains a locally chosen `GRAFANA_ADMIN_PASSWORD` (the value from a fresh `.env.example` is a placeholder and should be replaced).

## Local startup

Start PostgreSQL and Redis locally, then run migrations and Django from the repository root:

```sh
python backend/manage.py migrate
python backend/manage.py runserver
```

For the Compose-backed dependencies, run `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up -d ordering-db redis` first. PowerShell commands are identical after activating the environment. Django loads `backend/.env`; the local settings module is selected automatically by `manage.py`.

The health endpoints are:

- `GET http://127.0.0.1:8000/health/live` — confirms the application process responds.
- `GET http://127.0.0.1:8000/health/ready` — runs `SELECT 1` against the configured database and returns 503 if the database is unavailable.

The migrations create the `orders`, `order_items`, and `outbox_messages` tables. The PostgreSQL UnitOfWork writes an aggregate and its outbox events in the same transaction.

## Docker startup

Compose starts Keycloak, the React frontend, Ordering and Payment with their separate PostgreSQL 16 databases, Redis, outbox publishers, and the local workflow adapter. Keycloak imports a local-only realm that uses Authorization Code with PKCE. Only each service can reach its own database; the workflow adapter can call service APIs but cannot reach either database. API, publisher, and workflow containers run as non-root users. Credentials are supplied at runtime from the ignored environment file and are not copied into images.

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build
~~~

The command is the same in Windows PowerShell. Ordering is available on port 8000 and Payment on port 8001. Their PostgreSQL containers pass pg_isready checks before the APIs start. Payment PostgreSQL also publishes port 5433 for host-based service development.

The frontend is available at `http://127.0.0.1:5173`; local Keycloak is at `http://127.0.0.1:8081`. Sign in as `quickship-operator`; use the `QUICKSHIP_DEMO_PASSWORD` value in your ignored `backend/.env`. The local account has all four development permissions so the saga controls can be tried. Nginx forwards same-origin API requests, and the browser uses a public OIDC client without a client secret. The browser never receives the internal workflow token.

Phase 11 also starts Prometheus, Grafana, and Jaeger. Set a local `GRAFANA_ADMIN_PASSWORD` in `backend/.env` before Compose startup. Open Prometheus at `http://localhost:9090`, Grafana at `http://localhost:3000`, and Jaeger at `http://localhost:16686`. The provisioning dashboard and alert rules are under `infrastructure/observability`. Follow [docs/operations/tracing-an-order.md](docs/operations/tracing-an-order.md) to search the event flow by correlation ID.

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down
~~~

The data volumes are quickship-postgres-data, quickship-payment-postgres-data, quickship-local-workflow-data, and quickship-keycloak-data. They remain after down. To remove local data, add --volumes to the Compose down command.

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down --volumes
~~~

This command is also valid in Windows PowerShell.

## Redis read cache and performance evidence

Ordering caches only the single-order GET read model using the Redis key `order:v1:{order_id}` with a 60-second TTL. A successful Ordering UnitOfWork invalidates changed Order keys after PostgreSQL commits. Redis is best effort: cache connection errors fall through to PostgreSQL, and cache entries never become the system of record. Order list responses are not cached. The local test settings use Django's in-memory cache and do not require Redis.

The Phase 9 load harness and captured runs are under [performance](performance/README.md). It records the uncached baseline before the cache change and reruns the same 50/20/20/10 traffic profile after the change. Start the local stack with the performance overlay, then run:

Linux/macOS:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml -f performance/compose.yml up --build -d
./performance/run.sh improved
```

Windows PowerShell:

```powershell
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml -f performance/compose.yml up --build -d
powershell.exe -NoProfile -ExecutionPolicy Bypass -File performance/run.ps1 -RunName improved
```

The runner saves raw k6 output, a summary, environment and dataset snapshots, database query and connection samples, container CPU and memory, and local queue depth and oldest-message age under `performance/improved-results/<run-id>/`. See [performance/analysis.md](performance/analysis.md) for the recorded comparison and known measurement limits.

## Test and quality commands

From the repository root, these commands work after installing the development dependencies:

```sh
python -m pytest backend
python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests
python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests
python -m pytest -c backend/pytest-postgres.ini
python -m pytest -c workflow/pyproject.toml workflow/tests
python -m pytest -c payment/pyproject.toml payment/tests
python -m pytest security/tests
python -m ruff check backend
python -m ruff format --check backend
python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py
```

The standard `pytest backend` run uses isolated test settings and excludes the PostgreSQL integration filename pattern. PostgreSQL integration tests use `pytest-postgres.ini`; they require a PostgreSQL database user allowed to create a test database. The Compose test target runs them inside the Docker network.

Run the local workflow tests without a database or network using `make docker-test-workflow` (or the Docker Compose command below). Those tests exercise the full happy path, all three compensation paths, duplicate delivery, bounded retries and DLQ redrive, worker restart, and saga timeout using in-memory HTTP service boundaries and a temporary SQLite store.

The Makefile exposes the command set below. On systems with GNU Make, run `make <target>` from the repository root. The listed commands also work in Windows PowerShell after environment setup.

| Target | Linux/macOS and Windows PowerShell |
| --- | --- |
| `install` | `python -m pip install -e "./backend[dev]"` |
| `install-payment` | `python -m pip install -e "./payment[dev]"` |
| `install-workflow` | `python -m pip install -e "./workflow[dev]"` |
| `install-all` | Installs the shared security package and all Python services |
| `run` | `python backend/manage.py runserver` |
| `run-payment` | Initializes Payment tables and starts Uvicorn on port 8001 |
| `test` | `python -m pytest backend` |
| `test-payment` | `python -m pytest -c payment/pyproject.toml payment/tests` |
| `test-payment-postgres` | `python -m pytest -c payment/pytest-postgres.ini payment/tests` |
| `test-workflow` | `python -m pytest workflow/tests` |
| `test-domain` | `python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests` |
| `test-application` | `python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests` |
| `test-postgres` | `python -m pytest -c backend/pytest-postgres.ini` (requires local PostgreSQL) |
| `lint` | `python -m ruff check backend` then `python -m ruff format --check backend` |
| `lint-payment` | Ruff lint and format checks for Payment |
| `lint-workflow` | Ruff lint and format checks for the local adapter |
| `type-check` | `python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py` |
| `type-check-payment` | `python -m mypy --config-file payment/pyproject.toml payment/payment_service` |
| `migrate` | `python backend/manage.py migrate` |
| `openapi` | `python backend/manage.py spectacular --file docs/api/openapi.yaml --validate` |
| `docker-up` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build` |
| `docker-down` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down` |
| `docker-test-postgres` | Runs Ordering PostgreSQL integration tests in its container |
| `docker-test-payment` | Runs Payment tests in the Payment container and database |
| `docker-test-payment-postgres` | Runs Payment PostgreSQL integration tests in its container |
| `docker-test-workflow` | Runs isolated end-to-end workflow tests in a one-off container |
| `docker-openapi` | Generate the schema from a running backend and copy it to `docs/api/openapi.yaml` |

## Authentication and security

Ordering, Payment, and workflow operations validate signed OIDC access tokens before serving protected routes. The API validates the configured issuer, API audience, expiry and RS256 signature against the provider JWKS, then enforces the route scope. Local Keycloak emits the permissions as realm role claims; enterprise providers can emit OAuth `scope` or `scp` claims. Set `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URL` for Cognito or another provider. Cognito access tokens without `aud` use the configured audience matched against `client_id`.

`payments:refund` and `operations:redrive` are privileged scopes. Both operations require a nonblank reason and write the actor subject and reason to a service-owned audit table. Payment API responses omit provider and refund references. QuickShip does not collect or store PAN or CVV. `quickship_security.secrets.SecretsProvider` is the secret-source port; local development uses environment variables. The AWS Secrets Manager/Parameter Store adapter remains for the AWS phase.

See [the STRIDE threat model](docs/security/threat-model.md), [security controls](docs/security/security-controls.md), and [security test guide](docs/security/security-testing.md). Run the automated checks with `make install-security-tools` followed by the `security-*` targets. Equivalent commands and Windows notes are listed in the test guide. These are local checks only; CI/CD is deferred.

To verify the Compose database integration, start the stack:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml exec ordering python manage.py check
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
curl --fail http://127.0.0.1:8001/health/ready
```

Expected results: Django's check reports no issues, Ordering liveness and readiness return 200, Payment readiness returns 200, and the local messaging adapter responds on port 8020. The Ordering pytest suite verifies that readiness returns 503 when its database connection fails. In Windows PowerShell, use the same Docker and Django commands. Replace each `curl --fail URL` with `(Invoke-WebRequest -Uri URL -Method Get).StatusCode`.

## Local event workflow

The local adapter exposes an EventBridge-like bus, durable SQS-like queues and DLQs, and an SNS-like notification topic. It runs the Order saga and local Inventory, Shipping, and Notification consumers. It is intentionally isolated from AWS SDKs so the transport can be replaced in the AWS phase. See [docs/event-driven-workflow.md](docs/event-driven-workflow.md) for resource names, failure controls, queue redrive, and end-to-end examples.

Run the complete local workflow suite:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --build --rm workflow-test
~~~

The same command runs in PowerShell. `GET http://127.0.0.1:8020/resources` lists the local bus, queues, DLQs, topic, and subscriptions. Development controls are available under `/dev`; they are intended for local use only.

## Frontend application

The React, TypeScript, Vite, and Material UI app provides the Order board, draft creation and editing, submission, draft cancellation, payment status, a live processing timeline, failure explanations, and local-only failure scenario controls. It is available at `http://127.0.0.1:5173` when Compose is running. See [frontend/README.md](frontend/README.md) for host development, component tests, and Playwright browser flows.

Run the browser-level happy path, payment rejection, and inventory-compensation flows against the local stack:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml --profile test run --build --rm frontend-e2e
~~~

The command works the same in Windows PowerShell. The frontend’s public `VITE_*` variables are URL paths and feature flags only; no secrets are placed in browser bundles. API requests use same-origin proxies, avoiding a browser CORS dependency.

Run PostgreSQL integration tests in the Compose network without publishing the database port:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm ordering python -m pytest -c pytest-postgres.ini
```

Compose starts Ordering PostgreSQL if needed and waits for its health check. Django creates a temporary test database, runs the persistence tests, then removes the one-off Ordering container. This command works the same in PowerShell.

Run Payment unit and API tests with:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pyproject.toml
~~~

Run Payment PostgreSQL ownership and transaction tests with:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pytest-postgres.ini
~~~

## Troubleshooting

- **`could not connect to server`**: Ensure PostgreSQL is running, the host and port in `DATABASE_URL` are correct, and credentials match. For Compose, check `docker compose -f infrastructure/docker/docker-compose.yml ps` and the database logs.
- **Compose reports `backend/.env` is missing**: Copy `backend/.env.example` to `backend/.env` before starting Compose. The Compose command also reads it for database credentials.
- **An API container exits during startup**: Inspect `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml logs ordering ordering-db payment payment-db`. Each API waits for its own PostgreSQL health check.
- **PowerShell blocks virtual environment activation**: Use `py -3.12 -m venv .venv` and invoke `\.venv\Scripts\python.exe` directly, or adjust the execution policy for the current user according to your environment policy.
- **`python` is not Python 3.12**: Check `python --version` (or `py -3.12 --version` on Windows), then create the environment with the explicit Python 3.12 interpreter.
- **PostgreSQL tests cannot create a test database**: Ensure the configured user has `CREATEDB` permission. The local Compose `POSTGRES_USER` has that permission.
- **Host PostgreSQL tests cannot connect to Compose**: Compose keeps PostgreSQL on its private network. Run `make docker-test-postgres` or the equivalent Compose `run` command.

## Domain documentation

- [Domain model](docs/domain-model.md)
- [Ubiquitous language](docs/ubiquitous-language.md)
- [Context map](docs/context-map.md)
- [ADR-001: Order as aggregate root](docs/adr/ADR-001-use-order-as-aggregate-root.md)
- [Database design](docs/database-design.md)
- [ADR-002: Transactional outbox](docs/adr/ADR-002-transactional-outbox.md)
- [Ordering API](docs/api/ordering-api.md)
- [Payment service](payment/README.md)

## Current implementation scope

Phase 1 provides split Django settings (`base`, `local`, and `test`), environment-based configuration, liveness and database-readiness endpoints, PostgreSQL 16 Compose configuration, pytest, Ruff, and mypy with django-stubs. Phase 2 adds the Ordering aggregate and pure domain tests. Phase 3 adds Ordering application handlers, immutable commands and queries, ports, explicit read DTOs, and in-memory tests.

Phase 4 adds relational Django persistence for Orders and items, PostgreSQL optimistic locking, a PostgreSQL UnitOfWork, and atomic outbox storage with PostgreSQL-only integration tests. No event publisher, retry worker, or dead-letter queue is included yet.

Phase 5 adds the Ordering REST API, Problem Details errors, correlation IDs, and OpenAPI with Swagger UI.

Phase 6 adds the Payment domain, application use cases, fake provider, independent PostgreSQL persistence and outgoing-event store, idempotent OrderSubmitted consumer handler, and FastAPI endpoints. The Payment and Ordering databases are isolated by separate Compose networks. No EventBridge, SQS, SNS, frontend, AWS deployment, or CI/CD is included.

Phase 7 adds the replaceable local event bus, durable queues and DLQs, idempotent consumers, bounded retry/redrive, saga persistence and compensation, and local Inventory, Shipping, and Notification simulations.

Phase 8 adds the separate responsive frontend, aligned typed API client, Order list query, Payment-by-Order read query, processing timeline, Payment status and failure explanations, and browser-level local fulfillment flows. AWS deployment, CI/CD, and Kubernetes remain deferred.

Phase 9 records repeatable load-test evidence and adds a Redis read-through cache for Order read models with PostgreSQL fallback.

Phase 10 adds OIDC Authorization Code with PKCE for the browser, signed JWT validation and scopes across APIs, actor-attributed security audits, required refund/redrive reasons, secret/token log redaction, and local security checks. Keycloak is the local identity provider; production issuer settings can target Cognito or an enterprise IdP. AWS deployment, Kubernetes, and CI/CD remain deferred.

## Security documentation

- [STRIDE threat model](docs/security/threat-model.md)
- [Security controls](docs/security/security-controls.md)
- [Security testing](docs/security/security-testing.md)
