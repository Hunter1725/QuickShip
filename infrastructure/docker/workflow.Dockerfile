FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN groupadd --system --gid 10004 workflow \
    && useradd --system --uid 10004 --gid workflow --create-home workflow \
    && mkdir -p /data \
    && chown workflow:workflow /data
COPY workflow/pyproject.toml ./pyproject.toml
COPY workflow/local_workflow ./local_workflow
COPY workflow/schemas ./schemas
COPY security/quickship_security ./quickship_security
RUN python -m pip install --upgrade pip && python -m pip install .
USER 10004:10004
EXPOSE 8020
CMD ["uvicorn", "local_workflow.main:app", "--host", "0.0.0.0", "--port", "8020"]
