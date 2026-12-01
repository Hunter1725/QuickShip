PYTHON ?= python
COMPOSE_FILE := infrastructure/docker/docker-compose.yml

.PHONY: install run test lint type-check migrate docker-up docker-down

install:
	$(PYTHON) -m pip install -e "./backend[dev]"

run:
	$(PYTHON) backend/manage.py runserver

test:
	$(PYTHON) -m pytest backend

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend

type-check:
	$(PYTHON) -m mypy --config-file backend/pyproject.toml backend/quickship_config backend/shared backend/manage.py

migrate:
	$(PYTHON) backend/manage.py migrate

docker-up:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) up --build

docker-down:
	docker compose --env-file backend/.env -f $(COMPOSE_FILE) down
