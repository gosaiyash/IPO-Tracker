"""
Pydantic schemas for IPO entities and list refresh.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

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

class RegistrarSummary(BaseModel):
    name: str
    slug: str
    last_refresh_at: Optional[datetime] = None
    last_refresh_status: Optional[str] = None
    discovered_count: int = 0
    new_count: int = 0
    stale_count: int = 0
    error: Optional[str] = None

class RefreshSummaryResponse(BaseModel):
    status: str # SUCCESS, PARTIAL, FAILED
    message: str
    refreshed_at: datetime
    registrars: List[RegistrarSummary]
