from decimal import Decimal
from typing import Optional, Set

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_assigned_location_ids
from app.models.alert_dismissal import AlertDismissal
from app.models.item import Item
from app.models.location import Location
from app.models.user import User, UserRole
from app.schemas.alerts import AlertCount, LowStockAlert, LowStockAlertList
from app.services.stock import get_stock_matrix


def _allowed_locations(db: Session, user: User) -> Optional[Set[int]]:
    return None if user.role == UserRole.MANAGER else get_assigned_location_ids(db, user)


def get_active_alerts(db: Session, user: User) -> LowStockAlertList:
    allowed = _allowed_locations(db, user)
    locations_q = db.query(Location).filter(Location.is_active.is_(True))
    if allowed is not None:
        if not allowed:
            return LowStockAlertList(alerts=[], count=0)
        locations_q = locations_q.filter(Location.id.in_(allowed))
    locations = locations_q.order_by(Location.name, Location.id).all()
    items = (
        db.query(Item)
        .filter(Item.is_archived.is_(False))
        .order_by(Item.name, Item.id)
        .all()
    )
    loc_ids = {loc.id for loc in locations}
    matrix = get_stock_matrix(db, item_ids=[item.id for item in items], allowed_location_ids=loc_ids)

    # A stock recovery ends the dismissal episode. Doing this while listing also
    # reconciles changed reorder levels and legacy dismissals.
    dismissals = (
        db.query(AlertDismissal)
        .filter(AlertDismissal.is_active.is_(True), AlertDismissal.location_id.in_(loc_ids))
        .all()
    ) if loc_ids else []
    dismissal_map = {(d.item_id, d.location_id): d for d in dismissals}
    alerts = []
    for item in items:
        reorder = Decimal(item.reorder_level)
        for loc in locations:
            qty = matrix.get((item.id, loc.id), Decimal("0.00"))
            dismissal = dismissal_map.get((item.id, loc.id))
            if qty > reorder:
                if dismissal:
                    dismissal.is_active = False
                continue
            if dismissal:
                continue
            alerts.append(LowStockAlert(
                item_id=item.id, sku=item.sku, item_name=item.name,
                unit_of_measure=item.unit_of_measure, location_id=loc.id,
                location_name=loc.name, location_code=loc.code,
                quantity=qty, reorder_level=reorder, status="active",
            ))
    db.commit()
    return LowStockAlertList(alerts=alerts, count=len(alerts))


def get_active_alert_count(db: Session, user: User) -> AlertCount:
    return AlertCount(count=get_active_alerts(db, user).count)


def dismiss_alert(db: Session, item_id: int, location_id: int, user: User) -> dict:
    allowed = _allowed_locations(db, user)
    if allowed is not None and location_id not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this location")
    item = db.query(Item).filter(Item.id == item_id).with_for_update().first()
    if not item or item.is_archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active item not found")
    location = db.query(Location).filter(Location.id == location_id).with_for_update().first()
    if not location or not location.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active location not found")
    from app.services.stock import get_location_stock
    quantity = get_location_stock(db, item_id, location_id)
    if quantity > Decimal(item.reorder_level):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Alert is no longer active")
    existing = db.query(AlertDismissal).filter(
        AlertDismissal.item_id == item_id,
        AlertDismissal.location_id == location_id,
        AlertDismissal.is_active.is_(True),
    ).first()
    if existing:
        db.commit()
        return {"status": "dismissed", "item_id": item_id, "location_id": location_id}
    db.add(AlertDismissal(
        item_id=item_id, location_id=location_id, dismissed_by_id=user.id,
        stock_level_at_dismissal=quantity,
        reorder_level_at_dismissal=item.reorder_level,
        is_active=True,
    ))
    db.commit()
    return {"status": "dismissed", "item_id": item_id, "location_id": location_id}
