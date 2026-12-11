import hashlib
from datetime import datetime, timedelta, timezone

from app.core.security import hash_password
from app.models.organization import OrganizationMember
from app.models.organization_invitation import OrganizationInvitation
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def login(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def setup(client, db):
    admin = bootstrap_administrator(db, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    users = [User(email=f"{name}@example.com", full_name=name, hashed_password=hash_password("SuperSecret1"), role=UserRole.VIEWER) for name in ("owner", "recipient", "other")]
    db.add_all(users); db.commit()
    admin_h = login(client, admin.email)
    org = client.post("/api/v1/organizations", headers=admin_h, json={"name": "Test"}).json()["id"]
    member = client.post(f"/api/v1/organizations/{org}/members", headers=admin_h, json={"user_id": users[0].id}).json()
    assert client.patch(f"/api/v1/organizations/{org}/members/{member['id']}/role", headers=admin_h, json={"role": "owner"}).status_code == 200
    return admin_h, users, org, member


def test_invitation_account_binding_one_use_no_secret_storage(client, db_session):
    admin_h, users, org, _ = setup(client, db_session)
    owner_h, recipient_h, other_h = [login(client, u.email) for u in users]
    assert client.post(f"/api/v1/organizations/{org}/invitations", headers=other_h, json={"recipient_user_id": users[1].id}).status_code == 404
    # Invitation creation does not reveal whether the recipient account exists.
    assert client.post(f"/api/v1/organizations/{org}/invitations", headers=owner_h, json={"recipient_user_id": 99999999}).status_code == 201
    created = client.post(f"/api/v1/organizations/{org}/invitations", headers=owner_h, json={"recipient_user_id": users[1].id, "expires_hours": 1})
    assert created.status_code == 201 and created.headers["cache-control"] == "no-store"
    code = created.json()["code"]
    invitation = db_session.get(OrganizationInvitation, created.json()["id"])
    assert invitation.token_hash == hashlib.sha256(code.encode()).hexdigest() and invitation.token_hash != code
    listed = client.get(f"/api/v1/organizations/{org}/invitations", headers=owner_h)
    assert listed.status_code == 200 and code not in listed.text and "token_hash" not in listed.text
    assert client.get(f"/api/v1/organizations/{org}/invitations", headers=recipient_h).status_code == 404
    wrong_account = client.post("/api/v1/organization-invitations/accept", headers=other_h, json={"code": code})
    assert wrong_account.status_code == 404 and wrong_account.headers["cache-control"] == "no-store"
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": code}).status_code == 200
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": code}).status_code == 404
    assert db_session.query(OrganizationMember).filter_by(organization_id=org, user_id=users[1].id).one().role == "member"
    assert all(code not in (event.detail or "") for event in db_session.query(ActivityLog).all())
    assert client.post(f"/api/v1/organizations/{org}/invitations", headers=owner_h, json={"recipient_user_id": users[2].id, "role": "owner"}).status_code == 422


def test_invitation_expiration_revocation_and_owner_demotion(client, db_session):
    admin_h, users, org, owner = setup(client, db_session)
    owner_h, recipient_h, _ = [login(client, u.email) for u in users]
    endpoint = f"/api/v1/organizations/{org}/invitations"
    expired = client.post(endpoint, headers=owner_h, json={"recipient_user_id": users[1].id}).json()
    invite = db_session.get(OrganizationInvitation, expired["id"])
    invite.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1); db_session.commit()
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": expired["code"]}).status_code == 404
    revoked = client.post(endpoint, headers=owner_h, json={"recipient_user_id": users[1].id}).json()
    assert client.post(f"{endpoint}/{revoked['id']}/revoke", headers=owner_h).status_code == 204
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": revoked["code"]}).status_code == 404
    pending = client.post(endpoint, headers=owner_h, json={"recipient_user_id": users[1].id}).json()
    assert client.patch(f"/api/v1/organizations/{org}/members/{owner['id']}/role", headers=admin_h, json={"role": "member"}).status_code == 200
    assert client.patch(f"/api/v1/organizations/{org}/members/{owner['id']}/role", headers=admin_h, json={"role": "owner"}).status_code == 200
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": pending["code"]}).status_code == 404
    db_session.expire_all()
    assert db_session.get(OrganizationInvitation, pending["id"]).revoked_at is not None


def test_member_removal_revokes_outstanding_recipient_codes(client, db_session):
    admin_h, users, org, _ = setup(client, db_session)
    owner_h, recipient_h, _ = [login(client, u.email) for u in users]
    member = client.post(f"/api/v1/organizations/{org}/members", headers=admin_h, json={"user_id": users[1].id}).json()
    invite = client.post(f"/api/v1/organizations/{org}/invitations", headers=owner_h, json={"recipient_user_id": users[1].id}).json()
    assert client.delete(f"/api/v1/organizations/{org}/members/{member['id']}", headers=owner_h).status_code == 204
    assert client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": invite["code"]}).status_code == 404


def test_invalid_secret_input_is_not_reflected(client, db_session):
    _, users, _, _ = setup(client, db_session)
    recipient_h = login(client, users[1].email)
    sensitive = "a" * 43 + "!"
    response = client.post("/api/v1/organization-invitations/accept", headers=recipient_h, json={"code": sensitive})
    assert response.status_code == 422
    assert sensitive not in response.text


def test_outstanding_invitation_cap(client, db_session):
    admin_h, users, org, _ = setup(client, db_session)
    owner_h = login(client, users[0].email)
    for number in range(100):
        db_session.add(OrganizationInvitation(organization_id=org, created_by_id=users[0].id,
            recipient_user_id=users[1].id, token_hash=f"{number:064x}",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
    db_session.commit()
    response = client.post(f"/api/v1/organizations/{org}/invitations", headers=owner_h, json={"recipient_user_id": users[1].id})
    assert response.status_code == 429
    assert db_session.query(OrganizationInvitation).filter_by(organization_id=org).count() == 100
