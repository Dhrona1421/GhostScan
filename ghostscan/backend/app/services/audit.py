"""
Centralized audit-log writer. Every meaningful state change in the app
(login, project create/delete, scan trigger, report export, etc.) should
call log_activity() so the Activity Log / audit trail stays complete.
"""
from sqlalchemy.orm import Session

from app.models.report import ActivityLog


def log_activity(db: Session, user_id: int | None, action: str, detail: str | None = None, ip_address: str | None = None) -> None:
    entry = ActivityLog(user_id=user_id, action=action, detail=detail, ip_address=ip_address)
    db.add(entry)
    db.commit()
