from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_analyst_or_admin
from app.models.project import Project, ProjectNote, ProjectStatus
from app.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectOrganizationAssignment,
    ProjectOwnershipTransfer,
    ProjectNoteCreate,
    ProjectNoteOut,
    ProjectOut,
    ProjectUpdate,
)
from app.services.audit import log_activity
from app.services.project_access import project_access_filter
from app.services.project_organizations import AssignmentError, assign_organization
from app.services.project_transfers import TransferError, transfer_project
from app.services.project_scope import revoke_project_scopes

router = APIRouter(prefix="/projects", tags=["Projects"])


def _get_owned_project(db: Session, project_id: int, user: User, action: str = "read") -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if db.query(Project.id).filter(Project.id == project_id, project_access_filter(user, action)).first() is None:
        raise HTTPException(status_code=403, detail="Not authorized to access this project")
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(
    status_filter: ProjectStatus | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Project)
    query = query.filter(project_access_filter(current_user))
    if status_filter:
        query = query.filter(Project.status == status_filter)
    return query.order_by(Project.created_at.desc()).all()


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    if not payload.authorization_confirmed:
        raise HTTPException(
            status_code=400,
            detail="You must confirm explicit authorization to assess these targets before creating a project.",
        )
    project = Project(
        name=payload.name,
        description=payload.description,
        authorization_confirmed=payload.authorization_confirmed,
        authorization_note=payload.authorization_note,
        owner_id=current_user.id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    log_activity(db, current_user.id, "project.create", detail=project.name)
    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _get_owned_project(db, project_id, current_user)


@router.post("/{project_id}/organization", response_model=ProjectOut)
def assign_project_organization(
    project_id: int, payload: ProjectOrganizationAssignment,
    db: Session = Depends(get_db), current_user: User = Depends(require_admin),
):
    project = _get_owned_project(db, project_id, current_user)
    try:
        return assign_organization(db, project, payload.organization_id, current_user)
    except AssignmentError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{project_id}/transfer-owner", response_model=ProjectOut)
def transfer_project_owner(project_id: int, payload: ProjectOwnershipTransfer,
                           db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    project = _get_owned_project(db, project_id, current_user)
    try:
        return transfer_project(db, project, payload.new_owner_id, payload.expected_owner_id, current_user)
    except TransferError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="manage")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    if not project.authorization_confirmed:
        revoke_project_scopes(db, project.id, current_user.id, "Project authorization was withdrawn.")
    elif project.status != ProjectStatus.ACTIVE:
        revoke_project_scopes(db, project.id, current_user.id, "Project was archived or completed.")
    db.add(project)
    db.commit()
    db.refresh(project)
    log_activity(db, current_user.id, "project.update", detail=project.name)
    return project


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_analyst_or_admin)):
    project = _get_owned_project(db, project_id, current_user, action="manage")
    project.status = ProjectStatus.ARCHIVED
    revoke_project_scopes(db, project.id, current_user.id, "Project was archived.")
    db.add(project)
    db.commit()
    db.refresh(project)
    log_activity(db, current_user.id, "project.archive", detail=project.name)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_analyst_or_admin)):
    project = _get_owned_project(db, project_id, current_user, action="manage")
    db.delete(project)
    db.commit()
    log_activity(db, current_user.id, "project.delete", detail=project.name)
    return None


@router.post("/{project_id}/notes", response_model=ProjectNoteOut, status_code=status.HTTP_201_CREATED)
def add_note(
    project_id: int,
    payload: ProjectNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    note = ProjectNote(project_id=project.id, author_id=current_user.id, content=payload.content)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@router.get("/{project_id}/notes", response_model=list[ProjectNoteOut])
def list_notes(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(ProjectNote).filter(ProjectNote.project_id == project.id).order_by(ProjectNote.created_at.desc()).all()
