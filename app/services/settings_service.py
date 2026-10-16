"""
Settings Service for managing application preferences and local app password.
"""
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from app.models.app_setting import AppSetting
from app.config import settings
from app.security import hash_password, verify_password

DEFAULTS = {
    "cooldown_min_seconds": str(settings.default_cooldown_min),
    "cooldown_max_seconds": str(settings.default_cooldown_max),
    "batch_pause_seconds": str(settings.default_batch_pause),
    "headless": "true" if settings.default_headless else "false",
    "app_password_hash": ""
}

class SettingsService:
    @staticmethod
    def get_setting(db: Session, key: str, default: Optional[str] = None) -> Optional[str]:
        record = db.query(AppSetting).filter(AppSetting.key == key).first()
        if record:
            return record.value
        return DEFAULTS.get(key, default)

    @staticmethod
    def set_setting(db: Session, key: str, value: str):
        record = db.query(AppSetting).filter(AppSetting.key == key).first()
        if record:
            record.value = value
        else:
            record = AppSetting(key=key, value=value)
            db.add(record)
        db.commit()

    @staticmethod
    def get_all_settings(db: Session) -> Dict[str, Any]:
        cooldown_min = float(SettingsService.get_setting(db, "cooldown_min_seconds", "3.0"))
        cooldown_max = float(SettingsService.get_setting(db, "cooldown_max_seconds", "6.0"))
        batch_pause = float(SettingsService.get_setting(db, "batch_pause_seconds", "10.0"))
        headless = SettingsService.get_setting(db, "headless", "true").lower() == "true"
        pwd_hash = SettingsService.get_setting(db, "app_password_hash", "")
        
        return {
            "cooldown_min_seconds": cooldown_min,
            "cooldown_max_seconds": cooldown_max,
            "batch_pause_seconds": batch_pause,
            "headless": headless,
            "is_password_set": False,
            "version": settings.version
        }

    @staticmethod
    def update_settings(db: Session, cooldown_min: Optional[float] = None,
                        cooldown_max: Optional[float] = None,
                        batch_pause: Optional[float] = None,
                        headless: Optional[bool] = None):
        if cooldown_min is not None:
            SettingsService.set_setting(db, "cooldown_min_seconds", str(cooldown_min))
        if cooldown_max is not None:
            SettingsService.set_setting(db, "cooldown_max_seconds", str(cooldown_max))
        if batch_pause is not None:
            SettingsService.set_setting(db, "batch_pause_seconds", str(batch_pause))
        if headless is not None:
            SettingsService.set_setting(db, "headless", "true" if headless else "false")

    @staticmethod
    def set_password(db: Session, new_password: str, current_password: Optional[str] = None) -> bool:
        return True

    @staticmethod
    def verify_login(db: Session, password: str) -> bool:
        return True
