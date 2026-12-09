"""Prometheus endpoint and Ordering persistence gauges."""

from django.db import connections
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from prometheus_client import CONTENT_TYPE_LATEST
from quickship_security.observability import (
    DB_CONNECTION_LIMIT,
    DB_CONNECTIONS,
    OUTBOX_OLDEST_AGE,
    OUTBOX_UNPUBLISHED,
    render_metrics,
)

from quickship.ordering.infrastructure.django.models import OutboxMessageRecord


def metrics(_request: HttpRequest) -> HttpResponse:
    """Refresh PostgreSQL-backed gauges and expose the default Prometheus registry."""
    now = timezone.now()
    pending = OutboxMessageRecord.objects.filter(published_at__isnull=True)
    oldest = pending.order_by("occurred_at").values_list("occurred_at", flat=True).first()
    OUTBOX_UNPUBLISHED.labels("ordering").set(pending.count())
    age = max(0.0, (now - oldest).total_seconds()) if oldest else 0.0
    OUTBOX_OLDEST_AGE.labels("ordering").set(age)
    database = connections["default"]
    if database.vendor == "postgresql":
        with database.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database()"
            )
            connection_count = float(cursor.fetchone()[0])
            cursor.execute("SHOW max_connections")
            connection_limit = float(cursor.fetchone()[0])
    else:
        # SQLite is used by fast tests; report the process-local connection in that environment.
        connection_count = float(database.connection is not None)
        connection_limit = 1.0
    DB_CONNECTIONS.labels("ordering").set(connection_count)
    DB_CONNECTION_LIMIT.labels("ordering").set(connection_limit)
    body, _ = render_metrics()
    return HttpResponse(body, content_type=CONTENT_TYPE_LATEST)
