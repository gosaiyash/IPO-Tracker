"""
PAN Profile model for storing encrypted PAN records.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class PanProfile(Base):
    __tablename__ = "pan_profiles"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    display_name = Column(String(100), nullable=True)
    encrypted_pan = Column(String(500), nullable=False)
    encryption_version = Column(String(10), default="v1", nullable=False)
    pan_fingerprint = Column(String(64), unique=True, index=True, nullable=False)
    masked_pan = Column(String(20), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    checks = relationship("AllotmentCheck", back_populates="pan_profile", cascade="all, delete-orphan")
