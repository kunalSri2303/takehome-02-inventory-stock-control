import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies.auth import get_assigned_location_ids
from app.models.item import Item
from app.models.alert_dismissal import AlertDismissal
from app.models.location import Location
from app.models.stock_movement import AdjustmentDirection, MovementType, StockMovement
from app.models.user import User, UserRole
from app.schemas.stock import (
    ItemStockAtLocation,
    ItemStockResponse,
    LocationStockEntry,
    LocationStockResponse,
    StockMovementCreate,
    StockPositionRow,
    StockSummaryResponse,
)


def compute_request_hash(payload: StockMovementCreate) -> str:
    canonical = {
        "item_id": payload.item_id,
        "movement_type": payload.movement_type.value,
        "quantity": str(Decimal(payload.quantity).quantize(Decimal("0.01"))),
        "adjustment_direction": (
            payload.adjustment_direction.value
            if payload.adjustment_direction is not None
            else None
        ),
        "location_id": payload.location_id,
        "source_location_id": payload.source_location_id,
        "destination_location_id": payload.destination_location_id,
        "reason": payload.reason.strip() if payload.reason else None,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_location_stock(db: Session, item_id: int, location_id: int) -> Decimal:
    delta = case(
        (
            (StockMovement.movement_type == MovementType.RECEIPT)
            & (StockMovement.location_id == location_id),
            StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.ISSUE)
            & (StockMovement.location_id == location_id),
            -StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.ADJUSTMENT)
            & (StockMovement.location_id == location_id)
            & (StockMovement.adjustment_direction == AdjustmentDirection.INCREASE),
            StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.ADJUSTMENT)
            & (StockMovement.location_id == location_id)
            & (StockMovement.adjustment_direction == AdjustmentDirection.DECREASE),
            -StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.TRANSFER)
            & (StockMovement.destination_location_id == location_id),
            StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.TRANSFER)
            & (StockMovement.source_location_id == location_id),
            -StockMovement.quantity,
        ),
        else_=0,
    )
    total = (
        db.query(func.coalesce(func.sum(delta), 0))
        .filter(
            StockMovement.item_id == item_id,
            or_(
                StockMovement.location_id == location_id,
                StockMovement.source_location_id == location_id,
                StockMovement.destination_location_id == location_id,
            ),
        )
        .scalar()
    )
    return Decimal(total or 0).quantize(Decimal("0.01"))


def get_stock_matrix(
    db: Session,
    item_ids: Optional[Iterable[int]] = None,
    allowed_location_ids: Optional[Set[int]] = None,
    filter_location_id: Optional[int] = None,
) -> Dict[Tuple[int, int], Decimal]:
    """Return mapping of (item_id, location_id) -> derived on-hand quantity."""
    if allowed_location_ids is not None and len(allowed_location_ids) == 0:
        return {}

    item_id_list = list(item_ids) if item_ids is not None else None
    if item_id_list is not None and len(item_id_list) == 0:
        return {}

    balances: Dict[Tuple[int, int], Decimal] = defaultdict(lambda: Decimal("0.00"))

    # 1. Direct location movements (receipt, issue, adjustment)
    direct_delta = case(
        (
            StockMovement.movement_type == MovementType.RECEIPT,
            StockMovement.quantity,
        ),
        (
            (StockMovement.movement_type == MovementType.ADJUSTMENT)
            & (StockMovement.adjustment_direction == AdjustmentDirection.INCREASE),
            StockMovement.quantity,
        ),
        else_=-StockMovement.quantity,
    )
    q_direct = db.query(
        StockMovement.item_id,
        StockMovement.location_id,
        func.coalesce(func.sum(direct_delta), 0),
    ).filter(StockMovement.location_id.isnot(None))
    if item_id_list is not None:
        q_direct = q_direct.filter(StockMovement.item_id.in_(item_id_list))
    if allowed_location_ids is not None:
        q_direct = q_direct.filter(StockMovement.location_id.in_(allowed_location_ids))
    if filter_location_id is not None:
        q_direct = q_direct.filter(StockMovement.location_id == filter_location_id)
    for item_id, loc_id, qty in q_direct.group_by(
        StockMovement.item_id, StockMovement.location_id
    ).all():
        balances[(item_id, loc_id)] += Decimal(qty or 0)

    # 2. Outgoing transfers
    q_out = db.query(
        StockMovement.item_id,
        StockMovement.source_location_id,
        func.coalesce(func.sum(StockMovement.quantity), 0),
    ).filter(StockMovement.movement_type == MovementType.TRANSFER)
    if item_id_list is not None:
        q_out = q_out.filter(StockMovement.item_id.in_(item_id_list))
    if allowed_location_ids is not None:
        q_out = q_out.filter(StockMovement.source_location_id.in_(allowed_location_ids))
    if filter_location_id is not None:
        q_out = q_out.filter(StockMovement.source_location_id == filter_location_id)
    for item_id, loc_id, qty in q_out.group_by(
        StockMovement.item_id, StockMovement.source_location_id
    ).all():
        balances[(item_id, loc_id)] -= Decimal(qty or 0)

    # 3. Incoming transfers
    q_in = db.query(
        StockMovement.item_id,
        StockMovement.destination_location_id,
        func.coalesce(func.sum(StockMovement.quantity), 0),
    ).filter(StockMovement.movement_type == MovementType.TRANSFER)
    if item_id_list is not None:
        q_in = q_in.filter(StockMovement.item_id.in_(item_id_list))
    if allowed_location_ids is not None:
        q_in = q_in.filter(
            StockMovement.destination_location_id.in_(allowed_location_ids)
        )
    if filter_location_id is not None:
        q_in = q_in.filter(StockMovement.destination_location_id == filter_location_id)
    for item_id, loc_id, qty in q_in.group_by(
        StockMovement.item_id, StockMovement.destination_location_id
    ).all():
        balances[(item_id, loc_id)] += Decimal(qty or 0)

    return {k: v.quantize(Decimal("0.01")) for k, v in balances.items()}


def get_items_on_hand(
    db: Session,
    item_ids: Iterable[int],
    allowed_location_ids: Optional[Set[int]] = None,
    filter_location_id: Optional[int] = None,
) -> Dict[int, Decimal]:
    matrix = get_stock_matrix(
        db,
        item_ids=item_ids,
        allowed_location_ids=allowed_location_ids,
        filter_location_id=filter_location_id,
    )
    totals: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for (item_id, _loc_id), qty in matrix.items():
        totals[item_id] += qty
    return {k: v.quantize(Decimal("0.01")) for k, v in totals.items()}


def create_stock_movement(
    db: Session,
    payload: StockMovementCreate,
    current_user: User,
    header_idempotency_key: Optional[str] = None,
) -> Tuple[StockMovement, bool]:
    key = (
        header_idempotency_key.strip()
        if header_idempotency_key and header_idempotency_key.strip()
        else payload.idempotency_key
    )

    # 1. Server-side authorization check
    if (
        payload.movement_type == MovementType.ADJUSTMENT
        and current_user.role != UserRole.MANAGER
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only managers can record stock adjustments",
        )

    if payload.movement_type == MovementType.TRANSFER:
        involved_loc_ids = [payload.source_location_id, payload.destination_location_id]
    else:
        involved_loc_ids = [payload.location_id]

    if current_user.role != UserRole.MANAGER:
        assigned = get_assigned_location_ids(db, current_user)
        for loc_id in involved_loc_ids:
            if loc_id not in assigned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authorized for one or more locations",
                )

    req_hash = compute_request_hash(payload)

    # 2. Fast-path idempotency check
    if key:
        existing = (
            db.query(StockMovement)
            .filter(StockMovement.idempotency_key == key)
            .first()
        )
        if existing:
            if existing.request_hash != req_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key already used with a different payload",
                )
            return existing, False

    # 3. Acquire deterministic row-level locks & validate state
    try:
        item = (
            db.query(Item)
            .filter(Item.id == payload.item_id)
            .with_for_update()
            .first()
        )
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
            )
        if item.is_archived:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot record movement for an archived item",
            )

        sorted_loc_ids = sorted(set(involved_loc_ids))
        locations = (
            db.query(Location)
            .filter(Location.id.in_(sorted_loc_ids))
            .order_by(Location.id.asc())
            .with_for_update()
            .all()
        )
        if len(locations) != len(sorted_loc_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Location not found"
            )
        for loc in locations:
            if not loc.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Location '{loc.name}' is inactive",
                )

        # 4. Negative stock checks under locks
        if payload.movement_type == MovementType.ISSUE:
            available = get_location_stock(db, item.id, payload.location_id)
            if available < payload.quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient stock at location (available: {available}, requested: {payload.quantity})",
                )
        elif (
            payload.movement_type == MovementType.ADJUSTMENT
            and payload.adjustment_direction == AdjustmentDirection.DECREASE
        ):
            available = get_location_stock(db, item.id, payload.location_id)
            if available < payload.quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Adjustment would result in negative stock (available: {available}, decrease: {payload.quantity})",
                )
        elif payload.movement_type == MovementType.TRANSFER:
            available = get_location_stock(db, item.id, payload.source_location_id)
            if available < payload.quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient stock at source location (available: {available}, requested: {payload.quantity})",
                )

        # 5. Persist movement
        movement = StockMovement(
            item_id=payload.item_id,
            movement_type=payload.movement_type,
            quantity=payload.quantity,
            adjustment_direction=payload.adjustment_direction,
            location_id=payload.location_id,
            source_location_id=payload.source_location_id,
            destination_location_id=payload.destination_location_id,
            reason=payload.reason,
            user_id=current_user.id,
            idempotency_key=key,
            request_hash=req_hash,
        )
        db.add(movement)
        db.flush()
        # A dismissed alert belongs to the current below-threshold episode.
        # End it on the first committed stock recovery so a later decrease
        # creates a fresh visible alert even if nobody opened the alerts view.
        affected_locations = (
            [payload.source_location_id, payload.destination_location_id]
            if payload.movement_type == MovementType.TRANSFER
            else [payload.location_id]
        )
        for affected_location_id in affected_locations:
            if get_location_stock(db, item.id, affected_location_id) > Decimal(item.reorder_level):
                db.query(AlertDismissal).filter(
                    AlertDismissal.item_id == item.id,
                    AlertDismissal.location_id == affected_location_id,
                    AlertDismissal.is_active.is_(True),
                ).update({AlertDismissal.is_active: False}, synchronize_session=False)
        db.commit()
        db.refresh(movement)
        return movement, True
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        if key:
            existing = (
                db.query(StockMovement)
                .filter(StockMovement.idempotency_key == key)
                .first()
            )
            if existing:
                if existing.request_hash != req_hash:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key already used with a different payload",
                    )
                return existing, False
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Stock movement violates database constraints",
        )
    except Exception:
        db.rollback()
        raise


def get_item_stock_detail(
    db: Session, item_id: int, current_user: User
) -> ItemStockResponse:
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )

    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )
    loc_query = db.query(Location).order_by(Location.name.asc())
    if allowed_ids is not None:
        if not allowed_ids:
            locations: List[Location] = []
        else:
            locations = loc_query.filter(Location.id.in_(allowed_ids)).all()
    else:
        locations = loc_query.all()

    matrix = get_stock_matrix(
        db, item_ids=[item.id], allowed_location_ids=allowed_ids
    )
    loc_entries: List[LocationStockEntry] = []
    total_qty = Decimal("0.00")
    for loc in locations:
        qty = matrix.get((item.id, loc.id), Decimal("0.00"))
        if qty != Decimal("0.00") or loc.is_active:
            loc_entries.append(
                LocationStockEntry(
                    location_id=loc.id,
                    location_name=loc.name,
                    location_code=loc.code,
                    quantity=qty,
                )
            )
            total_qty += qty

    return ItemStockResponse(
        item_id=item.id,
        sku=item.sku,
        name=item.name,
        unit_of_measure=item.unit_of_measure,
        reorder_level=Decimal(item.reorder_level).quantize(Decimal("0.01")),
        is_archived=item.is_archived,
        total_quantity=total_qty.quantize(Decimal("0.01")),
        locations=loc_entries,
    )


def get_location_stock_detail(
    db: Session, location_id: int, current_user: User
) -> LocationStockResponse:
    loc = db.query(Location).filter(Location.id == location_id).first()
    if not loc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Location not found"
        )
    if current_user.role != UserRole.MANAGER:
        assigned = get_assigned_location_ids(db, current_user)
        if location_id not in assigned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized for this location",
            )

    matrix = get_stock_matrix(db, filter_location_id=location_id)
    items = (
        db.query(Item)
        .filter(Item.is_archived.is_(False))
        .order_by(Item.name.asc())
        .all()
    )
    item_entries = [
        ItemStockAtLocation(
            item_id=it.id,
            sku=it.sku,
            name=it.name,
            unit_of_measure=it.unit_of_measure,
            reorder_level=Decimal(it.reorder_level).quantize(Decimal("0.01")),
            is_archived=it.is_archived,
            quantity=matrix.get((it.id, location_id), Decimal("0.00")),
        )
        for it in items
    ]
    return LocationStockResponse(
        location_id=loc.id,
        location_name=loc.name,
        location_code=loc.code,
        is_active=loc.is_active,
        items=item_entries,
    )


def get_stock_summary(db: Session, current_user: User) -> StockSummaryResponse:
    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )
    matrix = get_stock_matrix(db, allowed_location_ids=allowed_ids)

    item_map = {
        it.id: it
        for it in db.query(Item).order_by(Item.name.asc()).all()
    }
    loc_query = db.query(Location).order_by(Location.name.asc())
    if allowed_ids is not None:
        if not allowed_ids:
            loc_map = {}
        else:
            loc_map = {
                loc.id: loc
                for loc in loc_query.filter(Location.id.in_(allowed_ids)).all()
            }
    else:
        loc_map = {loc.id: loc for loc in loc_query.all()}

    rows: List[StockPositionRow] = []
    for (item_id, loc_id), qty in sorted(
        matrix.items(),
        key=lambda kv: (
            item_map[kv[0][0]].name if kv[0][0] in item_map else "",
            loc_map[kv[0][1]].name if kv[0][1] in loc_map else "",
        ),
    ):
        it = item_map.get(item_id)
        loc = loc_map.get(loc_id)
        if it and loc:
            rows.append(
                StockPositionRow(
                    item_id=it.id,
                    sku=it.sku,
                    name=it.name,
                    unit_of_measure=it.unit_of_measure,
                    location_id=loc.id,
                    location_name=loc.name,
                    location_code=loc.code,
                    quantity=qty,
                )
            )
    return StockSummaryResponse(positions=rows)
