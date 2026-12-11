"""Optional development-only demo fixture. Never creates accounts or credentials.

Usage: python -m app.seed --admin-email existing-admin@example.com
"""
import argparse

from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.models.asset import Asset, AssetType, Domain, Host, RiskLevel, Technology
from app.models.project import Project, ProjectStatus
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.models.user import User, UserRole


def seed(admin_email: str):
    if settings.ENVIRONMENT.lower() != "development":
        raise RuntimeError("Demo seeding is available only in development.")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == admin_email, User.role == UserRole.ADMIN, User.is_active.is_(True)).first()
        if not admin:
            raise ValueError("An existing active administrator is required for demo ownership.")
        if db.query(Project).filter(Project.owner_id == admin.id, Project.name == "DEMO — Acme Lab Assessment").first():
            print("Demo project already present, skipping.")
            return

        project = Project(
            name="DEMO — Acme Lab Assessment",
            description="Example authorized lab environment for demo purposes.",
            status=ProjectStatus.ACTIVE,
            authorization_confirmed=True,
            authorization_note="Internal lab — self-authorized demo scope.",
            owner_id=admin.id,
        )
        db.add(project)
        db.flush()

        domain = Domain(
            project_id=project.id,
            name="lab.acme-example.test",
            is_root=True,
            dns_records={"A": ["10.10.10.5"], "MX": [], "TXT": ["v=spf1 -all"], "NS": ["ns1.acme-example.test"], "CNAME": []},
            ssl_certificate={"issuer": "Let's Encrypt", "notAfter": "2026-12-01"},
        )
        db.add(domain)
        db.flush()

        host = Host(
            project_id=project.id,
            domain_id=domain.id,
            ip_address="10.10.10.5",
            hostname="lab.acme-example.test",
            open_ports=[{"port": 443, "service": "https"}, {"port": 80, "service": "http"}],
            http_headers={"server": "nginx/1.25.3"},
            web_server="nginx/1.25.3",
            risk_level=RiskLevel.LOW,
        )
        db.add(host)
        db.flush()

        nginx = Technology(project_id=project.id, name="Nginx", category="Web Server", version="1.25.3")
        db.add(nginx)
        db.flush()
        host.technologies.append(nginx)

        db.add(Asset(project_id=project.id, asset_type=AssetType.DOMAIN, value=domain.name, risk_level=RiskLevel.INFO))
        db.add(Asset(project_id=project.id, asset_type=AssetType.IP_ADDRESS, value=host.ip_address, risk_level=RiskLevel.LOW))

        db.add(
            ScanJob(
                project_id=project.id,
                triggered_by_id=admin.id,
                scan_type=ScanType.FULL_RECON,
                status=ScanStatus.COMPLETED,
                target=domain.name,
                progress=100,
                result_summary={"note": "Seeded example result"},
            )
        )

        db.commit()
        print("Demo project created for the existing administrator; no accounts were created.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create an explicitly labelled development demo project")
    parser.add_argument("--admin-email", required=True)
    args = parser.parse_args()
    seed(args.admin_email)
