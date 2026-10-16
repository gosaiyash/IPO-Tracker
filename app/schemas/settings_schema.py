"""
Pydantic schemas for application settings and authentication.
"""
from typing import Optional
from pydantic import BaseModel, Field

class SettingsResponse(BaseModel):
    cooldown_min_seconds: float
    cooldown_max_seconds: float
    batch_pause_seconds: float
    headless: bool
    is_password_set: bool
    version: str

class SettingsUpdateRequest(BaseModel):
    cooldown_min_seconds: Optional[float] = Field(None, ge=1.0, le=60.0)
    cooldown_max_seconds: Optional[float] = Field(None, ge=1.0, le=120.0)
    batch_pause_seconds: Optional[float] = Field(None, ge=1.0, le=300.0)
    headless: Optional[bool] = None

class PasswordSetupRequest(BaseModel):
    password: str = Field(..., min_length=6, max_length=100)
    current_password: Optional[str] = None

class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1)

class LoginResponse(BaseModel):
    success: bool
    token: str
    message: str
