"""Organization directory only. Not a tenant isolation boundary."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models.organization import Organization, OrganizationMember
from app.models.user import User, UserRole
from app.schemas.organization import MemberCreate, MemberOut, MemberRoleUpdate, OrganizationCreate, OrganizationOut
from app.services import organizations as service

router = APIRouter(prefix="/organizations", tags=["Organizations (registry only)"])


def visible_org(db: Session, organization_id: int, user: User) -> Organization:
    query = db.query(Organization).filter(Organization.id == organization_id)
    if user.role != UserRole.ADMIN:
        query = query.join(OrganizationMember).filter(OrganizationMember.user_id == user.id)
    org = query.first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


@router.get("", response_model=list[OrganizationOut])
def list_organizations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Organization)
    if user.role != UserRole.ADMIN:
        query = query.join(OrganizationMember).filter(OrganizationMember.user_id == user.id)
    return query.order_by(Organization.id).all()


@router.post("", response_model=OrganizationOut, status_code=201)
def create_organization(payload: OrganizationCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return service.create_organization(db, payload.name, user)


@router.get("/{organization_id}/members", response_model=list[MemberOut])
def list_members(organization_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    org = visible_org(db, organization_id, user)
    return db.query(OrganizationMember).filter_by(organization_id=org.id).order_by(OrganizationMember.id).all()


@router.post("/{organization_id}/members", response_model=MemberOut, status_code=201)
def add_member(organization_id: int, payload: MemberCreate, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    org = visible_org(db, organization_id, actor)
    user = db.get(User, payload.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Active user not found")
    try:
        return service.add_member(db, org, user, actor)
    except service.DuplicateMembership:
        raise HTTPException(status_code=409, detail="Membership already exists")


@router.patch("/{organization_id}/members/{member_id}/role", response_model=MemberOut)
def update_member_role(organization_id: int, member_id: int, payload: MemberRoleUpdate,
                       db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    try:
        return service.change_member_role(db, organization_id, member_id, payload.role, actor)
    except service.MembershipError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/{organization_id}/members/{member_id}", status_code=204)
def delete_member(organization_id: int, member_id: int, db: Session = Depends(get_db),
                  actor: User = Depends(get_current_user)):
    # Recheck permissions after taking the organization lock, not only here.
    visible_org(db, organization_id, actor)
    try:
        service.remove_member(db, organization_id, member_id, actor)
    except service.MembershipForbidden as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except service.MembershipError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return Response(status_code=204)
