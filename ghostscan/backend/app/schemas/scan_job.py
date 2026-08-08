from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.scan_job import ScanStatus, ScanType


class ScanJobCreate(BaseModel):
    scan_type: ScanType
    target: str = Field(
        min_length=1,
        max_length=512,
        description="Domain or IP within an authorized project scope.",
    )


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
