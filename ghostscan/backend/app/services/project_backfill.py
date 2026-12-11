"""Reviewed, resumable explicit project assignments; no auto-discovery."""
import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy.orm import Session
from app.models.organization import Organization, OrganizationMember
from app.models.project import Project
from app.models.user import User, UserRole
from app.services.project_organizations import AssignmentError, assign_organization


class Mapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: int = Field(gt=0, strict=True)
    expected_owner_id: int = Field(gt=0, strict=True)
    organization_id: int = Field(gt=0, strict=True)


def load_manifest(path: str):
    data = Path(path).read_bytes()
    if len(data) > 128_000:
        raise ValueError("Manifest exceeds 128 KB")
    mappings = TypeAdapter(list[Mapping]).validate_python(json.loads(data))
    if not mappings or len(mappings) > 500:
        raise ValueError("Manifest must contain 1 to 500 mappings")
    if len({m.project_id for m in mappings}) != len(mappings):
        raise ValueError("Project IDs must be unique")
    return hashlib.sha256(data).hexdigest(), mappings


def plan(db: Session, mappings: list[Mapping]):
    result = []
    for mapping in mappings:
        project = db.get(Project, mapping.project_id)
        state = "ready"
        if project is None or project.owner_id != mapping.expected_owner_id:
            state = "missing project or owner changed"
        elif project.organization_id == mapping.organization_id:
            state = "already assigned"
        elif project.organization_id is not None:
            state = "assigned elsewhere"
        elif db.get(Organization, mapping.organization_id) is None:
            state = "organization missing"
        elif db.query(OrganizationMember.id).filter_by(organization_id=mapping.organization_id, user_id=project.owner_id).first() is None:
            state = "owner is not an organization member"
        result.append((mapping, state))
    return result


def apply(db: Session, mappings: list[Mapping], actor: User):
    if not actor.is_active or actor.role != UserRole.ADMIN:
        raise ValueError("An active global administrator actor is required")
    preview = plan(db, mappings)
    if any(state not in ("ready", "already assigned") for _, state in preview):
        raise ValueError("Preflight failed; no assignments applied")
    done = []
    # Each record is committed with an audit event; re-running skips matches.
    for mapping, state in preview:
        if state == "already assigned":
            done.append((mapping.project_id, state))
            continue
        db.refresh(actor)
        if not actor.is_active or actor.role != UserRole.ADMIN:
            raise ValueError(f"Stopped at project {mapping.project_id}: administrator is no longer active; earlier assignments remain committed")
        project = db.get(Project, mapping.project_id)
        if project is None:
            raise ValueError(f"Stopped at project {mapping.project_id}: project no longer exists; earlier assignments remain committed")
        try:
            assign_organization(db, project, mapping.organization_id, actor, expected_owner_id=mapping.expected_owner_id)
        except AssignmentError as exc:
            raise ValueError(f"Stopped at project {mapping.project_id}; earlier assignments remain committed") from exc
        done.append((mapping.project_id, "assigned"))
    return done
