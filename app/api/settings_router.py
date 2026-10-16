"""
Settings and Health API router.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.settings_schema import SettingsResponse, SettingsUpdateRequest
from app.services.settings_service import SettingsService
from app.security import verify_session
from app.config import settings

router = APIRouter(prefix="/api", tags=["Settings & Health"])

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "app": settings.app_name,
        "version": settings.version,
        "binding": settings.host
    }

@router.get("/settings", response_model=SettingsResponse, dependencies=[Depends(verify_session)])
def get_settings(db: Session = Depends(get_db)):
    return SettingsService.get_all_settings(db)

@router.put("/settings", dependencies=[Depends(verify_session)])
def update_settings(payload: SettingsUpdateRequest, db: Session = Depends(get_db)):
    SettingsService.update_settings(
        db,
        cooldown_min=payload.cooldown_min_seconds,
        cooldown_max=payload.cooldown_max_seconds,
        batch_pause=payload.batch_pause_seconds,
        headless=payload.headless
    )
    return {"success": True, "message": "Settings updated successfully."}
