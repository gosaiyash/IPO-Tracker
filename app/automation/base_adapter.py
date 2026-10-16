"""
Base Registrar Adapter interface.
Defines normalized models and abstract methods for official registrar integrations.
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from playwright.sync_api import Page

import re

class AllotmentStatus:
    ALLOTTED = "ALLOTTED"
    NOT_ALLOTTED = "NOT_ALLOTTED"
    PENDING = "PENDING"
    MANUAL_VERIFICATION_REQUIRED = "MANUAL_VERIFICATION_REQUIRED"
    CHECK_FAILED = "CHECK_FAILED"
    UNKNOWN = "UNKNOWN"

def parse_allotment_status(text: str) -> tuple[str, Optional[int], Optional[int]]:
    """
    Parses registrar text response and returns:
    (status, shares_applied, shares_allotted)

    Guarantees:
    If securities/shares allotted is 0, status is NOT_ALLOTTED.
    Only if securities/shares allotted > 0 is status ALLOTTED.
    """
    if not text:
        return AllotmentStatus.UNKNOWN, None, None

    text_lower = text.lower()

    # Extract applied shares if present
    applied = None
    applied_match = re.search(r'(?:securities|shares|qty|quantity)?\s*applied\s*[:\-\t]?\s*(\d+)', text, re.IGNORECASE)
    if applied_match:
        try:
            applied = int(applied_match.group(1))
        except ValueError:
            pass

    # Extract allotted shares if present
    allotted = None
    allotted_match = re.search(r'(?:securities|shares|qty|quantity)?\s*allotted\s*[:\-\t]?\s*(\d+)', text, re.IGNORECASE)
    if not allotted_match:
        allotted_match = re.search(r'(\d+)\s*(?:shares|securities|qty|quantity)?\s*allotted', text, re.IGNORECASE)
    
    if allotted_match:
        try:
            allotted = int(allotted_match.group(1))
        except ValueError:
            pass

    # 1. If numerical allotted count was extracted:
    if allotted is not None:
        if allotted == 0:
            return AllotmentStatus.NOT_ALLOTTED, applied, 0
        else:
            return AllotmentStatus.ALLOTTED, applied, allotted

    # 2. Check for explicit negative status phrases
    if any(neg in text_lower for neg in [
        "not allotted", "non allotted", "non-allotted", "no record",
        "not found", "unsuccessful", "allotment status was not found"
    ]):
        return AllotmentStatus.NOT_ALLOTTED, applied, 0

    # 3. Check for explicit pending/processing phrases
    if any(p in text_lower for p in ["under process", "pending", "awaited", "in progress"]):
        return AllotmentStatus.PENDING, applied, None

    # 4. Positive indicator without extracted number
    if "allotted" in text_lower and not any(neg in text_lower for neg in ["not", "non", "zero", " 0"]):
        return AllotmentStatus.ALLOTTED, applied, None

    return AllotmentStatus.UNKNOWN, applied, None

@dataclass
class DiscoveredIpo:
    source_option_id: str
    name: str

@dataclass
class AllotmentResult:
    status: str
    result_details: Optional[str] = None
    shares_applied: Optional[str] = None
    shares_allotted: Optional[str] = None
    error_category: Optional[str] = None
    sanitized_error: Optional[str] = None
    source_url: Optional[str] = None
    server_attempted: Optional[str] = None
    successful_server: Optional[str] = None
    attempt_count: int = 1

class BaseRegistrarAdapter(ABC):
    slug: str
    name: str
    base_url: str

    @abstractmethod
    def fetch_ipo_list(self, page: Page) -> List[DiscoveredIpo]:
        """Fetch available IPO options currently listed on the official registrar site."""
        pass

    @abstractmethod
    def check_allotment(self, page: Page, source_option_id: str, pan: str) -> AllotmentResult:
        """Execute a sequential lookup for a single PAN against a selected IPO."""
        pass

    @abstractmethod
    def validate_page(self, page: Page) -> bool:
        """Verify that the official page is accessible and expected controls exist."""
        pass
