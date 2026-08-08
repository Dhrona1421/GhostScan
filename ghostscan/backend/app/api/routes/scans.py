from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.schemas.scan_job import ScanJobCreate, ScanJobOut
from app.services.audit import log_activity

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
    project = _get_owned_project(db, project_id, current_user)
    if not project.authorization_confirmed:
        raise HTTPException(
            status_code=400,
            detail="This project has not confirmed authorization. Scans are disabled until it does.",
        )

    job = ScanJob(
        project_id=project.id,
        triggered_by_id=current_user.id,
        scan_type=payload.scan_type,
        target=payload.target,
        status=ScanStatus.QUEUED,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Import locally to avoid a hard dependency on Celery being importable
    # at API-module load time (keeps `pytest` fast / decoupled).
    from app.workers.scan_tasks import run_scan_job

    run_scan_job.delay(job.id)
    log_activity(db, current_user.id, "scan.queued", detail=f"{payload.scan_type} on {payload.target}")
    return job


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
    project = _get_owned_project(db, project_id, current_user)
    job = db.get(ScanJob, job_id)
    if not job or job.project_id != project.id:
        raise HTTPException(status_code=404, detail="Scan job not found")
    if job.status in (ScanStatus.QUEUED, ScanStatus.RUNNING):
        job.status = ScanStatus.CANCELLED
        db.add(job)
        db.commit()
        db.refresh(job)
    return job
