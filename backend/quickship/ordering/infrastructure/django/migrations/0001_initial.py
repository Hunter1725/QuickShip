"""Create relational Ordering tables and transactional outbox."""

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="OrderRecord",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("customer_id", models.UUIDField()),
                ("order_number", models.UUIDField(unique=True)),
                ("status", models.CharField(max_length=32)),
                ("currency", models.CharField(max_length=3)),
                ("total_amount", models.DecimalField(decimal_places=12, max_digits=38)),
                ("recipient_name", models.CharField(max_length=200)),
                ("address_line1", models.CharField(max_length=250)),
                ("address_line2", models.CharField(blank=True, max_length=250)),
                ("city", models.CharField(max_length=120)),
                ("region", models.CharField(blank=True, max_length=120)),
                ("postal_code", models.CharField(max_length=32)),
                ("country_code", models.CharField(max_length=2)),
                ("version", models.PositiveBigIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "orders"},
        ),
        migrations.CreateModel(
            name="OrderItemRecord",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("product_id", models.UUIDField()),
                ("product_name_snapshot", models.CharField(max_length=250)),
                ("unit_price", models.DecimalField(decimal_places=12, max_digits=38)),
                ("quantity", models.PositiveIntegerField()),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="ordering_persistence.orderrecord",
                    ),
                ),
            ],
            options={"db_table": "order_items"},
        ),
        migrations.CreateModel(
            name="OutboxMessageRecord",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("aggregate_id", models.UUIDField()),
                ("event_type", models.CharField(max_length=160)),
                ("payload", models.JSONField()),
                ("occurred_at", models.DateTimeField()),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("publish_attempts", models.PositiveIntegerField(default=0)),
                ("last_error", models.TextField(blank=True)),
            ],
            options={"db_table": "outbox_messages"},
        ),
        migrations.AddIndex(
            model_name="orderrecord",
            index=models.Index(fields=["status"], name="ordering_ord_status_idx"),
        ),
        migrations.AddIndex(
            model_name="orderrecord",
            index=models.Index(fields=["customer_id"], name="ordering_ord_customer_idx"),
        ),
        migrations.AddConstraint(
            model_name="orderitemrecord",
            constraint=models.UniqueConstraint(
                fields=("order", "product_id"),
                name="ordering_item_order_product_uniq",
            ),
        ),
        migrations.AddConstraint(
            model_name="orderitemrecord",
            constraint=models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="ordering_item_quantity_positive",
            ),
        ),
        migrations.AddIndex(
            model_name="orderitemrecord",
            index=models.Index(fields=["product_id"], name="ordering_item_product_idx"),
        ),
        migrations.AddIndex(
            model_name="outboxmessagerecord",
            index=models.Index(
                condition=Q(published_at__isnull=True),
                fields=["occurred_at", "id"],
                name="ordering_outbox_pending_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="outboxmessagerecord",
            index=models.Index(fields=["occurred_at"], name="ordering_outbox_occurred_idx"),
        ),
    ]
