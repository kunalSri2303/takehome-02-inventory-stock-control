from typing import Set
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.core.config import settings
from app.dependencies.db import get_db
from app.models.staff_assignment import StaffLocationAssignment
from app.models.user import User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user_id_str = decode_access_token(token)
    if not user_id_str:
        raise credentials_exception
    try:
        user_id = int(user_id_str)
    except (TypeError, ValueError):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_exception
    return user


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )
    return current_user


def require_manager(
    current_user: User = Depends(get_current_active_user),
) -> User:
    if current_user.role != UserRole.MANAGER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager role required",
        )
    return current_user


def get_assigned_location_ids(db: Session, user: User) -> Set[int]:
    rows = (
        db.query(StaffLocationAssignment.location_id)
        .filter(StaffLocationAssignment.user_id == user.id)
        .all()
    )
    return {row[0] for row in rows}


def ensure_location_access(db: Session, user: User, location_id: int) -> None:
    if user.role == UserRole.MANAGER:
        return
    assigned = (
        db.query(StaffLocationAssignment)
        .filter(
            StaffLocationAssignment.user_id == user.id,
            StaffLocationAssignment.location_id == location_id,
        )
        .first()
    )
    if not assigned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized for this location",
        )
