from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ItemBase(BaseModel):
    sku: str = Field(..., max_length=100)
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    unit_of_measure: str = Field(default="units", max_length=50)
    reorder_level: Decimal = Field(default=Decimal("0"), ge=0)
    category_id: int

    @field_validator("sku", "name", "unit_of_measure")
    @classmethod
    def not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field cannot be empty")
        return stripped


class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    sku: Optional[str] = Field(default=None, max_length=100)
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    unit_of_measure: Optional[str] = Field(default=None, max_length=50)
    reorder_level: Optional[Decimal] = Field(default=None, ge=0)
    category_id: Optional[int] = None

    @field_validator("sku", "name", "unit_of_measure")
    @classmethod
    def not_empty_if_provided(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            stripped = v.strip()
            if not stripped:
                raise ValueError("Field cannot be empty")
            return stripped
        return v


class ItemRead(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_archived: bool
    on_hand_quantity: Decimal = Decimal("0.00")
    category_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ItemListResponse(BaseModel):
    items: List[ItemRead]
    total: int
    page: int
    page_size: int


class ItemNoteCreate(BaseModel):
    note: str = Field(..., min_length=1)

    @field_validator("note")
    @classmethod
    def note_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Note cannot be empty")
        return stripped


class ItemNoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    author_id: int
    note: str
    created_at: datetime


class ItemTimelineEntry(BaseModel):
    entry_type: Literal["audit", "note"]
    id: int
    item_id: int
    actor_id: int
    actor_name: Optional[str] = None
    action: Optional[str] = None
    field_name: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    note: Optional[str] = None
    created_at: datetime
