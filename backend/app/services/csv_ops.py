import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.dependencies.auth import ensure_location_access, get_assigned_location_ids
from app.models.audit_log import ItemAuditLog
from app.models.category import Category
from app.models.item import Item
from app.models.location import Location
from app.models.stock_movement import MovementType
from app.models.user import User, UserRole
from app.schemas.csv_ops import CsvImportReport, CsvRowResult
from app.schemas.item import ItemCreate
from app.schemas.stock import StockMovementCreate
from app.services.stock import create_stock_movement, get_stock_matrix


def _read_csv_rows(
    upload: UploadFile, required_columns: set[str]
) -> Tuple[str, List[str], List[Tuple[int, Dict[str, str]]]]:
    raw = upload.file.read()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file is empty"
        )
    file_hash = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded",
        )

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file is missing a header row",
        )

    normalized_headers = [
        h.strip().lower() if h is not None else "" for h in reader.fieldnames
    ]
    missing = sorted(required_columns - set(normalized_headers))
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required CSV column(s): {', '.join(missing)}",
        )

    rows: List[Tuple[int, Dict[str, str]]] = []
    for idx, raw_row in enumerate(reader, start=2):
        # Map normalized header -> stripped value
        normalized_row: Dict[str, str] = {}
        for orig_key, val in raw_row.items():
            if orig_key is None:
                continue
            k = orig_key.strip().lower()
            normalized_row[k] = val.strip() if isinstance(val, str) else ""
        # Skip completely blank lines
        if all(v == "" for v in normalized_row.values()):
            continue
        rows.append((idx, normalized_row))
    return file_hash, normalized_headers, rows


def import_items_csv(
    db: Session, upload: UploadFile, current_user: User
) -> CsvImportReport:
    _, _, rows = _read_csv_rows(upload, required_columns={"sku", "name", "category"})

    categories = db.query(Category).all()
    cat_by_name = {c.name.strip().lower(): c for c in categories}

    results: List[CsvRowResult] = []
    imported_count = 0
    failed_count = 0

    for row_num, row in rows:
        sku = row.get("sku", "")
        name = row.get("name", "")
        cat_name = row.get("category", "")
        description = row.get("description") or None
        uom = row.get("unit_of_measure") or "units"
        reorder_raw = row.get("reorder_level", "")

        try:
            if not sku:
                raise ValueError("sku is required")
            if not name:
                raise ValueError("name is required")
            if not cat_name:
                raise ValueError("category is required")

            cat = cat_by_name.get(cat_name.lower())
            if not cat:
                raise ValueError(f"Category '{cat_name}' not found")

            if reorder_raw == "":
                reorder_level = Decimal("0")
            else:
                try:
                    reorder_level = Decimal(reorder_raw)
                except InvalidOperation:
                    raise ValueError(f"Invalid reorder_level '{reorder_raw}'")
                if reorder_level < 0:
                    raise ValueError("reorder_level must be >= 0")

            validated = ItemCreate(
                sku=sku,
                name=name,
                description=description,
                unit_of_measure=uom,
                reorder_level=reorder_level,
                category_id=cat.id,
            )

            existing = db.query(Item).filter(Item.sku == validated.sku).first()
            if existing:
                raise ValueError(f"SKU '{validated.sku}' already exists")

            item = Item(**validated.model_dump())
            db.add(item)
            db.flush()
            db.add(
                ItemAuditLog(
                    item_id=item.id,
                    changed_by_id=current_user.id,
                    action="created",
                    field_name=None,
                    old_value=None,
                    new_value=f"{item.sku} - {item.name} (CSV import)",
                )
            )
            db.commit()
            db.refresh(item)
            imported_count += 1
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status="imported",
                    identifier=item.sku,
                    record_id=item.id,
                )
            )
        except IntegrityError:
            db.rollback()
            failed_count += 1
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status="error",
                    identifier=sku or None,
                    error=f"SKU '{sku}' already exists or violates constraints",
                )
            )
        except Exception as exc:
            db.rollback()
            failed_count += 1
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status="error",
                    identifier=sku or None,
                    error=str(exc),
                )
            )

    return CsvImportReport(
        total_rows=len(rows),
        imported_count=imported_count,
        replayed_count=0,
        failed_count=failed_count,
        results=results,
    )


def import_receipts_csv(
    db: Session, upload: UploadFile, current_user: User
) -> CsvImportReport:
    file_hash, _, rows = _read_csv_rows(
        upload, required_columns={"sku", "location_code", "quantity"}
    )

    items_by_sku = {it.sku.strip().lower(): it for it in db.query(Item).all()}
    locs_by_code = {loc.code.strip().lower(): loc for loc in db.query(Location).all()}

    results: List[CsvRowResult] = []
    imported_count = 0
    replayed_count = 0
    failed_count = 0

    for row_num, row in rows:
        sku = row.get("sku", "")
        loc_code = row.get("location_code", "")
        qty_raw = row.get("quantity", "")
        reason = row.get("reason") or None
        explicit_idem_key = row.get("idempotency_key") or None
        idem_key = explicit_idem_key or f"csv-receipt:{file_hash}:row:{row_num}"
        ident = f"{sku}@{loc_code}" if (sku or loc_code) else None

        try:
            if not sku:
                raise ValueError("sku is required")
            if not loc_code:
                raise ValueError("location_code is required")
            if not qty_raw:
                raise ValueError("quantity is required")

            item = items_by_sku.get(sku.lower())
            if not item:
                raise ValueError(f"Item SKU '{sku}' not found")

            loc = locs_by_code.get(loc_code.lower())
            if not loc:
                raise ValueError(f"Location code '{loc_code}' not found")

            try:
                qty = Decimal(qty_raw)
            except InvalidOperation:
                raise ValueError(f"Invalid quantity '{qty_raw}'")
            if qty <= 0:
                raise ValueError("quantity must be > 0")

            payload = StockMovementCreate(
                item_id=item.id,
                movement_type=MovementType.RECEIPT,
                quantity=qty,
                location_id=loc.id,
                reason=reason,
                idempotency_key=idem_key,
            )
            movement, created = create_stock_movement(
                db=db,
                payload=payload,
                current_user=current_user,
                header_idempotency_key=idem_key,
            )
            if created:
                imported_count += 1
                row_status = "imported"
            else:
                replayed_count += 1
                row_status = "replayed"
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status=row_status,
                    identifier=ident,
                    record_id=movement.id,
                )
            )
        except HTTPException as exc:
            db.rollback()
            failed_count += 1
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status="error",
                    identifier=ident,
                    error=str(exc.detail),
                )
            )
        except Exception as exc:
            db.rollback()
            failed_count += 1
            results.append(
                CsvRowResult(
                    row_number=row_num,
                    status="error",
                    identifier=ident,
                    error=str(exc),
                )
            )

    return CsvImportReport(
        total_rows=len(rows),
        imported_count=imported_count,
        replayed_count=replayed_count,
        failed_count=failed_count,
        results=results,
    )


def export_stock_csv(
    db: Session,
    current_user: User,
    location_id: Optional[int] = None,
    category_id: Optional[int] = None,
    include_archived: bool = False,
) -> str:
    allowed_ids = (
        None
        if current_user.role == UserRole.MANAGER
        else get_assigned_location_ids(db, current_user)
    )
    if location_id is not None and current_user.role != UserRole.MANAGER:
        ensure_location_access(db, current_user, location_id)

    matrix = get_stock_matrix(
        db,
        allowed_location_ids=allowed_ids,
        filter_location_id=location_id,
    )

    item_q = db.query(Item).options(joinedload(Item.category)).order_by(Item.sku.asc())
    if not include_archived:
        item_q = item_q.filter(Item.is_archived.is_(False))
    if category_id is not None:
        item_q = item_q.filter(Item.category_id == category_id)
    items = item_q.all()
    item_map = {it.id: it for it in items}

    loc_q = db.query(Location).order_by(Location.code.asc())
    if allowed_ids is not None:
        if not allowed_ids:
            locations: List[Location] = []
        else:
            locations = loc_q.filter(Location.id.in_(allowed_ids)).all()
    else:
        locations = loc_q.all()
    if location_id is not None:
        locations = [l for l in locations if l.id == location_id]
    loc_map = {l.id: l for l in locations}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "sku",
            "item_name",
            "category",
            "unit_of_measure",
            "reorder_level",
            "is_archived",
            "location_code",
            "location_name",
            "quantity_on_hand",
        ]
    )

    # Emit every (item, accessible location) row where stock != 0 or for active items/locations
    rows_to_write: List[Tuple[Item, Location, Decimal]] = []
    for it in items:
        for loc in locations:
            qty = matrix.get((it.id, loc.id), Decimal("0.00"))
            if qty != Decimal("0.00") or (not it.is_archived and loc.is_active):
                rows_to_write.append((it, loc, qty))

    for it, loc, qty in rows_to_write:
        writer.writerow(
            [
                it.sku,
                it.name,
                it.category.name if it.category else "Uncategorized",
                it.unit_of_measure,
                f"{Decimal(it.reorder_level).quantize(Decimal('0.01'))}",
                "true" if it.is_archived else "false",
                loc.code,
                loc.name,
                f"{qty.quantize(Decimal('0.01'))}",
            ]
        )

    return output.getvalue()
