"""
Allotment check batch processing router.
Provides batch creation, status polling, pause, resume, and cancellation.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.check_schema import CheckCreateRequest, BatchResponse, BatchStatusResponse
from app.services.allotment_service import AllotmentService
from app.workers.job_worker import JobWorker
from app.security import verify_session

router = APIRouter(prefix="/api", tags=["Allotment Checks"], dependencies=[Depends(verify_session)])

@router.post("/checks", response_model=BatchResponse, status_code=status.HTTP_201_CREATED)
def start_batch(payload: CheckCreateRequest, db: Session = Depends(get_db)):
    try:
        batch = AllotmentService.create_batch(db, ipo_id=payload.ipo_id, pan_profile_ids=payload.pan_profile_ids)
        return BatchResponse(
            id=batch.id,
            ipo_id=batch.ipo_id,
            ipo_name=batch.ipo.name if batch.ipo else "Unknown",
            registrar_name=batch.registrar.name if batch.registrar else "Unknown",
            status=batch.status,
            total_jobs=batch.total_jobs,
            completed_jobs=batch.completed_jobs,
            failed_jobs=batch.failed_jobs,
            created_at=batch.created_at,
            started_at=batch.started_at,
            completed_at=batch.completed_at
        )
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.get("/batches", response_model=List[BatchResponse])
def list_batches(db: Session = Depends(get_db)):
    return AllotmentService.get_batches(db)

@router.get("/batches/{batch_id}", response_model=BatchStatusResponse)
def get_batch(batch_id: str, db: Session = Depends(get_db)):
    try:
        return AllotmentService.get_batch_status(db, batch_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

@router.post("/batches/{batch_id}/pause")
def pause_batch(batch_id: str):
    JobWorker.pause_batch(batch_id)
    return {"success": True, "message": "Batch pause signal sent."}

@router.post("/batches/{batch_id}/resume")
def resume_batch(batch_id: str):
    JobWorker.resume_batch(batch_id)
    return {"success": True, "message": "Batch resume signal sent."}

@router.post("/batches/{batch_id}/cancel")
def cancel_batch(batch_id: str):
    JobWorker.cancel_batch(batch_id)
    return {"success": True, "message": "Batch cancellation signal sent."}

@router.delete("/batches/{batch_id}")
def delete_batch(batch_id: str, db: Session = Depends(get_db)):
    try:
        AllotmentService.delete_batch(db, batch_id)
        return {"success": True, "message": "Batch deleted successfully."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
