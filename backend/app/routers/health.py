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
    db_status = "connected"
    detail = None
    status_code = status.HTTP_200_OK

    try:
        # Check database connectivity
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = "disconnected"
        detail = str(exc)
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    payload = {
        "status": "ok" if db_status == "connected" else "degraded",
        "version": settings.VERSION,
        "database": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "detail": detail,
    }

    return JSONResponse(status_code=status_code, content=payload)
