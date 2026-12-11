"""
Report generation: builds HTML (via Jinja2), PDF (via WeasyPrint from the
same HTML template), JSON, and CSV exports of a project's asset inventory,
technology overview, and scan findings.
"""
import csv
import io
import json
import os
from datetime import datetime, timezone

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.asset import Asset, Domain, Host, Technology
from app.models.project import Project
from app.models.scan_job import ScanJob

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html"]),
)


def _gather_report_context(db: Session, project: Project) -> dict:
    domains = db.query(Domain).filter(Domain.project_id == project.id).all()
    hosts = db.query(Host).filter(Host.project_id == project.id).all()
    technologies = db.query(Technology).filter(Technology.project_id == project.id).all()
    assets = db.query(Asset).filter(Asset.project_id == project.id).all()
    scans = db.query(ScanJob).filter(ScanJob.project_id == project.id).all()

    return {
        "project": project,
        "domains": domains,
        "hosts": hosts,
        "technologies": technologies,
        "assets": assets,
        "scans": scans,
        "generated_at": datetime.now(timezone.utc),
        "summary": {
            "total_domains": len(domains),
            "total_hosts": len(hosts),
            "total_technologies": len(technologies),
            "total_assets": len(assets),
            "total_scans": len(scans),
        },
    }


def render_html_report(db: Session, project: Project) -> str:
    ctx = _gather_report_context(db, project)
    template = _env.get_template("report.html")
    return template.render(**ctx)


def render_pdf_report(db: Session, project: Project, output_path: str) -> str:
    # Imported lazily: WeasyPrint pulls in native deps (Pango/Cairo) that
    # aren't needed unless a PDF export is actually requested.
    from weasyprint import HTML

    html_content = render_html_report(db, project)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    HTML(string=html_content).write_pdf(output_path)
    return output_path


def render_json_export(db: Session, project: Project) -> str:
    ctx = _gather_report_context(db, project)

    def serialize(obj):
        if hasattr(obj, "__table__"):
            return {
                col.name: getattr(obj, col.name).isoformat() if isinstance(getattr(obj, col.name), datetime) else getattr(obj, col.name)
                for col in obj.__table__.columns
            }
        return str(obj)

    domain_ids = {d.id for d in ctx["domains"]}
    domains = [serialize(d) for d in ctx["domains"]]
    hosts = [serialize(h) for h in ctx["hosts"]]
    for domain in domains:
        if domain["parent_domain_id"] not in domain_ids:
            domain["parent_domain_id"] = None
    for host in hosts:
        if host["domain_id"] not in domain_ids:
            host["domain_id"] = None
    payload = {
        "project": serialize(ctx["project"]),
        "domains": domains,
        "hosts": hosts,
        "technologies": [serialize(t) for t in ctx["technologies"]],
        "assets": [serialize(a) for a in ctx["assets"]],
        "summary": ctx["summary"],
        "generated_at": ctx["generated_at"].isoformat(),
    }
    return json.dumps(payload, indent=2, default=str)


def render_csv_export(db: Session, project: Project) -> str:
    ctx = _gather_report_context(db, project)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["type", "value", "detail", "risk_level"])

    for d in ctx["domains"]:
        writer.writerow(["domain", d.name, "", ""])
    for h in ctx["hosts"]:
        writer.writerow(["host", h.ip_address, h.hostname or "", h.risk_level.value])
    for a in ctx["assets"]:
        writer.writerow([a.asset_type.value, a.value, a.notes or "", a.risk_level.value])

    return buffer.getvalue()


def save_report_file(content: str, project_id: int, fmt: str) -> str:
    os.makedirs(settings.REPORT_DIR, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    filename = f"project-{project_id}-{timestamp}.{fmt}"
    path = os.path.join(settings.REPORT_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path
