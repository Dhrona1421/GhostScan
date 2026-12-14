"""
Import every model so Base.metadata is fully populated for Alembic
autogeneration and for `Base.metadata.create_all()` in dev/test.
"""
from app.models.user import User, UserRole  # noqa: F401
from app.models.auth_session import AuthSession, LoginThrottle  # noqa: F401
from app.models.project import Project, ProjectNote, ProjectStatus, Screenshot  # noqa: F401
from app.models.asset import (  # noqa: F401
    Asset,
    AssetType,
    Domain,
    Host,
    HostTechnology,
    RiskLevel,
    Technology,
)
from app.models.scan_job import ScanJob, ScanStatus, ScanType  # noqa: F401
from app.models.report import ActivityLog, Report, ReportFormat  # noqa: F401
from app.models.bootstrap import BootstrapState  # noqa: F401
from app.models.organization import Organization, OrganizationMember  # noqa: F401
from app.models.project_member import ProjectMember  # noqa: F401
from app.models.project_scope import ProjectScope  # noqa: F401
from app.models.organization_invitation import OrganizationInvitation  # noqa: F401
