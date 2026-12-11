"""Account-bound invitations; codes are returned once in a no-store response."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.organization_invitation import OrganizationInvitation
from app.models.user import User
from app.schemas.organization_invitation import InvitationAccept, InvitationCreate, InvitationCreated, InvitationOut
from app.services import organization_invitations as service
from app.services.organizations import lock_organization

router = APIRouter(tags=["Organization invitations"])


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


def handle_error(db, exc):
    db.rollback()
    # Only an authorized manager can hit the per-organization limit.
    if isinstance(exc, service.InvitationLimit):
        raise HTTPException(status_code=429, detail="Too many outstanding invitations", headers={"Cache-Control": "no-store"}) from exc
    # Do not reveal whether an organization or invitation exists.
    raise HTTPException(status_code=404, detail="Invitation unavailable", headers={"Cache-Control": "no-store"}) from exc


@router.post("/organizations/{organization_id}/invitations", response_model=InvitationCreated, status_code=201)
def create_invitation(organization_id: int, payload: InvitationCreate, response: Response,
                      db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    no_store(response)
    try:
        invite, code = service.create_invitation(db, organization_id, payload.recipient_user_id, payload.expires_hours, actor)
        return InvitationCreated(**InvitationOut.model_validate(invite).model_dump(), code=code)
    except service.InvitationError as exc:
        handle_error(db, exc)


@router.get("/organizations/{organization_id}/invitations", response_model=list[InvitationOut])
def list_invitations(organization_id: int, response: Response, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    no_store(response)
    try:
        if lock_organization(db, organization_id) is None:
            raise service.InvitationError("Organization not found")
        service.require_manager(db, organization_id, actor)
        return db.query(OrganizationInvitation).filter_by(organization_id=organization_id).order_by(OrganizationInvitation.id.desc()).limit(100).all()
    except service.InvitationError as exc:
        handle_error(db, exc)


@router.post("/organizations/{organization_id}/invitations/{invitation_id}/revoke", status_code=204)
def revoke_invitation(organization_id: int, invitation_id: int, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    try:
        service.revoke_invitation(db, organization_id, invitation_id, actor)
    except service.InvitationError as exc:
        handle_error(db, exc)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/organization-invitations/accept")
def accept_invitation(payload: InvitationAccept, response: Response, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    no_store(response)
    try:
        return {"organization_id": service.accept_invitation(db, payload.code.get_secret_value(), actor)}
    except service.InvitationError as exc:
        handle_error(db, exc)
