PYTHON ?= python
COMPOSE_FILE := infrastructure/docker/docker-compose.yml

.PHONY: install install-payment install-workflow install-security install-security-tools install-all run run-payment run-workflow test test-domain test-application test-postgres test-payment test-payment-postgres test-workflow test-security lint lint-payment lint-workflow lint-security type-check type-check-payment type-check-workflow migrate openapi docker-up docker-down docker-test-postgres docker-test-payment docker-test-payment-postgres docker-test-workflow docker-openapi observability-validate security-bandit security-semgrep security-pip-audit security-trivy-fs security-trivy-images security-gitleaks security-zap

install: install-security
	$(PYTHON) -m pip install -e "./backend[dev]"

install-security:
	$(PYTHON) -m pip install -e "./security[dev]"

install-payment: install-security
	$(PYTHON) -m pip install -e "./payment[dev]"

install-workflow: install-security
	$(PYTHON) -m pip install -e "./workflow[dev]"

install-all: install install-payment install-workflow

test-security:
	$(PYTHON) -m pytest security/tests

install-security-tools:
	$(PYTHON) -m pip install -r security/requirements-tools.txt

security-bandit:
	bandit -r backend/quickship backend/shared payment/payment_service workflow/local_workflow

security-semgrep:
	semgrep scan --config auto backend payment workflow frontend

security-pip-audit:
	pip-audit backend
	pip-audit payment
	pip-audit workflow
	pip-audit security

security-trivy-fs:
	trivy fs --scanners vuln,misconfig,secret --skip-files '**/.env' --skip-dirs .git,frontend/node_modules,.venv .

security-trivy-images:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) build ordering payment local-workflow frontend
	trivy image quickship-ordering:latest
	trivy image quickship-payment:latest
	trivy image quickship-local-workflow:latest
	trivy image quickship-frontend:latest

security-gitleaks:
	gitleaks git --redact .

security-zap:
	docker run --rm -t --add-host=host.docker.internal:host-gateway ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://host.docker.internal:5173

run:
	$(PYTHON) backend/manage.py runserver

run-payment:
	cd payment && $(PYTHON) -m payment_service.infrastructure.persistence.initialize && $(PYTHON) -m uvicorn payment_service.main:app --reload --port 8001

run-workflow:
	cd workflow && $(PYTHON) -m uvicorn local_workflow.main:app --reload --port 8020

test:
	$(PYTHON) -m pytest backend

test-payment:
	$(PYTHON) -m pytest -c payment/pyproject.toml payment/tests

test-payment-postgres:
	$(PYTHON) -m pytest -c payment/pytest-postgres.ini payment/tests

test-workflow:
	$(PYTHON) -m pytest -c workflow/pyproject.toml workflow/tests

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

lint-workflow:
	$(PYTHON) -m ruff check --config workflow/pyproject.toml workflow/local_workflow workflow/tests
	$(PYTHON) -m ruff format --check --config workflow/pyproject.toml workflow/local_workflow workflow/tests

lint-security:
	$(PYTHON) -m ruff check security
	$(PYTHON) -m ruff format --check security

type-check:
	$(PYTHON) -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/quickship backend/shared backend/manage.py

type-check-payment:
	$(PYTHON) -m mypy --config-file payment/pyproject.toml payment/payment_service

type-check-workflow:
	$(PYTHON) -m mypy --config-file workflow/pyproject.toml workflow/local_workflow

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

docker-test-workflow:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) run --build --rm workflow-test

docker-openapi:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) exec -T ordering python manage.py spectacular --file /tmp/quickship-openapi.yaml --validate
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) cp ordering:/tmp/quickship-openapi.yaml docs/api/openapi.yaml

observability-validate:
	docker run --rm --entrypoint /bin/promtool -v "$(CURDIR)/infrastructure/observability:/etc/prometheus:ro" prom/prometheus:v3.1.0 check rules /etc/prometheus/alerts.yml
