from datetime import datetime, timedelta, timezone

from app.models.asset import Asset, AssetType, Domain, Host, RiskLevel, Technology
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def test_dashboard_visualization_data_is_built_from_scoped_inventory(client, db_session):
    admin = bootstrap_administrator(
        db_session,
        UserCreate(email="dashboard-admin@example.com", full_name="Dashboard Admin", password="SuperSecret1"),
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "SuperSecret1"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    project_response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Real data", "authorization_confirmed": True},
    )
    project_id = project_response.json()["id"]

    now = datetime.now(timezone.utc)
    root = Domain(project_id=project_id, name="example.test", is_root=True, discovered_at=now - timedelta(days=1))
    db_session.add(root)
    db_session.flush()
    child = Domain(
        project_id=project_id,
        name="app.example.test",
        is_root=False,
        parent_domain_id=root.id,
        discovered_at=now,
    )
    host = Host(
        project_id=project_id,
        domain_id=root.id,
        ip_address="203.0.113.10",
        hostname="app.example.test",
        risk_level=RiskLevel.LOW,
        discovered_at=now,
    )
    asset = Asset(
        project_id=project_id,
        asset_type=AssetType.IP_ADDRESS,
        value="203.0.113.10",
        risk_level=RiskLevel.CRITICAL,
        created_at=now,
    )
    technology = Technology(project_id=project_id, name="Example server", category="Web server", version="2.1")
    db_session.add_all([child, host, asset, technology])
    db_session.flush()
    host.technologies.append(technology)
    db_session.add(ScanJob(
        project_id=project_id,
        triggered_by_id=admin.id,
        scan_type=ScanType.FULL_RECON,
        status=ScanStatus.COMPLETED,
        target="example.test",
        progress=100,
        created_at=now - timedelta(minutes=2),
        finished_at=now - timedelta(minutes=1),
    ))
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_projects"] == 1
    assert data["total_assets"] == 1
    assert data["total_hosts"] == 1
    assert data["total_domains"] == 2
    assert data["total_subdomains"] == 1
    assert data["total_technologies"] == 1
    assert data["risk_overview"]["low"] == 1
    assert data["risk_overview"]["critical"] == 1
    assert data["technology_summary"] == [{
        "name": "Example server",
        "category": "Web server",
        "version": "2.1",
        "host_count": 1,
    }]
    assert data["last_successful_sync"] is not None
    assert len(data["asset_growth"]) == 30
    assert data["asset_growth"][-1]["records_added"] == 3
    assert data["asset_growth"][-1]["cumulative_records"] == 4
    assert {event["event_type"] for event in data["recent_activity"]} == {
        "domain_discovered", "host_discovered", "scan_job"
    }
    assert all(event["project_name"] == "Real data" for event in data["recent_activity"])
