"""Local-only initial administrator setup, committed atomically with audit."""
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.bootstrap import BootstrapState
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import UserCreate


class BootstrapError(Exception):
    """Setup cannot proceed; no changes were committed."""


def bootstrap_administrator(db: Session, payload: UserCreate) -> User:
    # bcrypt silently truncates passwords past 72 bytes on some versions.
    if len(payload.password.encode("utf-8")) > 72:
        raise BootstrapError("Password must not exceed 72 UTF-8 bytes.")
    try:
        if db.get(BootstrapState, 1) is not None or db.query(User.id).filter(User.role == UserRole.ADMIN).first():
            raise BootstrapError("Administrator setup has already been completed or an administrator exists.")
        if db.query(User.id).filter(User.email == payload.email).first():
            raise BootstrapError("Email is already registered; setup cannot promote existing users.")
        user = User(email=payload.email, full_name=payload.full_name,
                    hashed_password=hash_password(payload.password), role=UserRole.ADMIN)
        db.add(user)
        db.flush()
        # A fixed primary key ensures concurrent setup attempts cannot both commit.
        db.add(BootstrapState(id=1, administrator_id=user.id))
        db.add(ActivityLog(user_id=user.id, action="auth.bootstrap", detail="Initial administrator created via local setup"))
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError as exc:
        db.rollback()
        raise BootstrapError("Setup failed because the account or setup state already exists.") from exc
    except Exception:
        db.rollback()
        raise
