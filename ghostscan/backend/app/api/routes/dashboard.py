from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Asset, AssetType, Domain, Host, HostTechnology, RiskLevel, Technology
from app.models.project import Project
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.schemas.report import (
    AssetCategoryCount,
    AssetGrowthPoint,
    DashboardActivity,
    DashboardStats,
    TechnologySummary,
)
from app.schemas.scan_job import ScanJobOut
from app.services.project_access import project_access_filter

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _scoped_project_ids(db: Session, user: User) -> list[int]:
    return [row[0] for row in db.query(Project.id).filter(project_access_filter(user)).all()]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _asset_growth(db: Session, project_ids: list[int], today: date) -> list[AssetGrowthPoint]:
    start = today - timedelta(days=29)
    daily: Counter[date] = Counter()
    baseline = 0
    timestamp_queries = (
        db.query(Domain.discovered_at).filter(Domain.project_id.in_(project_ids)),
        db.query(Host.discovered_at).filter(Host.project_id.in_(project_ids)),
        db.query(Asset.created_at).filter(Asset.project_id.in_(project_ids)),
    )
    for query in timestamp_queries:
        for (timestamp,) in query.all():
            if timestamp is None:
                continue
            observed_date = _as_utc(timestamp).date()
            if observed_date < start:
                baseline += 1
            elif observed_date <= today:
                daily[observed_date] += 1

    points = []
    cumulative = baseline
    for offset in range(30):
        observed_date = start + timedelta(days=offset)
        additions = daily[observed_date]
        cumulative += additions
        points.append(AssetGrowthPoint(
            date=observed_date.isoformat(),
            records_added=additions,
            cumulative_records=cumulative,
        ))
    return points


def _recent_activity(db: Session, project_ids: list[int]) -> list[DashboardActivity]:
    if not project_ids:
        return []

    events: list[DashboardActivity] = []
    for row in (
        db.query(
            Domain.id,
            Domain.name.label("domain_name"),
            Domain.discovered_at,
            Project.name.label("project_name"),
        )
        .join(Project, Project.id == Domain.project_id)
        .filter(Domain.project_id.in_(project_ids))
        .order_by(Domain.discovered_at.desc())
        .limit(8)
        .all()
    ):
        events.append(DashboardActivity(
            id=f"domain-{row.id}", event_type="domain_discovered", label=row.domain_name,
            project_name=row.project_name, timestamp=_as_utc(row.discovered_at),
        ))

    for row in (
        db.query(
            Host.id,
            Host.hostname.label("host_name"),
            Host.ip_address,
            Host.discovered_at,
            Project.name.label("project_name"),
        )
        .join(Project, Project.id == Host.project_id)
        .filter(Host.project_id.in_(project_ids))
        .order_by(Host.discovered_at.desc())
        .limit(8)
        .all()
    ):
        events.append(DashboardActivity(
            id=f"host-{row.id}", event_type="host_discovered", label=row.host_name or row.ip_address,
            project_name=row.project_name, timestamp=_as_utc(row.discovered_at),
        ))

    for row in (
        db.query(
            ScanJob.id,
            ScanJob.scan_type,
            ScanJob.status,
            ScanJob.target,
            ScanJob.created_at,
            Project.name.label("project_name"),
        )
        .join(Project, Project.id == ScanJob.project_id)
        .filter(ScanJob.project_id.in_(project_ids))
        .order_by(ScanJob.created_at.desc())
        .limit(8)
        .all()
    ):
        events.append(DashboardActivity(
            id=f"scan-{row.id}", event_type="scan_job", label=f"{row.scan_type.value.replace('_', ' ')} · {row.target}",
            project_name=row.project_name, timestamp=_as_utc(row.created_at), status=row.status.value,
        ))

    return sorted(events, key=lambda event: event.timestamp, reverse=True)[:12]


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project_ids = _scoped_project_ids(db, current_user)

    total_projects = len(project_ids)
    total_assets = db.query(func.count(Asset.id)).filter(Asset.project_id.in_(project_ids)).scalar() or 0
    total_hosts = db.query(func.count(Host.id)).filter(Host.project_id.in_(project_ids)).scalar() or 0
    total_domains = db.query(func.count(Domain.id)).filter(Domain.project_id.in_(project_ids)).scalar() or 0
    total_subdomains = (
        db.query(func.count(Domain.id))
        .filter(Domain.project_id.in_(project_ids), Domain.is_root.is_(False))
        .scalar() or 0
    )
    total_technologies = db.query(func.count(Technology.id)).filter(Technology.project_id.in_(project_ids)).scalar() or 0

    technology_rows = (
        db.query(
            Technology.name,
            Technology.category,
            Technology.version,
            func.count(func.distinct(Host.id)).label("host_count"),
        )
        .outerjoin(HostTechnology, HostTechnology.technology_id == Technology.id)
        .outerjoin(
            Host,
            and_(Host.id == HostTechnology.host_id, Host.project_id.in_(project_ids)),
        )
        .filter(Technology.project_id.in_(project_ids))
        .group_by(Technology.id, Technology.name, Technology.category, Technology.version)
        .order_by(func.count(func.distinct(Host.id)).desc(), Technology.name)
        .limit(12)
        .all()
    )
    technology_summary = [
        TechnologySummary(name=row.name, category=row.category, version=row.version, host_count=row.host_count)
        for row in technology_rows
    ]

    risk_counts = Counter({level.value: 0 for level in RiskLevel})
    for (risk,) in db.query(Host.risk_level).filter(Host.project_id.in_(project_ids)).all():
        risk_counts[risk.value] += 1
    for (risk,) in db.query(Asset.risk_level).filter(Asset.project_id.in_(project_ids)).all():
        risk_counts[risk.value] += 1

    root_domains = db.query(func.count(Domain.id)).filter(
        Domain.project_id.in_(project_ids), Domain.is_root.is_(True)
    ).scalar() or 0
    classification = [
        AssetCategoryCount(category="Root domains", count=root_domains),
        AssetCategoryCount(category="Subdomains", count=total_subdomains),
        AssetCategoryCount(category="Hosts / IP records", count=total_hosts),
    ]
    for asset_type in AssetType:
        count = db.query(func.count(Asset.id)).filter(
            Asset.project_id.in_(project_ids), Asset.asset_type == asset_type
        ).scalar() or 0
        classification.append(AssetCategoryCount(category=f"Inventory · {asset_type.value.replace('_', ' ')}", count=count))

    last_successful_row = (
        db.query(ScanJob.finished_at)
        .filter(
            ScanJob.project_id.in_(project_ids),
            ScanJob.status == ScanStatus.COMPLETED,
            ScanJob.finished_at.is_not(None),
        )
        .order_by(ScanJob.finished_at.desc())
        .first()
    )
    last_successful_sync = _as_utc(last_successful_row[0]) if last_successful_row else None

    recent_jobs = (
        db.query(ScanJob)
        .filter(ScanJob.project_id.in_(project_ids))
        .order_by(ScanJob.created_at.desc())
        .limit(10)
        .all()
    )
    today = datetime.now(timezone.utc).date()

    return DashboardStats(
        total_projects=total_projects,
        total_assets=total_assets,
        total_hosts=total_hosts,
        total_domains=total_domains,
        total_subdomains=total_subdomains,
        total_technologies=total_technologies,
        technology_summary=technology_summary,
        risk_overview=dict(risk_counts),
        asset_classification=classification,
        asset_growth=_asset_growth(db, project_ids, today),
        last_successful_sync=last_successful_sync,
        recent_activity=_recent_activity(db, project_ids),
        recent_scan_jobs=[ScanJobOut.model_validate(job) for job in recent_jobs],
    )
