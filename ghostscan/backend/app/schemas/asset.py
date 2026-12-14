from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class AssetImportOut(BaseModel):
    created: int
    duplicates_skipped: int


class AssetCreate(BaseModel):
    asset_type: AssetType
    value: str = Field(min_length=1, max_length=512)
    tags: list[str] | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=4000)
    risk_level: RiskLevel = RiskLevel.INFO

    @field_validator("value")
    @classmethod
    def trim_value(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, tags: list[str] | None) -> list[str] | None:
        if tags is None:
            return None
        normalized = [tag.strip() for tag in tags]
        if any(not tag for tag in normalized):
            raise ValueError("Tags must not be blank")
        if any(len(tag) > 64 for tag in normalized):
            raise ValueError("Tags must be no longer than 64 characters")
        return normalized
