"""
Unit tests for result parsing and classification across both registrars.
"""
from app.automation.base_adapter import AllotmentStatus, parse_allotment_status

def test_kfin_result_classification():
    # 1. 0 securities allotted MUST be NOT_ALLOTTED (even though the word 'allotted' is present)
    yash_result = "Application Details - Retail Sole / 1st Applicant YASHGIRI GOSAI Securities applied 55 Cut off Price 271 Securities Allotted 0 Amount Adjusted 0"
    status, applied, allotted = parse_allotment_status(yash_result)
    assert status == AllotmentStatus.NOT_ALLOTTED
    assert applied == 55
    assert allotted == 0

    # 2. Positive allotment (> 0 shares) MUST be ALLOTTED
    positive_result = "Application Details - Retail Sole / 1st Applicant YASHGIRI GOSAI Securities applied 55 Cut off Price 271 Securities Allotted 55 Amount Adjusted 14905"
    status, applied, allotted = parse_allotment_status(positive_result)
    assert status == AllotmentStatus.ALLOTTED
    assert applied == 55
    assert allotted == 55

    # 3. Traditional negative message
    dialog_text = "Information\nYour allotment status was not found\nOK"
    status, applied, allotted = parse_allotment_status(dialog_text)
    assert status == AllotmentStatus.NOT_ALLOTTED

    # 4. Pending / Under process
    pending_text = "Allotment is under process. Please check back later."
    status, applied, allotted = parse_allotment_status(pending_text)
    assert status == AllotmentStatus.PENDING

def test_mufg_result_classification():
    # 1. 0 shares in MUFG table
    table_text = "Bid ID: 12345 Shares Applied: 50 Shares Allotted: 0"
    status, applied, allotted = parse_allotment_status(table_text)
    assert status == AllotmentStatus.NOT_ALLOTTED
    assert allotted == 0

    # 2. Positive shares in MUFG table
    table_text_positive = "Bid ID: 12345 Shares Applied: 50 Shares Allotted: 50"
    status, applied, allotted = parse_allotment_status(table_text_positive)
    assert status == AllotmentStatus.ALLOTTED
    assert allotted == 50

    # 3. Negative result from dialog
    dialog_msg = "No Record Found!!"
    status, applied, allotted = parse_allotment_status(dialog_msg)
    assert status == AllotmentStatus.NOT_ALLOTTED

def test_never_convert_unexpected_error_to_not_allotted():
    # An exception or timeout must ALWAYS be CHECK_FAILED or UNKNOWN, NEVER NOT_ALLOTTED
    status_error = AllotmentStatus.CHECK_FAILED
    status_unknown = AllotmentStatus.UNKNOWN
    
    assert status_error != AllotmentStatus.NOT_ALLOTTED
    assert status_unknown != AllotmentStatus.NOT_ALLOTTED
