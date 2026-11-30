from pydantic import BaseModel, Field, validator
from typing import Optional

class LocationBase(BaseModel):
    name: str = Field(..., max_length=100)
    code: str = Field(..., max_length=50)
    description: Optional[str] = None

    @validator('name', 'code')
    def not_empty(cls, v: str):
        if not v.strip():
            raise ValueError('Field cannot be empty')
        return v.strip()

class LocationCreate(LocationBase):
    pass

class LocationUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

    @validator('name', 'code')
    def not_empty_if_provided(cls, v):
        if v is not None and not v.strip():
            raise ValueError('Field cannot be empty')
        return v.strip() if v else v

class LocationRead(LocationBase):
    id: int
    is_active: bool
    class Config:
        orm_mode = True
