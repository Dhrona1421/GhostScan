from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.project import ProjectStatus
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog
from app.models.user import User
from app.schemas.project_scope import ProjectScopeCreate, ProjectScopeOut, ProjectScopeRevoke

router = APIRouter(prefix="/projects/{project_id}/scope", tags=["Project Scope"])
MAX_UNREVOKED_SCOPES_PER_PROJECT = 500


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_editable_authorized_project(db: Session, project_id: int, user: User):
    project = _get_owned_project(db, project_id, user, action="edit")
    if not project.authorization_confirmed:
        raise HTTPException(status_code=409, detail="Confirm project authorization before recording target scope.")
    if project.status != ProjectStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Only active projects can add or revoke target scope.")
    return project


@router.get("", response_model=list[ProjectScopeOut])
def list_project_scope(
    project_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _get_owned_project(db, project_id, current_user)
    return (
        db.query(ProjectScope)
        .filter(ProjectScope.project_id == project.id)
        .order_by(ProjectScope.created_at.desc(), ProjectScope.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.post("", response_model=ProjectScopeOut, status_code=status.HTTP_201_CREATED)
def add_project_scope(
    project_id: int,
    payload: ProjectScopeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _ensure_editable_authorized_project(db, project_id, current_user)
    duplicate = (
        db.query(ProjectScope.id)
        .filter(
            ProjectScope.project_id == project.id,
            ProjectScope.hostname == payload.hostname,
            ProjectScope.revoked_at.is_(None),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="An unrevoked scope record already exists for this hostname. Revoke it before adding replacement authorization.",
        )

    existing_count = (
        db.query(ProjectScope.id)
        .filter(ProjectScope.project_id == project.id, ProjectScope.revoked_at.is_(None))
        .count()
    )
    if existing_count >= MAX_UNREVOKED_SCOPES_PER_PROJECT:
        raise HTTPException(status_code=409, detail="This project has reached its unrevoked scope-record limit.")

    scope = ProjectScope(
        project_id=project.id,
        hostname=payload.hostname,
        authorization_reference=payload.authorization_reference,
        expires_at=payload.expires_at,
        created_by_id=current_user.id,
    )
    db.add(scope)
    try:
        db.flush()
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scope.add",
                detail=(
                    f"project_id={project.id}; scope_id={scope.id}; hostname={scope.hostname}; "
                    f"expires_at={scope.expires_at.isoformat()}"
                ),
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A concurrent scope update conflicts with this hostname.") from exc
    db.refresh(scope)
    return scope


@router.post("/{scope_id}/revoke", response_model=ProjectScopeOut)
def revoke_project_scope(
    project_id: int,
    scope_id: int,
    payload: ProjectScopeRevoke | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _ensure_editable_authorized_project(db, project_id, current_user)
    scope = (
        db.query(ProjectScope)
        .filter(ProjectScope.project_id == project.id, ProjectScope.id == scope_id)
        .first()
    )
    if scope is None:
        raise HTTPException(status_code=404, detail="Project scope record not found.")
    if scope.revoked_at is None:
        scope.revoked_at = _utcnow()
        scope.revoked_by_id = current_user.id
        scope.revocation_reason = (
            payload.reason if payload and payload.reason else "Revoked by an authorized project operator."
        )
        db.add(scope)
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="scope.revoke",
                detail=f"project_id={project.id}; scope_id={scope.id}; hostname={scope.hostname}",
            )
        )
        db.commit()
        db.refresh(scope)
    return scope
