"""SQLAlchemy 2.x database engine, session factory, and declarative base."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()


def _build_engine():
    uri = settings.sqlalchemy_database_uri
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if uri.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_recycle"] = 1800
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        # Auto-enable TLS for managed cloud MySQL/TiDB hosts (e.g. TiDB Cloud Starter)
        if "tidbcloud.com" in uri or "ssl=true" in uri.lower():
            import certifi

            kwargs["connect_args"] = {"ssl": {"ca": certifi.where()}}
            uri = uri.replace("?ssl=true&", "?").replace("&ssl=true", "").replace("?ssl=true", "")
    return create_engine(uri, **kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
