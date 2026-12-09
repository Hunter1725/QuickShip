"""Django records used only by Ordering infrastructure adapters."""

from django.db import models
from django.db.models import Q


class OrderRecord(models.Model):
    """Relational snapshot of an Order aggregate root."""

    id = models.UUIDField(primary_key=True, editable=False)
    customer_id = models.UUIDField()
    order_number = models.UUIDField(unique=True)
    status = models.CharField(max_length=32)
    currency = models.CharField(max_length=3)
    total_amount = models.DecimalField(max_digits=38, decimal_places=12)
    recipient_name = models.CharField(max_length=200)
    address_line1 = models.CharField(max_length=250)
    address_line2 = models.CharField(max_length=250, blank=True)
    city = models.CharField(max_length=120)
    region = models.CharField(max_length=120, blank=True)
    postal_code = models.CharField(max_length=32)
    country_code = models.CharField(max_length=2)
    version = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "ordering_persistence"
        db_table = "orders"
        indexes = [
            models.Index(fields=["status"], name="ordering_ord_status_idx"),
            models.Index(fields=["customer_id"], name="ordering_ord_customer_idx"),
        ]


class OrderItemRecord(models.Model):
    """Relational product snapshot owned by an order row."""

    id = models.UUIDField(primary_key=True, editable=False)
    order = models.ForeignKey(
        OrderRecord,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product_id = models.UUIDField()
    product_name_snapshot = models.CharField(max_length=250)
    unit_price = models.DecimalField(max_digits=38, decimal_places=12)
    quantity = models.PositiveIntegerField()

    class Meta:
        app_label = "ordering_persistence"
        db_table = "order_items"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "product_id"],
                name="ordering_item_order_product_uniq",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="ordering_item_quantity_positive",
            ),
        ]
        indexes = [models.Index(fields=["product_id"], name="ordering_item_product_idx")]


class OutboxMessageRecord(models.Model):
    """Durable event envelope inserted in the aggregate's database transaction."""

    id = models.UUIDField(primary_key=True, editable=False)
    aggregate_id = models.UUIDField()
    event_type = models.CharField(max_length=160)
    payload = models.JSONField()
    occurred_at = models.DateTimeField()
    published_at = models.DateTimeField(null=True, blank=True)
    publish_attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)

    class Meta:
        app_label = "ordering_persistence"
        db_table = "outbox_messages"
        indexes = [
            models.Index(
                fields=["occurred_at", "id"],
                condition=Q(published_at__isnull=True),
                name="ordering_outbox_pending_idx",
            ),
            models.Index(fields=["occurred_at"], name="ordering_outbox_occurred_idx"),
        ]


class SecurityAuditRecord(models.Model):
    """Actor-attributed record of an authenticated Order write operation."""

    id = models.UUIDField(primary_key=True, editable=False)
    actor_id = models.CharField(max_length=255)
    action = models.CharField(max_length=64)
    resource_id = models.UUIDField()
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=128)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "ordering_persistence"
        db_table = "security_audit_records"
        indexes = [
            models.Index(fields=["resource_id", "occurred_at"], name="ordering_audit_resource_idx")
        ]
