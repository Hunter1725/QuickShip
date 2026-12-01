# QuickShip

QuickShip is a phased learning project for a resilient order fulfillment platform. This repository currently contains **Phase 1 only**: a Django backend foundation, local PostgreSQL development setup, health endpoints, and code-quality tooling. It has no order or other business-domain implementation.

## Prerequisites

- Python 3.12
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
python -m ruff check backend
python -m ruff format --check backend
python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/shared backend/manage.py
```

The Makefile exposes the complete command set below. On systems with GNU Make, run `make <target>` from the repository root. PowerShell alternatives are provided in the command reference table.

| Target | Linux/macOS and Windows PowerShell |
| --- | --- |
| `install` | `python -m pip install -e "./backend[dev]"` |
| `run` | `python backend/manage.py runserver` |
| `test` | `python -m pytest backend` |
| `lint` | `python -m ruff check backend` then `python -m ruff format --check backend` |
| `type-check` | `python -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/shared backend/manage.py` |
| `migrate` | `python backend/manage.py migrate` |
| `docker-up` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build` |
| `docker-down` | `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down` |

To verify the Compose database integration, start the stack:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml exec backend python manage.py check
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
```

Expected results: Django's check reports no issues and both endpoints return 200. The pytest suite verifies that readiness returns 503 when the database connection fails. In Windows PowerShell, use the same Docker and Django commands. Replace each `curl --fail URL` with `(Invoke-WebRequest -Uri URL -Method Get).StatusCode`.

## Troubleshooting

- **`could not connect to server`**: Ensure PostgreSQL is running, the host and port in `DATABASE_URL` are correct, and credentials match. For Compose, check `docker compose -f infrastructure/docker/docker-compose.yml ps` and the database logs.
- **Compose reports `backend/.env` is missing**: Copy `backend/.env.example` to `backend/.env` before starting Compose. The Compose command also reads it for database credentials.
- **The backend container exits during startup**: Inspect `docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml logs backend db`. The backend waits for PostgreSQL health and applies migrations before serving requests.
- **PowerShell blocks virtual environment activation**: Use `py -3.12 -m venv .venv` and invoke `\.venv\Scripts\python.exe` directly, or adjust the execution policy for the current user according to your environment policy.
- **`python` is not Python 3.12**: Check `python --version` (or `py -3.12 --version` on Windows), then create the environment with the explicit Python 3.12 interpreter.

## Phase 1 scope

This phase includes split Django settings (`base`, `local`, and `test`), environment-based configuration, a minimal liveness and database-readiness endpoint, PostgreSQL 16 Compose configuration, pytest tests, Ruff, and mypy with django-stubs. Payments, orders, inventory, shipping, events, Redis, cloud infrastructure, frontend, CI/CD, and Kubernetes are deferred to later phases.
