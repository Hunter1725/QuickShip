"""Best-effort Django cache adapter for single-order read models."""

import logging
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from quickship_security.observability import REDIS_REQUESTS

from quickship.ordering.application.dto.order_read_dto import OrderReadDTO
from quickship.ordering.application.ports.order_read_cache import OrderReadCache

logger = logging.getLogger(__name__)


def order_cache_key(key: str, key_prefix: str, version: int) -> str:
    """Keep the Redis key exactly in the documented ``order:v1:{id}`` form."""
    del key_prefix, version
    return key


class DjangoOrderReadCache(OrderReadCache):
    """Use the configured Django cache without making it a source of truth."""

    @staticmethod
    def key_for(order_id: UUID) -> str:
        return f"order:v1:{order_id}"

    def get(self, order_id: UUID) -> OrderReadDTO | None:
        try:
            value = cache.get(self.key_for(order_id))
        except Exception:
            logger.warning(
                "order_read_cache_unavailable",
                extra={"operation": "get", "order_id": str(order_id)},
                exc_info=True,
            )
            return None

        if isinstance(value, OrderReadDTO):
            REDIS_REQUESTS.labels("hit").inc()
            return value
        REDIS_REQUESTS.labels("miss").inc()
        return None

    def set(self, order_id: UUID, order: OrderReadDTO) -> None:
        try:
            cache.set(
                self.key_for(order_id),
                order,
                timeout=settings.ORDER_READ_CACHE_TTL_SECONDS,
            )
        except Exception:
            REDIS_REQUESTS.labels("error").inc()
            logger.warning(
                "order_read_cache_unavailable",
                extra={"operation": "set", "order_id": str(order_id)},
                exc_info=True,
            )

    def invalidate(self, order_id: UUID) -> None:
        try:
            cache.delete(self.key_for(order_id))
        except Exception:
            logger.warning(
                "order_read_cache_unavailable",
                extra={"operation": "delete", "order_id": str(order_id)},
                exc_info=True,
            )
