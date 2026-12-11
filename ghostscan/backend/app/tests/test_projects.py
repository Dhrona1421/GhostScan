from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def _register_and_login(client, db_session, email="analyst@example.com"):
    bootstrap_administrator(db_session, UserCreate(email=email, full_name="Admin", password="SuperSecret1"))
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"})
    return login.json()["access_token"]


def test_project_requires_authorization_confirmation(client, db_session):
    token = _register_and_login(client, db_session)
    headers = {"Authorization": f"Bearer {token}"}

    resp = client.post(
        "/api/v1/projects",
        json={"name": "Unauthorized Project", "authorization_confirmed": False},
        headers=headers,
    )
    assert resp.status_code == 400


def test_project_create_and_scan_flow(client, db_session):
    token = _register_and_login(client, db_session, email="admin2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    create = client.post(
        "/api/v1/projects",
        json={
            "name": "Authorized Lab",
            "authorization_confirmed": True,
            "authorization_note": "Self-owned lab",
        },
        headers=headers,
    )
    assert create.status_code == 201
    project_id = create.json()["id"]

    domain = client.post(
        f"/api/v1/projects/{project_id}/domains",
        json={"name": "example-lab.test", "is_root": True},
        headers=headers,
    )
    assert domain.status_code == 201

    stats = client.get("/api/v1/dashboard/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["total_domains"] == 1
