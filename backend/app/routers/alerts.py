from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_active_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.alerts import AlertCount, AlertDismissResponse, LowStockAlertList
from app.services.alerts import dismiss_alert, get_active_alert_count, get_active_alerts

router = APIRouter(prefix="/alerts", tags=["Low-stock alerts"])


@router.get("", response_model=LowStockAlertList)
def list_alerts(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return get_active_alerts(db, user)


@router.get("/count", response_model=AlertCount)
def alert_count(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return get_active_alert_count(db, user)


@router.post("/{item_id}/{location_id}/dismiss", response_model=AlertDismissResponse)
def dismiss(item_id: int, location_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return dismiss_alert(db, item_id, location_id, user)
