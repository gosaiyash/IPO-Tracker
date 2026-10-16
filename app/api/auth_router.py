"""
Authentication and local session management router.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.settings_schema import LoginRequest, LoginResponse, PasswordSetupRequest
from app.services.settings_service import SettingsService
from app.security import session_store, verify_session

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    token = session_store.create_session()
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=False
    )
    return LoginResponse(success=True, token=token, message="Authentication successful.")

@router.post("/setup-password")
def setup_password(payload: PasswordSetupRequest, db: Session = Depends(get_db)):
    return {"success": True, "message": "Password not required."}

@router.post("/logout")
def logout(request: Request, response: Response):
    response.delete_cookie("session_token")
    return {"success": True, "message": "Logged out successfully."}

@router.get("/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    return {
        "is_password_set": False,
        "is_authenticated": True
    }
