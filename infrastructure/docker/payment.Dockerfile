FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RUFF_CACHE_DIR=/tmp/quickship-payment-ruff-cache \
    MYPY_CACHE_DIR=/tmp/quickship-payment-mypy-cache \
    PYTEST_ADDOPTS="-o cache_dir=/tmp/quickship-payment-pytest-cache"

WORKDIR /app

RUN groupadd --system --gid 10002 payment \
    && useradd --system --uid 10002 --gid payment --create-home payment

COPY payment/pyproject.toml ./pyproject.toml
COPY payment/pytest-postgres.ini ./pytest-postgres.ini
COPY payment/README.md ./README.md
COPY payment/payment_service ./payment_service
COPY payment/tests ./tests
COPY security/quickship_security ./quickship_security

RUN python -m pip install --upgrade pip \
    && python -m pip install ".[dev]"

USER 10002:10002

EXPOSE 8001

CMD ["sh", "-c", "python -m payment_service.infrastructure.persistence.initialize && uvicorn payment_service.main:app --host 0.0.0.0 --port 8001"]
