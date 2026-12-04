"""Initialize the independent Payment database schema."""

from sqlalchemy import text

from payment_service.infrastructure.persistence.models import PaymentBase
from payment_service.infrastructure.persistence.session import get_engine


def initialize_schema() -> None:
    """Create Payment-owned tables if they do not already exist."""
    PaymentBase.metadata.create_all(bind=get_engine())
    if get_engine().dialect.name == "postgresql":
        with get_engine().begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE outgoing_events ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ"
                )
            )
            connection.execute(
                text(
                    "ALTER TABLE outgoing_events ADD COLUMN IF NOT EXISTS "
                    "publish_attempts INTEGER NOT NULL DEFAULT 0"
                )
            )
            connection.execute(
                text(
                    "ALTER TABLE outgoing_events ADD COLUMN IF NOT EXISTS "
                    "last_error TEXT NOT NULL DEFAULT ''"
                )
            )


if __name__ == "__main__":
    initialize_schema()
