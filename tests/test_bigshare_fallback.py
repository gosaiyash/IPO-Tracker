"""
Unit and integration tests for Bigshare sequential 3-server fallback:
- Server 1 -> Server 2 -> Server 3 ordered execution
- Fallback ONLY on recoverable technical failures
- Immediate termination on ALLOTTED, NOT_ALLOTTED, PENDING, 403, 429, WAF, CAPTCHA
- All 3 servers failing returns CHECK_FAILED (never NOT_ALLOTTED)
- Clean page reset between server attempts
- Batch worker cancellation stops execution
"""
import pytest
from unittest.mock import MagicMock, patch, call
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from app.automation.bigshare_adapter import (
    BigshareRegistrarAdapter,
    RecoverableServerError,
    NonRecoverableError
)
from app.automation.base_adapter import AllotmentStatus, AllotmentResult

SERVERS = [
    "https://ipo.bigshareonline.com/",
    "https://ipo1.bigshareonline.com/",
    "https://ipo2.bigshareonline.com/"
]

@pytest.fixture
def adapter():
    return BigshareRegistrarAdapter(servers=SERVERS)

def test_server_1_success_stops_fallback(adapter):
    mock_page = MagicMock()
    success_result = AllotmentResult(
        status=AllotmentStatus.ALLOTTED,
        result_details="Allotted 50 shares",
        shares_allotted="50"
    )

    with patch.object(adapter, "_check_single_server", return_value=success_result) as mock_check:
        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.ALLOTTED
        assert res.attempt_count == 1
        assert "Server 1" in res.server_attempted
        assert "Server 2" not in res.server_attempted
        assert "Server 1" in res.successful_server
        assert mock_check.call_count == 1
        assert mock_check.call_args[0][1] == SERVERS[0]

def test_server_1_valid_not_allotted_does_not_fallback(adapter):
    """CRITICAL: A negative result (NOT_ALLOTTED) is a definitive outcome and MUST NOT trigger fallback."""
    mock_page = MagicMock()
    not_allotted_result = AllotmentResult(
        status=AllotmentStatus.NOT_ALLOTTED,
        result_details="No Record Found (Not Allotted)",
        shares_allotted="0"
    )

    with patch.object(adapter, "_check_single_server", return_value=not_allotted_result) as mock_check:
        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.NOT_ALLOTTED
        assert res.attempt_count == 1
        assert mock_check.call_count == 1
        assert "Server 2" not in res.server_attempted

def test_server_1_recoverable_fails_server_2_succeeds(adapter):
    mock_page = MagicMock()
    s2_result = AllotmentResult(
        status=AllotmentStatus.ALLOTTED,
        result_details="Allotted 100 shares",
        shares_allotted="100"
    )

    with patch.object(adapter, "_check_single_server") as mock_check:
        mock_check.side_effect = [
            RecoverableServerError("Connection timeout on Server 1"),
            s2_result
        ]

        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.ALLOTTED
        assert res.attempt_count == 2
        assert res.server_attempted == "Server 1 -> Server 2"
        assert "Server 2" in res.successful_server
        assert mock_check.call_count == 2
        # Page should have navigated to about:blank between attempts
        mock_page.goto.assert_called_with("about:blank", timeout=5000)

def test_servers_1_and_2_recoverable_fail_server_3_succeeds(adapter):
    mock_page = MagicMock()
    s3_result = AllotmentResult(
        status=AllotmentStatus.NOT_ALLOTTED,
        result_details="0 Shares Allotted",
        shares_allotted="0"
    )

    with patch.object(adapter, "_check_single_server") as mock_check:
        mock_check.side_effect = [
            RecoverableServerError("Server 1 HTTP 503"),
            RecoverableServerError("Server 2 Warming"),
            s3_result
        ]

        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.NOT_ALLOTTED
        assert res.attempt_count == 3
        assert res.server_attempted == "Server 1 -> Server 2 -> Server 3"
        assert "Server 3" in res.successful_server
        assert mock_check.call_count == 3

def test_all_three_servers_fail(adapter):
    mock_page = MagicMock()

    with patch.object(adapter, "_check_single_server") as mock_check:
        mock_check.side_effect = [
            RecoverableServerError("Server 1 connection timeout"),
            RecoverableServerError("Server 2 connection reset"),
            RecoverableServerError("Server 3 HTTP 500")
        ]

        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.CHECK_FAILED
        assert res.error_category == "ALL_SERVERS_FAILED"
        assert res.attempt_count == 3
        assert res.server_attempted == "Server 1 -> Server 2 -> Server 3"
        assert res.successful_server is None
        assert "All three Bigshare servers failed" in res.sanitized_error
        # Never report failure as NOT_ALLOTTED
        assert res.status != AllotmentStatus.NOT_ALLOTTED

def test_non_recoverable_access_error_stops_without_fallback(adapter):
    mock_page = MagicMock()

    with patch.object(adapter, "_check_single_server") as mock_check:
        mock_check.side_effect = NonRecoverableError("HTTP 403 access denied on https://ipo.bigshareonline.com/")

        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.CHECK_FAILED
        assert res.error_category == "ACCESS_RESTRICTED"
        assert res.attempt_count == 1
        assert "Server 2" not in res.server_attempted
        assert mock_check.call_count == 1

def test_captcha_stops_without_fallback(adapter):
    mock_page = MagicMock()
    captcha_result = AllotmentResult(
        status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
        error_category="CAPTCHA_CHALLENGE",
        sanitized_error="CAPTCHA challenge detected."
    )

    with patch.object(adapter, "_check_single_server", return_value=captcha_result) as mock_check:
        res = adapter.check_allotment(mock_page, "101", "ABCDE1234F")

        assert res.status == AllotmentStatus.MANUAL_VERIFICATION_REQUIRED
        assert res.error_category == "CAPTCHA_CHALLENGE"
        assert res.attempt_count == 1
        assert mock_check.call_count == 1

def test_batch_cancellation_marks_remaining_jobs_cancelled():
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

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    reg = Registrar(name="Bigshare Services", slug="bigshare", base_url="https://ipo.bigshareonline.com/")
    session.add(reg)
    session.commit()

    ipo = Ipo(registrar_id=reg.id, source_option_id="500", name="Bigshare IPO", normalized_name="BIGSHARE IPO")
    pan1 = PanProfile(encrypted_pan="enc1", encryption_version="v1", pan_fingerprint="fp1", masked_pan="AAAAA••••A")
    pan2 = PanProfile(encrypted_pan="enc2", encryption_version="v1", pan_fingerprint="fp2", masked_pan="BBBBB••••B")
    session.add_all([ipo, pan1, pan2])
    session.commit()

    batch = CheckBatch(id="batch-cancel-test", ipo_id=ipo.id, registrar_id=reg.id, status="PENDING", total_jobs=2)
    chk1 = AllotmentCheck(id="chk-1", batch_id=batch.id, pan_profile_id=pan1.id, ipo_id=ipo.id, status="PENDING", job_order=1)
    chk2 = AllotmentCheck(id="chk-2", batch_id=batch.id, pan_profile_id=pan2.id, ipo_id=ipo.id, status="PENDING", job_order=2)
    session.add_all([batch, chk1, chk2])
    session.commit()

    # Pre-mark batch as CANCELLED before processing job 2
    batch.is_cancelled = True
    batch.status = "CANCELLED"
    session.commit()
    session.close()

    from tests.test_job_worker import pytest_mock_session
    with pytest_mock_session(Session):
        JobWorker._run_worker("batch-cancel-test")

    verify_db = Session()
    final_chk1 = verify_db.query(AllotmentCheck).filter(AllotmentCheck.id == "chk-1").first()
    final_chk2 = verify_db.query(AllotmentCheck).filter(AllotmentCheck.id == "chk-2").first()
    assert final_chk1.status == "CANCELLED"
    assert final_chk2.status == "CANCELLED"
    verify_db.close()
