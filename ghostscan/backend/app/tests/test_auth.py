def test_register_first_user_is_viewer(client):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.com", "full_name": "Admin", "password": "SuperSecret1"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "viewer"


def test_login_and_me(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "full_name": "User", "password": "SuperSecret1"},
    )
    login = client.post("/api/v1/auth/login", json={"email": "user@example.com", "password": "SuperSecret1"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "user@example.com"


def test_login_wrong_password_rejected(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "user2@example.com", "full_name": "User", "password": "SuperSecret1"},
    )
    login = client.post("/api/v1/auth/login", json={"email": "user2@example.com", "password": "WrongPass"})
    assert login.status_code == 401


def test_preview_header_requires_explicit_opt_in(client, monkeypatch):
    from app.core.config import settings
    client.post("/api/v1/auth/register", json={"email": "preview@example.com", "full_name": "Preview", "password": "SuperSecret1"})
    token = client.post("/api/v1/auth/login", json={"email": "preview@example.com", "password": "SuperSecret1"}).json()["access_token"]
    headers = {"X-GhostScan-Authorization": f"Bearer {token}"}
    monkeypatch.setattr(settings, "PREVIEW_AUTH_HEADER", False)
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    monkeypatch.setattr(settings, "PREVIEW_AUTH_HEADER", True)
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"X-GhostScan-Authorization": "Bearer invalid"}).status_code == 401
