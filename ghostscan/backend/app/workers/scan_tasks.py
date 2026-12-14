"""Fail-closed Celery task for bounded DNS/TLS/HTTP observations.

The task revalidates project authorization and exact-host scope, but the shared
execution gate rejects every queued job before claim or transport construction.
The bounded implementation remains available for isolated synthetic tests only.
Port discovery, vulnerability probes, and legacy recon helpers are excluded.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Callable

from app.core.database import SessionLocal
from app.models.asset import Domain, Host, Technology
from app.models.project import Project, ProjectStatus
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.services.project_scope import (
    InvalidScopeHostname,
    canonicalize_hostname,
    get_active_scope_for_target,
)
from app.services.scan_gate import SUPPORTED_SCAN_TYPES, scan_execution_available
from app.services.safe_transport import (
    OutboundDenied,
    ScopeAwareTransport,
    validate_public_address,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

MAX_SCAN_JOB_SECONDS = 60.0
MAX_SCAN_RESULT_BYTES = 512 * 1024


class ScanCancelled(OutboundDenied):
    """The user or another control plane cancelled the scan job."""


class ScanDeadlineExceeded(OutboundDenied):
    """The total wall-clock budget for this scan job has expired."""


class _JobGuard:
    """Read live job, project, and exact-host scope state from the database."""

    def __init__(self, job_id: int, project_id: int, target: str, deadline: float) -> None:
        self.job_id = job_id
        self.project_id = project_id
        self.target = target
        self.deadline = deadline

    def _check_live_job(self, db) -> ScanJob:
        job = db.get(ScanJob, self.job_id)
        if job is None or job.status == ScanStatus.CANCELLED:
            raise ScanCancelled("Scan was cancelled or removed.")
        if job.status != ScanStatus.RUNNING:
            raise ScanCancelled("Scan is no longer running.")
        if time.monotonic() >= self.deadline:
            raise ScanDeadlineExceeded("Scan exceeded its total execution deadline.")
        return job

    def check_running(self) -> None:
        with SessionLocal() as monitor_db:
            self._check_live_job(monitor_db)

    def scope_is_active(self, hostname: str) -> bool:
        """Return whether this hostname is still explicitly scoped right now."""
        try:
            canonical = canonicalize_hostname(hostname)
        except InvalidScopeHostname:
            return False
        with SessionLocal() as monitor_db:
            self._check_live_job(monitor_db)
            project = monitor_db.get(Project, self.project_id)
            if (
                project is None
                or not project.authorization_confirmed
                or project.status != ProjectStatus.ACTIVE
            ):
                return False
            active = get_active_scope_for_target(monitor_db, project, canonical) is not None
        if time.monotonic() >= self.deadline:
            raise ScanDeadlineExceeded("Scan exceeded its total execution deadline.")
        return active

    def require_scope(self, hostname: str) -> None:
        if not self.scope_is_active(hostname):
            raise OutboundDenied("Target is not covered by active exact-host project scope.")


def _record_event(db, user_id: int | None, action: str, detail: str) -> None:
    db.add(ActivityLog(user_id=user_id, action=action, detail=detail[:1024]))


def _worker_detail(job_id: int, project_id: int, reason: str) -> str:
    return f"job_id={job_id}; project_id={project_id}; reason={reason}"


def _finish_cancelled(db, job_id: int) -> dict[str, str]:
    db.rollback()
    now = datetime.now(timezone.utc)
    changed = (
        db.query(ScanJob)
        .filter(
            ScanJob.id == job_id,
            ScanJob.status.in_((ScanStatus.QUEUED, ScanStatus.RUNNING)),
        )
        .update(
            {
                ScanJob.status: ScanStatus.CANCELLED,
                ScanJob.error_message: "Scan cancelled.",
                ScanJob.finished_at: now,
            },
            synchronize_session=False,
        )
    )
    if changed:
        job = db.get(ScanJob, job_id)
        if job:
            _record_event(
                db,
                job.triggered_by_id,
                "scan.cancelled",
                _worker_detail(job_id, job.project_id, "worker_observed_cancellation"),
            )
        db.commit()
    else:
        db.rollback()
    return {"error": "cancelled"}


def _finish_failed(
    db,
    job_id: int,
    *,
    reason: str,
    error: str,
    message: str,
    audit_action: str = "scan.failed",
) -> dict[str, str]:
    db.rollback()
    now = datetime.now(timezone.utc)
    changed = (
        db.query(ScanJob)
        .filter(
            ScanJob.id == job_id,
            ScanJob.status.in_((ScanStatus.QUEUED, ScanStatus.RUNNING)),
        )
        .update(
            {
                ScanJob.status: ScanStatus.FAILED,
                ScanJob.error_message: message[:1024],
                ScanJob.finished_at: now,
            },
            synchronize_session=False,
        )
    )
    if changed:
        job = db.get(ScanJob, job_id)
        if job:
            _record_event(
                db,
                job.triggered_by_id,
                audit_action,
                _worker_detail(job_id, job.project_id, reason),
            )
        db.commit()
        return {"error": error}

    db.rollback()
    current = db.get(ScanJob, job_id)
    if current is not None and current.status == ScanStatus.CANCELLED:
        return _finish_cancelled(db, job_id)
    return {"error": "job is not runnable"}


def _reject_queued_job(
    db,
    job: ScanJob,
    *,
    reason: str,
    error: str,
    message: str,
) -> dict[str, str]:
    return _finish_failed(
        db,
        job.id,
        reason=reason,
        error=error,
        message=message,
        audit_action="scan.worker_denied",
    )


def _bounded_result_size(summary: dict[str, Any]) -> None:
    try:
        encoded = json.dumps(
            summary,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise OutboundDenied("Observation result could not be encoded safely.") from exc
    if len(encoded) > MAX_SCAN_RESULT_BYTES:
        raise OutboundDenied("Observation result exceeded the configured storage bound.")


def _persist_stage(
    db,
    job_id: int,
    summary: dict[str, Any],
    progress: int,
    guard: _JobGuard,
    *,
    write_assets: Callable[[Any], None] | None = None,
    additional_scope_hosts: tuple[str, ...] = (),
) -> None:
    guard.check_running()
    guard.require_scope(guard.target)
    for hostname in additional_scope_hosts:
        guard.require_scope(hostname)
    _bounded_result_size(summary)

    # The status predicate is important: cancellation and this write serialize
    # on the scan_jobs row. A cancelled job cannot be changed back to RUNNING or
    # have a later stage committed over the cancellation.
    changed = (
        db.query(ScanJob)
        .filter(ScanJob.id == job_id, ScanJob.status == ScanStatus.RUNNING)
        .update(
            {ScanJob.result_summary: summary, ScanJob.progress: progress},
            synchronize_session=False,
        )
    )
    if not changed:
        db.rollback()
        raise ScanCancelled("Scan was cancelled before the result could be stored.")
    if write_assets is not None:
        write_assets(db)
    db.commit()


def _get_or_create_domain(db, project_id: int, hostname: str) -> Domain:
    domain = (
        db.query(Domain)
        .filter(Domain.project_id == project_id, Domain.name == hostname)
        .first()
    )
    if domain is None:
        domain = Domain(project_id=project_id, name=hostname, is_root=True)
        db.add(domain)
        db.flush()
    return domain


def _store_http_observation(
    db,
    project_id: int,
    result: dict[str, Any],
    technologies: list[dict[str, Any]],
) -> None:
    peer_ip = result.get("peer_ip")
    hostname = result.get("connected_hostname")
    if not peer_ip or not hostname:
        return

    # Only the transport's actual pinned peer is persisted as a host. Validate
    # both values again at the persistence boundary; do not use system DNS or
    # the legacy socket/recon helpers.
    peer_ip = str(validate_public_address(peer_ip))
    hostname = canonicalize_hostname(hostname)
    domain = _get_or_create_domain(db, project_id, hostname)
    host = (
        db.query(Host)
        .filter(
            Host.project_id == project_id,
            Host.hostname == hostname,
            Host.ip_address == peer_ip,
        )
        .order_by(Host.id.asc())
        .first()
    )
    if host is None:
        host = Host(
            project_id=project_id,
            domain_id=domain.id,
            ip_address=peer_ip,
            hostname=hostname,
        )
        db.add(host)
    host.domain_id = domain.id
    host.http_headers = result.get("headers")
    web_server = result.get("web_server")
    host.web_server = web_server[:255] if isinstance(web_server, str) else None

    for observation in technologies:
        name = observation.get("name")
        if not isinstance(name, str) or not name:
            continue
        technology = (
            db.query(Technology)
            .filter(Technology.project_id == project_id, Technology.name == name[:255])
            .first()
        )
        category = observation.get("category")
        version = observation.get("version")
        category = category[:128] if isinstance(category, str) and category else None
        version = version[:64] if isinstance(version, str) and version else None
        if technology is None:
            technology = Technology(
                project_id=project_id,
                name=name[:255],
                category=category,
                version=version,
            )
            db.add(technology)
            db.flush()
        else:
            if not technology.category and category:
                technology.category = category
            if not technology.version and version:
                technology.version = version
        if technology not in host.technologies:
            host.technologies.append(technology)


def _complete_job(db, job_id: int, project_id: int, user_id: int, summary: dict[str, Any], guard: _JobGuard):
    guard.check_running()
    guard.require_scope(guard.target)
    _bounded_result_size(summary)
    now = datetime.now(timezone.utc)
    changed = (
        db.query(ScanJob)
        .filter(ScanJob.id == job_id, ScanJob.status == ScanStatus.RUNNING)
        .update(
            {
                ScanJob.result_summary: summary,
                ScanJob.progress: 100,
                ScanJob.status: ScanStatus.COMPLETED,
                ScanJob.error_message: None,
                ScanJob.finished_at: now,
            },
            synchronize_session=False,
        )
    )
    if not changed:
        db.rollback()
        raise ScanCancelled("Scan was cancelled before completion.")
    _record_event(db, user_id, "scan.completed", _worker_detail(job_id, project_id, "completed"))
    db.commit()
    # Scan evidence is already persisted on the job. Keep Celery's result
    # backend to a small status value rather than duplicating the result blob.
    return {"status": "completed", "job_id": job_id}


@celery_app.task(bind=True, name="run_scan_job", soft_time_limit=70, time_limit=90)
def run_scan_job(self, scan_job_id: int):
    db = SessionLocal()
    try:
        job = db.get(ScanJob, scan_job_id)
        if job is None:
            return {"error": "scan job not found"}
        if job.status != ScanStatus.QUEUED:
            return {"error": "job is not runnable"}

        if job.scan_type not in SUPPORTED_SCAN_TYPES:
            return _reject_queued_job(
                db,
                job,
                reason="scan_type_not_supported",
                error="scan type not supported",
                message="Only bounded DNS, TLS and HTTP observation types are supported.",
            )
        try:
            target = canonicalize_hostname(job.target)
        except InvalidScopeHostname:
            return _reject_queued_job(
                db,
                job,
                reason="invalid_target_hostname",
                error="invalid target hostname",
                message="Target is not a valid fully qualified DNS hostname.",
            )

        project = db.get(Project, job.project_id)
        if project is None or not project.authorization_confirmed:
            return _reject_queued_job(
                db,
                job,
                reason="project_authorization_not_confirmed",
                error="unauthorized",
                message="Project authorization not confirmed. Refusing to run scan.",
            )
        if get_active_scope_for_target(db, project, target) is None:
            return _reject_queued_job(
                db,
                job,
                reason="target_not_in_active_scope",
                error="target outside active project scope",
                message="Target is not covered by active exact-host project scope.",
            )

        # This hard-closed worker gate also rejects stale or manually queued
        # tasks before a job is claimed or any transport is constructed.
        if not scan_execution_available():
            return _reject_queued_job(
                db,
                job,
                reason="independent_security_review_pending",
                error="scan execution disabled",
                message="Outbound observations are disabled pending independent security review.",
            )

        task_id = getattr(getattr(self, "request", None), "id", None) or job.celery_task_id
        started_at = datetime.now(timezone.utc)
        claimed = (
            db.query(ScanJob)
            .filter(ScanJob.id == job.id, ScanJob.status == ScanStatus.QUEUED)
            .update(
                {
                    ScanJob.status: ScanStatus.RUNNING,
                    ScanJob.progress: 5,
                    ScanJob.started_at: started_at,
                    ScanJob.celery_task_id: task_id,
                },
                synchronize_session=False,
            )
        )
        if not claimed:
            db.rollback()
            return {"error": "job is not runnable"}
        _record_event(
            db,
            job.triggered_by_id,
            "scan.started",
            _worker_detail(job.id, job.project_id, "worker_claimed_job"),
        )
        db.commit()

        deadline = time.monotonic() + MAX_SCAN_JOB_SECONDS
        guard = _JobGuard(job.id, job.project_id, target, deadline)
        guard.check_running()
        guard.require_scope(target)
        transport = ScopeAwareTransport(
            target,
            scope_validator=guard.scope_is_active,
            operation_check=guard.check_running,
        )
        summary: dict[str, Any] = {}

        if job.scan_type in (ScanType.DNS_LOOKUP, ScanType.FULL_RECON):
            dns_observation = transport.resolve_dns_records(deadline=deadline)
            records = dns_observation.as_dict()
            summary["dns_records"] = records

            def persist_dns(stage_db):
                domain = _get_or_create_domain(stage_db, job.project_id, target)
                domain.dns_records = records
                stage_db.add(domain)

            _persist_stage(db, job.id, summary, 30, guard, write_assets=persist_dns)

        if job.scan_type in (ScanType.SSL_INSPECTION, ScanType.FULL_RECON):
            certificate = transport.inspect_tls(deadline=deadline)
            summary["ssl_certificate"] = certificate

            def persist_tls(stage_db):
                domain = _get_or_create_domain(stage_db, job.project_id, target)
                domain.ssl_certificate = certificate
                stage_db.add(domain)

            _persist_stage(db, job.id, summary, 55, guard, write_assets=persist_tls)

        if job.scan_type in (ScanType.HTTP_FINGERPRINT, ScanType.FULL_RECON):
            http_result = transport.fetch_http_metadata(deadline=deadline)
            technologies = http_result.get("technologies", [])
            summary["http"] = http_result
            summary["technologies"] = technologies
            connected_hostname = http_result.get("connected_hostname")
            additional_scope_hosts = (connected_hostname,) if connected_hostname else ()
            _persist_stage(
                db,
                job.id,
                summary,
                85,
                guard,
                additional_scope_hosts=additional_scope_hosts,
                write_assets=lambda stage_db: _store_http_observation(
                    stage_db,
                    job.project_id,
                    http_result,
                    technologies,
                ),
            )

        return _complete_job(db, job.id, job.project_id, job.triggered_by_id, summary, guard)

    except ScanCancelled:
        return _finish_cancelled(db, scan_job_id)
    except ScanDeadlineExceeded:
        return _finish_failed(
            db,
            scan_job_id,
            reason="job_deadline_exceeded",
            error="deadline exceeded",
            message="Scan exceeded its total execution deadline.",
        )
    except OutboundDenied:
        return _finish_failed(
            db,
            scan_job_id,
            reason="scope_or_outbound_policy_denied",
            error="observation denied",
            message="Current project scope or outbound safety policy does not permit this observation.",
            audit_action="scan.worker_denied",
        )
    except Exception:
        logger.exception("Scan job %s failed unexpectedly", scan_job_id)
        result = _finish_failed(
            db,
            scan_job_id,
            reason="worker_error",
            error="scan failed",
            message="Scan failed because of an internal observation error.",
        )
        if result.get("error") == "cancelled":
            return result
        raise RuntimeError("Scan failed due to an internal observation error.") from None
    finally:
        db.close()
