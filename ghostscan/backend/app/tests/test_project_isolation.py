"""Legacy owner boundary tests; this is NOT multi-tenant isolation."""
from app.core.security import hash_password
from app.models.user import User, UserRole


def analyst(db, email):
    user = User(email=email, full_name=email, hashed_password=hash_password("SuperSecret1"), role=UserRole.ANALYST)
    db.add(user)
    db.commit()
    return user


def token(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_analysts_cannot_access_each_others_project_resources(client, db_session):
    analyst(db_session, "alice@example.com")
    analyst(db_session, "bob@example.com")
    alice = token(client, "alice@example.com")
    bob = token(client, "bob@example.com")
    created = client.post("/api/v1/projects", headers=alice, json={"name": "Alice project", "authorization_confirmed": True})
    assert created.status_code == 201
    project_id = created.json()["id"]
    for suffix in ("", "/domains", "/hosts", "/assets", "/notes", "/scans", "/reports", "/graph/network", "/graph/timeline"):
        assert client.get(f"/api/v1/projects/{project_id}{suffix}", headers=bob).status_code == 403
    assert client.get("/api/v1/projects", headers=bob).json() == []
    assert client.get("/api/v1/dashboard/stats", headers=bob).json()["total_projects"] == 0
    assert client.post(f"/api/v1/projects/{project_id}/domains", headers=bob, json={"name": "example.test", "is_root": True}).status_code == 403
