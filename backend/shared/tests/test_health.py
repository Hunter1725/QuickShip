"""Tests for the health endpoints."""

from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.test import Client

pytestmark = pytest.mark.django_db


def test_liveness_reports_the_process_is_responsive() -> None:
    with patch("shared.web.health.connection.cursor") as database_cursor:
        response = Client().get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    database_cursor.assert_not_called()


def test_readiness_reports_database_available() -> None:
    response = Client().get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "available"}


def test_readiness_reports_database_unavailable() -> None:
    with patch(
        "shared.web.health.connection.cursor",
        side_effect=OperationalError("offline"),
    ):
        response = Client().get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
