"""Database engine and session management."""

from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str | None = None) -> Engine:
    settings = get_settings()
    url = database_url or settings.database_url
    connect_args: dict[str, object] = {}
    engine_kwargs: dict[str, object] = {
        "echo": settings.db_echo,
        "future": True,
        "pool_pre_ping": True,
    }
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    else:
        engine_kwargs["pool_size"] = settings.db_pool_size
        engine_kwargs["max_overflow"] = settings.db_max_overflow

    engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _ensure_vercel_preview_db_ready(engine: Engine) -> None:
    """Create tables and seed AP reference data lazily when running on Vercel with temp SQLite."""
    settings = get_settings()
    if not os.getenv("VERCEL") or settings.is_postgres or settings.app_env == "production":
        return

    from app.cli.seed_ap_reference import seed_reference_data
    from app.cli.seed_role_accounts import seed_role_accounts
    from app.db.base import Base
    from app.db.models.jurisdiction import Jurisdiction

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    with session_factory() as db:
        has_jurisdictions = db.execute(select(func.count(Jurisdiction.id))).scalar_one() > 0
        if not has_jurisdictions:
            seed_reference_data(db, include_synthetic_boundaries=True)
            seed_role_accounts(db)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = build_engine()
        _ensure_vercel_preview_db_ready(_engine)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def reset_engine() -> None:
    """Dispose cached engine/sessionmaker (used in tests or settings reload)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
