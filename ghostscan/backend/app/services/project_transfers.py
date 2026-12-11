"""Audited project ownership transfer within a single organization."""
from sqlalchemy.orm import Session
from app.models.organization import OrganizationMember
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.report import ActivityLog
from app.models.user import User, UserRole
from app.services.organizations import lock_organization


class TransferError(Exception):
    pass


def transfer_project(db: Session, project: Project, target_id: int, expected_owner_id: int, actor: User) -> Project:
    organization_id = project.organization_id
    if organization_id is None or lock_organization(db, organization_id) is None:
        raise TransferError("Project must be assigned to an organization")
    db.refresh(actor)
    if not actor.is_active or actor.role != UserRole.ADMIN:
        raise TransferError("Platform administrator required")
    # The shared lock order is organization, then project. Refresh stale reads.
    project = db.query(Project).filter_by(id=project.id).with_for_update().populate_existing().first()
    if project is None or project.organization_id != organization_id or project.owner_id != expected_owner_id:
        raise TransferError("Project ownership or organization changed; reload and review")
    target = db.get(User, target_id)
    if (target is None or not target.is_active or target.role not in (UserRole.ADMIN, UserRole.ANALYST)
            or target_id == project.owner_id
            or db.query(OrganizationMember.id).filter_by(organization_id=organization_id, user_id=target_id).first() is None):
        raise TransferError("New owner must be a different active analyst or admin in this organization")
    old_owner_id = project.owner_id
    # Ownership is implicit. Do not retain old or duplicate new-owner grants.
    db.query(ProjectMember).filter(ProjectMember.project_id == project.id,
                                   ProjectMember.user_id.in_([old_owner_id, target_id])).delete(synchronize_session=False)
    project.owner_id = target_id
    db.add(ActivityLog(user_id=actor.id, action="project.owner_transferred",
                       detail=f"organization_id={organization_id} project_id={project.id} old_owner_id={old_owner_id} new_owner_id={target_id}"))
    db.commit()
    db.refresh(project)
    return project
