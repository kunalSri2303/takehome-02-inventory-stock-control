from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from app.models.stock_movement import AdjustmentDirection, MovementType


class DashboardKPIs(BaseModel):
    total_active_items: int
    total_active_locations: int
    total_stock_quantity: Decimal
    items_below_reorder: int
    active_alert_count: int
    total_stock_movements: int
    movements_today: int
    movements_last_7_days: int


class CategoryStockSummary(BaseModel):
    category_id: Optional[int] = None
    category_name: str
    item_count: int
    total_quantity: Decimal


class LocationStockSummary(BaseModel):
    location_id: int
    location_name: str
    location_code: str
    is_active: bool
    item_count: int
    total_quantity: Decimal
    low_stock_items_count: int


class WeeklyActivityPoint(BaseModel):
    week_start: date
    week_end: date
    week_label: str
    receipt_quantity: Decimal
    issue_quantity: Decimal
    transfer_quantity: Decimal
    adjustment_increase_quantity: Decimal
    adjustment_decrease_quantity: Decimal
    adjustment_quantity: Decimal
    movement_count: int


class RecentMovementItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    item_sku: str
    item_name: str
    unit_of_measure: str
    movement_type: MovementType
    adjustment_direction: Optional[AdjustmentDirection] = None
    quantity: Decimal
    location_id: Optional[int] = None
    location_name: Optional[str] = None
    source_location_id: Optional[int] = None
    source_location_name: Optional[str] = None
    destination_location_id: Optional[int] = None
    destination_location_name: Optional[str] = None
    user_id: int
    user_name: str
    reason: Optional[str] = None
    created_at: datetime


class RecentMovementsResponse(BaseModel):
    items: List[RecentMovementItem]
    total: int
    page: int
    page_size: int


class DashboardOverviewResponse(BaseModel):
    kpis: DashboardKPIs
    categories: List[CategoryStockSummary]
    locations: List[LocationStockSummary]
    weekly_activity: List[WeeklyActivityPoint]
    recent_movements: List[RecentMovementItem]
