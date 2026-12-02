# QuickShip

QuickShip is a phased learning project for a resilient order fulfillment platform. This repository contains the Django backend foundation, the pure Python Ordering domain and application layer, Phase 4's PostgreSQL persistence and transactional outbox, and Phase 5's versioned Ordering API. Payment, inventory, shipment execution, event publication, and deployment infrastructure remain deferred.

## Prerequisites

- Python 3.12
- PostgreSQL 16 (for host-based startup and integration tests)
- Docker Engine with Docker Compose v2 (for the container workflow)
- `make` (optional; the same commands are provided for PowerShell)

## Environment setup

From the repository root, create the backend environment file:

### Linux/macOS

```sh
cp backend/.env.example backend/.env
python3.12 -m venv .venv
source .venv/bin/activate
```

### Windows PowerShell

```powershell
Copy-Item backend/.env.example backend/.env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the backend and development tools:

```sh
python -m pip install --upgrade pip
python -m pip install -e "./backend[dev]"
```

On Windows, use the same pip commands after activating the virtual environment.

The example environment uses a local PostgreSQL database at `127.0.0.1:5432`. For running Django directly on the host, use a local PostgreSQL 16 instance with the credentials in `backend/.env`. In the Compose workflow, PostgreSQL is available to the backend container on the internal Docker network and is not published to the host.

## Local startup

Start PostgreSQL locally, then run migrations and Django from the repository root:

```sh
python backend/manage.py migrate
python backend/manage.py runserver
```

PowerShell commands are identical after activating the environment. Django loads `backend/.env`; the local settings module is selected automatically by `manage.py`.

The health endpoints are:

- `GET http://127.0.0.1:8000/health/live` — confirms the application process responds.
- `GET http://127.0.0.1:8000/health/ready` — runs `SELECT 1` against the configured database and returns 503 if the database is unavailable.

The migrations create the `orders`, `order_items`, and `outbox_messages` tables. The PostgreSQL UnitOfWork writes an aggregate and its outbox events in the same transaction.

## Docker startup

The backend container applies Django migrations on startup and runs the development server as a non-root user. PostgreSQL 16 must pass its `pg_isready` health check before the backend starts.

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build
```

The same command works in Windows PowerShell. Open `http://127.0.0.1:8000/health/live` or `http://127.0.0.1:8000/health/ready` to verify the service. Stop and remove the containers with:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down
```

The PostgreSQL data volume is named `quickship-postgres-data` and remains after `down`. To remove it and its database contents, run `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down --volumes`.

## Test and quality commands

From the repository root, these commands work after installing the development dependencies:

```sh
python -m pytest backend
python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests
python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests
python -m pytest -c backend/pytest-postgres.ini
python -m ruff check backend
python -m ruff format --check backend
python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py
```

The standard `pytest backend` run uses isolated test settings and excludes the PostgreSQL integration filename pattern. PostgreSQL integration tests use `pytest-postgres.ini`; they require a PostgreSQL database user allowed to create a test database. The Compose test target runs them inside the Docker network.

The Makefile exposes the command set below. On systems with GNU Make, run `make <target>` from the repository root. The listed commands also work in Windows PowerShell after environment setup.

| Target | Linux/macOS and Windows PowerShell |
| --- | --- |
| `install` | `python -m pip install -e "./backend[dev]"` |
| `run` | `python backend/manage.py runserver` |
| `test` | `python -m pytest backend` |
| `test-domain` | `python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests` |
| `test-application` | `python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests` |
| `test-postgres` | `python -m pytest -c backend/pytest-postgres.ini` (requires local PostgreSQL) |
| `lint` | `python -m ruff check backend` then `python -m ruff format --check backend` |
| `type-check` | `python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py` |
| `migrate` | `python backend/manage.py migrate` |
| `openapi` | `python backend/manage.py spectacular --file docs/api/openapi.yaml --validate` |
| `docker-up` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build` |
| `docker-down` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down` |
| `docker-test-postgres` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm backend python -m pytest -c pytest-postgres.ini` |
| `docker-openapi` | Generate the schema from a running backend and copy it to `docs/api/openapi.yaml` |

To verify the Compose database integration, start the stack:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml exec backend python manage.py check
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
```

Expected results: Django's check reports no issues and both endpoints return 200. The pytest suite verifies that readiness returns 503 when the database connection fails. In Windows PowerShell, use the same Docker and Django commands. Replace each `curl --fail URL` with `(Invoke-WebRequest -Uri URL -Method Get).StatusCode`.

Run PostgreSQL integration tests in the Compose network without publishing the database port:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm backend python -m pytest -c pytest-postgres.ini
```

Compose starts PostgreSQL if needed and waits for its health check. Django creates a temporary test database, runs the persistence tests, then removes the one-off backend container. This command works the same in PowerShell.

## Troubleshooting

- **`could not connect to server`**: Ensure PostgreSQL is running, the host and port in `DATABASE_URL` are correct, and credentials match. For Compose, check `docker compose -f infrastructure/docker/docker-compose.yml ps` and the database logs.
- **Compose reports `backend/.env` is missing**: Copy `backend/.env.example` to `backend/.env` before starting Compose. The Compose command also reads it for database credentials.
- **The backend container exits during startup**: Inspect `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml logs backend db`. The backend waits for PostgreSQL health and applies migrations before serving requests.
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

## Current implementation scope

Phase 1 provides split Django settings (`base`, `local`, and `test`), environment-based configuration, liveness and database-readiness endpoints, PostgreSQL 16 Compose configuration, pytest, Ruff, and mypy with django-stubs. Phase 2 adds the Ordering aggregate and pure domain tests. Phase 3 adds Ordering application handlers, immutable commands and queries, ports, explicit read DTOs, and in-memory tests. REST endpoints, outbox publication, Payment, Redis, cloud infrastructure, frontend, CI/CD, and Kubernetes are deferred.

Phase 4 adds relational Django persistence for Orders and items, PostgreSQL optimistic locking, a PostgreSQL UnitOfWork, and atomic outbox storage with PostgreSQL-only integration tests. No event publisher, retry worker, or dead-letter queue is included yet.

Phase 5 adds the REST API, Problem Details errors, correlation IDs, and OpenAPI with Swagger UI. Development anonymous access is guarded by debug settings; production authentication and authorization are deferred to the security phase.
