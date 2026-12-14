"""Fail-closed legacy scan task entry point.

The task rechecks project authorization and exact active scope, then refuses
before any network helper because ``scan_execution_available`` is hard-coded
false. The API does not enqueue scans. The legacy body below the closed gate
is not a supported workflow and must not be enabled without integrating and
reviewing the scoped transport and the full job lifecycle.
"""
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.models.asset import Domain, Host, Technology
from app.models.project import Project
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.services import recon
from app.services.audit import log_activity
from app.services.project_scope import get_active_scope_for_target
from app.workers.celery_app import celery_app


def _set_progress(db, job: ScanJob, progress: int, status: ScanStatus | None = None):
    job.progress = progress
    if status:
        job.status = status
    db.add(job)
    db.commit()


def scan_execution_available() -> bool:
    """Never enable legacy outbound requests without a scoped transport."""
    return False


def _reject_job(db, job: ScanJob, *, reason: str, error: str, message: str):
    job.status = ScanStatus.FAILED
    job.error_message = message
    job.finished_at = datetime.now(timezone.utc)
    db.add(job)
    db.add(
        ActivityLog(
            user_id=job.triggered_by_id,
            action="scan.worker_denied",
            detail=f"job_id={job.id}; project_id={job.project_id}; reason={reason}",
        )
    )
    db.commit()
    return {"error": error}


@celery_app.task(bind=True, name="run_scan_job")
def run_scan_job(self, scan_job_id: int):
    db = SessionLocal()
    try:
        job = db.get(ScanJob, scan_job_id)
        if job is None:
            return {"error": "scan job not found"}

        if job.status not in (ScanStatus.QUEUED, ScanStatus.RUNNING):
            return {"error": "job is not runnable"}

        # Revalidate user authorization and exact project scope in the worker
        # immediately before the disabled transport gate. The legacy network
        # helpers remain unreachable while scan_execution_available() is false.
        project = db.get(Project, job.project_id)
        if project is None or not project.authorization_confirmed:
            return _reject_job(
                db,
                job,
                reason="project_authorization_not_confirmed",
                error="unauthorized",
                message="Project authorization not confirmed. Refusing to run scan.",
            )
        if get_active_scope_for_target(db, project, job.target) is None:
            return _reject_job(
                db,
                job,
                reason="target_not_in_active_scope",
                error="target outside active project scope",
                message="Target is not covered by active exact-host project scope.",
            )
        if not scan_execution_available():
            return _reject_job(
                db,
                job,
                reason="scoped_transport_unavailable",
                error="scope enforcement unavailable",
                message="Scanning disabled pending scoped-transport integration, adversarial review, and worker lifecycle verification.",
            )

        job.started_at = datetime.now(timezone.utc)
        job.celery_task_id = self.request.id
        _set_progress(db, job, 5, ScanStatus.RUNNING)

        target = job.target
        summary: dict = {}

        if job.scan_type in (ScanType.DNS_LOOKUP, ScanType.FULL_RECON):
            records = recon.resolve_dns_records(target)
            _set_progress(db, job, 30)
            domain = (
                db.query(Domain)
                .filter(Domain.project_id == project.id, Domain.name == target)
                .first()
            )
            if domain is None:
                domain = Domain(project_id=project.id, name=target, is_root=True)
                db.add(domain)
                db.flush()
            domain.dns_records = records
            db.add(domain)
            db.commit()
            summary["dns_records"] = records

        if job.scan_type in (ScanType.SSL_INSPECTION, ScanType.FULL_RECON):
            cert = recon.fetch_ssl_certificate(target)
            _set_progress(db, job, 55)
            if cert:
                domain = (
                    db.query(Domain)
                    .filter(Domain.project_id == project.id, Domain.name == target)
                    .first()
                )
                if domain:
                    domain.ssl_certificate = cert
                    db.add(domain)
                    db.commit()
            summary["ssl_certificate"] = cert

        if job.scan_type in (ScanType.HTTP_FINGERPRINT, ScanType.FULL_RECON):
            headers_result = recon.fetch_http_headers(target)
            _set_progress(db, job, 80)
            techs = recon.detect_technologies(headers_result.get("headers", {}))

            ip_address = None
            try:
                import socket

                ip_address = socket.gethostbyname(target)
            except Exception:
                pass

            host = Host(
                project_id=project.id,
                ip_address=ip_address or "unknown",
                hostname=target,
                http_headers=headers_result.get("headers"),
                web_server=headers_result.get("web_server"),
            )
            db.add(host)
            db.flush()

            for t in techs:
                tech = (
                    db.query(Technology)
                    .filter(Technology.project_id == project.id, Technology.name == t["name"])
                    .first()
                )
                if tech is None:
                    tech = Technology(project_id=project.id, name=t["name"], category=t.get("category"))
                    db.add(tech)
                    db.flush()
                host.technologies.append(tech)

            db.commit()
            summary["http"] = headers_result
            summary["technologies"] = techs

        job.result_summary = summary
        job.finished_at = datetime.now(timezone.utc)
        _set_progress(db, job, 100, ScanStatus.COMPLETED)

        log_activity(db, job.triggered_by_id, "scan.completed", detail=f"{job.scan_type} on {target}")
        return summary

    except Exception as exc:  # noqa: BLE001
        job = db.get(ScanJob, scan_job_id)
        if job:
            job.status = ScanStatus.FAILED
            job.error_message = str(exc)[:1024]
            db.add(job)
            db.commit()
        raise
    finally:
        db.close()
