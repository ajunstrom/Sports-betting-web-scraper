from __future__ import annotations

import os
from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from config import get_settings

_engine = None


def _get_db_path() -> str:
    settings = get_settings()
    # Extract file path from sqlite URL
    url = settings.database_url
    if url.startswith("sqlite:///"):
        path = url[len("sqlite:///"):]
        # Ensure parent directory exists
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    return url


def get_engine():
    global _engine
    if _engine is None:
        db_url = _get_db_path()
        connect_args = {"check_same_thread": False}
        _engine = create_engine(db_url, connect_args=connect_args, echo=False)
    return _engine


# Public alias
engine = property(lambda _: get_engine())


def init_db() -> None:
    """Create all tables if they don't exist."""
    # Import models so SQLModel registers them before create_all
    import models.projections  # noqa: F401
    import models.odds          # noqa: F401

    SQLModel.metadata.create_all(get_engine())


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session."""
    with Session(get_engine()) as session:
        yield session
