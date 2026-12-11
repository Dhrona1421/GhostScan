from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Domain, Host, Technology
from app.models.user import User

router = APIRouter(prefix="/projects/{project_id}/graph", tags=["Visualization"])


@router.get("/network")
def network_graph(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Returns a generic nodes/edges graph combining domains -> hosts ->
    technologies, shaped for direct consumption by React Flow / D3 on
    the frontend.
    """
    project = _get_owned_project(db, project_id, current_user)

    nodes: list[dict] = []
    edges: list[dict] = []

    domains = db.query(Domain).filter(Domain.project_id == project.id).all()
    domain_ids = {d.id for d in domains}
    for d in domains:
        nodes.append({"id": f"domain-{d.id}", "type": "domain", "label": d.name})
        if d.parent_domain_id in domain_ids:
            edges.append({"source": f"domain-{d.parent_domain_id}", "target": f"domain-{d.id}"})

    hosts = db.query(Host).filter(Host.project_id == project.id).all()
    for h in hosts:
        node_id = f"host-{h.id}"
        nodes.append({"id": node_id, "type": "host", "label": h.hostname or h.ip_address})
        if h.domain_id in domain_ids:
            edges.append({"source": f"domain-{h.domain_id}", "target": node_id})

        for tech in h.technologies:
            if tech.project_id != project.id:
                continue
            tech_node_id = f"tech-{tech.id}"
            if not any(n["id"] == tech_node_id for n in nodes):
                nodes.append({"id": tech_node_id, "type": "technology", "label": tech.name})
            edges.append({"source": node_id, "target": tech_node_id})

    return {"nodes": nodes, "edges": edges}


@router.get("/timeline")
def discovery_timeline(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Chronological feed of when each domain/host/technology was first observed."""
    project = _get_owned_project(db, project_id, current_user)

    events = []
    for d in db.query(Domain).filter(Domain.project_id == project.id).all():
        events.append({"type": "domain", "label": d.name, "timestamp": d.discovered_at.isoformat()})
    for h in db.query(Host).filter(Host.project_id == project.id).all():
        events.append({"type": "host", "label": h.hostname or h.ip_address, "timestamp": h.discovered_at.isoformat()})

    events.sort(key=lambda e: e["timestamp"])
    return {"events": events}
