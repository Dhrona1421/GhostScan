from app.core.security import hash_password
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def headers(client, email):
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_organization_registry_access_and_audit(client, db_session):
    admin = bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    users = [User(email=f"{name}@example.com", full_name=name, hashed_password=hash_password("SuperSecret1"), role=UserRole.VIEWER) for name in ("alice", "bob")]
    db_session.add_all(users)
    db_session.commit()
    ah, alice, bob = (headers(client, email) for email in (admin.email, users[0].email, users[1].email))
    assert client.post("/api/v1/organizations", headers=alice, json={"name": "Denied"}).status_code == 403
    org = client.post("/api/v1/organizations", headers=ah, json={"name": " Example "})
    assert org.status_code == 201 and org.json()["name"] == "Example"
    org_id = org.json()["id"]
    assert client.get(f"/api/v1/organizations/{org_id}/members", headers=alice).status_code == 404
    assert client.post(f"/api/v1/organizations/{org_id}/members", headers=alice, json={"user_id": users[0].id}).status_code == 403
    assert client.post(f"/api/v1/organizations/{org_id}/members", headers=ah, json={"user_id": users[0].id, "role": "owner"}).status_code == 422
    assert client.post(f"/api/v1/organizations/{org_id}/members", headers=ah, json={"user_id": users[0].id}).status_code == 201
    assert client.post(f"/api/v1/organizations/{org_id}/members", headers=ah, json={"user_id": users[0].id}).status_code == 409
    assert client.post(f"/api/v1/organizations/{org_id}/members", headers=ah, json={"user_id": 99999}).status_code == 404
    assert [o["id"] for o in client.get("/api/v1/organizations", headers=alice).json()] == [org_id]
    assert client.get("/api/v1/organizations", headers=bob).json() == []
    assert client.get(f"/api/v1/organizations/{org_id}/members", headers=bob).status_code == 404
    members = client.get(f"/api/v1/organizations/{org_id}/members", headers=alice).json()
    assert {m["user_id"] for m in members} == {admin.id, users[0].id}
    assert db_session.query(ActivityLog).filter_by(action="organization.create").count() == 1
    assert db_session.query(ActivityLog).filter_by(action="organization.member_added").count() == 1
    assert client.post("/api/v1/organizations", headers=ah, json={"name": "  "}).status_code == 422
    other = client.post("/api/v1/organizations", headers=ah, json={"name": "Other"}).json()["id"]
    assert client.post(f"/api/v1/organizations/{other}/members", headers=ah, json={"user_id": users[1].id}).status_code == 201
    assert client.get(f"/api/v1/organizations/{other}/members", headers=alice).status_code == 404
    assert client.get(f"/api/v1/organizations/{org_id}/members", headers=bob).status_code == 404
    project = client.post("/api/v1/projects", headers=ah, json={"name": "Admin project", "authorization_confirmed": True}).json()
    assert client.get(f"/api/v1/projects/{project['id']}", headers=alice).status_code == 403


def test_organization_owner_revocation_and_platform_admin_roles(client, db_session):
    from app.models.organization import OrganizationMember
    from app.models.project_member import ProjectMember
    admin = bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    users = [User(email=f"{name}@example.com", full_name=name, hashed_password=hash_password("SuperSecret1"), role=UserRole.ANALYST) for name in ("manager", "reader", "owner", "outsider")]
    db_session.add_all(users); db_session.commit()
    ah = headers(client, admin.email)
    manager_h, reader_h, owner_h, outsider_h = [headers(client, u.email) for u in users]
    org = client.post("/api/v1/organizations", headers=ah, json={"name": "One"}).json()["id"]
    other = client.post("/api/v1/organizations", headers=ah, json={"name": "Other"}).json()["id"]
    m = {}
    for u in users[:3]:
        response = client.post(f"/api/v1/organizations/{org}/members", headers=ah, json={"user_id": u.id})
        assert response.status_code == 201
        m[u.id] = response.json()["id"]
    assert client.post(f"/api/v1/organizations/{other}/members", headers=ah, json={"user_id": users[3].id}).status_code == 201
    role_path = f"/api/v1/organizations/{org}/members/{m[users[0].id]}/role"
    assert client.patch(role_path, headers=manager_h, json={"role": "owner"}).status_code == 403
    assert client.patch(role_path, headers=ah, json={"role": "owner"}).status_code == 200
    assert client.delete(f"/api/v1/organizations/{other}/members/{m[users[1].id]}", headers=manager_h).status_code == 404
    assert client.delete(f"/api/v1/organizations/{org}/members/{m[users[1].id]}", headers=reader_h).status_code == 403
    assert client.delete(f"/api/v1/organizations/{org}/members/{m[users[0].id]}", headers=ah).status_code == 409
    owner_membership = db_session.query(OrganizationMember).filter_by(organization_id=org, user_id=admin.id).one()
    assert client.patch(f"/api/v1/organizations/{org}/members/{owner_membership.id}/role", headers=ah, json={"role": "member"}).status_code == 200
    assert client.patch(role_path, headers=ah, json={"role": "member"}).status_code == 409
    project = client.post("/api/v1/projects", headers=owner_h, json={"name": "Owned", "authorization_confirmed": True}).json()["id"]
    assert client.post(f"/api/v1/projects/{project}/organization", headers=ah, json={"organization_id": org}).status_code == 200
    assert client.delete(f"/api/v1/organizations/{org}/members/{m[users[2].id]}", headers=manager_h).status_code == 409
    grant = client.post(f"/api/v1/projects/{project}/members", headers=ah, json={"user_id": users[1].id, "role": "viewer"})
    assert grant.status_code == 201
    assert client.get(f"/api/v1/projects/{project}", headers=reader_h).status_code == 200
    assert client.delete(f"/api/v1/organizations/{org}/members/{m[users[1].id]}", headers=manager_h).status_code == 204
    assert client.get(f"/api/v1/projects/{project}", headers=reader_h).status_code == 403
    assert db_session.query(ProjectMember).filter_by(project_id=project, user_id=users[1].id).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="organization.member_removed").count() == 1
    assert db_session.query(ActivityLog).filter_by(action="organization.member_role_changed").count() == 2
    # Rejoining the organization must not resurrect previous project grants.
    assert client.post(f"/api/v1/organizations/{org}/members", headers=ah, json={"user_id": users[1].id}).status_code == 201
    assert client.get(f"/api/v1/projects/{project}", headers=reader_h).status_code == 403
