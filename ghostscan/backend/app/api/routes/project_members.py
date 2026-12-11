"""Platform-admin-managed project sharing; not a tenant administration API."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models.organization import OrganizationMember
from app.models.project_member import ProjectMember
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.project_member import ProjectMemberCreate, ProjectMemberOut
from app.services.organizations import lock_organization

router = APIRouter(prefix="/projects/{project_id}/members", tags=["Project members"])


@router.get("", response_model=list[ProjectMemberOut])
def list_members(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _get_owned_project(db, project_id, user)
    return db.query(ProjectMember).filter_by(project_id=project_id).order_by(ProjectMember.id).all()


@router.post("", response_model=ProjectMemberOut, status_code=201)
def add_member(project_id: int, payload: ProjectMemberCreate, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    project = _get_owned_project(db, project_id, actor)
    if project.organization_id is None:
        raise HTTPException(status_code=409, detail="Assign the project to an organization first")
    if lock_organization(db, project.organization_id) is None:
        raise HTTPException(status_code=409, detail="Organization no longer exists")
    member_user = db.get(User, payload.user_id)
    if (member_user is None or not member_user.is_active or member_user.id == project.owner_id
            or db.query(OrganizationMember.id).filter_by(organization_id=project.organization_id, user_id=payload.user_id).first() is None):
        raise HTTPException(status_code=400, detail="An active, non-owner organization member is required")
    if payload.role == "editor" and member_user.role not in (UserRole.ADMIN, UserRole.ANALYST):
        raise HTTPException(status_code=400, detail="Editors require an analyst or administrator application role")
    member = ProjectMember(project_id=project_id, user_id=payload.user_id, role=payload.role)
    db.add(member)
    db.add(ActivityLog(user_id=actor.id, action="project.member_added", detail=f"project_id={project_id} user_id={payload.user_id} role={payload.role}"))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Membership already exists or is no longer valid") from exc
    db.refresh(member)
    return member


@router.delete("/{member_id}", status_code=204)
def remove_member(project_id: int, member_id: int, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    _get_owned_project(db, project_id, actor)
    member = db.get(ProjectMember, member_id)
    if member is None or member.project_id != project_id:
        raise HTTPException(status_code=404, detail="Project membership not found")
    db.add(ActivityLog(user_id=actor.id, action="project.member_removed", detail=f"project_id={project_id} user_id={member.user_id} role={member.role}"))
    db.delete(member)
    db.commit()
    return Response(status_code=204)
