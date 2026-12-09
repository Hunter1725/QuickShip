FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RUFF_CACHE_DIR=/tmp/quickship-ruff-cache \
    PYTEST_ADDOPTS="-o cache_dir=/tmp/quickship-pytest-cache"

WORKDIR /app

RUN groupadd --system --gid 10001 quickship \
    && useradd --system --uid 10001 --gid quickship --create-home quickship

COPY backend/pyproject.toml ./pyproject.toml
COPY backend/README.md ./README.md
COPY backend/manage.py ./manage.py
COPY backend/pytest-application.ini ./pytest-application.ini
COPY backend/pytest-domain.ini ./pytest-domain.ini
COPY backend/pytest-postgres.ini ./pytest-postgres.ini
COPY backend/quickship_config ./quickship_config
COPY backend/quickship ./quickship
COPY backend/shared ./shared
COPY security/quickship_security ./quickship_security
COPY security/tests ./security_tests

RUN python -m pip install --upgrade pip \
    && python -m pip install ".[dev]"

USER 10001:10001

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
