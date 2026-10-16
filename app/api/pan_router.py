"""
PAN Profile management API router.
Enforces authentication and strict masked PAN output.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.pan_schema import PanCreate, PanUpdate, PanResponse, PanDetailResponse
from app.services.pan_service import PanService
from app.security import verify_session

router = APIRouter(prefix="/api/pans", tags=["PAN Profiles"], dependencies=[Depends(verify_session)])

@router.get("", response_model=List[PanResponse])
def list_pans(
    search: Optional[str] = Query(None, description="Search profile name or masked PAN"),
    active_only: bool = Query(False, description="Filter only active profiles"),
    db: Session = Depends(get_db)
):
    return PanService.get_profiles(db, search=search, active_only=active_only)

@router.get("/{profile_id}", response_model=PanDetailResponse)
def get_pan_detail(profile_id: int, db: Session = Depends(get_db)):
    profile = PanService.get_profile_by_id(db, profile_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PAN Profile not found.")
    decrypted_pan = PanService.get_decrypted_pan(profile)
    return PanDetailResponse(
        id=profile.id,
        display_name=profile.display_name,
        masked_pan=profile.masked_pan,
        pan=decrypted_pan,
        is_active=profile.is_active,
        created_at=profile.created_at,
        updated_at=profile.updated_at
    )


@router.post("", response_model=PanResponse, status_code=status.HTTP_201_CREATED)
def create_pan(payload: PanCreate, db: Session = Depends(get_db)):
    try:
        profile = PanService.create_pan_profile(db, pan=payload.pan, display_name=payload.display_name)
        return profile
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.patch("/{profile_id}", response_model=PanResponse)
def update_pan(profile_id: int, payload: PanUpdate, db: Session = Depends(get_db)):
    try:
        profile = PanService.update_profile(
            db,
            profile_id=profile_id,
            display_name=payload.display_name,
            pan=payload.pan,
            is_active=payload.is_active
        )
        return profile
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg)

@router.delete("/{profile_id}")
def delete_pan(profile_id: int, db: Session = Depends(get_db)):
    try:
        PanService.delete_profile(db, profile_id)
        return {"success": True, "message": "PAN profile deleted successfully."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
