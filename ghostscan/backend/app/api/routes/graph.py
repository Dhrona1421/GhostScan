from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Domain, Host, HostTechnology, Technology
from app.models.user import User

router = APIRouter(prefix="/projects/{project_id}/graph", tags=["Visualization"])


@router.get("/network")
def network_graph(
    project_id: int,
    limit: int = Query(default=600, ge=50, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return bounded, evidence-backed Domain → Host → Technology edges.

    Relationships are emitted only from stored parent/domain foreign keys and
    host_technologies associations. The per-category budget keeps large
    projects from forcing an unbounded browser layout.
    """
    project = _get_owned_project(db, project_id, current_user)
    domain_limit = max(1, limit // 3)
    host_limit = max(1, limit // 2)
    technology_limit = max(1, limit - domain_limit - host_limit)

    total_domains = db.query(func.count(Domain.id)).filter(Domain.project_id == project.id).scalar() or 0
    total_hosts = db.query(func.count(Host.id)).filter(Host.project_id == project.id).scalar() or 0
    total_technologies = db.query(func.count(Technology.id)).filter(Technology.project_id == project.id).scalar() or 0

    domains = (
        db.query(Domain)
        .filter(Domain.project_id == project.id)
        .order_by(Domain.is_root.desc(), Domain.name)
        .limit(domain_limit)
        .all()
    )
    hosts = (
        db.query(Host)
        .filter(Host.project_id == project.id)
        .order_by(Host.hostname, Host.ip_address)
        .limit(host_limit)
        .all()
    )
    technologies = (
        db.query(Technology)
        .filter(Technology.project_id == project.id)
        .order_by(Technology.name)
        .limit(technology_limit)
        .all()
    )

    domain_ids = {domain.id for domain in domains}
    host_ids = {host.id for host in hosts}
    technology_ids = {technology.id for technology in technologies}
    edge_limit = limit * 8
    association_limit = max(0, edge_limit - domain_limit - host_limit)
    tech_counts = dict(
        db.query(HostTechnology.technology_id, func.count(func.distinct(Host.id)))
        .join(Host, Host.id == HostTechnology.host_id)
        .filter(Host.project_id == project.id, HostTechnology.technology_id.in_(technology_ids))
        .group_by(HostTechnology.technology_id)
        .all()
    ) if technology_ids else {}

    association_rows = []
    if host_ids and technology_ids:
        association_rows = (
            db.query(HostTechnology.host_id, HostTechnology.technology_id)
            .join(Technology, Technology.id == HostTechnology.technology_id)
            .filter(
                HostTechnology.host_id.in_(host_ids),
                HostTechnology.technology_id.in_(technology_ids),
                Technology.project_id == project.id,
            )
            .order_by(HostTechnology.host_id, HostTechnology.technology_id)
            .limit(association_limit + 1)
            .all()
        )
    edges_truncated = len(association_rows) > association_limit
    association_rows = association_rows[:association_limit]

    nodes: list[dict] = []
    edges: list[dict] = []
    for domain in domains:
        nodes.append({
            "id": f"domain-{domain.id}",
            "type": "domain",
            "label": domain.name,
            "metadata": {
                "id": domain.id,
                "is_root": domain.is_root,
                "parent_domain_id": domain.parent_domain_id,
                "dns_records": domain.dns_records,
                "ssl_certificate": domain.ssl_certificate,
                "first_seen": domain.discovered_at,
            },
        })
        if domain.parent_domain_id in domain_ids:
            edges.append({
                "source": f"domain-{domain.parent_domain_id}",
                "target": f"domain-{domain.id}",
                "relation": "parent_domain",
            })

    for host in hosts:
        host_node_id = f"host-{host.id}"
        nodes.append({
            "id": host_node_id,
            "type": "host",
            "label": host.hostname or host.ip_address,
            "metadata": {
                "id": host.id,
                "hostname": host.hostname,
                "ip_address": host.ip_address,
                "domain_id": host.domain_id,
                "open_ports": host.open_ports,
                "http_headers": host.http_headers,
                "web_server": host.web_server,
                "risk_level": host.risk_level.value,
                "first_seen": host.discovered_at,
            },
        })
        if host.domain_id in domain_ids:
            edges.append({
                "source": f"domain-{host.domain_id}",
                "target": host_node_id,
                "relation": "resolves_to_host",
            })
    for host_id, technology_id in association_rows:
        edges.append({
            "source": f"host-{host_id}",
            "target": f"technology-{technology_id}",
            "relation": "observed_technology",
        })

    for technology in technologies:
        nodes.append({
            "id": f"technology-{technology.id}",
            "type": "technology",
            "label": technology.name,
            "metadata": {
                "id": technology.id,
                "category": technology.category,
                "version": technology.version,
                "associated_host_count": tech_counts.get(technology.id, 0),
            },
        })

    nodes_truncated = (
        total_domains > domain_limit
        or total_hosts > host_limit
        or total_technologies > technology_limit
    )
    return {
        "nodes": nodes,
        "edges": edges,
        "truncated": nodes_truncated or edges_truncated,
        "nodes_truncated": nodes_truncated,
        "edges_truncated": edges_truncated,
        "edge_limit": edge_limit,
        "included_edge_count": len(edges),
        "total_counts": {
            "domain": total_domains,
            "host": total_hosts,
            "technology": total_technologies,
        },
        "included_counts": {
            "domain": len(domains),
            "host": len(hosts),
            "technology": len(technologies),
        },
        "limit": limit,
    }


@router.get("/timeline")
def discovery_timeline(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Chronological first-seen timestamps. Property changes/removals are not modeled."""
    project = _get_owned_project(db, project_id, current_user)
    events = []
    for domain in db.query(Domain).filter(Domain.project_id == project.id).order_by(Domain.discovered_at.desc()).limit(250):
        events.append({"type": "domain", "label": domain.name, "timestamp": domain.discovered_at.isoformat()})
    for host in db.query(Host).filter(Host.project_id == project.id).order_by(Host.discovered_at.desc()).limit(250):
        events.append({"type": "host", "label": host.hostname or host.ip_address, "timestamp": host.discovered_at.isoformat()})

    events.sort(key=lambda event: event["timestamp"], reverse=True)
    return {"events": events[:500], "history_kind": "first_seen_only"}
