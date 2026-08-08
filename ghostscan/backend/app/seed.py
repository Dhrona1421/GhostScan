"""
Seed the database with an example admin user, a demo project, and sample
recon data so the dashboard/UI look populated out of the box.

Usage: python -m app.seed
"""
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models.asset import Asset, AssetType, Domain, Host, RiskLevel, Technology
from app.models.project import Project, ProjectStatus
from app.models.scan_job import ScanJob, ScanStatus, ScanType
from app.models.user import User, UserRole


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == "admin@ghostscan.local").first():
            print("Seed data already present, skipping.")
            return

        admin = User(
            email="admin@ghostscan.local",
            full_name="Ghost Admin",
            hashed_password=hash_password("ChangeMe123!"),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.flush()

        project = Project(
            name="Acme Corp — Lab Assessment",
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
        print("Seed data created. Login with admin@ghostscan.local / ChangeMe123!")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
