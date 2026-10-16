"""
AppSetting model for persistent application-wide preferences.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
