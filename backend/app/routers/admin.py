from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import get_password_hash
from app.dependencies.auth import require_manager
from app.dependencies.db import get_db
from app.models.location import Location
from app.models.staff_assignment import StaffLocationAssignment
from app.models.user import User, UserRole
from app.schemas.auth import (
    AssignmentCreate,
    AssignmentRead,
    StaffCreate,
    UserRead,
    UserStatusUpdate,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/users", response_model=List[UserRead])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    return db.query(User).order_by(User.id.asc()).all()


@router.post("/staff", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    normalized_email = str(payload.email).strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="User already exists"
        )
    new_user = User(
        email=normalized_email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        role=UserRole.STAFF,
        is_active=True,
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="User already exists"
        )
    db.refresh(new_user)
    return new_user


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    if user.id == current_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account",
        )
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return user


@router.get("/assignments", response_model=List[AssignmentRead])
def list_assignments(
    user_id: Optional[int] = Query(default=None),
    location_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    query = db.query(StaffLocationAssignment)
    if user_id is not None:
        query = query.filter(StaffLocationAssignment.user_id == user_id)
    if location_id is not None:
        query = query.filter(StaffLocationAssignment.location_id == location_id)
    return query.order_by(StaffLocationAssignment.id.asc()).all()


@router.post(
    "/assignments",
    response_model=AssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_staff(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    staff = (
        db.query(User)
        .filter(User.id == payload.staff_id, User.role == UserRole.STAFF)
        .first()
    )
    if not staff:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Staff user not found"
        )
    location = db.query(Location).filter(Location.id == payload.location_id).first()
    if not location:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Location not found"
        )
    existing = (
        db.query(StaffLocationAssignment)
        .filter(
            StaffLocationAssignment.user_id == staff.id,
            StaffLocationAssignment.location_id == location.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Assignment already exists",
        )
    assignment = StaffLocationAssignment(
        user_id=staff.id,
        location_id=location.id,
        assigned_by_id=current_user.id,
    )
    db.add(assignment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Assignment already exists",
        )
    db.refresh(assignment)
    return assignment


@router.delete(
    "/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    assignment = (
        db.query(StaffLocationAssignment)
        .filter(StaffLocationAssignment.id == assignment_id)
        .first()
    )
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found"
        )
    db.delete(assignment)
    db.commit()
    return None
