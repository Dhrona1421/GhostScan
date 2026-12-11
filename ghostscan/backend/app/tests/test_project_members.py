from app.core.security import hash_password
from app.models.organization import OrganizationMember
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def auth(client, email):
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_project_member_access_permissions_and_revocation(client, db_session):
    bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    people = [User(email=f"{name}@example.com", full_name=name, hashed_password=hash_password("SuperSecret1"), role=role) for name, role in [
        ("owner", UserRole.ANALYST), ("reader", UserRole.ANALYST), ("editor", UserRole.ANALYST), ("outsider", UserRole.ANALYST), ("viewer", UserRole.VIEWER)]]
    db_session.add_all(people); db_session.commit()
    admin_h = auth(client, "admin@example.com")
    owner_h, reader_h, editor_h, outsider_h, viewer_h = [auth(client, u.email) for u in people]
    org = client.post("/api/v1/organizations", headers=admin_h, json={"name": "One"}).json()["id"]
    other_org = client.post("/api/v1/organizations", headers=admin_h, json={"name": "Two"}).json()["id"]
    for u in [people[0], people[1], people[2], people[4]]:
        assert client.post(f"/api/v1/organizations/{org}/members", headers=admin_h, json={"user_id": u.id}).status_code == 201
    assert client.post(f"/api/v1/organizations/{other_org}/members", headers=admin_h, json={"user_id": people[3].id}).status_code == 201
    pid = client.post("/api/v1/projects", headers=owner_h, json={"name": "Project", "authorization_confirmed": True}).json()["id"]
    assert client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[1].id, "role": "viewer"}).status_code == 409
    assert client.post(f"/api/v1/projects/{pid}/organization", headers=admin_h, json={"organization_id": org}).status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/members", headers=owner_h, json={"user_id": people[1].id, "role": "editor"}).status_code == 403
    assert client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[3].id, "role": "viewer"}).status_code == 400
    assert client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[4].id, "role": "editor"}).status_code == 400
    reader = client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[1].id, "role": "viewer"})
    editor = client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[2].id, "role": "editor"})
    assert reader.status_code == editor.status_code == 201
    assert client.post(f"/api/v1/projects/{pid}/members", headers=admin_h, json={"user_id": people[2].id, "role": "editor"}).status_code == 409
    for h in (reader_h, editor_h):
        assert client.get(f"/api/v1/projects/{pid}", headers=h).status_code == 200
        assert client.get(f"/api/v1/projects/{pid}/graph/network", headers=h).status_code == 200
        assert client.get("/api/v1/dashboard/stats", headers=h).json()["total_projects"] == 1
        assert client.patch(f"/api/v1/projects/{pid}", headers=h, json={"name": "Changed"}).status_code == 403
        assert client.delete(f"/api/v1/projects/{pid}", headers=h).status_code == 403
        assert client.post(f"/api/v1/projects/{pid}/reports", headers=h, json={"title": "Report", "format": "json"}).status_code == 403
    assert client.post(f"/api/v1/projects/{pid}/notes", headers=reader_h, json={"content": "No"}).status_code == 403
    assert client.post(f"/api/v1/projects/{pid}/notes", headers=editor_h, json={"content": "Yes"}).status_code == 201
    assert client.get(f"/api/v1/projects/{pid}", headers=outsider_h).status_code == 403
    assert client.get(f"/api/v1/projects/{pid}", headers=viewer_h).status_code == 403
    org_member = db_session.query(OrganizationMember).filter_by(organization_id=org, user_id=people[2].id).one()
    db_session.delete(org_member); db_session.commit()
    assert client.get(f"/api/v1/projects/{pid}", headers=editor_h).status_code == 403
    assert client.get("/api/v1/dashboard/stats", headers=editor_h).json()["total_projects"] == 0
    assert client.delete(f"/api/v1/projects/{pid}/members/{reader.json()['id']}", headers=admin_h).status_code == 204
    assert client.get(f"/api/v1/projects/{pid}", headers=reader_h).status_code == 403
    assert db_session.query(ActivityLog).filter_by(action="project.member_added").count() == 2
    assert db_session.query(ActivityLog).filter_by(action="project.member_removed").count() == 1


def test_cross_project_relationships_not_accepted_or_exposed(client, db_session):
    from app.models.asset import Domain, Host, Technology
    bootstrap_administrator(db_session, UserCreate(email="admin@example.com", full_name="Admin", password="SuperSecret1"))
    admin_h = auth(client, "admin@example.com")
    p1 = client.post("/api/v1/projects", headers=admin_h, json={"name": "One", "authorization_confirmed": True}).json()["id"]
    p2 = client.post("/api/v1/projects", headers=admin_h, json={"name": "Two", "authorization_confirmed": True}).json()["id"]
    foreign = Domain(project_id=p2, name="private.example.com", is_root=True)
    db_session.add(foreign); db_session.flush()
    assert client.post(f"/api/v1/projects/{p1}/domains", headers=admin_h, json={"name": "child.example.com", "parent_domain_id": foreign.id}).status_code == 400
    # Simulate inconsistent historical data without using the protected API.
    local = Domain(project_id=p1, name="local.example.com", is_root=False, parent_domain_id=foreign.id)
    tech = Technology(project_id=p2, name="foreign-private-tech")
    host = Host(project_id=p1, domain_id=foreign.id, ip_address="192.0.2.1")
    host.technologies.append(tech); db_session.add_all([local, host]); db_session.commit()
    from app.services.reporting import render_json_export
    from app.models.project import Project
    import json
    domains = client.get(f"/api/v1/projects/{p1}/domains", headers=admin_h).json()
    assert domains[0]["parent_domain_id"] is None
    exported = json.loads(render_json_export(db_session, db_session.get(Project, p1)))
    assert exported["domains"][0]["parent_domain_id"] is None
    assert exported["hosts"][0]["domain_id"] is None
    result = client.get(f"/api/v1/projects/{p1}/hosts", headers=admin_h).json()[0]
    assert result["domain_id"] is None and result["technologies"] == []
    graph = client.get(f"/api/v1/projects/{p1}/graph/network", headers=admin_h).json()
    assert all(n["label"] != "foreign-private-tech" for n in graph["nodes"])
    assert all(edge["source"] != f"domain-{foreign.id}" for edge in graph["edges"])
