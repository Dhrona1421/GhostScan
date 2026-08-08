import enum
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AssetType(str, enum.Enum):
    DOMAIN = "domain"
    SUBDOMAIN = "subdomain"
    IP_ADDRESS = "ip_address"
    URL = "url"
    SERVICE = "service"


class RiskLevel(str, enum.Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Domain(Base):
    """A root or discovered subdomain in scope for a project."""

    __tablename__ = "domains"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_domain_per_project"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    is_root: Mapped[bool] = mapped_column(default=False)
    parent_domain_id: Mapped[int | None] = mapped_column(ForeignKey("domains.id"), nullable=True)

    # DNS + certificate metadata gathered during recon
    dns_records: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {"A": [...], "MX": [...], ...}
    ssl_certificate: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # issuer, expiry, SANs, etc.

    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="domains")
    children: Mapped[list["Domain"]] = relationship(backref="parent", remote_side=[id])
    hosts: Mapped[list["Host"]] = relationship(back_populates="domain", cascade="all, delete-orphan")


class Host(Base):
    """A resolved IP / server behind a domain, with HTTP + technology fingerprint data."""

    __tablename__ = "hosts"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    domain_id: Mapped[int | None] = mapped_column(ForeignKey("domains.id"), nullable=True)

    ip_address: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    open_ports: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{"port": 443, "service": "https"}]
    http_headers: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    web_server: Mapped[str | None] = mapped_column(String(255), nullable=True)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), default=RiskLevel.INFO)

    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    domain: Mapped["Domain"] = relationship(back_populates="hosts")
    technologies: Mapped[list["Technology"]] = relationship(
        secondary="host_technologies", back_populates="hosts"
    )


class Technology(Base):
    """A detected technology/framework/library (deduplicated per project)."""

    __tablename__ = "technologies"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_tech_per_project"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str | None] = mapped_column(String(128), nullable=True)  # e.g. "CMS", "Web Server", "JS Framework"
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)

    hosts: Mapped[list["Host"]] = relationship(secondary="host_technologies", back_populates="technologies")


class HostTechnology(Base):
    """Association table between hosts and technologies."""

    __tablename__ = "host_technologies"

    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"), primary_key=True)
    technology_id: Mapped[int] = mapped_column(ForeignKey("technologies.id"), primary_key=True)


class Asset(Base):
    """
    Generic asset record used for dashboard aggregation & tagging across
    domains/hosts/urls. Keeps a lightweight unified inventory view.
    """

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    asset_type: Mapped[AssetType] = mapped_column(Enum(AssetType), nullable=False)
    value: Mapped[str] = mapped_column(String(512), nullable=False)
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), default=RiskLevel.INFO)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="assets")
