"""Explicit, irreversible project mapping pending a reviewed transfer workflow."""
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session

from app.models.organization import OrganizationMember
from app.services.organizations import lock_organization
from app.models.project import Project
from app.models.report import ActivityLog
from app.models.user import User


class AssignmentError(Exception):
    pass


def assign_organization(db: Session, project: Project, organization_id: int, actor: User, expected_owner_id: int | None = None) -> Project:
    if lock_organization(db, organization_id) is None:
        raise AssignmentError("Organization not found")
    if expected_owner_id is not None and project.owner_id != expected_owner_id:
        raise AssignmentError("Project owner differs from reviewed manifest")
    if project.organization_id is not None:
        raise AssignmentError("Project is already assigned; transfers are not supported")
    membership = exists(select(OrganizationMember.id).where(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == Project.owner_id,
    ))
    # Compare-and-set protects against conflicting administrator assignments.
    conditions = [Project.id == project.id, Project.organization_id.is_(None), membership]
    if expected_owner_id is not None:
        conditions.append(Project.owner_id == expected_owner_id)
    changed = db.execute(update(Project).where(*conditions).values(organization_id=organization_id), execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback()
        raise AssignmentError("Assignment failed: project may be assigned already or its owner is not an organization member")
    db.add(ActivityLog(user_id=actor.id, action="project.organization_assigned",
                       detail=f"project_id={project.id} organization_id={organization_id}"))
    db.commit()
    db.refresh(project)
    return project
