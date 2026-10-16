"""
History querying and CSV export router.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Response
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.check_schema import CheckItemResponse
from app.services.allotment_service import AllotmentService
from app.security import verify_session

router = APIRouter(prefix="/api/history", tags=["History"], dependencies=[Depends(verify_session)])

@router.get("", response_model=List[CheckItemResponse])
def get_history(
    ipo_id: Optional[int] = Query(None),
    registrar_id: Optional[int] = Query(None),
    pan_profile_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(100, le=500),
    db: Session = Depends(get_db)
):
    return AllotmentService.get_history(
        db,
        ipo_id=ipo_id,
        registrar_id=registrar_id,
        pan_profile_id=pan_profile_id,
        status=status,
        limit=limit
    )

@router.get("/export")
def export_history(
    ipo_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Export history results to CSV with masked PAN values."""
    csv_data = AllotmentService.export_history_csv(db, ipo_id=ipo_id, status=status)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ipo_allotment_history.csv"'}
    )

@router.delete("/{check_id}")
def delete_history_record(check_id: str, db: Session = Depends(get_db)):
    try:
        AllotmentService.delete_check_record(db, check_id)
        return {"success": True, "message": "History record deleted successfully."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
