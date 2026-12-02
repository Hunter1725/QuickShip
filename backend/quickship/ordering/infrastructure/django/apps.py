"""Django application configuration for Ordering persistence."""

from django.apps import AppConfig


class OrderingPersistenceConfig(AppConfig):
    """Register the database schema that backs Ordering adapters."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "quickship.ordering.infrastructure.django"
    label = "ordering_persistence"
    verbose_name = "QuickShip Ordering Persistence"
