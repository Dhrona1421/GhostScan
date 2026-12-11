"""Organization administration; not a complete tenant boundary."""
from datetime import datetime, timezone
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.organization import Organization, OrganizationMember
from app.models.organization_invitation import OrganizationInvitation
from app.models.report import ActivityLog
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User, UserRole


class DuplicateMembership(Exception):
    pass


class MembershipError(Exception):
    pass


class MembershipForbidden(MembershipError):
    pass


def lock_organization(db: Session, organization_id: int):
    # PostgreSQL serializes assignment, sharing and revocation per organization.
    return db.query(Organization).filter_by(id=organization_id).with_for_update().populate_existing().first()


def create_organization(db: Session, name: str, actor: User) -> Organization:
    org = Organization(name=name)
    db.add(org)
    db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=actor.id, role="owner"))
    db.add(ActivityLog(user_id=actor.id, action="organization.create", detail=f"organization_id={org.id}"))
    db.commit()
    db.refresh(org)
    return org


def add_member(db: Session, org: Organization, user: User, actor: User) -> OrganizationMember:
    if lock_organization(db, org.id) is None:
        raise MembershipError("Organization not found")
    member = OrganizationMember(organization_id=org.id, user_id=user.id, role="member")
    db.add(member)
    db.add(ActivityLog(user_id=actor.id, action="organization.member_added", detail=f"organization_id={org.id} user_id={user.id}"))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateMembership from exc
    db.refresh(member)
    return member


def change_member_role(db: Session, organization_id: int, member_id: int, role: str, actor: User):
    if lock_organization(db, organization_id) is None:
        raise MembershipError("Organization not found")
    db.refresh(actor)
    if not actor.is_active or actor.role != UserRole.ADMIN:
        raise MembershipError("Platform administrator required")
    member = db.query(OrganizationMember).filter_by(id=member_id, organization_id=organization_id).first()
    if member is None:
        raise MembershipError("Organization membership not found")
    target = db.get(User, member.user_id)
    if role == "owner" and (target is None or not target.is_active):
        raise MembershipError("An active user is required")
    if member.role == "owner" and role != "owner":
        active_others = (db.query(OrganizationMember.id).join(User, User.id == OrganizationMember.user_id)
                         .filter(OrganizationMember.organization_id == organization_id,
                                 OrganizationMember.role == "owner", OrganizationMember.id != member.id,
                                 User.is_active.is_(True)).first())
        if active_others is None:
            raise MembershipError("At least one other active organization owner is required")
    if member.role != role:
        old_role = member.role
        if old_role == "owner" and role != "owner":
            (db.query(OrganizationInvitation).filter_by(organization_id=organization_id, created_by_id=member.user_id,
                                                        accepted_at=None, revoked_at=None)
             .update({OrganizationInvitation.revoked_at: datetime.now(timezone.utc)}, synchronize_session=False))
        member.role = role
        db.add(ActivityLog(user_id=actor.id, action="organization.member_role_changed",
                           detail=f"organization_id={organization_id} user_id={member.user_id} role={old_role}->{role}"))
        db.commit()
        db.refresh(member)
    return member


def remove_member(db: Session, organization_id: int, member_id: int, actor: User):
    if lock_organization(db, organization_id) is None:
        raise MembershipError("Organization not found")
    db.refresh(actor)
    if not actor.is_active:
        raise MembershipForbidden("Not authorized")
    if actor.role != UserRole.ADMIN:
        is_owner = db.query(OrganizationMember.id).filter_by(
            organization_id=organization_id, user_id=actor.id, role="owner").first()
        if is_owner is None:
            raise MembershipForbidden("Not authorized")
    member = db.query(OrganizationMember).filter_by(id=member_id, organization_id=organization_id).first()
    if member is None:
        raise MembershipError("Organization membership not found")
    if member.role == "owner":
        raise MembershipError("Organization owners must be demoted by a platform administrator first")
    if db.query(Project.id).filter_by(organization_id=organization_id, owner_id=member.user_id).first():
        raise MembershipError("Member owns a project in this organization; transfer ownership first")
    # Invalidates outstanding codes targeting or created by the removed user;
    # rejoining must not revive pre-revocation invitations or project grants.
    (db.query(OrganizationInvitation).filter(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.accepted_at.is_(None), OrganizationInvitation.revoked_at.is_(None),
        or_(OrganizationInvitation.recipient_user_id == member.user_id, OrganizationInvitation.created_by_id == member.user_id),
    ).update({OrganizationInvitation.revoked_at: datetime.now(timezone.utc)}, synchronize_session=False))
    projects = db.query(Project.id).filter_by(organization_id=organization_id)
    removed = db.query(ProjectMember).filter(ProjectMember.user_id == member.user_id,
                                               ProjectMember.project_id.in_(projects)).delete(synchronize_session=False)
    db.add(ActivityLog(user_id=actor.id, action="organization.member_removed",
                       detail=f"organization_id={organization_id} user_id={member.user_id} project_grants_removed={removed}"))
    db.delete(member)
    db.commit()
