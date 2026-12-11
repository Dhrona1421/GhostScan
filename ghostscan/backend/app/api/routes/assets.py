from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.asset import Asset, Domain, Host, Technology
from app.models.user import User
from app.schemas.asset import AssetCreate, AssetOut, DomainCreate, DomainOut, HostOut

router = APIRouter(prefix="/projects/{project_id}", tags=["Assets"])


@router.get("/domains", response_model=list[DomainOut])
def list_domains(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    domains = db.query(Domain).filter(Domain.project_id == project.id).all()
    domain_ids = {domain.id for domain in domains}
    results = []
    for domain in domains:
        result = DomainOut.model_validate(domain)
        if result.parent_domain_id not in domain_ids:
            result.parent_domain_id = None
        results.append(result)
    return results


@router.post("/domains", response_model=DomainOut, status_code=201)
def create_domain(
    project_id: int,
    payload: DomainCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    if payload.parent_domain_id is not None:
        parent = db.query(Domain.id).filter_by(id=payload.parent_domain_id, project_id=project.id).first()
        if parent is None:
            raise HTTPException(status_code=400, detail="Parent domain must belong to this project")
    domain = Domain(project_id=project.id, **payload.model_dump())
    db.add(domain)
    db.commit()
    db.refresh(domain)
    return domain


@router.get("/hosts", response_model=list[HostOut])
def list_hosts(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    hosts = db.query(Host).filter(Host.project_id == project.id).all()
    # Old databases may contain cross-project relationships. Do not expose
    # foreign technology or domain metadata through nested serialization.
    technology_ids = {row[0] for row in db.query(Technology.id).filter_by(project_id=project.id).all()}
    domain_ids = {row[0] for row in db.query(Domain.id).filter_by(project_id=project.id).all()}
    results = []
    for host in hosts:
        result = HostOut.model_validate(host)
        result.technologies = [technology for technology in result.technologies if technology.id in technology_ids]
        if result.domain_id not in domain_ids:
            result.domain_id = None
        results.append(result)
    return results


@router.get("/assets", response_model=list[AssetOut])
def list_assets(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(Asset).filter(Asset.project_id == project.id).all()


@router.post("/assets", response_model=AssetOut, status_code=201)
def create_asset(
    project_id: int,
    payload: AssetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    asset = Asset(project_id=project.id, **payload.model_dump())
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(
    project_id: int,
    asset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user, action="edit")
    asset = db.get(Asset, asset_id)
    if not asset or asset.project_id != project.id:
        raise HTTPException(status_code=404, detail="Asset not found")
    db.delete(asset)
    db.commit()
    return None
