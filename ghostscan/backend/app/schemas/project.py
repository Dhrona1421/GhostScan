from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.project import ProjectStatus


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    authorization_confirmed: bool = Field(
        default=False,
        description="Must be true — confirms the user is authorized to assess these targets.",
    )
    authorization_note: str | None = Field(
        default=None, description="e.g. scope document reference, client sign-off, or lab environment name."
    )


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    status: ProjectStatus | None = None
    authorization_confirmed: bool | None = None
    authorization_note: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    status: ProjectStatus
    authorization_confirmed: bool
    authorization_note: str | None
    owner_id: int
    organization_id: int | None
    created_at: datetime
    updated_at: datetime


class ProjectNoteCreate(BaseModel):
    content: str = Field(min_length=1)


class ProjectNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    author_id: int
    content: str
    created_at: datetime


class ProjectOrganizationAssignment(BaseModel):
    organization_id: int = Field(gt=0)


class ProjectOwnershipTransfer(BaseModel):
    new_owner_id: int = Field(gt=0)
    expected_owner_id: int = Field(gt=0)
