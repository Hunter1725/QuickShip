# Phase 9 Performance Analysis

This report uses only captured run files. The baseline completed before the cache was added. Two post-cache runs completed their k6 schedules: the first began with an empty active workflow queue and provides the closest latency comparison, while its resource sampler stopped after about 11m48s; the second completed resource sampling but began with a substantial workflow backlog. Results are shown separately so the different starting conditions remain visible.

## Environment and load profile

| Attribute | Captured value |
| --- | --- |
| Source commit | `5cf0cff7d0b10bab53ce9e123cf44d5618bc5763` |
| Working tree | Dirty; Phase 9 harness and cache changes were uncommitted |
| Host OS | Windows 10.0.26300.0 |
| Processor identifier | AMD64 Family 23 Model 96 Stepping 1, AuthenticAMD |
| Logical processors | 12 |
| Docker allocation | 12 CPUs and 8,020,312,064 bytes (about 7.47 GiB) |
| PostgreSQL | 16, separate Ordering and Payment databases |
| k6 | `grafana/k6:2.4.0` |

All scheduled runs used 2 minutes at 5 VUs, 10 minutes at 20 VUs, 3 minutes at 30 VUs, and 5 minutes at 5 VUs, with one-second transitions. Each ten-request cycle sent five GET order requests, two create requests, two add-item requests, and one submit request. The 30-VU burst was 1.5 times steady load. The improved runs use route-normalized k6 tags and disable the per-URL tag; request paths, methods, and VU schedule are unchanged.

## Run conditions

| Run | Start dataset | Active queue state near start | Scenario | k6 summary |
| --- | --- | --- | --- | --- |
| Baseline, `baseline-20261205T041756Z` | Ordering: 3 orders, 3 items, 6 outbox rows, 8,690,711 bytes. Payment: 9 payments, 9 processed messages, 9 outgoing events, 8,092,695 bytes. | No active backlog observed in the first resource sample; 7 pre-existing saga DLQ messages. | 20m03s, 81,679 requests | Complete |
| Improved 1, `improved-20261205T053606Z` | Ordering: 16,335 orders, 16,326 items, 16,312 outbox rows, 31,521,815 bytes. Payment: 8,162 payments, 8,162 processed messages, 15,864 outgoing events, 31,210,519 bytes. | Queue check immediately before run: active queues empty; 7 saga DLQ messages. | 20m03s, 79,998 requests | Complete; resource sampler ended at 11m48s |
| Improved 2, `improved-20261205T061252Z` | Ordering: 32,334 orders, 32,310 items, 29,542 outbox rows, 51,928,087 bytes. Payment: 16,146 payments, 16,146 processed messages, 30,237 outgoing events, 50,281,495 bytes. | First sample: saga queue 12,935 messages, oldest 876.3s; Payment OrderSubmitted queue 0; saga DLQ 7. | 20m03s, 92,205 requests | Complete, with 65 samples in the scheduled window |

The baseline and Improved 1 have the closest queue starting conditions. Improved 1 starts near the baseline's final dataset size, rather than the baseline's initial dataset size. Improved 2 is a complete supplemental resource run, but its larger dataset and existing saga backlog make it unsuitable as a clean latency comparison.

## Request results

| Measure | Baseline, no cache | Improved 1, empty active queues | Improved 2, full resource sampling |
| --- | ---: | ---: | ---: |
| Total requests | 81,679 | 79,998 | 92,205 |
| Throughput | 67.897/s | 66.500/s | 76.648/s |
| Error rate | 0.00% | 0.00% | 0.00% |
| Overall p50 | 207.34 ms | 123.61 ms | 103.53 ms |
| Overall p95 | 551.71 ms | 675.69 ms | 615.64 ms |
| Overall p99 | 707.77 ms | 1,010.65 ms | 767.47 ms |
| GET order requests | 40,871 | 40,031 | 46,131 |
| GET order throughput | 33.975/s | 33.277/s | 38.348/s |
| GET order p50 | 187.64 ms | 75.62 ms | 67.87 ms |
| GET order p95 | 355.88 ms | 271.19 ms | 215.33 ms |
| GET order p99 | 456.01 ms | 403.44 ms | 291.41 ms |

GET order latency was lower in both cached runs than in the baseline. Improved 1's GET p50/p95/p99 fell by 59.7%/23.8%/11.5% against baseline. The overall tail percentiles increased in Improved 1, so the measured change does not support a claim that caching improved total-workload tail latency. Improved 2 also has shorter GET latency, but it ran with a much larger dataset and a growing saga backlog; treat it as supplemental evidence.

All three k6 summaries report zero failures across the scheduled workload. The improved summaries record `workload_requests` and operation-specific counters, phase latency, p50/p95/p99, and throughput. The error-rate figures are request-level k6 values, not workflow completion rates.

## Database, resource, and queue evidence

Baseline resource sampling covered `04:17:59.310Z` through `04:37:50.791Z` (64 samples; the last sample was about 12 seconds before scenario end). Improved 2 resource sampling covered `06:12:55.886Z` through `06:33:23.079Z` (65 samples; a 20m27s window around its 20m03s scenario). Query-call deltas use the first and last samples in those windows; small setup/teardown edges are included.

| Measure | Baseline | Improved 2, supplemental full sample |
| --- | ---: | ---: |
| PostgreSQL query calls, Ordering | 543,575 | 459,882 |
| PostgreSQL query calls, Payment | 99,933 | 102,348 |
| Peak active DB connections, Ordering | 30 | 25 |
| Peak active DB connections, Payment | 4 | 4 |
| Peak sum of sampled container CPU | 426.23% | 419.00% |
| Peak sum of sampled container memory | 16.99% | 14.78% |
| Peak active queue depth, all active queues | 12,607 | 26,608 |
| Peak saga queue depth | 11,241 | 23,862 |
| Peak Payment OrderSubmitted queue depth | 2,486 | 3,238 |
| Maximum active-message age | 630.4s | 1,556.7s |

Docker reports container CPU percentages where 100% equals one logical CPU. In the baseline, the highest per-container peaks were Ordering API 167.99%, Ordering PostgreSQL 128.42%, Payment API 106.75%, and local workflow 85.91%. In Improved 2 they were Ordering API 148.51%, local workflow 128.80%, and Ordering PostgreSQL 122.02%. The aggregate values sum container percentages; they are not host-wide percentages.

The 7 pre-existing saga DLQ messages remained present. Their oldest age grew during each run. No other measured DLQ had messages in the captured active queue samples. Improved 2's active queue backlog grew from about 12,935 saga messages at its first sample to 23,862 at its peak; the Payment OrderSubmitted queue peaked at 3,238. The 5-VU recovery interval did not drain the saga backlog. This is evidence that the local workflow consumers did not keep pace with this generated submit rate.

Improved 2's database size and row counts changed from 32,334 orders / 32,310 items / 29,542 outbox rows / 51,928,087 bytes to 50,780 orders / 50,734 items / 41,484 outbox rows / 70,908,951 bytes. Payment changed from 16,146 payments / 50,281,495 bytes to 25,350 payments / 71,777,303 bytes. These are end-of-run snapshots taken after k6 raw-output finalization, not at the exact scenario boundary.

## Interpretation and limitations

- The GET-only read model cache is working: the live load test populated keys in the required `order:v1:{order_id}` namespace. A post-run GET returned HTTP 200 and Redis reported the configured 60-second TTL in `cache-smoke.json`. Cache unit/integration tests cover miss, hit, invalidation, expiry, Redis failure fallback, response correctness, and authorization before cache access.
- GET latency was lower in the two cached k6 summaries. Dataset size, the first improved run's missing late resource samples, and the second improved run's starting backlog prevent treating the overall percentile changes as a controlled benchmark of the cache alone.
- Improved 2 has full resource and queue samples, but starts with 12,935 saga messages; use those resource figures as supplemental measurements with that condition disclosed.
- The runner recorded `k6_exit_code: null` for Improved 2 even though k6 produced its complete 20m03s summary, 92,205 requests, zero request failures, and zero interrupted iterations. The process exit code is therefore unknown, not inferred as zero.
- k6 raw JSON export took about 16 minutes after Improved 2's scenario completed. The sampler continued through that export tail; analysis above filters its 65-point measurement window and excludes later exporter-only samples.
- Baseline raw output was 447,188,683 bytes and emitted warnings because dynamic URLs created high-cardinality tags. Improved output uses normalized route labels; its raw output was 378.54 MB for Improved 2 and emitted no cardinality warning. To keep the repository within Git hosting file limits, the complete NDJSON streams are archived as `raw.ndjson.gz`; each archive was decompressed and its byte count verified against the original.
- The baseline and Improved 1 run starts used different data volumes. Improved 2 used both a larger dataset and a starting queue backlog. Do not infer production capacity or a guaranteed percentage improvement from these local results.

## Evidence files

- Baseline: [baseline-results/baseline-20261205T041756Z](baseline-results/baseline-20261205T041756Z)
- Improved 1, closest latency comparison: [improved-results/improved-20261205T053606Z](improved-results/improved-20261205T053606Z)
- Improved 2, full resource sample: [improved-results/improved-20261205T061252Z](improved-results/improved-20261205T061252Z)
- `summary.json` holds k6 machine-readable metrics; `k6.stdout.txt` has its console summary; `raw.ndjson.gz` stores the complete gzip-compressed k6 NDJSON stream; `resource-samples.jsonl` stores database, container, and queue samples; environment and dataset JSON files hold run conditions. The three raw streams decompressed to 447,188,683, 344,459,397, and 396,931,937 bytes respectively.

## Commands

Windows PowerShell, baseline (run before cache implementation):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File performance/run.ps1 -RunName baseline
```

Windows PowerShell, improved run:

```powershell
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml -f performance/compose.yml up --build -d
powershell.exe -NoProfile -ExecutionPolicy Bypass -File performance/run.ps1 -RunName improved
```

Linux/macOS commands are documented in [performance/README.md](README.md). Both use the same k6 script and scenario stages. The runner records each run's actual starting dataset and the resource samples so differences remain inspectable.
