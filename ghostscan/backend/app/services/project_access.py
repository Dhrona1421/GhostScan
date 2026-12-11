"""Shared project policy. Global admin and unassigned legacy access remain."""
from typing import Literal
from sqlalchemy import and_, exists, or_, select
from app.models.organization import OrganizationMember
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User, UserRole


def project_access_filter(user: User, action: Literal["read", "edit", "manage"] = "read"):
    if user.role == UserRole.ADMIN:
        return True
    owner = Project.owner_id == user.id
    is_org_member = exists(select(OrganizationMember.id).where(
        OrganizationMember.organization_id == Project.organization_id,
        OrganizationMember.user_id == user.id,
    ))
    grants = [owner]
    if action != "manage":
        member_query = select(ProjectMember.id).where(ProjectMember.project_id == Project.id, ProjectMember.user_id == user.id)
        if action == "edit":
            member_query = member_query.where(ProjectMember.role == "editor")
        grants.append(exists(member_query))
    # Unassigned projects can only be accessed by the legacy owner.
    return or_(and_(Project.organization_id.is_(None), owner),
               and_(Project.organization_id.is_not(None), is_org_member, or_(*grants)))
