# QuickShip performance evidence

The load harness uses the pinned Grafana k6 `2.4.0` Docker image. Run the **baseline before adding Redis or any cache code**. The same `performance/load/orders.js` scenario and resource collector are used for the improved run.

## Load profile and traffic

Each VU performs one measured API operation per iteration. The deterministic 10-operation cycle is 5 `GET /orders/{id}`, 2 `POST /orders`, 2 `POST /orders/{id}/items`, and 1 `POST /orders/{id}/submit`. Per-VU cycling preserves the specified 50/20/20/10 proportions while allowing add and submit to use Orders created earlier by that VU. A pre-existing Order ID is used for GET; the runner creates a read-only seed Order only if the database has no Orders.

The schedule is 2 minutes at 5 VUs, a 1-second transition to 20 VUs, 10 minutes at 20 VUs, a 1-second transition to 30 VUs, 3 minutes at 30 VUs, a 1-second transition to 5 VUs, and 5 minutes at 5 VUs. The 30-VU burst is 1.5x the steady VU count against the observed Docker allocation of 12 CPUs and 8,020,312,064 bytes. Reduce that target if Docker allocation or local headroom is lower; record any change in the run metadata.

## Metrics and interpretation

- k6 records raw request samples and summaries with p50, p95, and p99, request counts, phase latency, and error rate. Setup and metrics collection are excluded from the custom `workload_*` counters. Dynamic order IDs are normalized to route names, and the high-cardinality `url` system tag is disabled so raw output remains bounded.
- The runner samples container CPU and memory, PostgreSQL `pg_stat_statements` call counts, active connections, database size and row counts, and active queue depth/oldest message age every 15 seconds.
- PostgreSQL query counts are read from `pg_stat_statements` after a reset immediately before each run. The query used to collect those stats is excluded by filtering its `pg_stat_statements` text.
- Queue metrics read only `pending` and `processing` rows from the local SQLite workflow store. Oldest-message age is measured from the event envelope's `occurred_at` timestamp.
- A run creates Orders, items, submissions, outbox rows, Payments, and workflow messages. It does not delete or truncate existing data. `dataset-before.json` and `dataset-after.json` record the data size so append-only growth is visible between baseline and improved runs.
- The runner stores environment, source commit, working-tree state, test-script SHA-256, dataset snapshots, raw k6 NDJSON, summary JSON, logs, and resource samples under a timestamped directory.
- The runner writes raw NDJSON during execution. Archived runs in this repository keep that complete stream as `raw.ndjson.gz`; decompress with `gzip -dk raw.ndjson.gz` on Linux/macOS or `7z x raw.ndjson.gz` with 7-Zip on Windows. The compressed evidence is integrity-checked before archiving.

## Prepare and run

Use the performance Compose overlay so PostgreSQL preloads `pg_stat_statements` and the queue sampler can read the workflow database. Do not add Redis before the baseline run.

From the repository root, Linux/macOS:

```sh
cp backend/.env.example backend/.env
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml -f performance/compose.yml up --build -d
./performance/run.sh baseline
```

Windows PowerShell:

```powershell
Copy-Item backend/.env.example backend/.env
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml -f performance/compose.yml up --build -d
./performance/run.ps1 -RunName baseline
```

The workload takes 20 minutes and 3 seconds plus startup and sampling overhead. Results are saved under `performance/baseline-results/<run-id>/`. The first uncached baseline in this workspace used the same traffic profile but retained k6's per-order URL tag, producing a 447 MB raw file and a 10-minute output flush; the improved run uses normalized route tags. Keep the corresponding commit and environment metadata with each run.

After baseline evidence is collected, add and validate the GET read-model cache. Then use the exact same command with `improved`:

```sh
./performance/run.sh improved
```

```powershell
./performance/run.ps1 -RunName improved
```

Results are saved under `performance/improved-results/<run-id>/`. `performance/analysis.md` compares only recorded artifacts; do not fill it with estimated or invented values.
