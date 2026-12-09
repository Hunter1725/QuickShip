"""SQLAlchemy engine and session configuration."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def database_url() -> str:
    """Return the explicit Payment database URL."""
    value = os.environ.get("PAYMENT_DATABASE_URL")
    if not value:
        raise RuntimeError("PAYMENT_DATABASE_URL must be configured")
    return value


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Build the Payment-owned database engine lazily."""
    engine = create_engine(database_url(), pool_pre_ping=True)
    SQLAlchemyInstrumentor().instrument(engine=engine)
    return engine


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Build reusable SQLAlchemy sessions."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)
