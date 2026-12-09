"""Persistence adapter for actor-attributed Order operation audit records."""

from uuid import UUID, uuid4

from quickship.ordering.infrastructure.django.models import SecurityAuditRecord


class DjangoSecurityAuditRecorder:
    """Persist only identity, action, resource, reason and correlation metadata."""

    def record(
        self,
        *,
        actor_id: str,
        action: str,
        resource_id: UUID,
        correlation_id: str,
        reason: str = "",
    ) -> None:
        SecurityAuditRecord.objects.create(
            id=uuid4(),
            actor_id=actor_id,
            action=action,
            resource_id=resource_id,
            correlation_id=correlation_id,
            reason=reason,
        )
