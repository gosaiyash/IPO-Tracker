"""
Allotment Service for batch creation, progress monitoring,
historical results querying, and masked CSV export.
"""
import io
import csv
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.check_batch import CheckBatch
from app.models.allotment_check import AllotmentCheck
from app.models.pan_profile import PanProfile
from app.models.ipo import Ipo
from app.models.registrar import Registrar
from app.workers.job_worker import JobWorker, WorkerState
from app.schemas.check_schema import BatchStatusResponse, CheckItemResponse, BatchResponse

class AllotmentService:
    @staticmethod
    def create_batch(db: Session, ipo_id: int, pan_profile_ids: List[int]) -> CheckBatch:
        """Create a new allotment check batch with persistent sequential jobs."""
        if WorkerState.active_batch_id is not None:
            raise RuntimeError("Another allotment batch is currently running. Please wait for it to finish.")

        ipo = db.query(Ipo).filter(Ipo.id == ipo_id).first()
        if not ipo:
            raise ValueError("Selected IPO was not found.")

        # Filter enabled profiles
        profiles = db.query(PanProfile).filter(
            PanProfile.id.in_(pan_profile_ids),
            PanProfile.is_active == True
        ).all()

        if not profiles:
            raise ValueError("No active PAN profiles selected for this allotment check.")

        batch_id = str(uuid.uuid4())
        batch = CheckBatch(
            id=batch_id,
            ipo_id=ipo.id,
            registrar_id=ipo.registrar_id,
            status="PENDING",
            total_jobs=len(profiles),
            completed_jobs=0,
            failed_jobs=0,
            created_at=datetime.now(timezone.utc)
        )
        db.add(batch)

        # Create persistent checks in order
        for order, profile in enumerate(profiles):
            check_id = str(uuid.uuid4())
            check = AllotmentCheck(
                id=check_id,
                batch_id=batch_id,
                pan_profile_id=profile.id,
                ipo_id=ipo.id,
                registrar_id=ipo.registrar_id,
                job_order=order,
                status="PENDING",
                created_at=datetime.now(timezone.utc)
            )
            db.add(check)

        db.commit()
        db.refresh(batch)

        # Launch background worker
        JobWorker.start_batch(batch_id)
        return batch

    @staticmethod
    def get_batch_status(db: Session, batch_id: str) -> BatchStatusResponse:
        batch = db.query(CheckBatch).filter(CheckBatch.id == batch_id).first()
        if not batch:
            raise ValueError("Batch not found.")

        checks = db.query(AllotmentCheck).filter(
            AllotmentCheck.batch_id == batch_id
        ).order_by(AllotmentCheck.job_order.asc()).all()

        check_responses: List[CheckItemResponse] = []
        current_masked_pan = None
        current_job_status = None

        for c in checks:
            profile = c.pan_profile
            ipo = c.ipo
            reg = c.batch.registrar
            item = CheckItemResponse(
                id=c.id,
                batch_id=c.batch_id,
                pan_profile_id=c.pan_profile_id,
                profile_name=profile.display_name if profile else None,
                masked_pan=profile.masked_pan if profile else "••••••••••",
                ipo_id=c.ipo_id,
                ipo_name=ipo.name if ipo else "Unknown",
                registrar_name=reg.name if reg else "Unknown",
                job_order=c.job_order,
                status=c.status,
                result_details=c.result_details,
                error_category=c.error_category,
                sanitized_error=c.sanitized_error,
                source_url=c.source_url,
                server_attempted=c.server_attempted,
                successful_server=c.successful_server,
                attempt_count=c.attempt_count or 1,
                started_at=c.started_at,
                completed_at=c.completed_at,
                checked_at=c.checked_at,
                created_at=c.created_at
            )
            check_responses.append(item)
            if c.status == "RUNNING":
                current_masked_pan = item.masked_pan
                current_job_status = "Checking registrar..."

        remaining = batch.total_jobs - (batch.completed_jobs + batch.failed_jobs)
        elapsed = None
        if batch.started_at:
            started = batch.started_at.replace(tzinfo=None) if batch.started_at.tzinfo else batch.started_at
            if batch.completed_at:
                ended = batch.completed_at.replace(tzinfo=None) if batch.completed_at.tzinfo else batch.completed_at
            else:
                ended = datetime.now(timezone.utc).replace(tzinfo=None)
            elapsed = round(max(0.0, (ended - started).total_seconds()), 1)

        return BatchStatusResponse(
            id=batch.id,
            status=batch.status,
            ipo_name=batch.ipo.name if batch.ipo else "Unknown",
            registrar_name=batch.registrar.name if batch.registrar else "Unknown",
            total_jobs=batch.total_jobs,
            completed_jobs=batch.completed_jobs,
            failed_jobs=batch.failed_jobs,
            remaining_jobs=max(0, remaining),
            current_masked_pan=current_masked_pan,
            current_job_status=current_job_status,
            elapsed_seconds=elapsed,
            checks=check_responses
        )

    @staticmethod
    def get_batches(db: Session, limit: int = 50) -> List[BatchResponse]:
        batches = db.query(CheckBatch).order_by(CheckBatch.created_at.desc()).limit(limit).all()
        result = []
        for b in batches:
            result.append(BatchResponse(
                id=b.id,
                ipo_id=b.ipo_id,
                ipo_name=b.ipo.name if b.ipo else "Unknown",
                registrar_name=b.registrar.name if b.registrar else "Unknown",
                status=b.status,
                total_jobs=b.total_jobs,
                completed_jobs=b.completed_jobs,
                failed_jobs=b.failed_jobs,
                created_at=b.created_at,
                started_at=b.started_at,
                completed_at=b.completed_at
            ))
        return result

    @staticmethod
    def get_history(db: Session, ipo_id: Optional[int] = None,
                    registrar_id: Optional[int] = None,
                    pan_profile_id: Optional[int] = None,
                    status: Optional[str] = None,
                    limit: int = 100) -> List[CheckItemResponse]:
        query = (
            db.query(AllotmentCheck)
            .join(CheckBatch, AllotmentCheck.batch_id == CheckBatch.id)
            .join(Ipo, AllotmentCheck.ipo_id == Ipo.id)
            .join(PanProfile, AllotmentCheck.pan_profile_id == PanProfile.id)
            .join(Registrar, CheckBatch.registrar_id == Registrar.id)
        )

        if ipo_id:
            query = query.filter(AllotmentCheck.ipo_id == ipo_id)
        if registrar_id:
            query = query.filter(CheckBatch.registrar_id == registrar_id)
        if pan_profile_id:
            query = query.filter(AllotmentCheck.pan_profile_id == pan_profile_id)
        if status:
            query = query.filter(AllotmentCheck.status == status.upper())

        checks = query.order_by(AllotmentCheck.created_at.desc()).limit(limit).all()

        results = []
        for c in checks:
            results.append(CheckItemResponse(
                id=c.id,
                batch_id=c.batch_id,
                pan_profile_id=c.pan_profile_id,
                profile_name=c.pan_profile.display_name if c.pan_profile else None,
                masked_pan=c.pan_profile.masked_pan if c.pan_profile else "••••••••••",
                ipo_id=c.ipo_id,
                ipo_name=c.ipo.name if c.ipo else "Unknown",
                registrar_name=c.batch.registrar.name if c.batch and c.batch.registrar else "Unknown",
                job_order=c.job_order,
                status=c.status,
                result_details=c.result_details,
                error_category=c.error_category,
                sanitized_error=c.sanitized_error,
                source_url=c.source_url,
                server_attempted=c.server_attempted,
                successful_server=c.successful_server,
                attempt_count=c.attempt_count or 1,
                started_at=c.started_at,
                completed_at=c.completed_at,
                checked_at=c.checked_at,
                created_at=c.created_at
            ))
        return results

    @staticmethod
    def export_history_csv(db: Session, ipo_id: Optional[int] = None,
                           status: Optional[str] = None) -> str:
        """Export history with strictly masked PAN values."""
        records = AllotmentService.get_history(db, ipo_id=ipo_id, status=status, limit=1000)
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Checked At", "IPO Name", "Registrar", "Server Used", "Profile Name",
            "Masked PAN", "Status", "Result Details", "Error Category"
        ])
        for r in records:
            writer.writerow([
                r.checked_at.strftime("%Y-%m-%d %H:%M:%S") if r.checked_at else r.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                r.ipo_name,
                r.registrar_name,
                r.successful_server or r.source_url or "",
                r.profile_name or "Unnamed",
                r.masked_pan,
                r.status,
                r.result_details or "",
                r.error_category or ""
            ])
        return output.getvalue()

    @staticmethod
    def delete_check_record(db: Session, check_id: str) -> bool:
        c = db.query(AllotmentCheck).filter(AllotmentCheck.id == check_id).first()
        if not c:
            raise ValueError("Record not found.")
        db.delete(c)
        db.commit()
        return True

    @staticmethod
    def delete_batch(db: Session, batch_id: str) -> bool:
        b = db.query(CheckBatch).filter(CheckBatch.id == batch_id).first()
        if not b:
            raise ValueError("Batch not found.")
        db.delete(b)
        db.commit()
        return True
