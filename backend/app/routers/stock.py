import io
from typing import Optional

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.dependencies.auth import get_assigned_location_ids, get_current_active_user
from app.dependencies.db import get_db
from app.models.stock_movement import MovementType, StockMovement
from app.models.user import User, UserRole
from app.schemas.csv_ops import CsvImportReport
from app.schemas.stock import (
    ItemStockResponse,
    LocationStockResponse,
    StockMovementCreate,
    StockMovementListResponse,
    StockMovementRead,
    StockSummaryResponse,
)
from app.services.csv_ops import export_stock_csv, import_receipts_csv
from app.services.stock import (
    create_stock_movement,
    get_item_stock_detail,
    get_location_stock_detail,
    get_stock_summary,
)

router = APIRouter(prefix="/stock", tags=["Stock"])


@router.post(
    "/movements",
    response_model=StockMovementRead,
    status_code=status.HTTP_201_CREATED,
)
def record_movement(
    payload: StockMovementCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    movement, created = create_stock_movement(
        db=db,
        payload=payload,
        current_user=current_user,
        header_idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return movement


@router.get("/movements", response_model=StockMovementListResponse)
def list_movements(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    item_id: Optional[int] = Query(default=None),
    location_id: Optional[int] = Query(default=None),
    movement_type: Optional[MovementType] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    query = db.query(StockMovement)

    if current_user.role != UserRole.MANAGER:
        assigned = get_assigned_location_ids(db, current_user)
        if location_id is not None and location_id not in assigned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized for this location",
            )
        if not assigned:
            return StockMovementListResponse(
                items=[], total=0, page=page, page_size=page_size
            )
        query = query.filter(
            or_(
                StockMovement.location_id.in_(assigned),
                StockMovement.source_location_id.in_(assigned),
                StockMovement.destination_location_id.in_(assigned),
            )
        )

    if item_id is not None:
        query = query.filter(StockMovement.item_id == item_id)
    if location_id is not None:
        query = query.filter(
            or_(
                StockMovement.location_id == location_id,
                StockMovement.source_location_id == location_id,
                StockMovement.destination_location_id == location_id,
            )
        )
    if movement_type is not None:
        query = query.filter(StockMovement.movement_type == movement_type)

    total = query.count()
    items = (
        query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return StockMovementListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/movements/{movement_id}", response_model=StockMovementRead)
def get_movement(
    movement_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    movement = (
        db.query(StockMovement).filter(StockMovement.id == movement_id).first()
    )
    if not movement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stock movement not found"
        )

    if current_user.role != UserRole.MANAGER:
        assigned = get_assigned_location_ids(db, current_user)
        involved = {
            loc_id
            for loc_id in (
                movement.location_id,
                movement.source_location_id,
                movement.destination_location_id,
            )
            if loc_id is not None
        }
        if not (involved & assigned):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this movement",
            )
    return movement


@router.get("/items/{item_id}", response_model=ItemStockResponse)
def get_item_stock(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return get_item_stock_detail(db=db, item_id=item_id, current_user=current_user)


@router.get("/locations/{location_id}", response_model=LocationStockResponse)
def get_location_stock_view(
    location_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return get_location_stock_detail(
        db=db, location_id=location_id, current_user=current_user
    )


@router.get("/summary", response_model=StockSummaryResponse)
def stock_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return get_stock_summary(db=db, current_user=current_user)


@router.post("/import-receipts", response_model=CsvImportReport)
def import_receipts_from_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return import_receipts_csv(db=db, upload=file, current_user=current_user)


@router.get("/export")
def export_stock_positions_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    location_id: Optional[int] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    include_archived: bool = Query(default=False),
):
    csv_text = export_stock_csv(
        db=db,
        current_user=current_user,
        location_id=location_id,
        category_id=category_id,
        include_archived=include_archived,
    )
    return StreamingResponse(
        io.BytesIO(csv_text.encode("utf-8")),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="stock-positions.csv"'},
    )
