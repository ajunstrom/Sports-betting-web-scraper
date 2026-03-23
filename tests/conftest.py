"""
Pytest fixtures shared across all tests.
Uses an in-memory SQLite database so tests never touch the real data file.
"""
import os
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

# Override DB URL before any app imports read from config
os.environ["DATABASE_URL"] = "sqlite://"  # in-memory
os.environ["THE_ODDS_API_KEY"] = "test_key"
os.environ["EXPORT_DIR"] = "/tmp/sports_test_exports"


@pytest.fixture(scope="session")
def engine():
    """Create in-memory SQLite engine with all tables."""
    import models.projections  # noqa: F401 — register SQLModel tables
    import models.odds          # noqa: F401
    _engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(_engine)
    return _engine


@pytest.fixture
def session(engine):
    """Yield a session backed by the in-memory engine."""
    with Session(engine) as s:
        yield s


@pytest.fixture
def client(engine):
    """FastAPI test client with the in-memory DB injected."""
    from api.app import create_app
    from api.dependencies import get_db
    from storage.database import _get_db_path  # noqa — just to ensure engine is set

    app = create_app()

    def override_get_db():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as c:
        yield c
