from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.models.category import Category
from app.dependencies.auth import get_current_user, require_manager
from app.schemas.category import CategoryCreate, CategoryUpdate, CategoryRead

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get('/categories', response_model=list[CategoryRead], tags=['Categories'])
def list_categories(db: Session = Depends(get_db), _: None = Depends(get_current_user)):
    return db.query(Category).all()

@router.post('/categories', response_model=CategoryRead, status_code=status.HTTP_201_CREATED, tags=['Categories'], dependencies=[Depends(require_manager)])
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    cat = Category(name=payload.name, description=payload.description)
    db.add(cat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Category name already exists')
    db.refresh(cat)
    return cat

@router.get('/categories/{cat_id}', response_model=CategoryRead, tags=['Categories'])
def get_category(cat_id: int, db: Session = Depends(get_db), _: None = Depends(get_current_user)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Category not found')
    return cat

@router.put('/categories/{cat_id}', response_model=CategoryRead, tags=['Categories'], dependencies=[Depends(require_manager)])
def update_category(cat_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Category not found')
    if payload.name is not None:
        cat.name = payload.name
    if payload.description is not None:
        cat.description = payload.description
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Category name already exists')
    db.refresh(cat)
    return cat

@router.delete('/categories/{cat_id}', status_code=status.HTTP_204_NO_CONTENT, tags=['Categories'], dependencies=[Depends(require_manager)])
def delete_category(cat_id: int, db: Session = Depends(get_db)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Category not found')
    if cat.items:  # relationship defined
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Cannot delete category with existing items')
    db.delete(cat)
    db.commit()
    return
