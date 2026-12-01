from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies.auth import (
    ensure_location_access,
    get_assigned_location_ids,
    get_current_active_user,
    require_manager,
)
from app.dependencies.db import get_db
from app.models.location import Location
from app.models.user import User, UserRole
from app.schemas.location import LocationCreate, LocationRead, LocationUpdate

router = APIRouter(prefix="/locations", tags=["Locations"])


@router.get("", response_model=List[LocationRead])
def list_locations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(Location).order_by(Location.name.asc())
    if current_user.role == UserRole.MANAGER:
        return query.all()
    assigned_ids = get_assigned_location_ids(db, current_user)
    if not assigned_ids:
        return []
    return query.filter(Location.id.in_(assigned_ids)).all()


@router.post("", response_model=LocationRead, status_code=status.HTTP_201_CREATED)
def create_location(
    payload: LocationCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    loc = Location(
        name=payload.name,
        code=payload.code,
        description=payload.description,
    )
    db.add(loc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Location name or code already exists",
        )
    db.refresh(loc)
    return loc


@router.get("/{location_id}", response_model=LocationRead)
def get_location(
    location_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    location = db.query(Location).filter(Location.id == location_id).first()
    if not location:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Location not found"
        )
    ensure_location_access(db, current_user, location_id)
    return location


@router.put("/{location_id}", response_model=LocationRead)
def update_location(
    location_id: int,
    payload: LocationUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    location = db.query(Location).filter(Location.id == location_id).first()
    if not location:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Location not found"
        )
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(location, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Location name or code already exists",
        )
    db.refresh(location)
    return location
