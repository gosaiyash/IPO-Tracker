"""
Unit tests for sequential batch worker and restart recovery policy.
"""
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models.check_batch import CheckBatch
from app.models.allotment_check import AllotmentCheck
from app.models.pan_profile import PanProfile
from app.models.ipo import Ipo
from app.models.registrar import Registrar
from app.workers.job_worker import JobWorker

def test_interrupted_recovery_on_startup():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Create dummy registrar, ipo, pan
    reg = Registrar(name="KFin", slug="kfin", base_url="https://example.com")
    session.add(reg)
    session.commit()

    ipo = Ipo(registrar_id=reg.id, source_option_id="1", name="Test IPO", normalized_name="TEST IPO")
    pan = PanProfile(encrypted_pan="v1:a:b", encryption_version="v1", pan_fingerprint="fp1", masked_pan="ABCDE••••F")
    session.add_all([ipo, pan])
    session.commit()

    # Create a batch and check in RUNNING state (as if power cut occurred)
    batch = CheckBatch(id="batch-uuid-1", ipo_id=ipo.id, registrar_id=reg.id, status="RUNNING", total_jobs=1)
    check = AllotmentCheck(id="check-uuid-1", batch_id="batch-uuid-1", pan_profile_id=pan.id, ipo_id=ipo.id, status="RUNNING")
    session.add_all([batch, check])
    session.commit()
    session.close()

    # Mock SessionLocal in JobWorker
    with pytest_mock_session(Session):
        JobWorker.recover_interrupted_batches()

    verify_session = Session()
    updated_batch = verify_session.query(CheckBatch).filter(CheckBatch.id == "batch-uuid-1").first()
    updated_check = verify_session.query(AllotmentCheck).filter(AllotmentCheck.id == "check-uuid-1").first()

    assert updated_batch.status == "INTERRUPTED"
    assert updated_check.status == "INTERRUPTED"
    assert "interrupted by application shutdown/restart" in updated_check.sanitized_error
    verify_session.close()

def test_unknown_result_retries_and_succeeds():
    """Verify that when an UNKNOWN result is returned, the worker retries up to 2 times."""
    from unittest.mock import MagicMock, patch
    from app.automation.base_adapter import AllotmentResult, AllotmentStatus
    
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    reg = Registrar(name="KFin", slug="kfin", base_url="https://example.com")
    session.add(reg)
    session.commit()

    ipo = Ipo(registrar_id=reg.id, source_option_id="1", name="Test IPO", normalized_name="TEST IPO")
    pan = PanProfile(encrypted_pan="v1:a:b", encryption_version="v1", pan_fingerprint="fp1", masked_pan="ABCDE••••F")
    session.add_all([ipo, pan])
    session.commit()

    batch = CheckBatch(id="batch-retry-1", ipo_id=ipo.id, registrar_id=reg.id, status="PENDING", total_jobs=1)
    check = AllotmentCheck(id="check-retry-1", batch_id="batch-retry-1", pan_profile_id=pan.id, ipo_id=ipo.id, status="PENDING", job_order=1)
    session.add_all([batch, check])
    session.commit()
    session.close()

    mock_adapter = MagicMock()
    # First attempt: UNKNOWN, Second attempt: ALLOTTED
    mock_adapter.check_allotment.side_effect = [
        AllotmentResult(status=AllotmentStatus.UNKNOWN, sanitized_error="Temporary glitch"),
        AllotmentResult(status=AllotmentStatus.ALLOTTED, result_details="150 Shares Allotted")
    ]

    mock_browser_mgr = MagicMock()
    mock_browser_mgr.new_context.return_value = MagicMock()

    with pytest_mock_session(Session), \
         patch("app.workers.job_worker.KFinRegistrarAdapter", return_value=mock_adapter), \
         patch("app.workers.job_worker.BrowserManager", return_value=mock_browser_mgr), \
         patch("app.workers.job_worker.PanService.get_decrypted_pan", return_value="ABCDE1234F"), \
         patch("time.sleep", return_value=None):
        JobWorker._run_worker("batch-retry-1")

    verify_session = Session()
    final_check = verify_session.query(AllotmentCheck).filter(AllotmentCheck.id == "check-retry-1").first()
    assert final_check.status == AllotmentStatus.ALLOTTED
    assert final_check.result_details == "150 Shares Allotted"
    assert mock_adapter.check_allotment.call_count == 2
    verify_session.close()

def test_unknown_result_exhausts_2_retries_and_moves_on():
    """Verify that when UNKNOWN persists, worker stops after 2 retries (3 attempts total)."""
    from unittest.mock import MagicMock, patch
    from app.automation.base_adapter import AllotmentResult, AllotmentStatus
    
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    reg = Registrar(name="KFin", slug="kfin", base_url="https://example.com")
    session.add(reg)
    session.commit()

    ipo = Ipo(registrar_id=reg.id, source_option_id="1", name="Test IPO", normalized_name="TEST IPO")
    pan = PanProfile(encrypted_pan="v1:a:b", encryption_version="v1", pan_fingerprint="fp1", masked_pan="ABCDE••••F")
    session.add_all([ipo, pan])
    session.commit()

    batch = CheckBatch(id="batch-retry-2", ipo_id=ipo.id, registrar_id=reg.id, status="PENDING", total_jobs=1)
    check = AllotmentCheck(id="check-retry-2", batch_id="batch-retry-2", pan_profile_id=pan.id, ipo_id=ipo.id, status="PENDING", job_order=1)
    session.add_all([batch, check])
    session.commit()
    session.close()

    mock_adapter = MagicMock()
    # All 3 attempts return UNKNOWN
    mock_adapter.check_allotment.return_value = AllotmentResult(status=AllotmentStatus.UNKNOWN, sanitized_error="Registrar timed out")

    mock_browser_mgr = MagicMock()
    mock_browser_mgr.new_context.return_value = MagicMock()

    with pytest_mock_session(Session), \
         patch("app.workers.job_worker.KFinRegistrarAdapter", return_value=mock_adapter), \
         patch("app.workers.job_worker.BrowserManager", return_value=mock_browser_mgr), \
         patch("app.workers.job_worker.PanService.get_decrypted_pan", return_value="ABCDE1234F"), \
         patch("time.sleep", return_value=None):
        JobWorker._run_worker("batch-retry-2")

    verify_session = Session()
    final_check = verify_session.query(AllotmentCheck).filter(AllotmentCheck.id == "check-retry-2").first()
    assert final_check.status == AllotmentStatus.UNKNOWN
    assert "Retried 2 times" in final_check.result_details
    assert mock_adapter.check_allotment.call_count == 3
    verify_session.close()

class pytest_mock_session:
    def __init__(self, session_maker):
        self.session_maker = session_maker
    def __enter__(self):
        import app.workers.job_worker as jw
        self.orig = jw.SessionLocal
        jw.SessionLocal = self.session_maker
    def __exit__(self, exc_type, exc_val, exc_tb):
        import app.workers.job_worker as jw
        jw.SessionLocal = self.orig
