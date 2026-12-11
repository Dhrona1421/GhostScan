from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.core.database import Base


def test_fresh_database_upgrade_matches_models(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'fresh.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    assert set(Base.metadata.tables) <= set(inspector.get_table_names())
    for name, table in Base.metadata.tables.items():
        assert set(table.columns.keys()) == {column["name"] for column in inspector.get_columns(name)}
    engine.dispose()


def test_legacy_database_requires_explicit_stamp(tmp_path, monkeypatch):
    import pytest
    url = f"sqlite:///{tmp_path / 'existing.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "20261211_bootstrap")
    engine = create_engine(url)
    with engine.begin() as connection:
        from sqlalchemy import text
        connection.execute(text("DROP TABLE alembic_version"))
    with pytest.raises(RuntimeError, match="Database is not empty"):
        command.upgrade(Config("alembic.ini"), "head")
    # Only after an operator has compared the database with the frozen baseline.
    command.stamp(Config("alembic.ini"), "20261211_baseline")
    command.upgrade(Config("alembic.ini"), "head")
    engine.dispose()


def test_project_org_migration_preserves_existing_project_and_domain(tmp_path, monkeypatch):
    from sqlalchemy import text
    url = f"sqlite:///{tmp_path / 'before_assignment.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "20261211_orgs")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, full_name, hashed_password, role, is_active) VALUES (1, 'u@example.com', 'User', 'hash', 'ANALYST', 1)"))
        conn.execute(text("INSERT INTO projects (id, name, status, authorization_confirmed, owner_id) VALUES (1, 'Legacy', 'ACTIVE', 1, 1)"))
        conn.execute(text("INSERT INTO domains (id, project_id, name, is_root) VALUES (1, 1, 'example.com', 1)"))
    command.upgrade(Config("alembic.ini"), "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name, organization_id FROM projects WHERE id=1")).one() == ("Legacy", None)
        assert conn.execute(text("SELECT project_id, name FROM domains WHERE id=1")).one() == (1, "example.com")
    engine.dispose()
