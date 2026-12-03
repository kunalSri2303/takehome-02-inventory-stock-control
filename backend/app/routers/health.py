from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.dependencies.db import get_db
from app.schemas.health import HealthCheckResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Health check endpoint",
    description="Returns the operational status of the backend API and database connection.",
)
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        payload = {
            "status": "ok",
            "version": settings.VERSION,
            "database": "connected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detail": None,
        }
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload)
    except Exception:
        payload = {
            "status": "degraded",
            "version": settings.VERSION,
            "database": "disconnected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            # Driver exceptions can include hostnames, usernames, and connection
            # details, so do not include them in this public endpoint.
            "detail": "Database connection unavailable",
        }
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload,
        )
