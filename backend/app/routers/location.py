from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.location import Location
from app.dependencies.auth import get_current_user, require_manager

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get('/locations/{location_id}', tags=['Locations'])
def get_location(location_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    location = db.query(Location).filter(Location.id == location_id).first()
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Location not found')
    # Manager can see any
    if current_user.role.value == 'manager':
        return location
    # Staff: check assignment
    assignment = db.query(app.models.staff_assignment.StaffLocationAssignment).filter(
        app.models.staff_assignment.StaffLocationAssignment.user_id == current_user.id,
        app.models.staff_assignment.StaffLocationAssignment.location_id == location_id,
    ).first()
    if not assignment:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Access to location denied')
    return location
