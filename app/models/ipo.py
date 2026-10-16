"""
IPO model representing an issue discovered from an official registrar.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class Ipo(Base):
    __tablename__ = "ipos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    registrar_id = Column(Integer, ForeignKey("registrars.id", ondelete="CASCADE"), nullable=False, index=True)
    source_option_id = Column(String(200), nullable=False)
    name = Column(String(300), nullable=False)
    normalized_name = Column(String(300), index=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    first_seen_at = Column(DateTime, default=utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=utcnow, nullable=False)
    last_successful_refresh_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("registrar_id", "source_option_id", name="uq_registrar_source_option"),
    )

    registrar = relationship("Registrar", back_populates="ipos")
    batches = relationship("CheckBatch", back_populates="ipo")
    checks = relationship("AllotmentCheck", back_populates="ipo")
