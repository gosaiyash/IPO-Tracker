"""
Pydantic schemas for IPO entities and list refresh.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from pydantic import BaseModel, field_serializer

def serialize_utc_datetime(v: Optional[datetime]) -> Optional[str]:
    if v is None:
        return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.isoformat()

class IpoResponse(BaseModel):
    id: int
    registrar_id: int
    registrar_name: str
    source_option_id: str
    name: str
    normalized_name: str
    is_active: bool
    first_seen_at: datetime
    last_seen_at: datetime
    last_successful_refresh_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @field_serializer("first_seen_at", "last_seen_at", "last_successful_refresh_at", check_fields=False)
    def serialize_dates(self, v: Optional[datetime]) -> Optional[str]:
        return serialize_utc_datetime(v)

class RegistrarSummary(BaseModel):
    name: str
    slug: str
    last_refresh_at: Optional[datetime] = None
    last_refresh_status: Optional[str] = None
    discovered_count: int = 0
    new_count: int = 0
    stale_count: int = 0
    error: Optional[str] = None

    @field_serializer("last_refresh_at", check_fields=False)
    def serialize_dates(self, v: Optional[datetime]) -> Optional[str]:
        return serialize_utc_datetime(v)

class RefreshSummaryResponse(BaseModel):
    status: str # SUCCESS, PARTIAL, FAILED
    message: str
    refreshed_at: datetime
    registrars: List[RegistrarSummary]

    @field_serializer("refreshed_at", check_fields=False)
    def serialize_dates(self, v: Optional[datetime]) -> Optional[str]:
        return serialize_utc_datetime(v)
