"""Project report generation with confined, atomic file writes."""
import csv
import enum
import io
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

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
_ALLOWED_FORMATS = {"html", "json", "csv", "pdf"}


def _report_root() -> Path:
    root = Path(settings.REPORT_DIR).expanduser().resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _new_report_path(project_id: int, fmt: str) -> Path:
    if fmt not in _ALLOWED_FORMATS:
        raise ValueError("Unsupported report format")
    return _report_root() / f"project-{project_id}-{uuid.uuid4().hex}.{fmt}"


def resolve_report_path(stored_path: str) -> Path:
    """Reject paths outside report storage, including symlink escapes."""
    root = _report_root()
    candidate = Path(stored_path).expanduser().resolve(strict=False)
    if not candidate.is_relative_to(root) or candidate == root:
        raise ValueError("Report path is outside the report storage directory")
    return candidate


def _atomic_write_text(path: Path, content: str) -> None:
    fd, temporary_path = tempfile.mkstemp(prefix=".ghostscan-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def _gather_report_context(db: Session, project: Project) -> dict:
    domains = db.query(Domain).filter(Domain.project_id == project.id).order_by(Domain.name).all()
    hosts = db.query(Host).filter(Host.project_id == project.id).order_by(Host.ip_address).all()
    technologies = db.query(Technology).filter(Technology.project_id == project.id).order_by(Technology.name).all()
    assets = db.query(Asset).filter(Asset.project_id == project.id).order_by(Asset.asset_type, Asset.value).all()
    scans = db.query(ScanJob).filter(ScanJob.project_id == project.id).order_by(ScanJob.created_at.desc()).all()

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
    return _env.get_template("report.html").render(**_gather_report_context(db, project))


def save_report_file(content: str, project_id: int, fmt: str) -> str:
    path = _new_report_path(project_id, fmt)
    _atomic_write_text(path, content)
    return str(path)


def render_pdf_report(db: Session, project: Project) -> str:
    # Import lazily; native PDF dependencies are not needed for other formats.
    from weasyprint import HTML

    html_content = render_html_report(db, project)
    path = _new_report_path(project.id, "pdf")
    fd, temporary_path = tempfile.mkstemp(prefix=".ghostscan-", suffix=".tmp", dir=path.parent)
    os.close(fd)
    try:
        HTML(string=html_content).write_pdf(temporary_path)
        os.replace(temporary_path, path)
    except Exception:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise
    return str(path)


def _serialize(obj):
    if hasattr(obj, "__table__"):
        result = {}
        for column in obj.__table__.columns:
            value = getattr(obj, column.name)
            if isinstance(value, datetime):
                value = value.isoformat()
            elif isinstance(value, enum.Enum):
                value = value.value
            result[column.name] = value
        return result
    return str(obj)


def render_json_export(db: Session, project: Project) -> str:
    ctx = _gather_report_context(db, project)
    domain_ids = {domain.id for domain in ctx["domains"]}
    domains = [_serialize(domain) for domain in ctx["domains"]]
    hosts = [_serialize(host) for host in ctx["hosts"]]
    for domain in domains:
        if domain["parent_domain_id"] not in domain_ids:
            domain["parent_domain_id"] = None
    for host in hosts:
        if host["domain_id"] not in domain_ids:
            host["domain_id"] = None

    payload = {
        "project": _serialize(ctx["project"]),
        "domains": domains,
        "hosts": hosts,
        "technologies": [_serialize(technology) for technology in ctx["technologies"]],
        "assets": [_serialize(asset) for asset in ctx["assets"]],
        "summary": ctx["summary"],
        "generated_at": ctx["generated_at"].isoformat(),
    }
    return json.dumps(payload, indent=2, default=str)


def _safe_csv_cell(value) -> str:
    text = "" if value is None else str(value)
    # Spreadsheet applications may execute formula-prefixed values as cells.
    if text.lstrip(" \t\r\n\x00").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def render_csv_export(db: Session, project: Project) -> str:
    ctx = _gather_report_context(db, project)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["type", "value", "detail", "risk_level"])

    for domain in ctx["domains"]:
        writer.writerow([_safe_csv_cell("domain"), _safe_csv_cell(domain.name), "", ""])
    for host in ctx["hosts"]:
        writer.writerow([
            _safe_csv_cell("host"),
            _safe_csv_cell(host.ip_address),
            _safe_csv_cell(host.hostname or ""),
            _safe_csv_cell(host.risk_level.value),
        ])
    for asset in ctx["assets"]:
        writer.writerow([
            _safe_csv_cell(asset.asset_type.value),
            _safe_csv_cell(asset.value),
            _safe_csv_cell(asset.notes or ""),
            _safe_csv_cell(asset.risk_level.value),
        ])
    return buffer.getvalue()
