from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.asset import AssetType, RiskLevel


class DomainOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    is_root: bool
    parent_domain_id: int | None
    dns_records: dict | None
    ssl_certificate: dict | None
    discovered_at: datetime


class DomainCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    is_root: bool = True
    parent_domain_id: int | None = None


class TechnologyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str | None
    version: str | None


class HostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    domain_id: int | None
    ip_address: str
    hostname: str | None
    open_ports: list | None
    http_headers: dict | None
    web_server: str | None
    risk_level: RiskLevel
    discovered_at: datetime
    technologies: list[TechnologyOut] = []


class HostCreate(BaseModel):
    ip_address: str
    hostname: str | None = None
    domain_id: int | None = None
    open_ports: list | None = None
    http_headers: dict | None = None
    web_server: str | None = None


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    asset_type: AssetType
    value: str
    tags: list | None
    notes: str | None
    risk_level: RiskLevel
    created_at: datetime


class AssetCreate(BaseModel):
    asset_type: AssetType
    value: str = Field(min_length=1, max_length=512)
    tags: list[str] | None = None
    notes: str | None = None
    risk_level: RiskLevel = RiskLevel.INFO
