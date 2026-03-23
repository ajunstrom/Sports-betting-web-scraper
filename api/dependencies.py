from collections.abc import Generator

from sqlmodel import Session

from storage.database import get_engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a SQLModel session."""
    with Session(get_engine()) as session:
        yield session
