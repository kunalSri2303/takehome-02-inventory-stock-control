from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.stock_movement import AdjustmentDirection, MovementType


class StockMovementCreate(BaseModel):
    item_id: int
    movement_type: MovementType
    quantity: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    adjustment_direction: Optional[AdjustmentDirection] = None
    location_id: Optional[int] = None
    source_location_id: Optional[int] = None
    destination_location_id: Optional[int] = None
    reason: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_movement_rules(self) -> "StockMovementCreate":
        if self.reason is not None:
            self.reason = self.reason.strip() or None
        if self.idempotency_key is not None:
            self.idempotency_key = self.idempotency_key.strip() or None

        if self.movement_type == MovementType.TRANSFER:
            if self.location_id is not None:
                raise ValueError("location_id must be null for transfer movements")
            if self.source_location_id is None or self.destination_location_id is None:
                raise ValueError(
                    "source_location_id and destination_location_id are required for transfers"
                )
            if self.source_location_id == self.destination_location_id:
                raise ValueError(
                    "source_location_id and destination_location_id must be different"
                )
            if self.adjustment_direction is not None:
                raise ValueError(
                    "adjustment_direction must be null for non-adjustment movements"
                )
        elif self.movement_type == MovementType.ADJUSTMENT:
            if self.location_id is None:
                raise ValueError("location_id is required for adjustment movements")
            if self.source_location_id is not None or self.destination_location_id is not None:
                raise ValueError(
                    "source_location_id and destination_location_id must be null for adjustments"
                )
            if self.adjustment_direction is None:
                raise ValueError(
                    "adjustment_direction is required for adjustment movements"
                )
            if not self.reason:
                raise ValueError("reason is required for adjustment movements")
        else:
            # receipt or issue
            if self.location_id is None:
                raise ValueError(
                    f"location_id is required for {self.movement_type.value} movements"
                )
            if self.source_location_id is not None or self.destination_location_id is not None:
                raise ValueError(
                    f"source_location_id and destination_location_id must be null for {self.movement_type.value} movements"
                )
            if self.adjustment_direction is not None:
                raise ValueError(
                    "adjustment_direction must be null for non-adjustment movements"
                )
        return self


class StockMovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    movement_type: MovementType
    quantity: Decimal
    adjustment_direction: Optional[AdjustmentDirection] = None
    location_id: Optional[int] = None
    source_location_id: Optional[int] = None
    destination_location_id: Optional[int] = None
    reason: Optional[str] = None
    user_id: int
    idempotency_key: Optional[str] = None
    created_at: datetime


class StockMovementListResponse(BaseModel):
    items: List[StockMovementRead]
    total: int
    page: int
    page_size: int


class LocationStockEntry(BaseModel):
    location_id: int
    location_name: str
    location_code: str
    quantity: Decimal


class ItemStockResponse(BaseModel):
    item_id: int
    sku: str
    name: str
    unit_of_measure: str
    reorder_level: Decimal
    is_archived: bool
    total_quantity: Decimal
    locations: List[LocationStockEntry]


class ItemStockAtLocation(BaseModel):
    item_id: int
    sku: str
    name: str
    unit_of_measure: str
    reorder_level: Decimal
    is_archived: bool
    quantity: Decimal


class LocationStockResponse(BaseModel):
    location_id: int
    location_name: str
    location_code: str
    is_active: bool
    items: List[ItemStockAtLocation]


class StockPositionRow(BaseModel):
    item_id: int
    sku: str
    name: str
    unit_of_measure: str
    location_id: int
    location_name: str
    location_code: str
    quantity: Decimal


class StockSummaryResponse(BaseModel):
    positions: List[StockPositionRow]
