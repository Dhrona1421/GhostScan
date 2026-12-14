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

router = APIRouter(prefix="/projects/{project_id}/scans", tags=["Scan Jobs"])


@router.get("", response_model=list[ScanJobOut])
def list_scan_jobs(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(ScanJob).filter(ScanJob.project_id == project.id).order_by(ScanJob.created_at.desc()).all()


@router.post("", response_model=ScanJobOut, status_code=201)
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

    # A matching hostname grant does not independently prove authorization.
    # The standalone pinned transport is not integrated or independently
    # reviewed, so no scan job may be created or enqueued here.
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="scan.denied",
            detail=f"project_id={project.id}; scope_id={scope.id}; reason=scoped_transport_unavailable",
        )
    )
    db.commit()
    raise HTTPException(
        status_code=503,
        detail="Scanning remains disabled until the scoped network transport security gate is verified.",
    )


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
    if job.status in (ScanStatus.QUEUED, ScanStatus.RUNNING):
        job.status = ScanStatus.CANCELLED
        db.add(job)
        db.commit()
        db.refresh(job)
    return job
