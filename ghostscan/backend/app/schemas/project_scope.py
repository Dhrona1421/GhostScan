from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.project_scope import canonicalize_hostname


class ProjectScopeCreate(BaseModel):
    hostname: str = Field(min_length=1, max_length=253, description="One exact fully qualified DNS hostname; no wildcard.")
    authorization_reference: str = Field(min_length=1, max_length=512)
    expires_at: datetime
    confirm_authorized: bool = Field(description="Explicitly attest that this exact hostname is in authorized scope.")

    @field_validator("hostname")
    @classmethod
    def validate_hostname(cls, value: str) -> str:
        return canonicalize_hostname(value)

    @field_validator("authorization_reference")
    @classmethod
    def normalize_reference(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A scope document, ticket, or authorization reference is required.")
        if any(ord(char) < 32 and char not in "\t" for char in value):
            raise ValueError("The authorization reference contains control characters.")
        return value

    @field_validator("expires_at")
    @classmethod
    def validate_expiration(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("The authorization expiry must include a timezone.")
        value = value.astimezone(timezone.utc)
        if value <= datetime.now(timezone.utc):
            raise ValueError("The authorization expiry must be in the future.")
        return value

    @field_validator("confirm_authorized")
    @classmethod
    def require_attestation(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Explicit authorization for this exact hostname must be confirmed.")
        return value


class ProjectScopeRevoke(BaseModel):
    reason: str | None = Field(default=None, max_length=512)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("A revocation reason must not be blank.")
        return value


class ProjectScopeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    hostname: str
    authorization_reference: str
    expires_at: datetime
    created_by_id: int
    created_at: datetime
    revoked_at: datetime | None
    revoked_by_id: int | None
    revocation_reason: str | None
    is_active: bool

    @field_validator("expires_at", "created_at", "revoked_at")
    @classmethod
    def serialize_utc_timestamps(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
