from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.asset import Domain, Host, Technology
from app.models.project import Project
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator
from app.services.safe_transport import OutboundDenied
from app.workers import scan_tasks


def _worker_job(
    db_session,
    *,
    target="example.com",
    authorized=True,
    scoped=True,
    status=ScanStatus.QUEUED,
    scan_type=ScanType.FULL_RECON,
):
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
        scan_type=scan_type,
        target=target,
        status=status,
    )
    db_session.add(job)
    db_session.commit()
    return job.id


def _forbid_legacy_network(monkeypatch):
    from app.services import recon

    def unexpected(*args, **kwargs):
        raise AssertionError("legacy recon network helper must not run")

    monkeypatch.setattr(recon, "resolve_dns_records", unexpected)
    monkeypatch.setattr(recon, "fetch_http_headers", unexpected)
    monkeypatch.setattr(recon, "fetch_ssl_certificate", unexpected)


class _FakeDNSObservation:
    def as_dict(self):
        return {
            "A": ["8.8.8.8"],
            "AAAA": [],
            "CNAME": [],
            "MX": [],
            "NS": [],
            "TXT": [],
            "SOA": [],
            "_meta": {
                "resolved_addresses": ["8.8.8.8"],
                "query_errors": {},
                "ttls_seconds": {"A": 60},
                "observed_at": "2026-12-11T00:00:00+00:00",
            },
        }


class _FakeTransport:
    instances = []

    def __init__(self, hostname, scope_validator, *, operation_check=None, **kwargs):
        self.hostname = hostname
        self.scope_validator = scope_validator
        self.operation_check = operation_check or (lambda: None)
        self.deadlines = []
        self.calls = []
        self.operation_check()
        assert self.scope_validator(hostname)
        type(self).instances.append(self)

    def _before_observation(self, name, deadline):
        self.operation_check()
        if not self.scope_validator(self.hostname):
            raise OutboundDenied("Target is not covered by active exact-host project scope.")
        assert deadline is not None
        self.deadlines.append(deadline)
        self.calls.append(name)

    def resolve_dns_records(self, *, deadline=None):
        self._before_observation("dns", deadline)
        return _FakeDNSObservation()

    def inspect_tls(self, *, deadline=None):
        self._before_observation("tls", deadline)
        return {
            "hostname": self.hostname,
            "peer_ip": "8.8.8.8",
            "tls_version": "TLSv1.3",
            "certificate_validated": True,
            "subject": "CN=example.com",
            "issuer": "CN=example.com",
            "subject_alt_names": [self.hostname],
            "sha256_fingerprint": "a" * 64,
            "certificate_chain": [],
            "observed_at": "2026-12-11T00:00:00+00:00",
        }

    def fetch_http_metadata(self, *, deadline=None):
        self._before_observation("http", deadline)
        return {
            "hostname": self.hostname,
            "connected_hostname": self.hostname,
            "peer_ip": "8.8.8.8",
            "status_code": 200,
            "headers": {"server": "nginx/1.25.4", "content-type": "text/html"},
            "web_server": "nginx/1.25.4" * 30,
            "page_title": "Inventory",
            "html_metadata": {"generator": None, "script_paths": [], "markers": []},
            "security_headers": {},
            "missing_security_headers": ["strict-transport-security"],
            "technologies": [
                {
                    "name": "Nginx",
                    "category": "Web server " * 20,
                    "version": "1.25.4" * 20,
                    "confidence": "medium",
                    "confidence_score": 0.7,
                    "evidence": [{"source": "http_header", "name": "server", "value": "nginx/1.25.4"}],
                }
            ],
            "tls": None,
            "redirect": None,
            "redirect_history": [],
            "response_bytes_observed": 9,
            "response_body_truncated": False,
            "response_time_ms": 2.0,
            "observed_at": "2026-12-11T00:00:00+00:00",
        }


def _patch_worker(monkeypatch, db_session, transport=_FakeTransport, *, allow_test_execution=False):
    monkeypatch.setattr(scan_tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))
    monkeypatch.setattr(scan_tasks, "ScopeAwareTransport", transport)
    if allow_test_execution:
        # Exercise worker lifecycle logic only with the in-memory fake transport.
        monkeypatch.setattr(scan_tasks, "scan_execution_available", lambda: True)
    _forbid_legacy_network(monkeypatch)
    if hasattr(transport, "instances"):
        transport.instances = []


def test_scan_submission_requires_exact_scope_and_stays_fail_closed(client, db_session, monkeypatch):
    from app.api.routes import scans as scans_route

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

    def forbidden_enqueue(*args, **kwargs):
        raise AssertionError("closed API gate must not enqueue a Celery task")

    monkeypatch.setattr(scan_tasks.run_scan_job, "apply_async", forbidden_enqueue)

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

    unsupported = client.post(
        f"/api/v1/projects/{project['id']}/scans",
        json={"scan_type": "subdomain_enumeration", "target": "example.com"},
        headers=headers,
    )
    assert unsupported.status_code == 422

    response = client.post(
        f"/api/v1/projects/{project['id']}/scans",
        json={"scan_type": "full_recon", "target": "EXAMPLE.COM."},
        headers=headers,
    )
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Scan submissions are disabled pending independent security review. No scan job was created."
    )
    assert db_session.query(ScanJob).count() == 0

    # The API has no queueing implementation even if the shared worker gate is
    # accidentally flipped; only a separately reviewed route change can submit.
    monkeypatch.setattr(scans_route, "scan_execution_available", lambda: True)
    toggled_gate = client.post(
        f"/api/v1/projects/{project['id']}/scans",
        json={"scan_type": "dns_lookup", "target": "example.com"},
        headers=headers,
    )
    assert toggled_gate.status_code == 503
    assert toggled_gate.json()["detail"] == (
        "Scan submission path is not implemented in this revision. No scan job was created."
    )
    assert db_session.query(ScanJob).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="scan.denied").count() == 4
    assert db_session.query(ActivityLog).filter_by(action="scan.queued").count() == 0


@pytest.mark.parametrize("status", [ScanStatus.QUEUED, ScanStatus.RUNNING])
def test_existing_scan_job_can_be_cancelled_without_submission(client, db_session, status):
    job_id = _worker_job(db_session, status=status)
    job = db_session.get(ScanJob, job_id)
    actor = db_session.get(User, job.triggered_by_id)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": actor.email, "password": "SuperSecret1"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post(
        f"/api/v1/projects/{job.project_id}/scans/{job.id}/cancel",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    db_session.expire_all()
    cancelled = db_session.get(ScanJob, job_id)
    assert cancelled.status == ScanStatus.CANCELLED
    assert cancelled.error_message == "Scan cancelled by user."
    assert cancelled.finished_at is not None
    assert db_session.query(ActivityLog).filter_by(action="scan.cancelled").count() == 1


def test_worker_enforces_result_summary_byte_limit():
    oversized = {"observation": "x" * scan_tasks.MAX_SCAN_RESULT_BYTES}

    with pytest.raises(OutboundDenied, match="storage bound"):
        scan_tasks._bounded_result_size(oversized)


def test_worker_gate_rejects_scoped_queued_job_before_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scan_type=ScanType.DNS_LOOKUP)
    _patch_worker(monkeypatch, db_session, transport=object)

    assert scan_tasks.scan_execution_available() is False
    assert scan_tasks.run_scan_job.run(job_id) == {"error": "scan execution disabled"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert job.error_message == "Outbound observations are disabled pending independent security review."
    assert job.started_at is None
    assert job.progress == 0
    assert db_session.query(Domain).count() == 0
    assert db_session.query(Host).count() == 0
    audit = db_session.query(ActivityLog).filter_by(action="scan.worker_denied").one()
    assert "reason=independent_security_review_pending" in audit.detail


def test_worker_persists_only_bounded_transport_results(db_session, monkeypatch):
    _FakeTransport.instances = []
    job_id = _worker_job(db_session, scan_type=ScanType.FULL_RECON)
    _patch_worker(monkeypatch, db_session, allow_test_execution=True)

    result = scan_tasks.run_scan_job.run(job_id)

    assert result == {"status": "completed", "job_id": job_id}
    assert _FakeTransport.instances[0].calls == ["dns", "tls", "http"]
    assert len(set(_FakeTransport.instances[0].deadlines)) == 1
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.COMPLETED
    assert job.progress == 100
    assert set(job.result_summary) == {"dns_records", "ssl_certificate", "http", "technologies"}
    domain = db_session.query(Domain).one()
    assert domain.dns_records["_meta"]["resolved_addresses"] == ["8.8.8.8"]
    assert domain.ssl_certificate["certificate_validated"] is True
    host = db_session.query(Host).one()
    assert host.ip_address == "8.8.8.8"
    assert host.hostname == "example.com"
    assert host.http_headers["server"] == "nginx/1.25.4"
    assert len(host.web_server) == 255
    technology = db_session.query(Technology).one()
    assert technology.name == "Nginx"
    assert len(technology.category) == 128
    assert len(technology.version) == 64
    assert db_session.query(ProjectScope).count() == 1
    assert db_session.query(ActivityLog).filter_by(action="scan.completed").count() == 1


def test_worker_does_not_authorize_or_persist_a_discovered_hostname(db_session, monkeypatch):
    class DiscoveredHostTransport(_FakeTransport):
        def fetch_http_metadata(self, *, deadline=None):
            result = super().fetch_http_metadata(deadline=deadline)
            result["connected_hostname"] = "child.example.com"
            return result

    job_id = _worker_job(db_session, scan_type=ScanType.HTTP_FINGERPRINT)
    _patch_worker(monkeypatch, db_session, transport=DiscoveredHostTransport, allow_test_execution=True)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "observation denied"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert job.result_summary is None
    assert db_session.query(ProjectScope).count() == 1
    assert db_session.query(Domain).count() == 0
    assert db_session.query(Host).count() == 0
    assert db_session.query(Technology).count() == 0


def test_worker_rejects_unscoped_target_before_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scoped=False)
    _patch_worker(monkeypatch, db_session, transport=object)

    result = scan_tasks.run_scan_job.run(job_id)

    assert result == {"error": "target outside active project scope"}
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
    _patch_worker(monkeypatch, db_session, transport=object)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "target outside active project scope"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.FAILED


def test_worker_rejects_project_without_current_authorization(db_session, monkeypatch):
    job_id = _worker_job(db_session, authorized=False, scoped=True)
    _patch_worker(monkeypatch, db_session, transport=object)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "unauthorized"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert "authorization not confirmed" in job.error_message


def test_unsupported_legacy_scan_type_never_reaches_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scan_type=ScanType.SUBDOMAIN_ENUM)
    _patch_worker(monkeypatch, db_session, transport=object)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "scan type not supported"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert "Only bounded DNS" in job.error_message


def test_worker_preserves_cancellation_during_observation(db_session, monkeypatch):
    job_id = _worker_job(db_session, scan_type=ScanType.FULL_RECON)

    class CancellingTransport(_FakeTransport):
        def resolve_dns_records(self, *, deadline=None):
            self._before_observation("dns", deadline)
            with scan_tasks.SessionLocal() as cancel_db:
                job = cancel_db.get(ScanJob, job_id)
                job.status = ScanStatus.CANCELLED
                job.error_message = "Scan cancelled by user."
                job.finished_at = datetime.now(timezone.utc)
                cancel_db.commit()
            self.operation_check()
            return _FakeDNSObservation()

    _patch_worker(monkeypatch, db_session, transport=CancellingTransport, allow_test_execution=True)
    result = scan_tasks.run_scan_job.run(job_id)

    assert result == {"error": "cancelled"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.CANCELLED
    assert db_session.query(Domain).count() == 0


def test_worker_rechecks_scope_before_each_observation_and_keeps_prior_result(db_session, monkeypatch):
    job_id = _worker_job(db_session, scan_type=ScanType.FULL_RECON)

    class RevokingTransport(_FakeTransport):
        def inspect_tls(self, *, deadline=None):
            with scan_tasks.SessionLocal() as revoke_db:
                scope = revoke_db.query(ProjectScope).one()
                scope.revoked_at = datetime.now(timezone.utc)
                scope.revoked_by_id = scope.created_by_id
                scope.revocation_reason = "test revoke"
                revoke_db.commit()
            self._before_observation("tls", deadline)
            return super().inspect_tls(deadline=deadline)

    _patch_worker(monkeypatch, db_session, transport=RevokingTransport, allow_test_execution=True)
    result = scan_tasks.run_scan_job.run(job_id)

    assert result == {"error": "observation denied"}
    assert RevokingTransport.instances[0].calls == ["dns"]
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert job.result_summary["dns_records"]["A"] == ["8.8.8.8"]
    assert db_session.query(Domain).one().dns_records["A"] == ["8.8.8.8"]
    assert db_session.query(ActivityLog).filter_by(action="scan.worker_denied").count() == 1


def test_worker_total_deadline_fails_closed_before_transport(db_session, monkeypatch):
    job_id = _worker_job(db_session, scan_type=ScanType.DNS_LOOKUP)
    _patch_worker(monkeypatch, db_session, allow_test_execution=True)
    monkeypatch.setattr(scan_tasks, "MAX_SCAN_JOB_SECONDS", -1.0)

    assert scan_tasks.run_scan_job.run(job_id) == {"error": "deadline exceeded"}
    db_session.expire_all()
    job = db_session.get(ScanJob, job_id)
    assert job.status == ScanStatus.FAILED
    assert job.error_message == "Scan exceeded its total execution deadline."
    assert _FakeTransport.instances == []


def test_cancelled_job_remains_cancelled(db_session, monkeypatch):
    job_id = _worker_job(db_session, status=ScanStatus.CANCELLED)
    _patch_worker(monkeypatch, db_session)
    assert scan_tasks.run_scan_job.run(job_id) == {"error": "job is not runnable"}
    db_session.expire_all()
    assert db_session.get(ScanJob, job_id).status == ScanStatus.CANCELLED
