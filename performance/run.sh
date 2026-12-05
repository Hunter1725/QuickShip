#!/usr/bin/env bash
set -Eeuo pipefail

RUN_NAME="${1:-}"
SAMPLE_SECONDS="${SAMPLE_SECONDS:-15}"
if [[ "$RUN_NAME" != "baseline" && "$RUN_NAME" != "improved" ]]; then
  echo "Usage: ./performance/run.sh baseline|improved" >&2
  exit 2
fi
if ! [[ "$SAMPLE_SECONDS" =~ ^[0-9]+$ ]] || (( SAMPLE_SECONDS < 5 || SAMPLE_SECONDS > 60 )); then
  echo "SAMPLE_SECONDS must be between 5 and 60." >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
RESULTS_ROOT="performance/${RUN_NAME}-results"
RUN_ID="${RUN_NAME}-$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="${RESULTS_ROOT}/${RUN_ID}"
mkdir -p "$RUN_DIR"

compose() {
  docker compose --env-file backend/.env \
    -f infrastructure/docker/docker-compose.yml \
    -f performance/compose.yml "$@"
}

if [[ ! -f backend/.env ]]; then
  echo "Copy backend/.env.example to backend/.env before running the performance test." >&2
  exit 1
fi
command -v jq >/dev/null || { echo "jq is required." >&2; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 is required to render Docker stats." >&2; exit 1; }

ORDER_BASE="http://127.0.0.1:8000/api/v1"
orders_json="$(curl --fail --silent --show-error "$ORDER_BASE/orders?limit=1")"
ORDER_ID="$(jq -r '.orders[0].order_id // empty' <<<"$orders_json")"
if [[ -z "$ORDER_ID" ]]; then
  seed_body='{"customer_id":"11111111-1111-4111-8111-111111111111","currency":"USD","shipping_address":{"recipient_name":"QuickShip Load Test","line1":"100 Performance Avenue","city":"Da Nang","postal_code":"550000","country_code":"VN"}}'
  seed_response="$(curl --fail --silent --show-error -H 'Content-Type: application/json' -d "$seed_body" "$ORDER_BASE/orders")"
  ORDER_ID="$(jq -r '.order_id' <<<"$seed_response")"
fi

compose exec -T ordering-db psql -X -q -U quickship -d quickship -c 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements;'
compose exec -T payment-db psql -X -q -U quickship_payment -d quickship_payment -c 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements;'

ORDERING_SQL="SELECT json_build_object('query_calls', COALESCE(SUM(calls), 0), 'active_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND backend_type = 'client backend'), 'database_size_bytes', pg_database_size(current_database()), 'orders', (SELECT count(*) FROM orders), 'order_items', (SELECT count(*) FROM order_items), 'outbox_messages', (SELECT count(*) FROM outbox_messages))::text FROM pg_stat_statements WHERE query NOT ILIKE '%pg_stat_statements%';"
PAYMENT_SQL="SELECT json_build_object('query_calls', COALESCE(SUM(calls), 0), 'active_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND backend_type = 'client backend'), 'database_size_bytes', pg_database_size(current_database()), 'payments', (SELECT count(*) FROM payments), 'processed_messages', (SELECT count(*) FROM processed_messages), 'outgoing_events', (SELECT count(*) FROM outgoing_events))::text FROM pg_stat_statements WHERE query NOT ILIKE '%pg_stat_statements%';"

db_snapshot() {
  local sampled ordering payment
  sampled="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  ordering="$(compose exec -T ordering-db psql -X -q -A -t -U quickship -d quickship -c "$ORDERING_SQL" | tr -d '\r')"
  payment="$(compose exec -T payment-db psql -X -q -A -t -U quickship_payment -d quickship_payment -c "$PAYMENT_SQL" | tr -d '\r')"
  jq -cn --arg sampled_at "$sampled" --argjson ordering "$ordering" --argjson payment "$payment" \
    '{sampled_at:$sampled_at,ordering:$ordering,payment:$payment}'
}

db_snapshot | jq '.' > "$RUN_DIR/dataset-before.json"
compose exec -T ordering-db psql -X -q -U quickship -d quickship -c 'SELECT pg_stat_statements_reset();'
compose exec -T payment-db psql -X -q -U quickship_payment -d quickship_payment -c 'SELECT pg_stat_statements_reset();'

docker_allocation="$(docker info --format '{{.NCPU}}|{{.MemTotal}}')"
docker_cpus="${docker_allocation%%|*}"
docker_memory="${docker_allocation#*|}"
host_cpus="$(sysctl -n hw.ncpu 2>/dev/null || nproc)"
host_memory="$(sysctl -n hw.memsize 2>/dev/null || awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo)"
commit="$(git rev-parse HEAD)"
dirty=false
if [[ -n "$(git status --porcelain)" ]]; then dirty=true; fi
script_hash="$(sha256sum performance/load/orders.js | awk '{print $1}')"
jq -n \
  --arg run_id "$RUN_ID" \
  --arg run_name "$RUN_NAME" \
  --arg started_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --arg source_commit "$commit" \
  --arg host_os "$(uname -a)" \
  --arg script_sha256 "$script_hash" \
  --argjson working_tree_dirty "$dirty" \
  --argjson host_logical_processors "$host_cpus" \
  --argjson host_memory_bytes "$host_memory" \
  --argjson docker_allocated_cpus "$docker_cpus" \
  --argjson docker_allocated_memory_bytes "$docker_memory" \
  --argjson sample_interval_seconds "$SAMPLE_SECONDS" \
  '{run_id:$run_id,run_name:$run_name,started_at:$started_at,source_commit:$source_commit,working_tree_dirty:$working_tree_dirty,load_script_sha256:$script_sha256,host_os:$host_os,host_logical_processors:$host_logical_processors,host_memory_bytes:$host_memory_bytes,docker_allocated_cpus:$docker_allocated_cpus,docker_allocated_memory_bytes:$docker_allocated_memory_bytes,load_profile:{warmup:"2 minutes at 5 VUs",steady:"10 minutes at 20 VUs",burst:"3 minutes at 30 VUs (1.5x steady)",recovery:"5 minutes at 5 VUs",transition_seconds:3,traffic_mix:"5 GET order, 2 create, 2 add item, 1 submit per 10 iterations per VU",sample_interval_seconds:$sample_interval_seconds}}' \
  > "$RUN_DIR/environment.json"

START_EPOCH_MS="$(($(date +%s) * 1000))"
CONTAINER_RUN_DIR="/performance/${RUN_NAME}-results/${RUN_ID}"
compose --profile performance run --rm \
  -e "LOADTEST_ORDER_ID=$ORDER_ID" \
  -e "PERF_START_EPOCH_MS=$START_EPOCH_MS" \
  loadtest run \
  --out "json=${CONTAINER_RUN_DIR}/raw.ndjson" \
  --summary-export "${CONTAINER_RUN_DIR}/summary.json" \
  /performance/load/orders.js \
  > "$RUN_DIR/k6.stdout.txt" 2> "$RUN_DIR/k6.stderr.txt" &
LOAD_PID=$!

stats_to_json() {
  docker stats --no-stream --format '{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}' \
    | python3 -c 'import json,sys; rows=[]
for line in sys.stdin:
    parts=line.rstrip("\n").split("|", 3)
    if len(parts)==4:
        rows.append({"container":parts[0],"cpu_percent":parts[1].rstrip("%"),"memory_usage":parts[2],"memory_percent":parts[3].rstrip("%")})
print(json.dumps(rows,separators=(",",":")))'
}

while kill -0 "$LOAD_PID" 2>/dev/null; do
  sampled_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  db="$(db_snapshot)"
  queues="$(compose exec -T local-workflow python /performance/queue_metrics.py | tr -d '\r')"
  containers="$(stats_to_json)"
  jq -cn --arg sampled_at "$sampled_at" --argjson databases "$db" --argjson queues "$queues" --argjson containers "$containers" \
    '{sampled_at:$sampled_at,databases:$databases,queues:$queues,containers:$containers}' \
    >> "$RUN_DIR/resource-samples.jsonl"
  sleep "$SAMPLE_SECONDS"
done

set +e
wait "$LOAD_PID"
K6_EXIT_CODE=$?
set -e
db_snapshot | jq '.' > "$RUN_DIR/dataset-after.json"
jq -n --arg run_id "$RUN_ID" --arg finished_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --argjson k6_exit_code "$K6_EXIT_CODE" \
  --slurpfile dataset_after "$RUN_DIR/dataset-after.json" \
  '{run_id:$run_id,finished_at:$finished_at,k6_exit_code:$k6_exit_code,dataset_after:$dataset_after[0]}' \
  > "$RUN_DIR/runner-summary.json"

echo "Results saved to $RUN_DIR (k6 exit code $K6_EXIT_CODE)."
exit "$K6_EXIT_CODE"
