from fastapi import APIRouter

from app.api.routes import activity, assets, auth, dashboard, graph, organization_invitations, organizations, project_members, project_scopes, projects, reports, scans, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(organizations.router)
api_router.include_router(organization_invitations.router)
api_router.include_router(projects.router)
api_router.include_router(project_members.router)
api_router.include_router(project_scopes.router)
api_router.include_router(assets.router)
api_router.include_router(scans.router)
api_router.include_router(graph.router)
api_router.include_router(reports.router)
api_router.include_router(dashboard.router)
api_router.include_router(activity.router)
