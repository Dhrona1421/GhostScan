import os

# Tests must never connect to a deployment database.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "tests-only-signing-key-0fcd9a5e62b14f3c9a8d7b6e5a4c3d2e"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import app.main as main_module

from app.core.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(autouse=True)
def clear_rate_limit_storage():
    from app.core.rate_limits import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture()
def db_session(monkeypatch):
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(main_module, "engine", engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
