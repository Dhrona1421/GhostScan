"""
Reusable FastAPI dependencies: current user resolution and RBAC guards.
"""
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from fastapi.security.utils import get_authorization_scheme_param
from app.core.config import settings
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models.auth_session import AuthSession
from app.models.user import User, UserRole

class PreviewCompatibleBearer(OAuth2PasswordBearer):
    async def __call__(self, request: Request) -> str | None:
        # Only trusted preview deployments may opt into the alternate header.
        if settings.PREVIEW_AUTH_HEADER and not request.headers.get("Authorization"):
            scheme, token = get_authorization_scheme_param(request.headers.get("X-GhostScan-Authorization"))
            if scheme.lower() == "bearer" and token:
                return token
        return await super().__call__(request)


oauth2_scheme = PreviewCompatibleBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exception
        user_id = int(payload.get("sub"))
        session_id = payload.get("sid")
        if user_id <= 0 or not isinstance(session_id, str):
            raise credentials_exception
    except (ValueError, TypeError):
        raise credentials_exception

    session = db.get(AuthSession, session_id)
    now = datetime.now(timezone.utc)
    expires_at = session.expires_at if session is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (session is None or session.user_id != user_id or session.revoked_at is not None
            or expires_at is None or expires_at <= now):
        raise credentials_exception

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def require_role(*allowed_roles: UserRole):
    """Dependency factory enforcing role-based access control on a route."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return _checker


require_admin = require_role(UserRole.ADMIN)
require_analyst_or_admin = require_role(UserRole.ADMIN, UserRole.ANALYST)
