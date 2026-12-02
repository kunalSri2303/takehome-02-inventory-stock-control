from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.dependencies.auth import get_assigned_location_ids
from app.models.category import Category
from app.models.item import Item
from app.models.location import Location
from app.models.stock_movement import AdjustmentDirection, MovementType, StockMovement
from app.models.user import User, UserRole
from app.schemas.dashboard import (
    CategoryStockSummary,
    DashboardKPIs,
    DashboardOverviewResponse,
    LocationStockSummary,
    RecentMovementItem,
    RecentMovementsResponse,
    WeeklyActivityPoint,
)
from app.services.stock import get_stock_matrix
from app.services.alerts import get_active_alert_count

ZERO = Decimal("0.00")


def _q2(val: Decimal) -> Decimal:
    return Decimal(val or 0).quantize(Decimal("0.01"))


def _apply_movement_location_scope(query, allowed_location_ids: Optional[Set[int]]):
    if allowed_location_ids is None:
        return query
    if not allowed_location_ids:
        return query.filter(False)
    return query.filter(
        or_(
            StockMovement.location_id.in_(allowed_location_ids),
            StockMovement.source_location_id.in_(allowed_location_ids),
            StockMovement.destination_location_id.in_(allowed_location_ids),
        )
    )


def _get_accessible_locations(
    db: Session, allowed_location_ids: Optional[Set[int]]
) -> List[Location]:
    query = db.query(Location).order_by(Location.name.asc())
    if allowed_location_ids is not None:
        if not allowed_location_ids:
            return []
        query = query.filter(Location.id.in_(allowed_location_ids))
    return query.all()


def _get_weekly_activity(
    db: Session,
    allowed_location_ids: Optional[Set[int]],
    reference_now: Optional[datetime] = None,
) -> List[WeeklyActivityPoint]:
    now = reference_now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)

    today = now.date()
    current_week_start = today - timedelta(days=today.weekday())
    first_week_start = current_week_start - timedelta(weeks=7)
    window_start_dt = datetime.combine(
        first_week_start, datetime.min.time(), tzinfo=timezone.utc
    )

    week_buckets: Dict[date, Dict[str, object]] = {}
    ordered_weeks: List[date] = []
    for offset in range(8):
        ws = first_week_start + timedelta(weeks=offset)
        ordered_weeks.append(ws)
        week_buckets[ws] = {
            "receipt": Decimal("0.00"),
            "issue": Decimal("0.00"),
            "transfer": Decimal("0.00"),
            "adj_inc": Decimal("0.00"),
            "adj_dec": Decimal("0.00"),
            "count": 0,
        }

    if allowed_location_ids is None or len(allowed_location_ids) > 0:
        day_expr = func.date(StockMovement.created_at)
        q = db.query(
            day_expr.label("mov_day"),
            StockMovement.movement_type,
            StockMovement.adjustment_direction,
            func.coalesce(func.sum(StockMovement.quantity), 0).label("total_qty"),
            func.count(StockMovement.id).label("mov_count"),
        ).filter(StockMovement.created_at >= window_start_dt)
        q = _apply_movement_location_scope(q, allowed_location_ids)
        rows = q.group_by(
            day_expr,
            StockMovement.movement_type,
            StockMovement.adjustment_direction,
        ).all()

        for mov_day, mtype, adj_dir, total_qty, mov_count in rows:
            if isinstance(mov_day, str):
                parsed_day = date.fromisoformat(mov_day)
            elif isinstance(mov_day, datetime):
                parsed_day = mov_day.date()
            else:
                parsed_day = mov_day
            ws = parsed_day - timedelta(days=parsed_day.weekday())
            if ws not in week_buckets:
                continue
            bucket = week_buckets[ws]
            qty = Decimal(total_qty or 0)
            bucket["count"] = int(bucket["count"]) + int(mov_count or 0)
            if mtype == MovementType.RECEIPT:
                bucket["receipt"] = Decimal(bucket["receipt"]) + qty
            elif mtype == MovementType.ISSUE:
                bucket["issue"] = Decimal(bucket["issue"]) + qty
            elif mtype == MovementType.TRANSFER:
                bucket["transfer"] = Decimal(bucket["transfer"]) + qty
            elif mtype == MovementType.ADJUSTMENT:
                if adj_dir == AdjustmentDirection.INCREASE:
                    bucket["adj_inc"] = Decimal(bucket["adj_inc"]) + qty
                else:
                    bucket["adj_dec"] = Decimal(bucket["adj_dec"]) + qty

    result: List[WeeklyActivityPoint] = []
    for ws in ordered_weeks:
        b = week_buckets[ws]
        adj_inc = _q2(b["adj_inc"])
        adj_dec = _q2(b["adj_dec"])
        result.append(
            WeeklyActivityPoint(
                week_start=ws,
                week_end=ws + timedelta(days=6),
                week_label=ws.strftime("%b %d"),
                receipt_quantity=_q2(b["receipt"]),
                issue_quantity=_q2(b["issue"]),
                transfer_quantity=_q2(b["transfer"]),
                adjustment_increase_quantity=adj_inc,
                adjustment_decrease_quantity=adj_dec,
                adjustment_quantity=_q2(adj_inc + adj_dec),
                movement_count=int(b["count"]),
            )
        )
    return result


def _serialize_recent_movement(m: StockMovement) -> RecentMovementItem:
    return RecentMovementItem(
        id=m.id,
        item_id=m.item_id,
        item_sku=m.item.sku if m.item else f"#{m.item_id}",
        item_name=m.item.name if m.item else "",
        unit_of_measure=m.item.unit_of_measure if m.item else "units",
        movement_type=m.movement_type,
        adjustment_direction=m.adjustment_direction,
        quantity=_q2(m.quantity),
        location_id=m.location_id,
        location_name=m.location.name if m.location else None,
        source_location_id=m.source_location_id,
        source_location_name=m.source_location.name if m.source_location else None,
        destination_location_id=m.destination_location_id,
        destination_location_name=(
            m.destination_location.name if m.destination_location else None
        ),
        user_id=m.user_id,
        user_name=m.user.full_name if m.user else f"User #{m.user_id}",
        reason=m.reason,
        created_at=m.created_at,
    )


def get_recent_movements(
    db: Session,
    current_user: User,
    page: int = 1,
    page_size: int = 10,
    sort_by: str = "created_at",
    sort_order: str = "desc",
) -> RecentMovementsResponse:
    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )
    query = db.query(StockMovement).options(
        joinedload(StockMovement.item),
        joinedload(StockMovement.location),
        joinedload(StockMovement.source_location),
        joinedload(StockMovement.destination_location),
        joinedload(StockMovement.user),
    )
    query = _apply_movement_location_scope(query, allowed_ids)

    sort_col_map = {
        "created_at": StockMovement.created_at,
        "quantity": StockMovement.quantity,
        "movement_type": StockMovement.movement_type,
    }
    sort_col = sort_col_map[sort_by]
    order_expr = sort_col.asc() if sort_order == "asc" else sort_col.desc()
    tie_expr = StockMovement.id.asc() if sort_order == "asc" else StockMovement.id.desc()

    total = query.count()
    rows = (
        query.order_by(order_expr, tie_expr)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return RecentMovementsResponse(
        items=[_serialize_recent_movement(m) for m in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_dashboard_overview(
    db: Session,
    current_user: User,
    recent_limit: int = 10,
    reference_now: Optional[datetime] = None,
) -> DashboardOverviewResponse:
    now = reference_now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)

    today_start = datetime.combine(now.date(), datetime.min.time(), tzinfo=timezone.utc)
    seven_days_ago = now - timedelta(days=7)

    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )

    # Accessible locations
    accessible_locations = _get_accessible_locations(db, allowed_ids)
    total_active_locations = sum(1 for loc in accessible_locations if loc.is_active)

    # Active items + categories (avoid N+1 via outerjoin)
    active_items_rows = (
        db.query(
            Item.id,
            Item.reorder_level,
            Item.category_id,
            Category.name.label("category_name"),
        )
        .outerjoin(Category, Item.category_id == Category.id)
        .filter(Item.is_archived.is_(False))
        .all()
    )
    all_categories = db.query(Category).order_by(Category.name.asc()).all()

    # Derived stock matrix across accessible locations
    matrix = get_stock_matrix(db, allowed_location_ids=allowed_ids)

    item_totals: Dict[int, Decimal] = defaultdict(lambda: ZERO)
    location_totals: Dict[int, Decimal] = defaultdict(lambda: ZERO)
    location_active_item_counts: Dict[int, int] = defaultdict(int)
    active_item_map: Dict[int, Tuple[Decimal, Optional[int], str]] = {}

    for item_id, reorder_level, cat_id, cat_name in active_items_rows:
        active_item_map[item_id] = (
            Decimal(reorder_level),
            cat_id,
            cat_name or "Uncategorized",
        )

    total_stock_quantity = ZERO
    for (item_id, loc_id), qty in matrix.items():
        total_stock_quantity += qty
        item_totals[item_id] += qty
        location_totals[loc_id] += qty
        if item_id in active_item_map and qty > ZERO:
            location_active_item_counts[loc_id] += 1

    # Low-stock active items across accessible locations
    items_below_reorder = sum(
        1
        for item_id, (reorder_lvl, _cid, _cname) in active_item_map.items()
        if item_totals.get(item_id, ZERO) <= reorder_lvl
    )

    # Movement counts via SQL
    mov_count_q = _apply_movement_location_scope(
        db.query(func.count(StockMovement.id)), allowed_ids
    )
    total_stock_movements = int(mov_count_q.scalar() or 0)

    mov_today_q = _apply_movement_location_scope(
        db.query(func.count(StockMovement.id)).filter(
            StockMovement.created_at >= today_start
        ),
        allowed_ids,
    )
    movements_today = int(mov_today_q.scalar() or 0)

    mov_7d_q = _apply_movement_location_scope(
        db.query(func.count(StockMovement.id)).filter(
            StockMovement.created_at >= seven_days_ago
        ),
        allowed_ids,
    )
    movements_last_7_days = int(mov_7d_q.scalar() or 0)

    kpis = DashboardKPIs(
        total_active_items=len(active_items_rows),
        total_active_locations=total_active_locations,
        total_stock_quantity=_q2(total_stock_quantity),
        items_below_reorder=items_below_reorder,
        active_alert_count=get_active_alert_count(db, current_user).count,
        total_stock_movements=total_stock_movements,
        movements_today=movements_today,
        movements_last_7_days=movements_last_7_days,
    )

    # Category summary (all categories + uncategorized if present)
    cat_item_counts: Dict[Optional[int], int] = defaultdict(int)
    cat_stock_totals: Dict[Optional[int], Decimal] = defaultdict(lambda: ZERO)
    cat_names: Dict[Optional[int], str] = {c.id: c.name for c in all_categories}

    for item_id, (_reorder, cat_id, cat_name) in active_item_map.items():
        cat_item_counts[cat_id] += 1
        cat_stock_totals[cat_id] += item_totals.get(item_id, ZERO)
        if cat_id not in cat_names:
            cat_names[cat_id] = cat_name

    # Also include stock from archived items if any exist in a category
    archived_cat_rows = (
        db.query(Item.id, Item.category_id, Category.name)
        .outerjoin(Category, Item.category_id == Category.id)
        .filter(Item.is_archived.is_(True))
        .all()
    )
    for item_id, cat_id, cat_name in archived_cat_rows:
        qty = item_totals.get(item_id, ZERO)
        if qty != ZERO:
            cat_stock_totals[cat_id] += qty
            if cat_id not in cat_names:
                cat_names[cat_id] = cat_name or "Uncategorized"

    categories_summary: List[CategoryStockSummary] = []
    for cat_id, cname in cat_names.items():
        categories_summary.append(
            CategoryStockSummary(
                category_id=cat_id,
                category_name=cname,
                item_count=cat_item_counts.get(cat_id, 0),
                total_quantity=_q2(cat_stock_totals.get(cat_id, ZERO)),
            )
        )
    categories_summary.sort(
        key=lambda c: (-c.total_quantity, c.category_name.lower())
    )

    # Location summary (low-stock per location for active items present or moved at that location)
    loc_low_stock_counts: Dict[int, int] = defaultdict(int)
    for (item_id, loc_id), qty in matrix.items():
        if item_id in active_item_map:
            reorder_lvl = active_item_map[item_id][0]
            if qty <= reorder_lvl:
                loc_low_stock_counts[loc_id] += 1

    locations_summary = [
        LocationStockSummary(
            location_id=loc.id,
            location_name=loc.name,
            location_code=loc.code,
            is_active=loc.is_active,
            item_count=location_active_item_counts.get(loc.id, 0),
            total_quantity=_q2(location_totals.get(loc.id, ZERO)),
            low_stock_items_count=loc_low_stock_counts.get(loc.id, 0),
        )
        for loc in accessible_locations
    ]

    weekly_activity = _get_weekly_activity(db, allowed_ids, reference_now=now)
    recent_movements = get_recent_movements(
        db, current_user=current_user, page=1, page_size=recent_limit
    ).items

    return DashboardOverviewResponse(
        kpis=kpis,
        categories=categories_summary,
        locations=locations_summary,
        weekly_activity=weekly_activity,
        recent_movements=recent_movements,
    )
