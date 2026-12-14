from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.project import Project
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob
from app.models.user import User
from app.services.project_scope import (
    InvalidScopeHostname,
    canonicalize_hostname,
    get_active_scope_for_target,
)
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def _admin_headers(client, db_session, email="scope-admin@example.com"):
    bootstrap_administrator(
        db_session,
        UserCreate(email=email, full_name="Scope Admin", password="SuperSecret1"),
    )
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "SuperSecret1"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_project(client, headers):
    response = client.post(
        "/api/v1/projects",
        json={"name": "Authorized Lab", "authorization_confirmed": True},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _scope_payload(hostname="app.example.com", **overrides):
    payload = {
        "hostname": hostname,
        "authorization_reference": "ENG-2026-042 / signed scope",
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "confirm_authorized": True,
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("APP.Example.COM.", "app.example.com"),
        ("täst.example.com", "xn--tst-qla.example.com"),
    ],
)
def test_canonicalize_hostname(raw, expected):
    assert canonicalize_hostname(raw) == expected


@pytest.mark.parametrize(
    "hostname",
    [
        "",
        " example.com",
        "example.com/path",
        "https://example.com",
        "example.com:443",
        "*.example.com",
        "127.0.0.1",
        "127.1",
        "0x7f.1",
        "169.254.169.254",
        "[::1]",
        "localhost",
        "host.local",
        "host.internal",
        "example..com",
        "example.com..",
    ],
)
def test_rejects_non_hostname_or_unsafe_local_scope(hostname):
    with pytest.raises(InvalidScopeHostname):
        canonicalize_hostname(hostname)


def test_scope_record_is_canonical_audited_and_revocable(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)

    created = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload("APP.Example.COM."),
    )
    assert created.status_code == 201
    scope = created.json()
    assert scope["hostname"] == "app.example.com"
    assert scope["authorization_reference"] == "ENG-2026-042 / signed scope"
    assert scope["expires_at"].endswith(("+00:00", "Z"))
    assert scope["created_at"].endswith(("+00:00", "Z"))
    assert scope["revoked_at"] is None
    assert db_session.query(ActivityLog).filter_by(action="scope.add").count() == 1

    listing = client.get(f"/api/v1/projects/{project_id}/scope", headers=headers)
    assert listing.status_code == 200
    assert [entry["id"] for entry in listing.json()] == [scope["id"]]

    duplicate = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload("app.example.com"),
    )
    assert duplicate.status_code == 409

    revoked = client.post(
        f"/api/v1/projects/{project_id}/scope/{scope['id']}/revoke",
        headers=headers,
        json={"reason": "Engagement ended"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    assert revoked.json()["revocation_reason"] == "Engagement ended"
    assert db_session.query(ActivityLog).filter_by(action="scope.revoke").count() == 1

    replacement = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload("app.example.com"),
    )
    assert replacement.status_code == 201
    assert replacement.json()["id"] != scope["id"]


def test_database_index_prevents_duplicate_unrevoked_scope_and_allows_reauthorization(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    user = db_session.query(User).filter_by(email="scope-admin@example.com").one()
    expires_at = datetime.now(timezone.utc) + timedelta(days=30)

    with pytest.raises(IntegrityError):
        db_session.add_all([
            ProjectScope(
                project_id=project_id,
                hostname="app.example.com",
                authorization_reference="SCOPE-A",
                expires_at=expires_at,
                created_by_id=user.id,
            ),
            ProjectScope(
                project_id=project_id,
                hostname="app.example.com",
                authorization_reference="SCOPE-B",
                expires_at=expires_at,
                created_by_id=user.id,
            ),
        ])
        db_session.commit()
    db_session.rollback()

    original = ProjectScope(
        project_id=project_id,
        hostname="app.example.com",
        authorization_reference="SCOPE-A",
        expires_at=expires_at,
        created_by_id=user.id,
    )
    db_session.add(original)
    db_session.commit()
    original.revoked_at = datetime.now(timezone.utc)
    original.revoked_by_id = user.id
    original.revocation_reason = "Original authorization replaced."
    db_session.commit()

    replacement = ProjectScope(
        project_id=project_id,
        hostname="app.example.com",
        authorization_reference="SCOPE-B",
        expires_at=expires_at,
        created_by_id=user.id,
    )
    db_session.add(replacement)
    db_session.commit()
    assert db_session.query(ProjectScope).filter_by(project_id=project_id, hostname="app.example.com").count() == 2


def test_scope_requires_explicit_attestation_and_timezone_aware_future_expiry(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)

    not_confirmed = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload(confirm_authorized=False),
    )
    assert not_confirmed.status_code == 422

    naive_expiry = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload(expires_at="2099-01-01T00:00:00"),
    )
    assert naive_expiry.status_code == 422

    expired = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload(expires_at=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()),
    )
    assert expired.status_code == 422

    no_reference = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload(authorization_reference="  "),
    )
    assert no_reference.status_code == 422
    assert db_session.query(ProjectScope).count() == 0


def test_scope_is_project_access_controlled(client, db_session):
    owner_headers = _admin_headers(client, db_session, "owner@example.com")
    project_id = _create_project(client, owner_headers)
    added = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=owner_headers,
        json=_scope_payload(),
    )
    assert added.status_code == 201

    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "outsider@example.com", "full_name": "Outsider", "password": "SuperSecret1"},
    )
    assert registered.status_code == 201
    outsider_login = client.post(
        "/api/v1/auth/login",
        json={"email": "outsider@example.com", "password": "SuperSecret1"},
    )
    outsider_headers = {"Authorization": f"Bearer {outsider_login.json()['access_token']}"}

    assert client.get(f"/api/v1/projects/{project_id}/scope", headers=outsider_headers).status_code == 403
    assert client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=outsider_headers,
        json=_scope_payload("other.example.com"),
    ).status_code == 403


def test_scans_require_active_exact_scope_and_remain_fail_closed(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)

    out_of_scope = client.post(
        f"/api/v1/projects/{project_id}/scans",
        headers=headers,
        json={"scan_type": "full_recon", "target": "app.example.com"},
    )
    assert out_of_scope.status_code == 403

    scope = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload("app.example.com"),
    )
    assert scope.status_code == 201

    implicit_subdomain = client.post(
        f"/api/v1/projects/{project_id}/scans",
        headers=headers,
        json={"scan_type": "full_recon", "target": "child.app.example.com"},
    )
    assert implicit_subdomain.status_code == 403

    in_scope = client.post(
        f"/api/v1/projects/{project_id}/scans",
        headers=headers,
        json={"scan_type": "full_recon", "target": "APP.Example.COM."},
    )
    assert in_scope.status_code == 503
    assert in_scope.json()["detail"].startswith("Scan submissions are disabled")
    assert "No scan job was created" in in_scope.json()["detail"]
    assert db_session.query(ScanJob).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="scan.denied").count() == 3
    assert db_session.query(ActivityLog).filter_by(action="scan.queued").count() == 0


def test_expired_scope_is_not_active(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    created = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload("app.example.com"),
    )
    assert created.status_code == 201
    scope = db_session.get(ProjectScope, created.json()["id"])
    scope.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    project = db_session.get(Project, project_id)
    assert get_active_scope_for_target(db_session, project, "app.example.com") is None


def test_project_authorization_withdrawal_revokes_scope(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    created = client.post(
        f"/api/v1/projects/{project_id}/scope",
        headers=headers,
        json=_scope_payload(),
    )
    assert created.status_code == 201

    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=headers,
        json={"authorization_confirmed": False},
    )
    assert updated.status_code == 200
    db_session.expire_all()
    scope = db_session.get(ProjectScope, created.json()["id"])
    assert scope.revoked_at is not None
    assert scope.revoked_by_id is not None
    assert scope.revocation_reason == "Project authorization was withdrawn."
