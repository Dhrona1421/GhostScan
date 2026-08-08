import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ScanType(str, enum.Enum):
    SUBDOMAIN_ENUM = "subdomain_enumeration"
    DNS_LOOKUP = "dns_lookup"
    SSL_INSPECTION = "ssl_inspection"
    HTTP_FINGERPRINT = "http_fingerprint"
    FULL_RECON = "full_recon"


class ScanStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ScanJob(Base):
    """
    Tracks a single background reconnaissance job (passive/authorized
    techniques only — DNS, cert transparency, banner/header fetches).
    """

    __tablename__ = "scan_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    triggered_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    scan_type: Mapped[ScanType] = mapped_column(Enum(ScanType), nullable=False)
    status: Mapped[ScanStatus] = mapped_column(Enum(ScanStatus), default=ScanStatus.QUEUED)
    target: Mapped[str] = mapped_column(String(512), nullable=False)

    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    progress: Mapped[int] = mapped_column(default=0)  # 0-100
    result_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="scan_jobs")
