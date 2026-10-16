"""
Registrar model representing supported IPO registrar entities.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class Registrar(Base):
    __tablename__ = "registrars"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(50), unique=True, index=True, nullable=False)
    base_url = Column(String(500), nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    last_refresh_at = Column(DateTime, nullable=True)
    last_refresh_status = Column(String(50), nullable=True) # SUCCESS, FAILED, PARTIAL
    last_refresh_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    ipos = relationship("Ipo", back_populates="registrar", cascade="all, delete-orphan")
    batches = relationship("CheckBatch", back_populates="registrar")
