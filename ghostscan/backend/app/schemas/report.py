from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.report import ReportFormat
from app.schemas.scan_job import ScanJobOut


class ReportCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    format: ReportFormat

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Report title cannot be blank")
        return cleaned


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    generated_by_id: int
    title: str
    format: ReportFormat
    created_at: datetime


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    detail: str | None
    created_at: datetime


class AssetGrowthPoint(BaseModel):
    date: str
    records_added: int
    cumulative_records: int


class AssetCategoryCount(BaseModel):
    category: str
    count: int


class TechnologySummary(BaseModel):
    name: str
    category: str | None = None
    version: str | None = None
    host_count: int


class DashboardActivity(BaseModel):
    id: str
    event_type: str
    label: str
    project_name: str
    timestamp: datetime
    status: str | None = None


class DashboardStats(BaseModel):
    total_projects: int
    total_assets: int
    total_hosts: int
    total_domains: int
    total_subdomains: int
    total_technologies: int
    technology_summary: list[TechnologySummary] = Field(default_factory=list)
    risk_overview: dict[str, int]
    asset_classification: list[AssetCategoryCount] = Field(default_factory=list)
    asset_growth: list[AssetGrowthPoint] = Field(default_factory=list)
    last_successful_sync: datetime | None = None
    recent_activity: list[DashboardActivity] = Field(default_factory=list)
    recent_scan_jobs: list[ScanJobOut] = Field(default_factory=list)
