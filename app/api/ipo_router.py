"""
IPO listings and refresh API router.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.ipo_schema import IpoResponse, RefreshSummaryResponse
from app.services.ipo_service import IpoService, IpoRefreshLock
from app.services.settings_service import SettingsService
from app.security import verify_session

router = APIRouter(prefix="/api/ipos", tags=["IPOs"], dependencies=[Depends(verify_session)])

@router.get("", response_model=List[IpoResponse])
def list_ipos(
    search: Optional[str] = Query(None, description="Search IPO name"),
    registrar_id: Optional[int] = Query(None, description="Filter by registrar ID"),
    active_only: bool = Query(False, description="Filter active only"),
    db: Session = Depends(get_db)
):
    ipos = IpoService.get_ipos(db, search=search, registrar_id=registrar_id, active_only=active_only)
    results = []
    for ipo in ipos:
        results.append(IpoResponse(
            id=ipo.id,
            registrar_id=ipo.registrar_id,
            registrar_name=ipo.registrar.name if ipo.registrar else "Unknown",
            source_option_id=ipo.source_option_id,
            name=ipo.name,
            normalized_name=ipo.normalized_name,
            is_active=ipo.is_active,
            first_seen_at=ipo.first_seen_at,
            last_seen_at=ipo.last_seen_at,
            last_successful_refresh_at=ipo.last_successful_refresh_at
        ))
    return results

@router.post("/refresh", response_model=RefreshSummaryResponse)
def refresh_ipos(db: Session = Depends(get_db)):
    """Trigger an on-demand refresh of IPO listings from official registrars."""
    settings_dict = SettingsService.get_all_settings(db)
    headless = settings_dict.get("headless", True)
    try:
        summary = IpoService.refresh_ipo_list(db, headless=headless)
        return summary
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Refresh failed: {str(e)[:150]}")

@router.get("/refresh/status")
def refresh_status():
    return {"is_refreshing": IpoRefreshLock.is_active()}
