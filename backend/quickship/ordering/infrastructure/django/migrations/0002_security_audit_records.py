"""Add actor-attributed records for authenticated Ordering writes."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ordering_persistence", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="SecurityAuditRecord",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("actor_id", models.CharField(max_length=255)),
                ("action", models.CharField(max_length=64)),
                ("resource_id", models.UUIDField()),
                ("reason", models.TextField(blank=True)),
                ("correlation_id", models.CharField(max_length=128)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "security_audit_records"},
        ),
        migrations.AddIndex(
            model_name="securityauditrecord",
            index=models.Index(
                fields=["resource_id", "occurred_at"], name="ordering_audit_resource_idx"
            ),
        ),
    ]
