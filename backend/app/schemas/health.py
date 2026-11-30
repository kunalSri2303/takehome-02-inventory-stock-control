from typing import Optional
from pydantic import BaseModel, Field


class HealthCheckResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    version: str = Field(..., examples=["0.1.0"])
    database: str = Field(..., examples=["connected"])
    timestamp: str = Field(..., examples=["2026-11-30T08:50:00Z"])
    detail: Optional[str] = None
