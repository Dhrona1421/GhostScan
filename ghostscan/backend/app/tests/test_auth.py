def test_register_first_user_becomes_admin(client):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.com", "full_name": "Admin", "password": "SuperSecret1"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"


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
