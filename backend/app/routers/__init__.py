from app.routers.admin import router as admin_router
from app.routers.alerts import router as alerts_router
from app.routers.auth import router as auth_router
from app.routers.category import router as category_router
from app.routers.dashboard import router as dashboard_router
from app.routers.health import router as health_router
from app.routers.item import router as item_router
from app.routers.location import router as location_router
from app.routers.stock import router as stock_router

__all__ = [
    "admin_router",
    "alerts_router",
    "auth_router",
    "category_router",
    "dashboard_router",
    "health_router",
    "item_router",
    "location_router",
    "stock_router",
]
