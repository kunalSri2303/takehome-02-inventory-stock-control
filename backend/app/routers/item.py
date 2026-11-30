from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.models.item import Item
from app.models.stock_movement import StockMovement
from app.dependencies.auth import get_current_user, require_manager
from app.schemas.item import ItemCreate, ItemUpdate, ItemRead

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Helper to enforce staff location restriction on item reads (if needed for future stock data)
def _enforce_location_access(item: Item, user):
    # For catalog view we allow all active items regardless of stock movements.
    # No further checks needed now.
    return item

@router.get('/items', response_model=list[ItemRead], tags=['Items'], dependencies=[Depends(get_current_user)])
def list_items(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user),
    search: str | None = None,
    category_id: int | None = None,
    archived: bool | None = None,
    sort: str = 'name',
    page: int = 1,
    page_size: int = 20,
):
    query = db.query(Item)
    if search:
        like = f"%{search}%"
        query = query.filter((Item.name.ilike(like)) | (Item.sku.ilike(like)))
    if category_id:
        query = query.filter(Item.category_id == category_id)
    if archived is not None:
        query = query.filter(Item.is_archived == archived)
    # sorting
    if sort == 'name':
        query = query.order_by(Item.name)
    elif sort == 'sku':
        query = query.order_by(Item.sku)
    elif sort == 'created':
        query = query.order_by(Item.created_at)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid sort field')
    # pagination
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return items

@router.get('/items/{item_id}', response_model=ItemRead, tags=['Items'], dependencies=[Depends(get_current_user)])
def get_item(item_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Item not found')
    return _enforce_location_access(item, current_user)

@router.post('/items', response_model=ItemRead, status_code=status.HTTP_201_CREATED, tags=['Items'], dependencies=[Depends(require_manager)])
def create_item(payload: ItemCreate, db: Session = Depends(get_db)):
    # validate category exists
    cat = db.query(Item).filter(False).first()  # placeholder; actual check below
    from app.models.category import Category
    cat = db.query(Category).filter(Category.id == payload.category_id).first()
    if not cat:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Category not found')
    item = Item(**payload.dict())
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='SKU already exists')
    db.refresh(item)
    return item

@router.put('/items/{item_id}', response_model=ItemRead, tags=['Items'], dependencies=[Depends(require_manager)])
def update_item(item_id: int, payload: ItemUpdate, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Item not found')
    data = payload.dict(exclude_unset=True)
    if 'category_id' in data:
        from app.models.category import Category
        cat = db.query(Category).filter(Category.id == data['category_id']).first()
        if not cat:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Category not found')
    for k, v in data.items():
        setattr(item, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='SKU already exists')
    db.refresh(item)
    return item

@router.post('/items/{item_id}/archive', response_model=ItemRead, tags=['Items'], dependencies=[Depends(require_manager)])
def archive_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Item not found')
    item.is_archived = True
    db.commit()
    db.refresh(item)
    return item

@router.post('/items/{item_id}/restore', response_model=ItemRead, tags=['Items'], dependencies=[Depends(require_manager)])
def restore_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Item not found')
    item.is_archived = False
    db.commit()
    db.refresh(item)
    return item

@router.delete('/items/{item_id}', status_code=status.HTTP_204_NO_CONTENT, tags=['Items'], dependencies=[Depends(require_manager)])
def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Item not found')
    db.delete(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Cannot delete item with historical records')
    return
