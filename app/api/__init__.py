from app.api.auth_router import router as auth_router
from app.api.pan_router import router as pan_router
from app.api.ipo_router import router as ipo_router
from app.api.check_router import router as check_router
from app.api.history_router import router as history_router
from app.api.settings_router import router as settings_router

__all__ = [
    "auth_router",
    "pan_router",
    "ipo_router",
    "check_router",
    "history_router",
    "settings_router"
]
