from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.dependencies.auth import (
    ensure_location_access,
    get_assigned_location_ids,
    get_current_active_user,
    require_manager,
)
from app.dependencies.db import get_db
from app.models.audit_log import ItemAuditLog
from app.models.category import Category
from app.models.item import Item
from app.models.item_note import ItemNote
from app.models.stock_movement import StockMovement
from app.models.user import User, UserRole
from app.schemas.csv_ops import CsvImportReport
from app.schemas.item import (
    ItemCreate,
    ItemListResponse,
    ItemNoteCreate,
    ItemNoteRead,
    ItemRead,
    ItemTimelineEntry,
    ItemUpdate,
)
from app.services.csv_ops import import_items_csv
from app.services.stock import get_items_on_hand

router = APIRouter(prefix="/items", tags=["Items"])


def _build_item_read(item: Item, on_hand: Decimal) -> ItemRead:
    return ItemRead(
        id=item.id,
        sku=item.sku,
        name=item.name,
        description=item.description,
        unit_of_measure=item.unit_of_measure,
        reorder_level=Decimal(item.reorder_level).quantize(Decimal("0.01")),
        category_id=item.category_id,
        category_name=item.category.name if item.category else None,
        is_archived=item.is_archived,
        on_hand_quantity=on_hand.quantize(Decimal("0.01")),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("", response_model=ItemListResponse)
def list_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    search: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    location_id: Optional[int] = Query(default=None),
    archived: Optional[bool] = Query(default=False),
    below_reorder: Optional[bool] = Query(default=None),
    sort: str = Query(default="name"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    allowed_ids = None
    if current_user.role != UserRole.MANAGER:
        allowed_ids = get_assigned_location_ids(db, current_user)
        if location_id is not None:
            ensure_location_access(db, current_user, location_id)

    query = db.query(Item).options(joinedload(Item.category))
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(or_(Item.name.ilike(like), Item.sku.ilike(like)))
    if category_id is not None:
        query = query.filter(Item.category_id == category_id)
    if location_id is not None:
        loc_item_subq = (
            db.query(StockMovement.item_id)
            .filter(
                or_(
                    StockMovement.location_id == location_id,
                    StockMovement.source_location_id == location_id,
                    StockMovement.destination_location_id == location_id,
                )
            )
            .distinct()
        )
        query = query.filter(Item.id.in_(loc_item_subq))
    if archived is not None:
        query = query.filter(Item.is_archived == archived)

    if sort not in {"name", "sku", "created", "reorder_level", "on_hand"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid sort field"
        )

    # For SQL-level sorting when below_reorder is not filtering and sort != on_hand:
    if below_reorder is None and sort != "on_hand":
        if sort == "name":
            query = query.order_by(Item.name.asc(), Item.id.asc())
        elif sort == "sku":
            query = query.order_by(Item.sku.asc(), Item.id.asc())
        elif sort == "created":
            query = query.order_by(Item.created_at.desc(), Item.id.desc())
        elif sort == "reorder_level":
            query = query.order_by(Item.reorder_level.asc(), Item.id.asc())

        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()
        on_hand_map = get_items_on_hand(
            db,
            item_ids=[it.id for it in items],
            allowed_location_ids=allowed_ids,
            filter_location_id=location_id,
        )
        return ItemListResponse(
            items=[
                _build_item_read(it, on_hand_map.get(it.id, Decimal("0.00")))
                for it in items
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    # Derived-stock filter or sort: compute on-hand quantities in a single batched query
    all_items = query.all()
    on_hand_map = get_items_on_hand(
        db,
        item_ids=[it.id for it in all_items],
        allowed_location_ids=allowed_ids,
        filter_location_id=location_id,
    )

    if below_reorder is True:
        all_items = [
            it
            for it in all_items
            if on_hand_map.get(it.id, Decimal("0.00"))
            <= Decimal(it.reorder_level)
        ]
    elif below_reorder is False:
        all_items = [
            it
            for it in all_items
            if on_hand_map.get(it.id, Decimal("0.00"))
            > Decimal(it.reorder_level)
        ]

    if sort == "on_hand":
        all_items.sort(
            key=lambda it: (on_hand_map.get(it.id, Decimal("0.00")), it.name.lower())
        )
    elif sort == "name":
        all_items.sort(key=lambda it: (it.name.lower(), it.id))
    elif sort == "sku":
        all_items.sort(key=lambda it: (it.sku.lower(), it.id))
    elif sort == "created":
        all_items.sort(key=lambda it: (it.created_at, it.id), reverse=True)
    elif sort == "reorder_level":
        all_items.sort(key=lambda it: (Decimal(it.reorder_level), it.id))

    total = len(all_items)
    start = (page - 1) * page_size
    page_items = all_items[start : start + page_size]
    return ItemListResponse(
        items=[
            _build_item_read(it, on_hand_map.get(it.id, Decimal("0.00")))
            for it in page_items
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/import", response_model=CsvImportReport)
def import_items_from_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    return import_items_csv(db=db, upload=file, current_user=current_user)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category))
        .filter(Item.id == item_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )
    on_hand_map = get_items_on_hand(
        db, item_ids=[item.id], allowed_location_ids=allowed_ids
    )
    return _build_item_read(item, on_hand_map.get(item.id, Decimal("0.00")))


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    cat = db.query(Category).filter(Category.id == payload.category_id).first()
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found"
        )
    item = Item(**payload.model_dump())
    db.add(item)
    try:
        db.flush()
        db.add(
            ItemAuditLog(
                item_id=item.id,
                changed_by_id=current_user.id,
                action="created",
                field_name=None,
                old_value=None,
                new_value=f"{item.sku} - {item.name}",
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="SKU already exists"
        )
    db.refresh(item)
    return _build_item_read(item, Decimal("0.00"))


@router.put("/{item_id}", response_model=ItemRead)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category))
        .filter(Item.id == item_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    data = payload.model_dump(exclude_unset=True)
    if "category_id" in data:
        cat = db.query(Category).filter(Category.id == data["category_id"]).first()
        if not cat:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found"
            )

    for k, new_val in data.items():
        old_val = getattr(item, k)
        if old_val != new_val:
            db.add(
                ItemAuditLog(
                    item_id=item.id,
                    changed_by_id=current_user.id,
                    action="updated",
                    field_name=k,
                    old_value=str(old_val) if old_val is not None else None,
                    new_value=str(new_val) if new_val is not None else None,
                )
            )
            setattr(item, k, new_val)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="SKU already exists"
        )
    db.refresh(item)
    on_hand_map = get_items_on_hand(db, item_ids=[item.id])
    return _build_item_read(item, on_hand_map.get(item.id, Decimal("0.00")))


@router.post("/{item_id}/archive", response_model=ItemRead)
def archive_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category))
        .filter(Item.id == item_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    if not item.is_archived:
        item.is_archived = True
        db.add(
            ItemAuditLog(
                item_id=item.id,
                changed_by_id=current_user.id,
                action="archived",
                field_name="is_archived",
                old_value="false",
                new_value="true",
            )
        )
        db.commit()
        db.refresh(item)
    on_hand_map = get_items_on_hand(db, item_ids=[item.id])
    return _build_item_read(item, on_hand_map.get(item.id, Decimal("0.00")))


@router.post("/{item_id}/restore", response_model=ItemRead)
def restore_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category))
        .filter(Item.id == item_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    if item.is_archived:
        item.is_archived = False
        db.add(
            ItemAuditLog(
                item_id=item.id,
                changed_by_id=current_user.id,
                action="restored",
                field_name="is_archived",
                old_value="true",
                new_value="false",
            )
        )
        db.commit()
        db.refresh(item)
    on_hand_map = get_items_on_hand(db, item_ids=[item.id])
    return _build_item_read(item, on_hand_map.get(item.id, Decimal("0.00")))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    has_movements = (
        db.query(StockMovement.id)
        .filter(StockMovement.item_id == item_id)
        .first()
    )
    if has_movements:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete item with historical records",
        )
    db.delete(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete item with historical records",
        )
    return None


@router.get("/{item_id}/timeline", response_model=List[ItemTimelineEntry])
def get_item_timeline(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    logs = (
        db.query(ItemAuditLog)
        .options(joinedload(ItemAuditLog.user))
        .filter(ItemAuditLog.item_id == item_id)
        .all()
    )
    notes = (
        db.query(ItemNote)
        .options(joinedload(ItemNote.author))
        .filter(ItemNote.item_id == item_id)
        .all()
    )
    entries: List[ItemTimelineEntry] = []
    for log in logs:
        entries.append(
            ItemTimelineEntry(
                entry_type="audit",
                id=log.id,
                item_id=log.item_id,
                actor_id=log.changed_by_id,
                actor_name=log.user.full_name if log.user else None,
                action=log.action,
                field_name=log.field_name,
                old_value=log.old_value,
                new_value=log.new_value,
                note=None,
                created_at=log.created_at,
            )
        )
    for note in notes:
        entries.append(
            ItemTimelineEntry(
                entry_type="note",
                id=note.id,
                item_id=note.item_id,
                actor_id=note.author_id,
                actor_name=note.author.full_name if note.author else None,
                action="note",
                field_name=None,
                old_value=None,
                new_value=None,
                note=note.note,
                created_at=note.created_at,
            )
        )
    entries.sort(key=lambda e: (e.created_at, e.id))
    return entries


@router.post(
    "/{item_id}/notes",
    response_model=ItemNoteRead,
    status_code=status.HTTP_201_CREATED,
)
def add_item_note(
    item_id: int,
    payload: ItemNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    note = ItemNote(
        item_id=item.id,
        author_id=current_user.id,
        note=payload.note,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note
