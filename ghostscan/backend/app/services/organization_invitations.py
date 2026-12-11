"""Account-bound invitation operations. Codes are never stored in plaintext."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.organization import OrganizationMember
from app.models.organization_invitation import OrganizationInvitation
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.services.organizations import lock_organization


class InvitationError(Exception):
    pass


class InvitationForbidden(InvitationError):
    pass


class InvitationLimit(InvitationError):
    pass


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def require_manager(db: Session, organization_id: int, actor: User):
    db.refresh(actor)
    if not actor.is_active:
        raise InvitationForbidden("Not authorized")
    if actor.role == UserRole.ADMIN:
        return
    if db.query(OrganizationMember.id).filter_by(organization_id=organization_id, user_id=actor.id, role="owner").first() is None:
        raise InvitationForbidden("Not authorized")


def create_invitation(db: Session, organization_id: int, recipient_user_id: int, hours: int, actor: User):
    if lock_organization(db, organization_id) is None:
        raise InvitationError("Organization not found")
    require_manager(db, organization_id, actor)
    pending = (db.query(OrganizationInvitation.id).filter(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.accepted_at.is_(None), OrganizationInvitation.revoked_at.is_(None),
        OrganizationInvitation.expires_at > utcnow()).count())
    if pending >= 100:
        raise InvitationLimit("Too many outstanding invitations")
    code = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(organization_id=organization_id, created_by_id=actor.id,
        recipient_user_id=recipient_user_id, token_hash=hashlib.sha256(code.encode("ascii")).hexdigest(),
        expires_at=utcnow() + timedelta(hours=hours))
    db.add(invitation)
    db.flush()
    db.add(ActivityLog(user_id=actor.id, action="organization.invitation_created",
                       detail=f"organization_id={organization_id} invitation_id={invitation.id} recipient_user_id={recipient_user_id}"))
    db.commit()
    db.refresh(invitation)
    return invitation, code


def revoke_invitation(db: Session, organization_id: int, invitation_id: int, actor: User):
    if lock_organization(db, organization_id) is None:
        raise InvitationError("Organization not found")
    require_manager(db, organization_id, actor)
    invite = db.query(OrganizationInvitation).filter_by(id=invitation_id, organization_id=organization_id).with_for_update().first()
    if invite is None or invite.accepted_at or invite.revoked_at:
        raise InvitationError("Invitation unavailable")
    invite.revoked_at = utcnow()
    db.add(ActivityLog(user_id=actor.id, action="organization.invitation_revoked",
                       detail=f"organization_id={organization_id} invitation_id={invitation_id}"))
    db.commit()


def accept_invitation(db: Session, code: str, actor: User):
    digest = hashlib.sha256(code.encode("ascii")).hexdigest()
    invite = db.query(OrganizationInvitation).filter_by(token_hash=digest).first()
    if invite is None:
        raise InvitationError("Invitation unavailable")
    if lock_organization(db, invite.organization_id) is None:
        raise InvitationError("Invitation unavailable")
    # All competing claims, role changes and revocations hold the org lock.
    invite = db.query(OrganizationInvitation).filter_by(id=invite.id).with_for_update().populate_existing().first()
    db.refresh(actor)
    issuer = db.get(User, invite.created_by_id) if invite else None
    if (invite is None or not actor.is_active or invite.recipient_user_id != actor.id
            or invite.accepted_at is not None or invite.revoked_at is not None
            or as_utc(invite.expires_at) <= utcnow() or issuer is None or not issuer.is_active):
        raise InvitationError("Invitation unavailable")
    # A demoted issuer cannot authorize old, unconsumed invitations.
    if issuer.role != UserRole.ADMIN and db.query(OrganizationMember.id).filter_by(
            organization_id=invite.organization_id, user_id=issuer.id, role="owner").first() is None:
        raise InvitationError("Invitation unavailable")
    if db.query(OrganizationMember.id).filter_by(organization_id=invite.organization_id, user_id=actor.id).first():
        raise InvitationError("Invitation unavailable")
    invite.accepted_at = utcnow()
    invite.accepted_by_id = actor.id
    db.add(OrganizationMember(organization_id=invite.organization_id, user_id=actor.id, role="member"))
    db.add(ActivityLog(user_id=actor.id, action="organization.invitation_accepted",
                       detail=f"organization_id={invite.organization_id} invitation_id={invite.id}"))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise InvitationError("Invitation unavailable") from exc
    return invite.organization_id
