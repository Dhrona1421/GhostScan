from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.project import Project
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator
from app.workers import scan_tasks


def _worker_job(db_session, *, target="example.com", authorized=True, scoped=True, status=ScanStatus.QUEUED):
    user = User(
        email=f"worker-{db_session.query(User).count()}@example.com",
        full_name="Worker Test",
        hashed_password=hash_password("SuperSecret1"),
        role=UserRole.ADMIN,
    )
    db_session.add(user)
    db_session.flush()
    project = Project(name="Worker project", owner_id=user.id, authorization_confirmed=authorized)
    db_session.add(project)
    db_session.flush()
    if scoped:
        db_session.add(
            ProjectScope(
                project_id=project.id,
                hostname="example.com",
                authorization_reference="WORKER-TEST-REF",
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                created_by_id=user.id,
            )
        )
    job = ScanJob(
        project_id=project.id,
        triggered_by_id=user.id,
        scan_type=ScanType.FULL_RECON,
        target=target,
        status=status,
    )
    db_session.add(job)
    db_session.commit()
    return job.id


def _forbid_network(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("legacy network helper must not run")

    monkeypatch.setattr(scan_tasks.recon, "resolve_dns_records", unexpected)
    monkeypatch.setattr(scan_tasks.recon, "fetch_http_headers", unexpected)
    monkeypatch.setattr(scan_tasks.recon, "fetch_ssl_certificate", unexpected)


def test_scan_submission_requires_exact_scope_and_never_queues(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(email="scan-admin@example.com", full_name="Admin", password="SuperSecret1"),
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "scan-admin@example.com", "password": "SuperSecret1"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post(
        "/api/v1/projects",
        json={"name": "Lab", "authorization_confirmed": True},
        headers=headers,
    ).json()

    for target in ("127.0.0.1", "127.1", "169.254.169.254", "https://example.com"):
        invalid = client.post(
            f"/api/v1/projects/{project['id']}/scans",
            json={"scan_type": "full_recon", "target": target},
            headers=headers,
        )
        assert invalid.status_code == 422

    out_of_scope = client.post(
        f"/api/v1/projects/{project['id']}/scans",
        json={"scan_type": "full_recon", "target": "example.com"},
        headers=headers,
    )
    assert out_of_scope.status_code == 403

    scope = client.post(
        f"/api/v1/projects/{project['id']}/scope",
        json={
            "hostname": "example.com",
            "authorization_reference": "SCAN-TEST-REF",
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
            "confirm_authorized": True,
        },
        headers=headers,
    )
    assert scope.status_code == 201
    in_scope = client.post(
        f"/api/v1/projects/{project['id']}/scans",
        json={"scan_type": "full_recon", "target": "EXAMPLE.COM."},
        headers=headers,
    )
    assert in_scope.status_code == 503
    assert db_session.query(ScanJob).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="scan.denied").count() == 2


def test_worker_rechecks_scope_then_stays_disabled_without_network(db_session, monkeypatch):
    job_id = _worker_job(db_session, scoped=True)
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    _forbid_network(monkeypatch)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "scope enforcement unavailable"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.FAILED
    assert db_session.get(ScanJob, job_id).error_message.startswith("Scanning disabled")
    assert db_session.query(ActivityLog).filter_by(action="scan.worker_denied").count() == 1


def test_worker_rejects_unscoped_target_before_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scoped=False)
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    _forbid_network(monkeypatch)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "target outside active project scope"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert job.error_message == "Target is not covered by active exact-host project scope."
    audit = db_session.query(ActivityLog).filter_by(action="scan.worker_denied").one()
    assert "target_not_in_active_scope" in audit.detail


def test_worker_rejects_expired_scope_before_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scoped=True)
    scope = db_session.query(ProjectScope).one()
    scope.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    _forbid_network(monkeypatch)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "target outside active project scope"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.FAILED


def test_worker_rejects_project_without_current_authorization(db_session, monkeypatch):
    job_id = _worker_job(db_session, authorized=False, scoped=True)
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    _forbid_network(monkeypatch)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "unauthorized"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert "authorization not confirmed" in job.error_message


def test_cancelled_job_remains_cancelled(db_session, monkeypatch):
    job_id = _worker_job(db_session, status=ScanStatus.CANCELLED)
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    assert scan_tasks.run_scan_job.run(job_id) == {"error": "job is not runnable"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.CANCELLED
