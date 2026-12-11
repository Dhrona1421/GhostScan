from sqlalchemy.orm import sessionmaker

from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.workers import scan_tasks
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def test_scan_submission_is_denied_without_scope_engine(client, db_session):
    bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    token = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "SuperSecret1"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post("/api/v1/projects", json={"name": "Lab", "authorization_confirmed": True}, headers=headers).json()
    for target in ("127.0.0.1", "example.com", "169.254.169.254"):
        response = client.post(f"/api/v1/projects/{project['id']}/scans", json={"scan_type": "full_recon", "target": target}, headers=headers)
        assert response.status_code == 503
    assert db_session.query(ScanJob).count() == 0


def test_queued_job_fails_closed_without_network(db_session, monkeypatch):
    job = ScanJob(project_id=1, triggered_by_id=1, scan_type=ScanType.FULL_RECON, target="example.com", status=ScanStatus.QUEUED)
    db_session.add(job)
    db_session.commit()
    job_id = job.id
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    def unexpected(*args, **kwargs):
        raise AssertionError("network helper called")
    monkeypatch.setattr(scan_tasks.recon, "resolve_dns_records", unexpected)
    monkeypatch.setattr(scan_tasks.recon, "fetch_http_headers", unexpected)
    monkeypatch.setattr(scan_tasks.recon, "fetch_ssl_certificate", unexpected)
    assert scan_tasks.run_scan_job.run(job_id) == {"error": "scope enforcement unavailable"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.FAILED


def test_cancelled_job_remains_cancelled(db_session, monkeypatch):
    job = ScanJob(project_id=1, triggered_by_id=1, scan_type=ScanType.DNS_LOOKUP, target="example.com", status=ScanStatus.CANCELLED)
    db_session.add(job)
    db_session.commit()
    job_id = job.id
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    assert scan_tasks.run_scan_job.run(job_id) == {"error": "job is not runnable"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.CANCELLED
