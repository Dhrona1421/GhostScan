import json
import pytest
from app.models.organization import Organization, OrganizationMember
from app.models.project import Project
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.services.project_backfill import Mapping, apply, load_manifest, plan


def test_reviewed_backfill_preflight_and_resume(db_session):
    actor = User(email="admin@example.com", full_name="Admin", hashed_password="hash", role=UserRole.ADMIN)
    owner = User(email="owner@example.com", full_name="Owner", hashed_password="hash", role=UserRole.ANALYST)
    db_session.add_all([actor, owner]); db_session.flush()
    org = Organization(name="Organization"); db_session.add(org); db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, user_id=owner.id, role="member"))
    p1 = Project(name="One", owner_id=owner.id, authorization_confirmed=True)
    p2 = Project(name="Two", owner_id=owner.id, authorization_confirmed=True)
    db_session.add_all([p1, p2]); db_session.commit()
    first = Mapping(project_id=p1.id, expected_owner_id=owner.id, organization_id=org.id)
    invalid = Mapping(project_id=p2.id, expected_owner_id=actor.id, organization_id=org.id)
    assert [state for _, state in plan(db_session, [first, invalid])] == ["ready", "missing project or owner changed"]
    with pytest.raises(ValueError, match="Preflight failed"):
        apply(db_session, [first, invalid], actor)
    db_session.refresh(p1)
    assert p1.organization_id is None
    assert apply(db_session, [first], actor) == [(p1.id, "assigned")]
    assert apply(db_session, [first], actor) == [(p1.id, "already assigned")]
    assert db_session.query(ActivityLog).filter_by(action="project.organization_assigned").count() == 1
    actor.role = UserRole.VIEWER; db_session.commit()
    with pytest.raises(ValueError, match="administrator"):
        apply(db_session, [first], actor)


def test_manifest_validation_and_digest(tmp_path):
    path = tmp_path / "mapping.json"
    entry = {"project_id": 1, "expected_owner_id": 2, "organization_id": 3}
    path.write_text(json.dumps([entry]))
    digest, rows = load_manifest(str(path))
    assert len(digest) == 64 and rows[0].project_id == 1
    path.write_text(json.dumps([entry, entry]))
    with pytest.raises(ValueError, match="unique"):
        load_manifest(str(path))
    path.write_text(json.dumps([{**entry, "project_id": "1"}]))
    with pytest.raises(ValueError):
        load_manifest(str(path))


def test_cli_dry_run_and_digest_confirmation(db_session, tmp_path, monkeypatch, capsys):
    import sys
    from sqlalchemy.orm import sessionmaker
    from app import project_backfill
    actor = User(email="admin@example.com", full_name="Admin", hashed_password="hash", role=UserRole.ADMIN)
    db_session.add(actor); db_session.flush()
    org = Organization(name="Org"); db_session.add(org); db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, user_id=actor.id, role="owner"))
    project = Project(name="Legacy", owner_id=actor.id, authorization_confirmed=True)
    db_session.add(project); db_session.commit()
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps([{"project_id": project.id, "expected_owner_id": actor.id, "organization_id": org.id}]))
    digest, _ = load_manifest(str(path))
    monkeypatch.setattr(project_backfill, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    monkeypatch.setattr(sys, "argv", ["project_backfill", "--manifest", str(path), "--actor-id", str(actor.id)])
    assert project_backfill.main() == 0
    assert digest in capsys.readouterr().out
    db_session.expire_all(); assert db_session.get(Project, project.id).organization_id is None
    monkeypatch.setattr(sys, "argv", ["project_backfill", "--manifest", str(path), "--actor-id", str(actor.id), "--apply", "--confirm-sha256", "wrong"])
    assert project_backfill.main() == 1
    db_session.expire_all(); assert db_session.get(Project, project.id).organization_id is None
    monkeypatch.setattr(sys, "argv", ["project_backfill", "--manifest", str(path), "--actor-id", str(actor.id), "--apply", "--confirm-sha256", digest])
    assert project_backfill.main() == 0
    db_session.expire_all(); assert db_session.get(Project, project.id).organization_id == org.id
