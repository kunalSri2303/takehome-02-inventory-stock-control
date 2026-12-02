from decimal import Decimal
from typing import List

from pydantic import BaseModel


class LowStockAlert(BaseModel):
    item_id: int
    sku: str
    item_name: str
    unit_of_measure: str
    location_id: int
    location_name: str
    location_code: str
    quantity: Decimal
    reorder_level: Decimal
    status: str = "active"


class LowStockAlertList(BaseModel):
    alerts: List[LowStockAlert]
    count: int


class AlertCount(BaseModel):
    count: int


class AlertDismissResponse(BaseModel):
    status: str
    item_id: int
    location_id: int
