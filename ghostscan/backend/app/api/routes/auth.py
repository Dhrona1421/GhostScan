"""Authentication routes with short-lived access and rotating refresh sessions."""
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, oauth2_scheme
from app.core.rate_limits import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token_id,
    verify_password,
)
from app.models.auth_session import AuthSession, LoginThrottle
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import LoginRequest, TokenPair, UserCreate, UserOut
from app.services.auth_sessions import (
    as_utc,
    create_session,
    current_login_lock,
    matches_refresh_id,
    record_failed_login,
    utc_now,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
REFRESH_COOKIE = "ghostscan_refresh"
# Equalize unknown-account login work enough to reduce simple email enumeration.
_DUMMY_PASSWORD_HASH = hash_password("ghostscan-dummy-login-not-a-real-credential")


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _set_refresh_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        max_age=max(1, max_age),
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="strict",
        path=f"{settings.API_V1_PREFIX}/auth",
    )
    _no_store(response)


def _auth_error(message: str, code: int = status.HTTP_401_UNAUTHORIZED) -> HTTPException:
    return HTTPException(
        status_code=code,
        detail=message,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/hour")
def register(payload: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)):
    _no_store(response)
    if len(payload.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=422, detail="Password must be at most 72 UTF-8 bytes", headers={"Cache-Control": "no-store"})
    email = str(payload.email).strip().lower()
    if db.query(User.id).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered", headers={"Cache-Control": "no-store"})

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=UserRole.VIEWER,
    )
    db.add(user)
    try:
        db.flush()
        db.add(ActivityLog(user_id=user.id, action="auth.register", detail="Self-registration"))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to register with that email") from exc
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenPair)
@limiter.limit("20/minute")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _no_store(response)
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).one_or_none()

    if user is None:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise _auth_error("Invalid email or password")

    now = utc_now()
    locked_until = current_login_lock(db, user.id, now)
    if locked_until:
        retry_after = max(1, int((locked_until - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )

    password_fits_bcrypt = len(payload.password.encode("utf-8")) <= 72
    valid_password = verify_password(payload.password if password_fits_bcrypt else payload.password[:72], user.hashed_password)
    if not user.is_active or not password_fits_bcrypt or not valid_password:
        locked_until = record_failed_login(db, user.id, now)
        if locked_until:
            retry_after = max(1, int((locked_until - now).total_seconds()))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
            )
        raise _auth_error("Invalid email or password")

    throttle = db.get(LoginThrottle, user.id)
    if throttle is not None:
        db.delete(throttle)

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    session, access_token, refresh_token = create_session(
        db,
        user,
        ip_address=client_ip,
        user_agent=user_agent,
        now=now,
    )
    db.add(ActivityLog(
        user_id=user.id,
        action="auth.login",
        detail=f"session_id={session.id}",
        ip_address=client_ip[:64] if client_ip else None,
    ))
    db.commit()

    max_age = int((as_utc(session.expires_at) - now).total_seconds())
    _set_refresh_cookie(response, refresh_token, max_age)
    return TokenPair(access_token=access_token)


@router.post("/refresh", response_model=TokenPair)
@limiter.limit("30/minute")
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
):
    _no_store(response)
    if not refresh_cookie:
        raise _auth_error("Refresh session unavailable")
    try:
        data = decode_token(refresh_cookie)
        session_id = data.get("sid")
        token_id = data.get("jti")
        subject = data.get("sub")
        if data.get("type") != "refresh" or not isinstance(session_id, str) or not isinstance(token_id, str):
            raise ValueError("Invalid refresh claims")
        user_id = int(subject)
    except (ValueError, TypeError):
        raise _auth_error("Refresh session unavailable")

    session = (
        db.query(AuthSession)
        .filter(AuthSession.id == session_id)
        .with_for_update()
        .one_or_none()
    )
    if session is None or session.user_id != user_id:
        raise _auth_error("Refresh session unavailable")

    now = utc_now()
    if session.revoked_at is not None or (as_utc(session.expires_at) or now) <= now:
        raise _auth_error("Refresh session unavailable")

    if not matches_refresh_id(session, token_id):
        # A previously rotated refresh token is replayed. Revoke the entire
        # session so the legitimate client must authenticate again as well.
        session.revoked_at = now
        db.add(ActivityLog(
            user_id=session.user_id,
            action="auth.refresh_reuse_detected",
            detail=f"session_id={session.id}",
            ip_address=request.client.host if request.client else None,
        ))
        db.commit()
        raise _auth_error("Refresh session unavailable")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        session.revoked_at = now
        db.commit()
        raise _auth_error("Refresh session unavailable")

    # The session's absolute expiry is fixed at login; rotation does not extend
    # a stolen session's lifetime indefinitely.
    new_refresh, new_token_id = create_refresh_token(
        str(user.id), session.id, as_utc(session.expires_at)
    )
    session.refresh_token_hash = hash_token_id(new_token_id)
    session.last_used_at = now
    access_token = create_access_token(str(user.id), user.role.value, session.id)
    db.add(ActivityLog(user_id=user.id, action="auth.session_refreshed", detail=f"session_id={session.id}"))
    db.commit()

    max_age = int((as_utc(session.expires_at) - now).total_seconds())
    _set_refresh_cookie(response, new_refresh, max_age)
    return TokenPair(access_token=access_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        claims = decode_token(token)
        session_id = claims.get("sid")
    except ValueError:
        session_id = None

    if isinstance(session_id, str):
        session = (
            db.query(AuthSession)
            .filter(AuthSession.id == session_id, AuthSession.user_id == current_user.id)
            .with_for_update()
            .one_or_none()
        )
        if session is not None and session.revoked_at is None:
            session.revoked_at = utc_now()
            db.add(ActivityLog(user_id=current_user.id, action="auth.logout", detail=f"session_id={session.id}"))
            db.commit()

    response.delete_cookie(
        key=REFRESH_COOKIE,
        path=f"{settings.API_V1_PREFIX}/auth",
        secure=settings.ENVIRONMENT == "production",
        httponly=True,
        samesite="strict",
    )
    _no_store(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user
