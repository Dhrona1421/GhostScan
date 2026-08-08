from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.report import ActivityLog
from app.models.user import User
from app.schemas.report import ActivityLogOut

router = APIRouter(prefix="/activity", tags=["Activity Log"])


@router.get("", response_model=list[ActivityLogOut])
def list_activity(
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit).all()
