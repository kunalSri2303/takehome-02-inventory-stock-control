from app.routers.health import router as health_router
from app.routers.auth import router as auth_router
from app.routers.category import router as category_router
from app.routers.location import router as location_router
from app.routers.item import router as item_router

__all__ = ["health_router", "auth_router", "category_router", "location_router", "item_router"]
