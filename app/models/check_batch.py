"""
CheckBatch model for tracking a batch allotment verification run.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class CheckBatch(Base):
    __tablename__ = "check_batches"

    id = Column(String(36), primary_key=True) # UUID string
    ipo_id = Column(Integer, ForeignKey("ipos.id", ondelete="CASCADE"), nullable=False, index=True)
    registrar_id = Column(Integer, ForeignKey("registrars.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(30), default="PENDING", nullable=False) # PENDING, RUNNING, PAUSED, COMPLETED, CANCELLED, INTERRUPTED
    total_jobs = Column(Integer, default=0, nullable=False)
    completed_jobs = Column(Integer, default=0, nullable=False)
    failed_jobs = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    ipo = relationship("Ipo", back_populates="batches")
    registrar = relationship("Registrar", back_populates="batches")
    checks = relationship("AllotmentCheck", back_populates="batch", cascade="all, delete-orphan", order_by="AllotmentCheck.job_order")
