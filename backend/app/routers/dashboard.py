from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_active_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.dashboard import DashboardOverviewResponse, RecentMovementsResponse
from app.services.dashboard import get_dashboard_overview, get_recent_movements

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", response_model=DashboardOverviewResponse)
def dashboard_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    recent_limit: int = Query(default=10, ge=1, le=50),
):
    return get_dashboard_overview(
        db=db,
        current_user=current_user,
        recent_limit=recent_limit,
    )


@router.get("/recent-movements", response_model=RecentMovementsResponse)
def dashboard_recent_movements(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
):
    if sort_by not in {"created_at", "quantity", "movement_type"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid sort_by field",
        )
    if sort_order not in {"asc", "desc"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid sort_order value",
        )
    return get_recent_movements(
        db=db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
