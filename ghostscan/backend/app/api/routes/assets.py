from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.projects import _get_owned_project
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst_or_admin
from app.models.asset import Asset, Domain, Host
from app.models.user import User
from app.schemas.asset import AssetCreate, AssetOut, DomainCreate, DomainOut, HostOut

router = APIRouter(prefix="/projects/{project_id}", tags=["Assets"])


@router.get("/domains", response_model=list[DomainOut])
def list_domains(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(Domain).filter(Domain.project_id == project.id).all()


@router.post("/domains", response_model=DomainOut, status_code=201)
def create_domain(
    project_id: int,
    payload: DomainCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_analyst_or_admin),
):
    project = _get_owned_project(db, project_id, current_user)
    domain = Domain(project_id=project.id, **payload.model_dump())
    db.add(domain)
    db.commit()
    db.refresh(domain)
    return domain


@router.get("/hosts", response_model=list[HostOut])
def list_hosts(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, current_user)
    return db.query(Host).filter(Host.project_id == project.id).all()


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
    project = _get_owned_project(db, project_id, current_user)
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
    project = _get_owned_project(db, project_id, current_user)
    asset = db.get(Asset, asset_id)
    if not asset or asset.project_id != project.id:
        raise HTTPException(status_code=404, detail="Asset not found")
    db.delete(asset)
    db.commit()
    return None
