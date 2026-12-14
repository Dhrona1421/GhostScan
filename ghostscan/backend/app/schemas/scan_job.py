from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.scan_job import ScanStatus, ScanType
from app.services.project_scope import canonicalize_hostname


class ScanJobCreate(BaseModel):
    scan_type: ScanType
    target: str = Field(
        min_length=1,
        max_length=253,
        description="Exact fully qualified DNS hostname within an active project scope.",
    )

    @field_validator("target")
    @classmethod
    def validate_target_hostname(cls, value: str) -> str:
        return canonicalize_hostname(value)


class ScanJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    triggered_by_id: int
    scan_type: ScanType
    status: ScanStatus
    target: str
    progress: int
    result_summary: dict | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
