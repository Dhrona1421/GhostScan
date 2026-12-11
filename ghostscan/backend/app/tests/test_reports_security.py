import csv
import io

from app.models.asset import Asset, AssetType, RiskLevel
from app.models.report import Report
from app.services.bootstrap import bootstrap_administrator
from app.schemas.user import UserCreate


def admin_headers(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(email="reports-admin@example.com", full_name="Reports Admin", password="SuperSecret1"),
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "reports-admin@example.com", "password": "SuperSecret1"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_report_download_is_confined_and_file_path_is_not_serialized(client, db_session, monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setattr(settings, "REPORT_DIR", str(tmp_path / "reports"))
    headers = admin_headers(client, db_session)
    project_response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Export project", "authorization_confirmed": True},
    )
    project_id = project_response.json()["id"]

    created = client.post(
        f"/api/v1/projects/{project_id}/reports",
        headers=headers,
        json={"title": "../..//private report", "format": "json"},
    )
    assert created.status_code == 201
    assert "file_path" not in created.json()
    report_id = created.json()["id"]
    report = db_session.get(Report, report_id)
    assert report.file_path.startswith(str(tmp_path / "reports"))
    assert "/private report" not in report.file_path

    download = client.get(
        f"/api/v1/projects/{project_id}/reports/{report_id}/download",
        headers=headers,
    )
    assert download.status_code == 200
    assert download.json()["project"]["name"] == "Export project"

    outside = tmp_path / "secret.txt"
    outside.write_text("not for download", encoding="utf-8")
    report.file_path = str(outside)
    db_session.commit()
    rejected = client.get(
        f"/api/v1/projects/{project_id}/reports/{report_id}/download",
        headers=headers,
    )
    assert rejected.status_code == 404
    assert "not for download" not in rejected.text


def test_csv_export_neutralizes_spreadsheet_formulas(client, db_session, monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setattr(settings, "REPORT_DIR", str(tmp_path / "reports"))
    headers = admin_headers(client, db_session)
    project_response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Formula cells", "authorization_confirmed": True},
    )
    project_id = project_response.json()["id"]
    db_session.add(Asset(
        project_id=project_id,
        asset_type=AssetType.URL,
        value="=HYPERLINK(\"https://example.invalid\",\"click\")",
        notes="  +SUM(1,2)",
        risk_level=RiskLevel.INFO,
    ))
    db_session.commit()

    created = client.post(
        f"/api/v1/projects/{project_id}/reports",
        headers=headers,
        json={"title": "Safe CSV", "format": "csv"},
    )
    assert created.status_code == 201
    report = db_session.get(Report, created.json()["id"])
    with open(report.file_path, encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows[1][1].startswith("'=HYPERLINK")
    assert rows[1][2].startswith("'  +SUM")


def test_report_path_rejects_relative_and_symlink_escape(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.services.reporting import resolve_report_path
    import pytest

    root = tmp_path / "reports"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = root / "escape.txt"
    link.symlink_to(outside)
    monkeypatch.setattr(settings, "REPORT_DIR", str(root))

    with pytest.raises(ValueError):
        resolve_report_path(str(outside))
    with pytest.raises(ValueError):
        resolve_report_path(str(link))
