# Reliability alerts

Prometheus rules live in `infrastructure/observability/alerts.yml`. Grafana and Prometheus are local development aids and do not send notifications. In production, map alert labels to an operator notification route.

| Alert | Condition | For |
|---|---|---:|
| DLQ non-empty | Any `quickship_dlq_messages` > 0 | 1 minute |
| Outbox backlog age | Oldest unpublished > 60 seconds | 1 minute |
| Outbox publication SLO | p99 publish delay > 60 seconds | 10 minutes |
| Queue age | Oldest message > 120 seconds | 2 minutes |
| API 5xx | 5xx ratio > 2% | 5 minutes |
| GET order latency | p95 > 300 ms | 10 minutes |
| Submit order latency | p95 > 500 ms | 10 minutes |
| Payment event processing | p95 > 10 seconds | 10 minutes |
| Saga timeout | Any timeout in the last 5 minutes | Immediate |
| Database pool | Connections > 80% of configured capacity | 5 minutes |
| Provider failures | Provider error ratio > 2% | 5 minutes |

Validate the rule file with the same pinned Prometheus image used by Compose:

```powershell
docker run --rm -v "${PWD}/infrastructure/observability:/etc/prometheus:ro" prom/prometheus:v3.1.0 promtool check rules /etc/prometheus/alerts.yml
```

The CloudWatch-compatible starter alarm document is `infrastructure/observability/cloudwatch-alarms.json`. It defines metric names, namespace, statistic, threshold, period, and evaluation count without creating AWS resources. Queue and outbox measurements will need an AWS metric publisher/CloudWatch dimensions mapping in the AWS phase.

