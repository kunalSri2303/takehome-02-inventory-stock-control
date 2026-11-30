from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, validator
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.user import User, UserRole
from app.models.location import Location
from app.models.staff_assignment import StaffLocationAssignment
from app.dependencies.auth import require_manager

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class StaffCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str

    @validator('password')
    def password_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('Password cannot be empty')
        return v

@router.post('/admin/staff', tags=['Admin'], dependencies=[Depends(require_manager)])
def create_staff(payload: StaffCreate, db: Session = Depends(get_db)):
    # Validate email already handled by EmailStr
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='User already exists')
    from app.auth.security import get_password_hash
    new_user = User(
        email=payload.email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        role=UserRole.STAFF,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"id": new_user.id, "email": new_user.email, "role": new_user.role.value}

class AssignmentCreate(BaseModel):
    staff_id: int
    location_id: int

@router.post('/admin/assign', tags=['Admin'], dependencies=[Depends(require_manager)])
def assign_staff(payload: AssignmentCreate, db: Session = Depends(get_db)):
    staff = db.query(User).filter(User.id == payload.staff_id, User.role == UserRole.STAFF).first()
    if not staff:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Staff not found')
    location = db.query(Location).filter(Location.id == payload.location_id).first()
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Location not found')
    existing = db.query(StaffLocationAssignment).filter(
        StaffLocationAssignment.user_id == staff.id,
        StaffLocationAssignment.location_id == location.id,
    ).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Assignment already exists')
    assign = StaffLocationAssignment(
        user_id=staff.id,
        location_id=location.id,
        assigned_by_id=None,
    )
    db.add(assign)
    db.commit()
    db.refresh(assign)
    return {"id": assign.id, "staff_id": staff.id, "location_id": location.id}
