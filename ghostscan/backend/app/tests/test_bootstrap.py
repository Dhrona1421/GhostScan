import pytest

from app.models.bootstrap import BootstrapState
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import BootstrapError, bootstrap_administrator


def payload(email="first@example.com", password="SuperSecret1"):
    return UserCreate(email=email, full_name="Administrator", password=password)


def test_bootstrap_atomic_and_one_time(db_session):
    user = bootstrap_administrator(db_session, payload())
    assert user.role == UserRole.ADMIN
    assert user.hashed_password != "SuperSecret1"
    assert db_session.get(BootstrapState, 1).administrator_id == user.id
    event = db_session.query(ActivityLog).filter_by(action="auth.bootstrap").one()
    assert event.user_id == user.id and "SuperSecret1" not in event.detail
    # Even if all administrators are later demoted, setup remains disabled.
    user.role = UserRole.VIEWER
    db_session.commit()
    with pytest.raises(BootstrapError):
        bootstrap_administrator(db_session, payload("second@example.com"))
    assert db_session.query(User).count() == 1


def test_existing_admin_disables_setup_without_marker(db_session):
    db_session.add(User(email="old@example.com", full_name="Existing", hashed_password="hash", role=UserRole.ADMIN))
    db_session.commit()
    with pytest.raises(BootstrapError):
        bootstrap_administrator(db_session, payload())
    assert db_session.query(User).count() == 1


def test_existing_viewer_not_promoted(db_session):
    db_session.add(User(email="first@example.com", full_name="Existing", hashed_password="hash", role=UserRole.VIEWER))
    db_session.commit()
    with pytest.raises(BootstrapError):
        bootstrap_administrator(db_session, payload())
    assert db_session.query(User).one().role == UserRole.VIEWER
    assert db_session.get(BootstrapState, 1) is None


def test_existing_viewers_do_not_prevent_new_local_admin(db_session):
    db_session.add(User(email="viewer@example.com", full_name="Existing", hashed_password="hash", role=UserRole.VIEWER))
    db_session.commit()
    assert bootstrap_administrator(db_session, payload()).role == UserRole.ADMIN
    assert db_session.query(User).count() == 2


def test_bcrypt_byte_limit_fails_without_changes(db_session):
    with pytest.raises(BootstrapError):
        bootstrap_administrator(db_session, payload(password="é" * 40))
    assert db_session.query(User).count() == 0
    assert db_session.get(BootstrapState, 1) is None


def test_registration_cannot_create_admin(client):
    result = client.post("/api/v1/auth/register", json={"email": "new@example.com", "full_name": "New", "password": "SuperSecret1", "role": "admin"})
    assert result.status_code == 201
    assert result.json()["role"] == "viewer"
    token = client.post("/api/v1/auth/login", json={"email": "new@example.com", "password": "SuperSecret1"}).json()["access_token"]
    assert client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"}).status_code == 403



def test_failed_commit_rolls_back_user_marker_and_audit(db_session, monkeypatch):
    def fail_commit():
        raise RuntimeError("simulated commit failure")
    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError):
        bootstrap_administrator(db_session, payload())
    assert db_session.query(User).count() == 0
    assert db_session.query(ActivityLog).count() == 0
    assert db_session.get(BootstrapState, 1) is None


def test_startup_marks_existing_administrator(db_session):
    from fastapi.testclient import TestClient
    from app.main import app
    admin = User(email="old@example.com", full_name="Existing", hashed_password="hash", role=UserRole.ADMIN)
    db_session.add(admin)
    db_session.commit()
    with TestClient(app):
        db_session.expire_all()
        assert db_session.get(BootstrapState, 1).administrator_id == admin.id


def test_targeted_migration_preserves_existing_admin(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from app.core.config import settings
    from app.core.database import Base

    db_path = tmp_path / "legacy.db"
    url = f"sqlite:///{db_path}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    Base.metadata.tables["organization_members"].drop(engine)
    Base.metadata.tables["organizations"].drop(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE bootstrap_state"))
        connection.execute(text("INSERT INTO users (email, full_name, hashed_password, role, is_active) VALUES ('old@example.com', 'Existing', 'hash', 'ADMIN', 1)"))
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    config = Config("alembic.ini")
    command.stamp(config, "20261211_baseline")
    command.upgrade(config, "20261211_bootstrap")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT administrator_id FROM bootstrap_state WHERE id = 1")).scalar_one() == 1
        assert connection.execute(text("SELECT email FROM users")).scalar_one() == "old@example.com"
    # create_all may have created this table before migration on another install.
    # Re-running the revision on such a schema is covered by a separate database.
    engine.dispose()




def test_role_change_is_audited(client, db_session):
    bootstrap_administrator(db_session, payload())
    client.post("/api/v1/auth/register", json={"email": "viewer@example.com", "full_name": "Viewer", "password": "SuperSecret1"})
    token = client.post("/api/v1/auth/login", json={"email": "first@example.com", "password": "SuperSecret1"}).json()["access_token"]
    viewer = db_session.query(User).filter_by(email="viewer@example.com").one()
    response = client.patch(f"/api/v1/users/{viewer.id}/role?role=analyst", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    audit = db_session.query(ActivityLog).filter_by(action="user.role_changed").one()
    assert audit.user_id != viewer.id and f"user_id={viewer.id}" in audit.detail


def test_demo_seed_rejects_non_development(monkeypatch):
    from app import seed
    monkeypatch.setattr(seed.settings, "ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="only in development"):
        seed.seed("admin@example.com")


def test_cli_refuses_noninteractive_input(monkeypatch, capsys):
    from app import bootstrap
    monkeypatch.setattr(bootstrap.sys.stdin, "isatty", lambda: False)
    assert bootstrap.main() == 1
    assert "interactive terminal" in capsys.readouterr().err


def test_migration_when_startup_already_created_marker_table(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from app.core.config import settings
    from app.core.database import Base

    url = f"sqlite:///{tmp_path / 'created.db'}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    Base.metadata.tables["organization_members"].drop(engine)
    Base.metadata.tables["organizations"].drop(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users (email, full_name, hashed_password, role, is_active) VALUES ('old@example.com', 'Existing', 'hash', 'ADMIN', 1)"))
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    command.stamp(Config("alembic.ini"), "20261211_baseline")
    command.upgrade(Config("alembic.ini"), "20261211_bootstrap")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT administrator_id FROM bootstrap_state")).scalar_one() == 1
    engine.dispose()


def test_demo_seed_uses_existing_admin_without_creating_account(db_session, monkeypatch):
    from app import seed
    from app.models.project import Project
    from sqlalchemy.orm import sessionmaker
    admin = bootstrap_administrator(db_session, payload())
    monkeypatch.setattr(seed.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(seed, "engine", db_session.get_bind())
    monkeypatch.setattr(seed, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    seed.seed(admin.email)
    seed.seed(admin.email)
    db_session.expire_all()
    assert db_session.query(User).count() == 1
    assert db_session.query(Project).filter_by(owner_id=admin.id).one().name.startswith("DEMO")
