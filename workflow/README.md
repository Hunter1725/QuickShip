# QuickShip local workflow adapter

This package supplies the Phase 7 local EventBridge/SQS/SNS-compatible transport, consumers, and Order saga. It has no dependency on AWS SDKs. The HTTP API accepts validated event envelopes, while a SQLite store persists event IDs, queue state, idempotency keys, simulated Inventory and Shipping effects, notification fanout, and saga deadlines.

Use Docker Compose for an end-to-end run with the Ordering and Payment services:

~~~sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --build --rm workflow-test
~~~

Windows PowerShell uses the same Docker commands. To run just this adapter, install `workflow[dev]` and run `python -m uvicorn local_workflow.main:app --port 8020` from this directory. Set `PAYMENT_SERVICE_URL`, `ORDERING_SERVICE_URL`, and `LOCAL_WORKFLOW_DB` when connecting to locally hosted services.

The service's `/dev` controls can trigger Payment rejection, Inventory and Shipping failures, schema-invalid poison events, duplicate delivery, and saga timeout. These controls are for local development only. See `docs/event-driven-workflow.md` for payload examples, queue inspection, retry policy, and redrive.

Inventory, Shipping, and notification email delivery are local simulations. The transport is at least once and uses event-ID idempotency; it does not promise exactly-once delivery.
