"""Initialize the independent Payment database schema."""

from payment_service.infrastructure.persistence.models import PaymentBase
from payment_service.infrastructure.persistence.session import get_engine


def initialize_schema() -> None:
    """Create Payment-owned tables if they do not already exist."""
    PaymentBase.metadata.create_all(bind=get_engine())


if __name__ == "__main__":
    initialize_schema()
