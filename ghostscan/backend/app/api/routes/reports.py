from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.report import Report, ReportFormat
from app.models.user import User
from app.schemas.report import ReportCreate, ReportOut
from app.services import reporting
from app.services.audit import log_activity

router = APIRouter(prefix="/projects/{project_id}/reports", tags=["Reports"])


@router.get("", response_model=list[ReportOut])
def list_reports(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(Report).filter(Report.project_id == project.id).order_by(Report.created_at.desc()).all()


@router.post("", response_model=ReportOut, status_code=201)
def generate_report(
    project_id: int,
    payload: ReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="manage")

    if payload.format == ReportFormat.HTML:
        content = reporting.render_html_report(db, project)
        path = reporting.save_report_file(content, project.id, "html")
    elif payload.format == ReportFormat.JSON:
        content = reporting.render_json_export(db, project)
        path = reporting.save_report_file(content, project.id, "json")
    elif payload.format == ReportFormat.CSV:
        content = reporting.render_csv_export(db, project)
        path = reporting.save_report_file(content, project.id, "csv")
    elif payload.format == ReportFormat.PDF:
        path = reporting.render_pdf_report(db, project)
    else:
        raise HTTPException(status_code=400, detail="Unsupported report format")

    report = Report(
        project_id=project.id,
        generated_by_id=current_user.id,
        title=payload.title,
        format=payload.format,
        file_path=path,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    log_activity(db, current_user.id, "report.generate", detail=f"{payload.format.value} — {payload.title}")
    return report


@router.get("/{report_id}/download")
def download_report(
    project_id: int, report_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    project = _get_owned_project(db, project_id, current_user)
    report = db.get(Report, report_id)
    if not report or report.project_id != project.id:
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        path = reporting.resolve_report_path(report.file_path)
    except (OSError, ValueError):
        raise HTTPException(status_code=404, detail="Report file not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Report file not found")
    return FileResponse(path, filename=path.name)
