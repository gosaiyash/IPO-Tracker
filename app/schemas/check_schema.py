"""
Pydantic schemas for Allotment Check Batches and Jobs.
"""
from typing import Optional, List, Any
from datetime import datetime, timezone
from pydantic import BaseModel, Field, field_serializer

def serialize_utc_datetime(v: Optional[datetime]) -> Optional[str]:
    if v is None:
        return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.isoformat()

class CheckCreateRequest(BaseModel):
    ipo_id: int
    pan_profile_ids: List[int] = Field(..., min_length=1)

class CheckItemResponse(BaseModel):
    id: str
    batch_id: str
    pan_profile_id: int
    profile_name: Optional[str] = None
    masked_pan: str
    ipo_id: int
    ipo_name: str
    registrar_name: str
    job_order: int
    status: str
    result_details: Optional[str] = None
    error_category: Optional[str] = None
    sanitized_error: Optional[str] = None
    source_url: Optional[str] = None
    server_attempted: Optional[str] = None
    successful_server: Optional[str] = None
    attempt_count: int = 1
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    checked_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("checked_at", "created_at", "started_at", "completed_at", check_fields=False)
    def serialize_dates(self, v: Optional[datetime]) -> Optional[str]:
        return serialize_utc_datetime(v)

class BatchResponse(BaseModel):
    id: str
    ipo_id: int
    ipo_name: str
    registrar_name: str
    status: str
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    checks: Optional[List[CheckItemResponse]] = None

    model_config = {"from_attributes": True}

    @field_serializer("created_at", "started_at", "completed_at", check_fields=False)
    def serialize_dates(self, v: Optional[datetime]) -> Optional[str]:
        return serialize_utc_datetime(v)

class BatchStatusResponse(BaseModel):
    id: str
    status: str
    ipo_name: str
    registrar_name: str
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    remaining_jobs: int
    current_masked_pan: Optional[str] = None
    current_job_status: Optional[str] = None
    elapsed_seconds: Optional[float] = None
    checks: List[CheckItemResponse]
