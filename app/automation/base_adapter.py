"""
Base Registrar Adapter interface.
Defines normalized models and abstract methods for official registrar integrations.
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from playwright.sync_api import Page

class AllotmentStatus:
    ALLOTTED = "ALLOTTED"
    NOT_ALLOTTED = "NOT_ALLOTTED"
    PENDING = "PENDING"
    MANUAL_VERIFICATION_REQUIRED = "MANUAL_VERIFICATION_REQUIRED"
    CHECK_FAILED = "CHECK_FAILED"
    UNKNOWN = "UNKNOWN"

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
