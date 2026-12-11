"""Transactional helpers for refresh sessions and account login throttling."""
from datetime import datetime, timedelta, timezone
import hmac
import uuid

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, hash_token_id
from app.models.auth_session import AuthSession, LoginThrottle
from app.models.user import User

LOGIN_FAILURE_LIMIT = 5
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LOCK_DURATION = timedelta(minutes=15)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def current_login_lock(db: Session, user_id: int, now: datetime | None = None) -> datetime | None:
    now = now or utc_now()
    throttle = (
        db.query(LoginThrottle)
        .filter(LoginThrottle.user_id == user_id)
        .with_for_update()
        .one_or_none()
    )
    locked_until = as_utc(throttle.locked_until) if throttle else None
    if locked_until and locked_until > now:
        return locked_until
    return None


def record_failed_login(db: Session, user_id: int, now: datetime | None = None) -> datetime | None:
    """Increment a 15-minute account window and return a lock expiry if locked."""
    now = now or utc_now()
    throttle = (
        db.query(LoginThrottle)
        .filter(LoginThrottle.user_id == user_id)
        .with_for_update()
        .one_or_none()
    )
    if throttle is None:
        throttle = LoginThrottle(user_id=user_id, failures=0, window_started_at=now)
        db.add(throttle)
        db.flush()
    else:
        started_at = as_utc(throttle.window_started_at)
        locked_until = as_utc(throttle.locked_until)
        if locked_until and locked_until > now:
            return locked_until
        if started_at is None or now - started_at >= LOGIN_WINDOW:
            throttle.failures = 0
            throttle.window_started_at = now
            throttle.locked_until = None

    throttle.failures += 1
    if throttle.failures >= LOGIN_FAILURE_LIMIT:
        throttle.locked_until = now + LOGIN_LOCK_DURATION
    db.commit()
    return as_utc(throttle.locked_until) if throttle.locked_until else None


def create_session(
    db: Session,
    user: User,
    *,
    ip_address: str | None,
    user_agent: str | None,
    now: datetime | None = None,
) -> tuple[AuthSession, str, str]:
    now = now or utc_now()
    session_id = str(uuid.uuid4())
    expires_at = now + timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES)
    refresh_token, token_id = create_refresh_token(str(user.id), session_id, expires_at)
    session = AuthSession(
        id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_token_id(token_id),
        expires_at=expires_at,
        ip_address=ip_address[:64] if ip_address else None,
        user_agent=user_agent[:512] if user_agent else None,
    )
    db.add(session)
    access_token = create_access_token(str(user.id), user.role.value, session_id)
    return session, access_token, refresh_token


def matches_refresh_id(session: AuthSession, token_id: str) -> bool:
    return hmac.compare_digest(session.refresh_token_hash, hash_token_id(token_id))
