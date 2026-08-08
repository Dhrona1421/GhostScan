def _register_and_login(client, email="analyst@example.com"):
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Analyst", "password": "SuperSecret1"},
    )
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"})
    return login.json()["access_token"]


def test_project_requires_authorization_confirmation(client):
    token = _register_and_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    resp = client.post(
        "/api/v1/projects",
        json={"name": "Unauthorized Project", "authorization_confirmed": False},
        headers=headers,
    )
    assert resp.status_code == 400


def test_project_create_and_scan_flow(client):
    # First user is admin (role required to create projects/scans)
    token = _register_and_login(client, email="admin2@example.com")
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
