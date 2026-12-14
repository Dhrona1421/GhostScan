from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.scan_job import ScanJob, ScanStatus
from app.models.report import ActivityLog
from app.models.user import User
from app.schemas.scan_job import ScanJobCreate, ScanJobOut
from app.services.project_scope import get_active_scope_for_target
from app.services.scan_gate import SUPPORTED_SCAN_TYPES, scan_execution_available

router = APIRouter(prefix="/projects/{project_id}/scans", tags=["Scan Jobs"])


@router.get("", response_model=list[ScanJobOut])
def list_scan_jobs(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(ScanJob).filter(ScanJob.project_id == project.id).order_by(ScanJob.created_at.desc()).all()


@router.post(
    "",
    status_code=503,
    responses={503: {"description": "Scan submissions are disabled; no job is created."}},
)
def create_scan_job(
    project_id: int,
    payload: ScanJobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    if not project.authorization_confirmed:
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scan.denied",
                detail=f"project_id={project.id}; reason=project_authorization_not_confirmed",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="This project has not confirmed authorization. No scan job was created.",
        )

    if payload.scan_type not in SUPPORTED_SCAN_TYPES:
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scan.denied",
                detail=f"project_id={project.id}; reason=scan_type_not_supported",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=422,
            detail="Only bounded DNS lookup, TLS inspection, HTTP fingerprinting, and full recon are supported. Port and vulnerability probing are not available.",
        )

    scope = get_active_scope_for_target(db, project, payload.target)
    if scope is None:
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scan.denied",
                detail=f"project_id={project.id}; reason=target_not_in_active_scope",
            )
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Target is not covered by active exact-host project scope.")

    # Keep this refusal after authorization and exact-scope checks so it can
    # be audited against the intended project/scope. The API submission path is
    # deliberately absent from this revision: no ScanJob is created and no
    # broker call can occur, even if someone accidentally changes the shared
    # worker gate. Future enablement requires an explicit security review and a
    # separately reviewed submission implementation.
    gate_is_closed = not scan_execution_available()
    reason = "independent_security_review_pending" if gate_is_closed else "submission_path_not_implemented"
    detail = (
        "Scan submissions are disabled pending independent security review. No scan job was created."
        if gate_is_closed
        else "Scan submission path is not implemented in this revision. No scan job was created."
    )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="scan.denied",
            detail=f"project_id={project.id}; scope_id={scope.id}; reason={reason}",
        )
    )
    db.commit()
    raise HTTPException(status_code=503, detail=detail)


@router.get("/{job_id}", response_model=ScanJobOut)
def get_scan_job(project_id: int, job_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    job = db.get(ScanJob, job_id)
    if not job or job.project_id != project.id:
        raise HTTPException(status_code=404, detail="Scan job not found")
    return job


@router.post("/{job_id}/cancel", response_model=ScanJobOut)
def cancel_scan_job(
    project_id: int,
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    job = db.get(ScanJob, job_id)
    if not job or job.project_id != project.id:
        raise HTTPException(status_code=404, detail="Scan job not found")

    cancelled_at = datetime.now(timezone.utc)
    changed = (
        db.query(ScanJob)
        .filter(
            ScanJob.id == job.id,
            ScanJob.status.in_((ScanStatus.QUEUED, ScanStatus.RUNNING)),
        )
        .update(
            {
                ScanJob.status: ScanStatus.CANCELLED,
                ScanJob.error_message: "Scan cancelled by user.",
                ScanJob.finished_at: cancelled_at,
            },
            synchronize_session=False,
        )
    )
    if changed:
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scan.cancelled",
                detail=f"project_id={project.id}; job_id={job.id}; reason=user_request",
            )
        )
    db.commit()
    db.refresh(job)
    return job
