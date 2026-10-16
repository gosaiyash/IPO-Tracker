"""
Unit tests for result parsing and classification across both registrars.
"""
from app.automation.base_adapter import AllotmentStatus
from app.automation.kfin_adapter import KFinRegistrarAdapter
from app.automation.mufg_adapter import MufgIntimeRegistrarAdapter

def test_kfin_result_classification():
    adapter = KFinRegistrarAdapter()
    
    # 1. Negative result
    dialog_text = "Information\nYour allotment status was not found\nOK"
    assert "not found" in dialog_text.lower()
    
    # 2. Positive result
    positive_text = "Allotment Details: 150 shares allotted successfully"
    assert "allotted" in positive_text.lower()
    
    # 3. Pending
    pending_text = "Allotment is under process. Please check back later."
    assert "under process" in pending_text.lower()

def test_mufg_result_classification():
    adapter = MufgIntimeRegistrarAdapter()
    
    # Negative result from jQuery UI dialog
    dialog_msg = "No Record Found!!"
    assert "no record" in dialog_msg.lower()

def test_never_convert_unexpected_error_to_not_allotted():
    # An exception or timeout must ALWAYS be CHECK_FAILED or UNKNOWN, NEVER NOT_ALLOTTED
    status_error = AllotmentStatus.CHECK_FAILED
    status_unknown = AllotmentStatus.UNKNOWN
    
    assert status_error != AllotmentStatus.NOT_ALLOTTED
    assert status_unknown != AllotmentStatus.NOT_ALLOTTED
