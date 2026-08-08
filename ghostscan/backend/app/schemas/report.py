from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.report import ReportFormat
from app.schemas.scan_job import ScanJobOut


class ReportCreate(BaseModel):
    title: str
    format: ReportFormat


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    generated_by_id: int
    title: str
    format: ReportFormat
    file_path: str
    created_at: datetime


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    detail: str | None
    created_at: datetime


class DashboardStats(BaseModel):
    total_projects: int
    total_assets: int
    total_hosts: int
    total_domains: int
    technology_summary: list[dict]
    risk_overview: dict[str, int]
    recent_scan_jobs: list[ScanJobOut] = []
