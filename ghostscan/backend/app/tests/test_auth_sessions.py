from app.models.auth_session import AuthSession, LoginThrottle
from app.models.user import User
from app.core.security import decode_token


def register_and_login(client, email="analyst@example.com"):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Analyst", "password": "SuperSecret1"},
    )
    assert registered.status_code == 201
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "SuperSecret1"},
    )


def test_login_sets_httponly_refresh_cookie_and_short_access_session(client, db_session):
    response = register_and_login(client, "session@example.com")
    assert response.status_code == 200
    assert "refresh_token" not in response.json()
    assert "Cache-Control" in response.headers and response.headers["Cache-Control"] == "no-store"

    cookie = response.cookies.get("ghostscan_refresh")
    assert cookie
    access_token = response.json()["access_token"]
    claims = decode_token(access_token)
    assert claims["type"] == "access"
    assert claims["exp"] - claims["iat"] <= 15 * 60
    assert claims["sid"]

    session = db_session.get(AuthSession, claims["sid"])
    assert session is not None
    assert session.user_id == db_session.query(User).filter_by(email="session@example.com").one().id
    assert session.refresh_token_hash
    assert cookie in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.status_code == 200


def test_refresh_rotates_cookie_and_replay_revokes_session(client, db_session):
    login = register_and_login(client, "rotate@example.com")
    assert login.status_code == 200
    old_cookie = login.cookies.get("ghostscan_refresh")
    old_access = login.json()["access_token"]

    rotated = client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    assert "refresh_token" not in rotated.json()
    new_cookie = rotated.cookies.get("ghostscan_refresh") or client.cookies.get("ghostscan_refresh")
    assert new_cookie and new_cookie != old_cookie
    new_access = rotated.json()["access_token"]
    session_id = decode_token(new_access)["sid"]

    replay = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"ghostscan_refresh={old_cookie}"},
    )
    assert replay.status_code == 401
    db_session.expire_all()
    session = db_session.get(AuthSession, session_id)
    assert session.revoked_at is not None
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401


def test_logout_revokes_current_session(client, db_session):
    login = register_and_login(client, "logout@example.com")
    access_token = login.json()["access_token"]
    session_id = decode_token(access_token)["sid"]

    response = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access_token}"})
    assert response.status_code == 204
    assert "ghostscan_refresh" in response.headers.get("set-cookie", "")
    db_session.expire_all()
    assert db_session.get(AuthSession, session_id).revoked_at is not None
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}).status_code == 401


def test_failed_logins_lock_one_account_without_disclosing_password(client, db_session):
    register = client.post(
        "/api/v1/auth/register",
        json={"email": "locked@example.com", "full_name": "Locked", "password": "SuperSecret1"},
    )
    assert register.status_code == 201

    for _ in range(4):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "locked@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401
    fifth = client.post(
        "/api/v1/auth/login",
        json={"email": "locked@example.com", "password": "wrong-password"},
    )
    assert fifth.status_code == 429
    assert int(fifth.headers["retry-after"]) > 0

    correct_password = client.post(
        "/api/v1/auth/login",
        json={"email": "locked@example.com", "password": "SuperSecret1"},
    )
    assert correct_password.status_code == 429
    throttle = db_session.query(LoginThrottle).one()
    assert throttle.failures == 5
    assert throttle.locked_until is not None


def test_registration_rejects_bcrypt_overlong_utf8_password(client):
    too_long = "é" * 37  # 74 UTF-8 bytes
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "bytes@example.com", "full_name": "Byte Limit", "password": too_long},
    )
    assert response.status_code == 422
