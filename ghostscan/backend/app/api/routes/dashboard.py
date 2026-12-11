from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Asset, Domain, Host, RiskLevel, Technology
from app.models.project import Project
from app.models.scan_job import ScanJob
from app.models.user import User
from app.schemas.report import DashboardStats
from app.schemas.scan_job import ScanJobOut
from app.services.project_access import project_access_filter

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _scoped_project_ids(db: Session, user: User) -> list[int]:
    query = db.query(Project.id)
    query = query.filter(project_access_filter(user))
    return [row[0] for row in query.all()]


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project_ids = _scoped_project_ids(db, current_user)

    total_projects = len(project_ids)
    total_assets = db.query(func.count(Asset.id)).filter(Asset.project_id.in_(project_ids)).scalar() or 0
    total_hosts = db.query(func.count(Host.id)).filter(Host.project_id.in_(project_ids)).scalar() or 0
    total_domains = db.query(func.count(Domain.id)).filter(Domain.project_id.in_(project_ids)).scalar() or 0

    tech_rows = (
        db.query(Technology.name, func.count(Technology.id))
        .filter(Technology.project_id.in_(project_ids))
        .group_by(Technology.name)
        .all()
    )
    technology_summary = [{"name": name, "count": count} for name, count in tech_rows]

    risk_counts = Counter({level.value: 0 for level in RiskLevel})
    host_risks = db.query(Host.risk_level).filter(Host.project_id.in_(project_ids)).all()
    for (risk,) in host_risks:
        risk_counts[risk.value] += 1

    recent_jobs = (
        db.query(ScanJob)
        .filter(ScanJob.project_id.in_(project_ids))
        .order_by(ScanJob.created_at.desc())
        .limit(10)
        .all()
    )

    return DashboardStats(
        total_projects=total_projects,
        total_assets=total_assets,
        total_hosts=total_hosts,
        total_domains=total_domains,
        technology_summary=technology_summary,
        risk_overview=dict(risk_counts),
        recent_scan_jobs=[ScanJobOut.model_validate(j) for j in recent_jobs],
    )
