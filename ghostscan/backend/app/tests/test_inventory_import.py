import pytest

from app.models.asset import Asset
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog
from app.models.scan_job import ScanJob
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator
from app.services.inventory_import import (
    AssetImportFormatError,
    AssetImportLimitExceeded,
    MAX_ASSET_IMPORT_BYTES,
    MAX_ASSET_IMPORT_ROWS,
    parse_asset_csv,
)


def _admin_headers(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(
            email="inventory-admin@example.com",
            full_name="Inventory Admin",
            password="SuperSecret1",
        ),
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "inventory-admin@example.com", "password": "SuperSecret1"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_project(client, headers):
    response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Manual Inventory", "authorization_confirmed": True},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_csv_import_deduplicates_exact_values_and_does_not_authorize_or_scan(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    existing = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=headers,
        json={"asset_type": "domain", "value": "example.test", "tags": ["owned"]},
    )
    assert existing.status_code == 201

    content = (
        "asset_type,value,tags,notes,risk_level\n"
        "domain,example.test,owned|production,Already in inventory,info\n"
        "url,https://portal.example.test,prod|web,Manually supplied,low\n"
        "url,https://portal.example.test,prod|web,Duplicate within file,info\n"
        "ip_address,203.0.113.10,lab,Documentation-only address,info\n"
    ).encode()
    response = client.post(
        f"/api/v1/projects/{project_id}/assets/import",
        headers=headers,
        files={"file": ("inventory.csv", content, "text/csv")},
    )

    assert response.status_code == 201
    assert response.json() == {"created": 2, "duplicates_skipped": 2}
    imported = db_session.query(Asset).filter(Asset.value == "https://portal.example.test").one()
    assert imported.tags == ["prod", "web"]
    assert imported.notes == "Manually supplied"
    assert imported.risk_level.value == "low"
    assert db_session.query(Asset).count() == 3
    assert db_session.query(ProjectScope).count() == 0
    assert db_session.query(ScanJob).count() == 0
    audit = db_session.query(ActivityLog).filter_by(action="asset.import").one()
    assert "created=2" in audit.detail
    assert "duplicates_skipped=2" in audit.detail


def test_csv_import_validation_is_atomic(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    content = (
        "asset_type,value,tags,notes,risk_level\n"
        "domain,valid.example.test,owned,,info\n"
        "not_a_supported_type,value,,,info\n"
    ).encode()

    response = client.post(
        f"/api/v1/projects/{project_id}/assets/import",
        headers=headers,
        files={"file": ("invalid.csv", content, "text/csv")},
    )

    assert response.status_code == 422
    assert "Row 3" in response.json()["detail"]
    assert db_session.query(Asset).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="asset.import").count() == 0
    assert db_session.query(ProjectScope).count() == 0
    assert db_session.query(ScanJob).count() == 0


def test_csv_import_requires_editor_role(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "inventory-viewer@example.com", "full_name": "Viewer", "password": "SuperSecret1"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "inventory-viewer@example.com", "password": "SuperSecret1"},
    )
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post(
        f"/api/v1/projects/{project_id}/assets/import",
        headers=viewer_headers,
        files={"file": ("inventory.csv", b"asset_type,value\ndomain,example.test\n", "text/csv")},
    )

    assert response.status_code == 403
    assert db_session.query(Asset).count() == 0


def test_csv_import_rejects_oversized_file_before_writing(client, db_session):
    headers = _admin_headers(client, db_session)
    project_id = _create_project(client, headers)
    content = b"asset_type,value\n" + b"x" * MAX_ASSET_IMPORT_BYTES

    response = client.post(
        f"/api/v1/projects/{project_id}/assets/import",
        headers=headers,
        files={"file": ("large.csv", content, "text/csv")},
    )

    assert response.status_code == 413
    assert db_session.query(Asset).count() == 0
    assert db_session.query(ActivityLog).filter_by(action="asset.import").count() == 0


def test_csv_parser_rejects_ambiguous_headers_and_bounds_rows():
    with pytest.raises(AssetImportFormatError, match="duplicate column"):
        parse_asset_csv(b"asset_type,value,VALUE\ndomain,example.test,other\n")

    too_many_rows = (
        "asset_type,value\n"
        + "domain,example.test\n" * (MAX_ASSET_IMPORT_ROWS + 1)
    ).encode()
    with pytest.raises(AssetImportLimitExceeded, match="at most"):
        parse_asset_csv(too_many_rows)


def test_csv_parser_accepts_utf8_bom_and_normalizes_values():
    rows = parse_asset_csv(
        "\ufeff Asset_Type , Value , Tags , Risk_Level\n domain , example.test , owned | prod , LOW \n".encode()
    )

    assert len(rows) == 1
    assert rows[0].value == "example.test"
    assert rows[0].tags == ["owned", "prod"]
    assert rows[0].risk_level.value == "low"
