"""
AllotmentCheck model for tracking each individual PAN allotment query.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class AllotmentCheck(Base):
    __tablename__ = "allotment_checks"

    id = Column(String(36), primary_key=True) # UUID string
    batch_id = Column(String(36), ForeignKey("check_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    pan_profile_id = Column(Integer, ForeignKey("pan_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    ipo_id = Column(Integer, ForeignKey("ipos.id", ondelete="CASCADE"), nullable=False, index=True)
    job_order = Column(Integer, default=0, nullable=False)
    
    # Fallback metadata
    registrar_id = Column(Integer, ForeignKey("registrars.id", ondelete="SET NULL"), nullable=True, index=True)
    server_attempted = Column(String(200), nullable=True)
    successful_server = Column(String(200), nullable=True)
    attempt_count = Column(Integer, default=1, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    # Classification: ALLOTTED, NOT_ALLOTTED, PENDING, MANUAL_VERIFICATION_REQUIRED, CHECK_FAILED, UNKNOWN, INTERRUPTED
    status = Column(String(40), default="PENDING", nullable=False, index=True)
    result_details = Column(Text, nullable=True) # JSON or sanitized summary
    error_category = Column(String(100), nullable=True)
    sanitized_error = Column(Text, nullable=True)
    source_url = Column(String(500), nullable=True)
    checked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    batch = relationship("CheckBatch", back_populates="checks")
    pan_profile = relationship("PanProfile", back_populates="checks")
    ipo = relationship("Ipo", back_populates="checks")
    registrar = relationship("Registrar")

