from pydantic import BaseModel, Field, validator
from typing import Optional

class ItemBase(BaseModel):
    sku: str = Field(..., max_length=100)
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    unit_of_measure: str = Field(default="units", max_length=50)
    reorder_level: float = Field(default=0, ge=0)
    category_id: int

    @validator('sku', 'name', 'unit_of_measure')
    def not_empty(cls, v: str):
        if not v.strip():
            raise ValueError('Field cannot be empty')
        return v.strip()

class ItemCreate(ItemBase):
    pass

class ItemUpdate(BaseModel):
    sku: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    unit_of_measure: Optional[str] = None
    reorder_level: Optional[float] = None
    category_id: Optional[int] = None
    is_archived: Optional[bool] = None

    @validator('sku', 'name', 'unit_of_measure')
    def not_empty_if_provided(cls, v):
        if v is not None and not v.strip():
            raise ValueError('Field cannot be empty')
        return v.strip() if v else v

class ItemRead(ItemBase):
    id: int
    is_archived: bool
    class Config:
        orm_mode = True
