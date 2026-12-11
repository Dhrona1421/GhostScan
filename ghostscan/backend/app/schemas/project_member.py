from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class ProjectMemberCreate(BaseModel):
    user_id: int = Field(gt=0)
    role: Literal["viewer", "editor"]


class ProjectMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    user_id: int
    role: Literal["viewer", "editor"]
    created_at: datetime
