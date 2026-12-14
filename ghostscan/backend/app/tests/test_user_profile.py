import pytest

from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def _profile_headers(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(email="profile-admin@example.com", full_name="Profile Admin", password="SuperSecret1"),
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "profile-admin@example.com", "password": "SuperSecret1"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_user_can_save_a_normalized_profile_name(client, db_session):
    headers = _profile_headers(client, db_session)

    response = client.patch("/api/v1/users/me", json={"full_name": "  Security Operator  "}, headers=headers)

    assert response.status_code == 200
    assert response.json()["full_name"] == "Security Operator"


@pytest.mark.parametrize("value", [None, "   ", "x" * 256])
def test_user_profile_rejects_null_blank_and_overlong_names(client, db_session, value):
    headers = _profile_headers(client, db_session)

    response = client.patch("/api/v1/users/me", json={"full_name": value}, headers=headers)

    assert response.status_code == 422
    current = client.get("/api/v1/auth/me", headers=headers)
    assert current.status_code == 200
    assert current.json()["full_name"] == "Profile Admin"
