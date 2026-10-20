"""
Unit tests for BigshareRegistrarAdapter:
- Page validation
- AJAX and DOM response classification
- Status code and exception handling (HTTP 5xx, 403, 429, WAF, CAPTCHA)
- PAN privacy verification
"""
import pytest
from unittest.mock import MagicMock, patch
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from app.automation.bigshare_adapter import (
    BigshareRegistrarAdapter,
    RecoverableServerError,
    NonRecoverableError
)
from app.automation.base_adapter import AllotmentStatus, AllotmentResult

@pytest.fixture
def adapter():
    return BigshareRegistrarAdapter(servers=[
        "https://ipo.bigshareonline.com/",
        "https://ipo1.bigshareonline.com/",
        "https://ipo2.bigshareonline.com/"
    ])

def test_validate_page_success(adapter):
    mock_page = MagicMock()
    mock_page.title.return_value = "IPO Allotment Status - Bigshare Services"
    mock_page.query_selector.return_value = MagicMock() # #ddlCompany found

    assert adapter.validate_page(mock_page) is True

def test_validate_page_blocked_or_rejected(adapter):
    mock_page = MagicMock()
    mock_page.title.return_value = "403 Forbidden - Access Denied"
    assert adapter.validate_page(mock_page) is False

    mock_page.title.return_value = "Request Rejected by Security Policy"
    assert adapter.validate_page(mock_page) is False

def test_validate_page_missing_controls(adapter):
    mock_page = MagicMock()
    mock_page.title.return_value = "IPO Allotment Status"
    mock_page.query_selector.return_value = None # #ddlCompany missing

    assert adapter.validate_page(mock_page) is False

def test_classify_response_positive_allotment(adapter):
    payload = {
        "d": {
            "Status": "OK",
            "ALLOTED": "75",
            "APPLIED": "75",
            "APPLICATION_NO": "BS12345678",
            "NAME": "JOHN DOE"
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.ALLOTTED
    assert result.shares_allotted == "75"
    assert result.shares_applied == "75"
    assert "BS12345678" in result.result_details

def test_classify_response_zero_shares_is_not_allotted(adapter):
    # CRITICAL: 0 shares allotted must be NOT_ALLOTTED, never ALLOTTED
    payload = {
        "d": {
            "Status": "OK",
            "ALLOTED": "0",
            "APPLIED": "50",
            "APPLICATION_NO": "BS99999999"
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.NOT_ALLOTTED
    assert result.shares_allotted == "0"
    assert "Not Allotted" in result.result_details

def test_classify_response_not_found(adapter):
    payload = {
        "d": {
            "Status": "NOTFOUND",
            "DPID": "No data found",
            "Message": "No record found"
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.NOT_ALLOTTED
    assert result.shares_allotted == "0"

def test_classify_response_server_warming_is_recoverable(adapter):
    payload = {
        "d": {
            "Status": "WARMING",
            "Message": "Server is warming up, please retry shortly"
        }
    }
    with pytest.raises(RecoverableServerError) as exc_info:
        adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert "warming" in str(exc_info.value).lower()

def test_classify_response_rate_limit(adapter):
    payload = {
        "d": {
            "Status": "RATELIMIT",
            "Message": "Too many requests. Please wait 10 seconds."
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.MANUAL_VERIFICATION_REQUIRED
    assert result.error_category == "RATE_LIMITED"

def test_classify_response_multiple_records_allotted(adapter):
    payload = {
        "d": {
            "Records": [
                {"ALLOTED": "35", "APPLIED": "35"},
                {"ALLOTED": "35", "APPLIED": "35"}
            ]
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.ALLOTTED
    assert result.shares_allotted == "70"

def test_classify_response_multiple_records_zero_allotted(adapter):
    payload = {
        "d": {
            "Records": [
                {"ALLOTED": "0", "APPLIED": "35"},
                {"ALLOTED": "0", "APPLIED": "35"}
            ]
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.NOT_ALLOTTED
    assert result.shares_allotted == "0"

def test_classify_response_invalid_pan(adapter):
    payload = {
        "d": {
            "Status": "ERROR",
            "DPID": "Please enter valid PAN number"
        }
    }
    result = adapter.classify_response(payload, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.CHECK_FAILED
    assert result.error_category == "INVALID_PAN"

def test_dom_classification_sweetalert(adapter):
    mock_page = MagicMock()
    mock_swal = MagicMock()
    mock_swal.is_visible.return_value = True
    mock_swal.inner_text.return_value = "No Record Found...!"
    mock_page.query_selector.return_value = mock_swal

    result = adapter._check_dom_response(mock_page, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.NOT_ALLOTTED

def test_dom_classification_table_dprint(adapter):
    mock_page = MagicMock()
    # No sweetalert
    def query_selector_mock(selector):
        if "sweet-alert" in selector:
            return None
        if selector == "#dPrint":
            return MagicMock(is_visible=lambda: True)
        if selector == "#lbl5":
            el = MagicMock()
            el.inner_text.return_value = "100"
            return el
        if selector == "#lbl4":
            el = MagicMock()
            el.inner_text.return_value = "100"
            return el
        if selector == "#lblAppno":
            el = MagicMock()
            el.inner_text.return_value = "BS100200"
            return el
        return None

    mock_page.query_selector.side_effect = query_selector_mock
    result = adapter._check_dom_response(mock_page, "https://ipo.bigshareonline.com/")
    assert result is not None
    assert result.status == AllotmentStatus.ALLOTTED
    assert result.shares_allotted == "100"

def test_check_single_server_http_500_raises_recoverable(adapter):
    mock_page = MagicMock()
    mock_resp = MagicMock(status=500)
    mock_page.goto.return_value = mock_resp

    with pytest.raises(RecoverableServerError):
        adapter._check_single_server(mock_page, "https://ipo.bigshareonline.com/", "101", "ABCDE1234F", 1)

def test_check_single_server_http_403_raises_non_recoverable(adapter):
    mock_page = MagicMock()
    mock_resp = MagicMock(status=403)
    mock_page.goto.return_value = mock_resp

    with pytest.raises(NonRecoverableError):
        adapter._check_single_server(mock_page, "https://ipo.bigshareonline.com/", "101", "ABCDE1234F", 1)

def test_check_single_server_http_206_raises_recoverable(adapter):
    mock_page = MagicMock()
    mock_resp = MagicMock(status=206)
    mock_page.goto.return_value = mock_resp

    with pytest.raises(RecoverableServerError):
        adapter._check_single_server(mock_page, "https://ipo.bigshareonline.com/", "101", "ABCDE1234F", 1)

def test_check_single_server_captcha_detected(adapter):
    mock_page = MagicMock()
    mock_page.goto.return_value = MagicMock(status=200)
    mock_page.title.return_value = "IPO Allotment"

    # Captcha iframe is found and visible
    mock_page.query_selector.side_effect = lambda sel: MagicMock(is_visible=lambda: True) if "recaptcha" in sel else None

    result = adapter._check_single_server(mock_page, "https://ipo.bigshareonline.com/", "101", "ABCDE1234F", 1)
    assert result.status == AllotmentStatus.MANUAL_VERIFICATION_REQUIRED
    assert result.error_category == "CAPTCHA_CHALLENGE"

def test_check_single_server_invisible_ad_iframe_does_not_trigger_captcha(adapter):
    mock_page = MagicMock()
    mock_page.goto.return_value = MagicMock(status=200)
    mock_page.title.return_value = "IPO Allotment"

    # Ad frame is hidden (is_visible returns False)
    hidden_iframe = MagicMock(is_visible=lambda: False)
    mock_page.query_selector_all.return_value = [hidden_iframe]
    mock_page.query_selector.return_value = None
    mock_page.wait_for_selector.side_effect = PlaywrightTimeoutError("Form control timeout")

    with pytest.raises(RecoverableServerError):
        adapter._check_single_server(mock_page, "https://ipo.bigshareonline.com/", "101", "ABCDE1234F", 1)

def test_pan_never_included_in_sanitized_errors_or_results(adapter):
    # Verify that real PAN is never leaked in errors, category, or result details
    secret_pan = "ABCDE1234F"
    mock_page = MagicMock()
    mock_page.goto.side_effect = PlaywrightTimeoutError(f"Failed to load with pan {secret_pan}")

    res = adapter.check_allotment(mock_page, "101", secret_pan)
    assert secret_pan not in (res.sanitized_error or "")
    assert secret_pan not in (res.result_details or "")
    assert secret_pan not in (res.server_attempted or "")
    assert secret_pan not in (res.error_category or "")
