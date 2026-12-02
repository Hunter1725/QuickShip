PYTHON ?= python
COMPOSE_FILE := infrastructure/docker/docker-compose.yml

.PHONY: install run test test-domain test-application test-postgres lint type-check migrate docker-up docker-down docker-test-postgres

install:
	$(PYTHON) -m pip install -e "./backend[dev]"

run:
	$(PYTHON) backend/manage.py runserver

test:
	$(PYTHON) -m pytest backend

test-domain:
	$(PYTHON) -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests

test-application:
	$(PYTHON) -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests

test-postgres:
	$(PYTHON) -m pytest -c backend/pytest-postgres.ini backend/quickship/ordering/infrastructure/tests

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend

type-check:
	$(PYTHON) -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py

migrate:
	$(PYTHON) backend/manage.py migrate

docker-up:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) up --build

docker-down:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) down

docker-test-postgres:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) run --rm backend python -m pytest -c pytest-postgres.ini quickship/ordering/infrastructure/tests
