"""
Pydantic schemas for PAN Profile operations.
"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.services.encryption_service import PAN_REGEX

class PanCreate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=100)
    pan: str = Field(..., min_length=10, max_length=10)

    @field_validator("pan")
    def validate_pan_format(cls, v: str) -> str:
        norm = v.strip().upper()
        if not PAN_REGEX.match(norm):
            raise ValueError("PAN must match valid Indian PAN format (5 letters, 4 numbers, 1 letter, e.g. ABCDE1234F).")
        return norm

class PanUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = None

class PanResponse(BaseModel):
    id: int
    display_name: Optional[str] = None
    masked_pan: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
