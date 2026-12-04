PYTHON ?= python
COMPOSE_FILE := infrastructure/docker/docker-compose.yml

.PHONY: install install-payment install-all run run-payment test test-domain test-application test-postgres test-payment test-payment-postgres lint lint-payment type-check type-check-payment migrate openapi docker-up docker-down docker-test-postgres docker-test-payment docker-test-payment-postgres docker-openapi

install:
	$(PYTHON) -m pip install -e "./backend[dev]"

install-payment:
	$(PYTHON) -m pip install -e "./payment[dev]"

install-all: install install-payment

run:
	$(PYTHON) backend/manage.py runserver

run-payment:
	cd payment && $(PYTHON) -m payment_service.infrastructure.persistence.initialize && $(PYTHON) -m uvicorn payment_service.main:app --reload --port 8001

test:
	$(PYTHON) -m pytest backend

test-payment:
	$(PYTHON) -m pytest -c payment/pyproject.toml payment/tests

test-payment-postgres:
	$(PYTHON) -m pytest -c payment/pytest-postgres.ini payment/tests

test-domain:
	$(PYTHON) -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests

test-application:
	$(PYTHON) -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests

test-postgres:
	$(PYTHON) -m pytest -c backend/pytest-postgres.ini

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend

lint-payment:
	$(PYTHON) -m ruff check payment
	$(PYTHON) -m ruff format --check payment

type-check:
	$(PYTHON) -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py

type-check-payment:
	$(PYTHON) -m mypy --config-file payment/pyproject.toml payment/payment_service

migrate:
	$(PYTHON) backend/manage.py migrate

openapi:
	$(PYTHON) backend/manage.py spectacular --file docs/api/openapi.yaml --validate

docker-up:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) up --build

docker-down:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) down

docker-test-postgres:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) run --rm ordering python -m pytest -c pytest-postgres.ini

docker-test-payment:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) run --rm payment python -m pytest -c pyproject.toml

docker-test-payment-postgres:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) run --rm payment python -m pytest -c pytest-postgres.ini

docker-openapi:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) exec -T ordering python manage.py spectacular --file /tmp/quickship-openapi.yaml --validate
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) cp ordering:/tmp/quickship-openapi.yaml docs/api/openapi.yaml
