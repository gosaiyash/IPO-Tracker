"""
Bigshare Services Registrar Playwright Adapter with Ordered 3-Server Fallback.
Official Entry: https://www.bigshareonline.com/ipo_allotment_status.aspx
Configured Servers:
  Server 1 (Primary): https://ipo.bigshareonline.com/
  Server 2 (First fallback): https://ipo1.bigshareonline.com/
  Server 3 (Second fallback): https://ipo2.bigshareonline.com/
"""
import time
import json
import logging
from typing import List, Dict, Any, Optional, Callable, Tuple
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, Response

from app.automation.base_adapter import (
    BaseRegistrarAdapter,
    DiscoveredIpo,
    AllotmentResult,
    AllotmentStatus,
    parse_allotment_status
)
from app.config import settings

logger = logging.getLogger(__name__)

class RecoverableServerError(Exception):
    """Raised when an individual server encounters a recoverable technical failure."""
    pass

class NonRecoverableError(Exception):
    """Raised when access is denied or blocked, where fallback must NOT occur."""
    pass

class BigshareRegistrarAdapter(BaseRegistrarAdapter):
    slug = "bigshare"
    name = "Bigshare Services"
    base_url = settings.bigshare_servers[0]
    servers = settings.bigshare_servers

    def __init__(self, servers: Optional[List[str]] = None):
        self.servers = servers or list(settings.bigshare_servers)
        self.base_url = self.servers[0] if self.servers else settings.bigshare_entry_url

    def validate_page(self, page: Page) -> bool:
        """Verify that the official Bigshare page is accessible and expected controls exist."""
        try:
            title = page.title()
            if any(term in title.lower() for term in ["rejected", "blocked", "access denied", "403"]):
                return False
            # Look for the company select dropdown
            return page.query_selector("#ddlCompany") is not None
        except Exception:
            return False

    def fetch_ipo_list(self, page: Page) -> List[DiscoveredIpo]:
        """
        Fetch available IPO options across configured Bigshare servers using sequential fallback:
        Server 1 -> Server 2 -> Server 3.
        """
        last_error = None
        attempted_servers: List[str] = []

        for index, server_url in enumerate(self.servers, start=1):
            server_label = f"Server {index} ({server_url})"
            attempted_servers.append(server_label)
            logger.info("Attempting Bigshare IPO list refresh from %s", server_label)

            try:
                ipos = self._fetch_ipo_list_from_server(page, server_url)
                if ipos:
                    logger.info("Successfully fetched %d IPOs from %s", len(ipos), server_label)
                    return ipos
                raise RecoverableServerError("Page loaded but no valid IPO options were found in dropdown.")
            except NonRecoverableError as e:
                # Terminal failure: do NOT continue to other servers
                logger.error("Terminal failure on %s: %s", server_label, e)
                raise RuntimeError(str(e))
            except Exception as e:
                last_error = e
                logger.warning("Recoverable failure on %s: %s. Proceeding to fallback if available.", server_label, e)
                # Ensure page state is cleared before trying next server
                try:
                    page.goto("about:blank", timeout=5000)
                except Exception:
                    pass

        # If all three servers failed
        error_summary = (
            "Unable to refresh IPO list right now. All three Bigshare servers failed. "
            "Please try again later or verify directly on the official website."
        )
        logger.error("%s Last error: %s", error_summary, last_error)
        raise RuntimeError(error_summary)

    def _fetch_ipo_list_from_server(self, page: Page, server_url: str) -> List[DiscoveredIpo]:
        """Attempt to fetch IPO options from a single specific Bigshare server."""
        try:
            if resp and resp.status in (403, 429):
                raise NonRecoverableError(f"Access restricted by Bigshare server (HTTP {resp.status})")
            if resp and (resp.status >= 500 or resp.status == 206):
                raise RecoverableServerError(f"Server returned HTTP {resp.status}")
        except PlaywrightTimeoutError:
            raise RecoverableServerError(f"Connection timeout navigating to {server_url}")
        except Exception as e:
            err_str = str(e).lower()
            if "net::err" in err_str or "connection" in err_str or "ssl" in err_str:
                raise RecoverableServerError(f"Network error connecting to {server_url}: {e}")
            raise

        title = page.title().lower()
        if any(term in title for term in ["rejected", "blocked", "access denied"]):
            raise NonRecoverableError("Access rejected by Bigshare security policy (WAF).")

        # Wait for #ddlCompany dropdown
        try:
            page.wait_for_selector("#ddlCompany", timeout=10000)
        except PlaywrightTimeoutError:
            raise RecoverableServerError(f"Expected #ddlCompany control missing on {server_url}")

        raw_options = page.eval_on_selector_all("#ddlCompany option", """
            elements => elements.map(el => ({
                value: (el.value || '').trim(),
                text: (el.textContent || '').trim()
            }))
        """)

        ipos: List[DiscoveredIpo] = []
        for opt in raw_options:
            val = opt.get("value")
            txt = opt.get("text")
            if val and val != "0" and "--select" not in txt.lower() and "select company" not in txt.lower():
                ipos.append(DiscoveredIpo(source_option_id=val, name=txt))

        return ipos

    def check_allotment(self, page: Page, source_option_id: str, pan: str) -> AllotmentResult:
        """
        Sequential allotment lookup with 3-server fallback:
        Server 1 -> Server 2 -> Server 3.
        Stops immediately upon definitive allotment result, CAPTCHA, or access restriction.
        Falls back ONLY on recoverable technical errors.
        """
        attempted_servers: List[str] = []
        last_error_details = None

        for index, server_url in enumerate(self.servers, start=1):
            server_label = f"Server {index}"
            attempted_servers.append(server_label)
            server_trail = " -> ".join(attempted_servers)
            logger.info("Checking Bigshare allotment on %s (%s)", server_label, server_url)

            try:
                result = self._check_single_server(page, server_url, source_option_id, pan, index)
                # Store attempt metadata
                result.server_attempted = server_trail
                result.attempt_count = index
                result.successful_server = f"{server_label} ({server_url})"
                return result

            except RecoverableServerError as e:
                last_error_details = str(e)
                logger.warning(
                    "%s encountered recoverable failure: %s. Moving to next fallback server.",
                    server_label, e
                )
                # Reset page state cleanly before trying next server
                try:
                    page.goto("about:blank", timeout=5000)
                except Exception:
                    pass
                continue

            except NonRecoverableError as e:
                # Terminal access error (WAF, 403, rate limit, CAPTCHA) - stop without fallback
                logger.error("Terminal failure on %s: %s", server_label, e)
                return AllotmentResult(
                    status=AllotmentStatus.CHECK_FAILED,
                    error_category="ACCESS_RESTRICTED",
                    sanitized_error=f"{server_label} access restricted: {str(e)}",
                    source_url=server_url,
                    server_attempted=server_trail,
                    attempt_count=index
                )

            except Exception as e:
                last_error_details = str(e)
                logger.warning("Unexpected error on %s: %s. Falling back.", server_label, e)
                try:
                    page.goto("about:blank", timeout=5000)
                except Exception:
                    pass
                continue

        # All three servers failed
        return AllotmentResult(
            status=AllotmentStatus.CHECK_FAILED,
            error_category="ALL_SERVERS_FAILED",
            sanitized_error=(
                "Unable to check the allotment right now. All three Bigshare servers failed. "
                "Please try again later or verify directly on the official website."
            ),
            result_details=f"Attempted: {' -> '.join(attempted_servers)}. Last error: {last_error_details}",
            source_url=self.servers[0],
            server_attempted=" -> ".join(attempted_servers),
            attempt_count=len(self.servers)
        )

    def _check_single_server(self, page: Page, server_url: str,
                             source_option_id: str, pan: str,
                             server_index: int) -> AllotmentResult:
        """
        Execute allotment check on one specific Bigshare server.
        Raises RecoverableServerError for technical failures.
        Raises NonRecoverableError for security/access blocks.
        Returns AllotmentResult for definitive outcomes.
        """
        # Intercept AJAX response from Data.aspx/FetchIpodetails
        ajax_payloads: List[Dict[str, Any]] = []

        def handle_response(response: Response):
            if "FetchIpodetails" in response.url:
                try:
                    if response.status == 200:
                        data = response.json()
                        if data:
                            ajax_payloads.append(data)
                except Exception:
                    pass

        page.on("response", handle_response)

        try:
            # 1. Navigate to server
            try:
                resp = page.goto(server_url, wait_until="networkidle", timeout=settings.default_timeout_ms)
                if resp and resp.status in (403, 429):
                    raise NonRecoverableError(f"HTTP {resp.status} access denied on {server_url}")
                if resp and (resp.status >= 500 or resp.status == 206):
                    raise RecoverableServerError(f"HTTP {resp.status} on {server_url}")
            except PlaywrightTimeoutError:
                raise RecoverableServerError(f"Navigation timed out on {server_url}")
            except Exception as e:
                if "net::err" in str(e).lower() or "connection" in str(e).lower():
                    raise RecoverableServerError(f"Network error on {server_url}: {e}")
                raise

            # 2. Check for WAF rejection / CAPTCHA
            title = page.title().lower()
            if any(term in title for term in ["rejected", "blocked", "access denied"]):
                raise NonRecoverableError("Access rejected by Bigshare WAF/security policy.")

            # Check for active, visible CAPTCHA challenge (excluding invisible background ad frames like recaptcha/api2/aframe)
            captcha_candidates = []
            if hasattr(page, "query_selector_all"):
                candidates = page.query_selector_all(
                    "iframe[src*='recaptcha']:not([src*='aframe']), "
                    "iframe[src*='turnstile'], "
                    "iframe[src*='challenges.cloudflare.com'], "
                    "[id*='captcha' i]"
                )
                if isinstance(candidates, (list, tuple)):
                    captcha_candidates.extend(candidates)
            if not captcha_candidates and hasattr(page, "query_selector"):
                single = page.query_selector(
                    "iframe[src*='recaptcha']:not([src*='aframe']), "
                    "iframe[src*='turnstile'], "
                    "iframe[src*='challenges.cloudflare.com'], "
                    "[id*='captcha' i]"
                )
                if single:
                    captcha_candidates.append(single)

            if any(el.is_visible() if hasattr(el, "is_visible") else True for el in captcha_candidates):
                return AllotmentResult(
                    status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                    error_category="CAPTCHA_CHALLENGE",
                    sanitized_error="CAPTCHA or human verification challenge detected on Bigshare.",
                    source_url=server_url
                )

            # 3. Select company from #ddlCompany
            try:
                page.wait_for_selector("#ddlCompany", timeout=10000)
                page.select_option("#ddlCompany", value=source_option_id)
            except PlaywrightTimeoutError:
                raise RecoverableServerError("Form control #ddlCompany timed out.")
            time.sleep(0.5)

            # 4. Select PAN option (value='PN') from #SelectionType
            try:
                page.wait_for_selector("#SelectionType", timeout=5000)
                page.select_option("#SelectionType", value="PN")
            except PlaywrightTimeoutError:
                raise RecoverableServerError("Form control #SelectionType timed out.")
            time.sleep(0.5)

            # 5. Wait for #txtpan to be visible and fill it
            try:
                page.wait_for_selector("#txtpan", state="visible", timeout=5000)
                page.fill("#txtpan", pan)
            except PlaywrightTimeoutError:
                raise RecoverableServerError("Form control #txtpan timed out or was not displayed.")
            time.sleep(0.5)

            # 6. Click Search button (#btn_Search)
            page.click("#btn_Search")

            # 7. Wait for response: either AJAX interception or DOM changes
            # Wait up to 10 seconds for result or loader to disappear
            start_wait = time.time()
            classified_result = None

            while time.time() - start_wait < 10.0:
                # Check intercepted AJAX data
                if ajax_payloads:
                    latest = ajax_payloads[-1]
                    classified_result = self.classify_response(latest, server_url)
                    if classified_result is not None:
                        break

                # Check DOM indicators (SweetAlert, #dPrint, #lblpan)
                dom_result = self._check_dom_response(page, server_url)
                if dom_result is not None:
                    classified_result = dom_result
                    break

                time.sleep(0.5)

            if classified_result is not None:
                return classified_result

            # If nothing was classified after 10s
            raise RecoverableServerError("Timed out waiting for Bigshare response to resolve.")

        finally:
            try:
                page.remove_listener("response", handle_response)
            except Exception:
                pass

    def classify_response(self, data: Dict[str, Any], server_url: str) -> Optional[AllotmentResult]:
        """
        Classifies Bigshare AJAX response (`Data.aspx/FetchIpodetails`).
        Raises RecoverableServerError if server responds with WARMING or 5xx.
        Returns AllotmentResult for valid outcomes.
        """
        comp = data.get("d") if isinstance(data, dict) and "d" in data else data
        if not isinstance(comp, dict):
            return None

        status_flag = str(comp.get("Status", "")).upper()
        dpid = str(comp.get("DPID", ""))
        msg = str(comp.get("Message", ""))
        allotted_raw = str(comp.get("ALLOTED", "")).strip()
        applied_raw = str(comp.get("APPLIED", "")).strip()
        app_no = str(comp.get("APPLICATION_NO", "")).strip()

        # Check server warming (recoverable failure)
        if status_flag == "WARMING":
            raise RecoverableServerError(f"Bigshare server warming: {msg or 'Server shedding load'}")

        # Check rate limit
        if status_flag == "RATELIMIT":
            return AllotmentResult(
                status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                error_category="RATE_LIMITED",
                sanitized_error=f"Bigshare rate limit reached: {msg or 'Please wait'}",
                source_url=server_url
            )

        # Check negative result: NOTFOUND
        if status_flag == "NOTFOUND" or "no data found" in dpid.lower() or "no record found" in msg.lower():
            return AllotmentResult(
                status=AllotmentStatus.NOT_ALLOTTED,
                result_details="No Record Found (Not Allotted)",
                shares_applied=applied_raw or "0",
                shares_allotted="0",
                source_url=server_url
            )

        # Check explicit invalid PAN from server
        if "valid pan" in dpid.lower():
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="INVALID_PAN",
                sanitized_error="Bigshare returned: Invalid PAN format.",
                source_url=server_url
            )

        # Check numerical allotment
        if allotted_raw:
            try:
                allotted_num = int(allotted_raw)
                if allotted_num == 0:
                    return AllotmentResult(
                        status=AllotmentStatus.NOT_ALLOTTED,
                        result_details="0 Shares Allotted (Not Allotted)",
                        shares_applied=applied_raw or None,
                        shares_allotted="0",
                        source_url=server_url
                    )
                else:
                    return AllotmentResult(
                        status=AllotmentStatus.ALLOTTED,
                        result_details=f"Allotted {allotted_num} shares (Application: {app_no or 'N/A'})",
                        shares_applied=applied_raw or None,
                        shares_allotted=str(allotted_num),
                        source_url=server_url
                    )
            except ValueError:
                pass

        # Check multiple records
        records = comp.get("Records")
        if isinstance(records, list) and len(records) > 0:
            total_allotted = 0
            for r in records:
                try:
                    total_allotted += int(r.get("ALLOTED", 0))
                except (ValueError, TypeError):
                    pass
            if total_allotted > 0:
                return AllotmentResult(
                    status=AllotmentStatus.ALLOTTED,
                    result_details=f"Allotted {total_allotted} shares across {len(records)} applications",
                    shares_applied=applied_raw or None,
                    shares_allotted=str(total_allotted),
                    source_url=server_url
                )
            else:
                return AllotmentResult(
                    status=AllotmentStatus.NOT_ALLOTTED,
                    result_details="0 Shares Allotted across applications",
                    shares_applied=applied_raw or None,
                    shares_allotted="0",
                    source_url=server_url
                )

        if status_flag == "OK":
            # OK status but no shares extracted
            return AllotmentResult(
                status=AllotmentStatus.NOT_ALLOTTED,
                result_details="Result confirmed without allocated shares",
                shares_applied=applied_raw or None,
                shares_allotted="0",
                source_url=server_url
            )

        return None

    def _check_dom_response(self, page: Page, server_url: str) -> Optional[AllotmentResult]:
        """Fallback check inspecting rendered DOM elements (SweetAlert, labels, or #dPrint)."""
        try:
            # 1. Check for SweetAlert error/warning
            swal_el = page.query_selector(".sweet-alert, .swal-modal, .swal2-modal")
            if swal_el and swal_el.is_visible():
                text = swal_el.inner_text().strip().lower()
                if "no record found" in text or "not found" in text:
                    return AllotmentResult(
                        status=AllotmentStatus.NOT_ALLOTTED,
                        result_details="No Record Found (Not Allotted)",
                        shares_applied="0",
                        shares_allotted="0",
                        source_url=server_url
                    )
                if "please wait" in text or "rate limit" in text:
                    return AllotmentResult(
                        status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                        error_category="RATE_LIMITED",
                        sanitized_error="Bigshare rate limit popup detected.",
                        source_url=server_url
                    )
                if "almost ready" in text or "warming" in text:
                    raise RecoverableServerError("Bigshare warming popup detected.")

            # 2. Check #lblpan validation message
            lbl_pan = page.query_selector("#lblpan")
            if lbl_pan and lbl_pan.is_visible():
                txt = lbl_pan.inner_text().strip()
                if txt:
                    return AllotmentResult(
                        status=AllotmentStatus.CHECK_FAILED,
                        error_category="INVALID_PAN",
                        sanitized_error=f"Form validation: {txt}",
                        source_url=server_url
                    )

            # 3. Check #dPrint table
            dprint = page.query_selector("#dPrint")
            if dprint and dprint.is_visible():
                lbl5 = page.query_selector("#lbl5")
                lbl4 = page.query_selector("#lbl4")
                if lbl5:
                    allotted_text = lbl5.inner_text().strip()
                    applied_text = lbl4.inner_text().strip() if lbl4 else ""
                    if allotted_text:
                        try:
                            num = int(allotted_text)
                            if num == 0:
                                return AllotmentResult(
                                    status=AllotmentStatus.NOT_ALLOTTED,
                                    result_details="0 Shares Allotted",
                                    shares_applied=applied_text or "0",
                                    shares_allotted="0",
                                    source_url=server_url
                                )
                            else:
                                return AllotmentResult(
                                    status=AllotmentStatus.ALLOTTED,
                                    result_details=f"Allotted {num} shares",
                                    shares_applied=applied_text or None,
                                    shares_allotted=str(num),
                                    source_url=server_url
                                )
                        except ValueError:
                            pass
        except RecoverableServerError:
            raise
        except Exception:
            pass

        return None
