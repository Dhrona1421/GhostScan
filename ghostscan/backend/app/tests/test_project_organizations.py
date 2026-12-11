from app.core.security import hash_password
from app.models.organization import OrganizationMember
from app.models.report import ActivityLog, Report, ReportFormat
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def login(client, email):
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_assignment_is_explicit_audited_and_owner_membership_gates_project_paths(client, db_session):
    admin = bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    owner = User(email="owner@example.com", full_name="Owner", hashed_password=hash_password("SuperSecret1"), role=UserRole.ANALYST)
    outsider = User(email="other@example.com", full_name="Other", hashed_password=hash_password("SuperSecret1"), role=UserRole.ANALYST)
    db_session.add_all([owner, outsider]); db_session.commit()
    admin_h, owner_h, outsider_h = (login(client, email) for email in ("admin@example.com", owner.email, outsider.email))
    org = client.post("/api/v1/organizations", headers=admin_h, json={"name": "Acme"}).json()["id"]
    org2 = client.post("/api/v1/organizations", headers=admin_h, json={"name": "Other"}).json()["id"]
    project = client.post("/api/v1/projects", headers=owner_h, json={"name": "Legacy", "authorization_confirmed": True}).json()
    pid = project["id"]
    report = Report(project_id=pid, generated_by_id=admin.id, title="Test", format=ReportFormat.JSON, file_path="/not-used")
    db_session.add(report); db_session.commit()
    report_id = report.id
    assert project["organization_id"] is None
    assert client.post(f"/api/v1/projects/{pid}/organization", headers=owner_h, json={"organization_id": org}).status_code == 403
    assert client.post(f"/api/v1/projects/{pid}/organization", headers=admin_h, json={"organization_id": org}).status_code == 409
    assert client.post(f"/api/v1/organizations/{org}/members", headers=admin_h, json={"user_id": owner.id}).status_code == 201
    assert client.post(f"/api/v1/projects/{pid}/organization", headers=admin_h, json={"organization_id": org}).json()["organization_id"] == org
    assert client.post(f"/api/v1/projects/{pid}/organization", headers=admin_h, json={"organization_id": org2}).status_code == 409
    assert db_session.query(ActivityLog).filter_by(action="project.organization_assigned").count() == 1
    assert client.get(f"/api/v1/projects/{pid}", headers=owner_h).status_code == 200
    assert client.get(f"/api/v1/projects/{pid}", headers=outsider_h).status_code == 403
    assert client.get("/api/v1/dashboard/stats", headers=owner_h).json()["total_projects"] == 1
    membership = db_session.query(OrganizationMember).filter_by(organization_id=org, user_id=owner.id).one()
    db_session.delete(membership); db_session.commit()
    # Revocation is simulated in DB; no membership-removal API exists yet.
    for suffix in ("", "/domains", "/hosts", "/assets", "/notes", "/scans", "/reports", "/graph/network", "/graph/timeline"):
        assert client.get(f"/api/v1/projects/{pid}{suffix}", headers=owner_h).status_code == 403
    assert client.get(f"/api/v1/projects/{pid}/reports/{report_id}/download", headers=owner_h).status_code == 403
    assert client.patch(f"/api/v1/projects/{pid}", headers=owner_h, json={"name": "Should fail"}).status_code == 403
    assert client.get("/api/v1/projects", headers=owner_h).json() == []
    assert client.get("/api/v1/dashboard/stats", headers=owner_h).json()["total_projects"] == 0
    assert client.get(f"/api/v1/projects/{pid}", headers=admin_h).status_code == 200


def test_assignment_cannot_be_smuggled_through_project_update(client, db_session):
    bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    admin_h = login(client, "admin@example.com")
    pid = client.post("/api/v1/projects", headers=admin_h, json={"name": "One", "authorization_confirmed": True}).json()["id"]
    response = client.patch(f"/api/v1/projects/{pid}", headers=admin_h, json={"organization_id": 42})
    assert response.status_code == 200
    assert response.json()["organization_id"] is None


def test_transfer_requires_reviewed_current_owner_and_same_org_member(client, db_session):
    from app.models.project_member import ProjectMember
    admin = bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    users = [User(email=f"{name}@example.com", full_name=name, hashed_password=hash_password("SuperSecret1"), role=UserRole.ANALYST) for name in ("old", "new", "other")]
    db_session.add_all(users); db_session.commit()
    ah = login(client, admin.email)
    old_h, new_h, other_h = [login(client, u.email) for u in users]
    org = client.post("/api/v1/organizations", headers=ah, json={"name": "Org"}).json()["id"]
    for u in users[:2]:
        assert client.post(f"/api/v1/organizations/{org}/members", headers=ah, json={"user_id": u.id}).status_code == 201
    project = client.post("/api/v1/projects", headers=old_h, json={"name": "Project", "authorization_confirmed": True}).json()["id"]
    payload = {"new_owner_id": users[1].id, "expected_owner_id": users[0].id}
    assert client.post(f"/api/v1/projects/{project}/transfer-owner", headers=ah, json=payload).status_code == 409
    assert client.post(f"/api/v1/projects/{project}/organization", headers=ah, json={"organization_id": org}).status_code == 200
    assert client.post(f"/api/v1/projects/{project}/transfer-owner", headers=old_h, json=payload).status_code == 403
    assert client.post(f"/api/v1/projects/{project}/transfer-owner", headers=ah, json={**payload, "expected_owner_id": 999}).status_code == 409
    assert client.post(f"/api/v1/projects/{project}/transfer-owner", headers=ah, json={**payload, "new_owner_id": users[2].id}).status_code == 409
    assert client.post(f"/api/v1/projects/{project}/members", headers=ah, json={"user_id": users[1].id, "role": "viewer"}).status_code == 201
    result = client.post(f"/api/v1/projects/{project}/transfer-owner", headers=ah, json=payload)
    assert result.status_code == 200 and result.json()["owner_id"] == users[1].id
    assert db_session.query(ProjectMember).filter_by(project_id=project, user_id=users[1].id).count() == 0
    assert client.get(f"/api/v1/projects/{project}", headers=old_h).status_code == 403
    assert client.get(f"/api/v1/projects/{project}", headers=new_h).status_code == 200
    assert client.get(f"/api/v1/projects/{project}", headers=other_h).status_code == 403
    assert db_session.query(ActivityLog).filter_by(action="project.owner_transferred").count() == 1
    old_member = db_session.query(OrganizationMember).filter_by(organization_id=org, user_id=users[0].id).one()
    assert client.delete(f"/api/v1/organizations/{org}/members/{old_member.id}", headers=ah).status_code == 204
