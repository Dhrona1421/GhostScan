from app.models.asset import Domain, Host, RiskLevel, Technology
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.bootstrap import bootstrap_administrator


def auth(client, email):
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "SuperSecret1"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_graph_returns_bounded_stored_relationships_and_first_seen_timeline(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(email="graph-admin@example.com", full_name="Graph Admin", password="SuperSecret1"),
    )
    administrator = db_session.query(User).filter_by(email="graph-admin@example.com").one()
    headers = auth(client, administrator.email)
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Graph data", "authorization_confirmed": True},
    ).json()["id"]

    root = Domain(project_id=project_id, name="example.test", is_root=True)
    db_session.add(root)
    db_session.flush()
    child = Domain(
        project_id=project_id,
        name="app.example.test",
        is_root=False,
        parent_domain_id=root.id,
        dns_records={"A": ["203.0.113.10"]},
    )
    db_session.add(child)
    db_session.flush()
    host = Host(
        project_id=project_id,
        domain_id=child.id,
        hostname="app.example.test",
        ip_address="203.0.113.10",
        open_ports=[{"port": 443, "service": "https"}],
        http_headers={"server": "nginx"},
        risk_level=RiskLevel.INFO,
    )
    technology = Technology(project_id=project_id, name="nginx", category="Web server", version="1.26")
    host.technologies.append(technology)
    extra_domains = [
        Domain(project_id=project_id, name=f"sub-{index:02d}.example.test", is_root=False)
        for index in range(15)
    ]
    db_session.add_all([host, technology, *extra_domains])
    db_session.commit()

    response = client.get(f"/api/v1/projects/{project_id}/graph/network?limit=50", headers=headers)
    assert response.status_code == 200
    graph = response.json()
    assert graph["limit"] == 50
    assert graph["total_counts"] == {"domain": 17, "host": 1, "technology": 1}
    assert graph["included_counts"] == {"domain": 16, "host": 1, "technology": 1}
    assert graph["nodes_truncated"] is True
    assert graph["edges_truncated"] is False
    assert graph["truncated"] is True
    assert len(graph["nodes"]) <= graph["limit"]

    nodes = {node["id"]: node for node in graph["nodes"]}
    assert nodes[f"host-{host.id}"]["metadata"]["open_ports"] == [{"port": 443, "service": "https"}]
    assert nodes[f"technology-{technology.id}"]["metadata"]["associated_host_count"] == 1
    edges = {(edge["source"], edge["target"], edge["relation"]) for edge in graph["edges"]}
    assert (f"domain-{root.id}", f"domain-{child.id}", "parent_domain") in edges
    assert (f"domain-{child.id}", f"host-{host.id}", "resolves_to_host") in edges
    assert (f"host-{host.id}", f"technology-{technology.id}", "observed_technology") in edges
    assert all(edge["source"] in nodes and edge["target"] in nodes for edge in graph["edges"])

    timeline = client.get(f"/api/v1/projects/{project_id}/graph/timeline", headers=headers)
    assert timeline.status_code == 200
    assert timeline.json()["history_kind"] == "first_seen_only"
    assert len(timeline.json()["events"]) == 18

    assert client.get(f"/api/v1/projects/{project_id}/graph/network?limit=49", headers=headers).status_code == 422


def test_graph_caps_high_density_technology_edges(client, db_session):
    bootstrap_administrator(
        db_session,
        UserCreate(email="graph-cap-admin@example.com", full_name="Graph Cap Admin", password="SuperSecret1"),
    )
    administrator = db_session.query(User).filter_by(email="graph-cap-admin@example.com").one()
    headers = auth(client, administrator.email)
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Dense graph", "authorization_confirmed": True},
    ).json()["id"]

    technologies = [
        Technology(project_id=project_id, name=f"tech-{index:02d}", category="framework")
        for index in range(17)
    ]
    hosts = []
    for index in range(50):
        host = Host(project_id=project_id, ip_address=f"203.0.113.{index + 1}")
        host.technologies.extend(technologies)
        hosts.append(host)
    db_session.add_all([*technologies, *hosts])
    db_session.commit()

    response = client.get(f"/api/v1/projects/{project_id}/graph/network?limit=100", headers=headers)
    assert response.status_code == 200
    graph = response.json()
    assert graph["nodes_truncated"] is False
    assert graph["edges_truncated"] is True
    assert graph["truncated"] is True
    assert graph["included_edge_count"] == len(graph["edges"])
    assert len(graph["edges"]) <= graph["edge_limit"] == 800
    node_ids = {node["id"] for node in graph["nodes"]}
    assert all(edge["source"] in node_ids and edge["target"] in node_ids for edge in graph["edges"])
