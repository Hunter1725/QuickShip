FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN python -m pip install --upgrade pip && python -m pip install \
    "fastapi>=0.115,<1.0" \
    "uvicorn[standard]>=0.30,<1.0" \
    "jsonschema>=4.23,<5.0" \
    "httpx>=0.27,<1.0" \
    "PyJWT[crypto]>=2.8,<3.0" \
    "pytest>=8.0,<9.0" \
    "ruff>=0.6,<1.0" \
    "mypy>=1.10,<2.0"
COPY workflow/local_workflow ./local_workflow
COPY workflow/schemas ./schemas
COPY workflow/tests ./tests
COPY workflow/pyproject.toml ./pyproject.toml
COPY security ./security
RUN python -m pip install ./security
CMD ["python", "-m", "pytest", "tests"]
