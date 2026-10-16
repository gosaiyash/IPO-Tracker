"""
Sequential Playwright Worker for Allotment Check Batches.
Enforces:
- Single active batch at a time
- Sequential job execution with configurable cooldown delays
- Batch pause, resume, and cancellation
- Recovery from application restart (marks orphaned running jobs as INTERRUPTED)
- No duplicate submissions
- Safe Playwright resource cleanup
"""
import time
import random
import threading
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.check_batch import CheckBatch
from app.models.allotment_check import AllotmentCheck
from app.models.pan_profile import PanProfile
from app.models.registrar import Registrar
from app.models.ipo import Ipo
from app.automation.browser_manager import BrowserManager
from app.automation.kfin_adapter import KFinRegistrarAdapter
from app.automation.mufg_adapter import MufgIntimeRegistrarAdapter
from app.automation.bigshare_adapter import BigshareRegistrarAdapter
from app.automation.base_adapter import AllotmentStatus, AllotmentResult
from app.services.pan_service import PanService
from app.services.settings_service import SettingsService

class WorkerState:
    _lock = threading.Lock()
    active_batch_id: Optional[str] = None
    is_paused: bool = False
    is_cancelled: bool = False
    current_check_id: Optional[str] = None
    worker_thread: Optional[threading.Thread] = None

class JobWorker:
    @classmethod
    def recover_interrupted_batches(cls):
        """Called on application startup: marks any lingering RUNNING batches as INTERRUPTED."""
        db = SessionLocal()
        try:
            running_batches = db.query(CheckBatch).filter(
                CheckBatch.status.in_(["RUNNING", "PENDING"])
            ).all()
            for b in running_batches:
                b.status = "INTERRUPTED"
                b.completed_at = datetime.now(timezone.utc)
                
            running_checks = db.query(AllotmentCheck).filter(
                AllotmentCheck.status.in_(["RUNNING", "PENDING"])
            ).all()
            for c in running_checks:
                c.status = "INTERRUPTED"
                c.sanitized_error = "Execution was interrupted by application shutdown/restart."
            db.commit()
        finally:
            db.close()

    @classmethod
    def start_batch(cls, batch_id: str):
        """Start executing a batch in a background worker thread."""
        with WorkerState._lock:
            if WorkerState.active_batch_id is not None:
                raise RuntimeError("Another allotment batch is already in progress.")
            WorkerState.active_batch_id = batch_id
            WorkerState.is_paused = False
            WorkerState.is_cancelled = False
            WorkerState.current_check_id = None
            
            thread = threading.Thread(target=cls._run_worker, args=(batch_id,), daemon=True)
            WorkerState.worker_thread = thread
            thread.start()

    @classmethod
    def pause_batch(cls, batch_id: str):
        with WorkerState._lock:
            if WorkerState.active_batch_id == batch_id:
                WorkerState.is_paused = True

    @classmethod
    def resume_batch(cls, batch_id: str):
        with WorkerState._lock:
            if WorkerState.active_batch_id == batch_id:
                WorkerState.is_paused = False

    @classmethod
    def cancel_batch(cls, batch_id: str):
        with WorkerState._lock:
            if WorkerState.active_batch_id == batch_id:
                WorkerState.is_cancelled = True

    @classmethod
    def get_status(cls, batch_id: str) -> dict:
        with WorkerState._lock:
            return {
                "active_batch_id": WorkerState.active_batch_id,
                "is_current": WorkerState.active_batch_id == batch_id,
                "is_paused": WorkerState.is_paused,
                "is_cancelled": WorkerState.is_cancelled,
                "current_check_id": WorkerState.current_check_id
            }

    @classmethod
    def _run_worker(cls, batch_id: str):
        db = SessionLocal()
        browser_manager: Optional[BrowserManager] = None
        try:
            batch = db.query(CheckBatch).filter(CheckBatch.id == batch_id).first()
            if not batch:
                return

            if batch.status == "CANCELLED":
                # Already cancelled before worker started
                remaining = db.query(AllotmentCheck).filter(
                    AllotmentCheck.batch_id == batch_id,
                    AllotmentCheck.status == "PENDING"
                ).all()
                for r in remaining:
                    r.status = "CANCELLED"
                db.commit()
                return

            batch.status = "RUNNING"
            batch.started_at = datetime.now(timezone.utc)
            db.commit()

            # Retrieve settings
            settings_dict = SettingsService.get_all_settings(db)
            cooldown_min = settings_dict["cooldown_min_seconds"]
            cooldown_max = settings_dict["cooldown_max_seconds"]
            headless = settings_dict["headless"]

            ipo = db.query(Ipo).filter(Ipo.id == batch.ipo_id).first()
            registrar = db.query(Registrar).filter(Registrar.id == batch.registrar_id).first()

            if not ipo or not registrar:
                batch.status = "CHECK_FAILED"
                db.commit()
                return

            # Instantiate registrar adapter
            if registrar.slug == "kfin":
                adapter = KFinRegistrarAdapter()
            elif registrar.slug == "mufg":
                adapter = MufgIntimeRegistrarAdapter()
            elif registrar.slug == "bigshare":
                adapter = BigshareRegistrarAdapter()
            else:
                batch.status = "CHECK_FAILED"
                db.commit()
                return

            # Start browser
            browser_manager = BrowserManager(headless=headless)
            browser_manager.start()

            # Process checks sequentially
            checks = db.query(AllotmentCheck).filter(
                AllotmentCheck.batch_id == batch_id
            ).order_by(AllotmentCheck.job_order.asc()).all()

            for check in checks:
                # Check for cancellation
                with WorkerState._lock:
                    cancelled = WorkerState.is_cancelled
                if cancelled or batch.status == "CANCELLED":
                    batch.status = "CANCELLED"
                    batch.completed_at = datetime.now(timezone.utc)
                    # Mark remaining checks as CANCELLED
                    remaining = db.query(AllotmentCheck).filter(
                        AllotmentCheck.batch_id == batch_id,
                        AllotmentCheck.status == "PENDING"
                    ).all()
                    for r in remaining:
                        r.status = "CANCELLED"
                    db.commit()
                    break

                # Handle pause
                while True:
                    with WorkerState._lock:
                        if not WorkerState.is_paused or WorkerState.is_cancelled:
                            break
                    time.sleep(1.0)

                with WorkerState._lock:
                    if WorkerState.is_cancelled:
                        break
                    WorkerState.current_check_id = check.id

                # Execute check
                check.status = "RUNNING"
                check.started_at = datetime.now(timezone.utc)
                check.registrar_id = registrar.id
                db.commit()

                profile = db.query(PanProfile).filter(PanProfile.id == check.pan_profile_id).first()
                if not profile:
                    check.status = AllotmentStatus.CHECK_FAILED
                    check.sanitized_error = "Associated PAN profile no longer exists."
                    check.completed_at = datetime.now(timezone.utc)
                    check.checked_at = check.completed_at
                    batch.failed_jobs += 1
                    db.commit()
                    continue

                # Decrypt PAN strictly in-memory for this check
                try:
                    plaintext_pan = PanService.get_decrypted_pan(profile)
                except Exception as e:
                    check.status = AllotmentStatus.CHECK_FAILED
                    check.sanitized_error = "Failed to decrypt PAN profile key."
                    check.completed_at = datetime.now(timezone.utc)
                    check.checked_at = check.completed_at
                    batch.failed_jobs += 1
                    db.commit()
                    continue

                # Bigshare handles its 3-server fallback sequence internally.
                # For KFin/MUFG, retry UNKNOWN up to 2 times (total 3 attempts).
                max_retries = 0 if registrar.slug == "bigshare" else 2
                attempt = 0
                final_result: Optional[AllotmentResult] = None

                while attempt <= max_retries:
                    with WorkerState._lock:
                        if WorkerState.is_cancelled:
                            break

                    attempt += 1
                    context = browser_manager.new_context()
                    page = context.new_page()
                    try:
                        result: AllotmentResult = adapter.check_allotment(
                            page=page,
                            source_option_id=ipo.source_option_id,
                            pan=plaintext_pan
                        )
                        final_result = result

                        # If definitive status reached, stop retrying immediately
                        if result.status in (AllotmentStatus.ALLOTTED, AllotmentStatus.NOT_ALLOTTED, AllotmentStatus.MANUAL_VERIFICATION_REQUIRED):
                            break

                        # If UNKNOWN and retries remain, update details and pause before retry
                        if result.status == AllotmentStatus.UNKNOWN and attempt <= max_retries:
                            check.result_details = f"Attempt {attempt} returned UNKNOWN. Retrying ({attempt}/{max_retries})..."
                            db.commit()
                            time.sleep(3.0)

                    except Exception as e:
                        final_result = AllotmentResult(
                            status=AllotmentStatus.UNKNOWN,
                            error_category="AUTOMATION_EXCEPTION",
                            sanitized_error=f"Attempt {attempt} exception: {str(e)[:100]}",
                            source_url=registrar.base_url
                        )
                        if attempt <= max_retries:
                            check.result_details = f"Attempt {attempt} error. Retrying ({attempt}/{max_retries})..."
                            db.commit()
                            time.sleep(3.0)
                    finally:
                        try:
                            page.close()
                            context.close()
                        except Exception:
                            pass

                if not final_result:
                    final_result = AllotmentResult(
                        status=AllotmentStatus.UNKNOWN,
                        error_category="CANCELLED_OR_UNKNOWN",
                        sanitized_error="Check ended without definitive result.",
                        source_url=registrar.base_url
                    )

                check.status = final_result.status
                check.completed_at = datetime.now(timezone.utc)
                check.checked_at = check.completed_at
                check.server_attempted = final_result.server_attempted or registrar.name
                check.successful_server = final_result.successful_server or (registrar.base_url if final_result.status in (AllotmentStatus.ALLOTTED, AllotmentStatus.NOT_ALLOTTED) else None)
                check.attempt_count = final_result.attempt_count or attempt
                check.error_category = final_result.error_category
                check.sanitized_error = final_result.sanitized_error
                check.source_url = final_result.source_url or registrar.base_url

                if final_result.status == AllotmentStatus.UNKNOWN and attempt > 1:
                    base_msg = final_result.result_details or final_result.sanitized_error or "Unknown response from registrar"
                    check.result_details = f"{base_msg} (Retried {attempt-1} time{'s' if attempt > 2 else ''})"
                else:
                    check.result_details = final_result.result_details

                if final_result.status == AllotmentStatus.CHECK_FAILED:
                    batch.failed_jobs += 1
                else:
                    batch.completed_jobs += 1

                # Clean plaintext PAN from memory
                del plaintext_pan
                db.commit()

                # Cooldown between sequential checks
                cooldown_delay = random.uniform(cooldown_min, cooldown_max)
                time.sleep(cooldown_delay)

            # Finalize batch status
            if batch.status == "RUNNING":
                batch.status = "COMPLETED"
                batch.completed_at = datetime.now(timezone.utc)
                db.commit()

        except Exception as e:
            try:
                batch = db.query(CheckBatch).filter(CheckBatch.id == batch_id).first()
                if batch and batch.status == "RUNNING":
                    batch.status = "CHECK_FAILED"
                    batch.completed_at = datetime.now(timezone.utc)
                    db.commit()
            except Exception:
                pass
        finally:
            if browser_manager:
                browser_manager.close()
            with WorkerState._lock:
                WorkerState.active_batch_id = None
                WorkerState.is_paused = False
                WorkerState.is_cancelled = False
                WorkerState.current_check_id = None
            db.close()
