import re
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_user_id: int = Field(gt=0, strict=True)
    expires_hours: int = Field(default=24, ge=1, le=24, strict=True)


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    organization_id: int
    created_by_id: int
    recipient_user_id: int
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None


class InvitationCreated(InvitationOut):
    code: str


class InvitationAccept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: SecretStr

    @field_validator("code")
    @classmethod
    def valid_code(cls, value: SecretStr):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", value.get_secret_value()):
            raise ValueError("Invalid invitation code format")
        return value
