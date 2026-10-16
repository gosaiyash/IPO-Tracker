"""
KFin Technologies Registrar Playwright Adapter.
Official Source: https://ipostatus.kfintech.com/
"""
import time
import json
from typing import List, Dict, Any, Optional
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from app.automation.base_adapter import BaseRegistrarAdapter, DiscoveredIpo, AllotmentResult, AllotmentStatus
from app.config import settings

class KFinRegistrarAdapter(BaseRegistrarAdapter):
    slug = "kfin"
    name = "KFin Technologies"
    base_url = settings.kfin_base_url

    def validate_page(self, page: Page) -> bool:
        title = page.title()
        if "rejected" in title.lower() or "blocked" in title.lower():
            return False
        return page.query_selector(".MuiSelect-select, #root") is not None

    def fetch_ipo_list(self, page: Page) -> List[DiscoveredIpo]:
        """Fetch available IPO options from KFin Technologies."""
        page.goto(self.base_url, wait_until="networkidle", timeout=settings.default_timeout_ms)
        
        # Check if page was rejected by WAF
        if "rejected" in page.title().lower():
            raise RuntimeError("KFintech returned 'Request Rejected'. Access restricted.")
            
        # Give React app a brief moment to finish mounting state
        time.sleep(2)
        
        # 1. First attempt: click MUI Select to render option list items
        ipos: List[DiscoveredIpo] = []
        try:
            select_el = page.wait_for_selector(".MuiSelect-select", timeout=10000)
            if select_el:
                select_el.click()
                time.sleep(1)
                
                # Extract all options rendered in the Material UI popover menu
                raw_options = page.eval_on_selector_all("li[role='option']", """
                    elements => elements.map(el => ({
                        value: el.getAttribute('data-value') || '',
                        text: el.innerText.trim()
                    }))
                """)
                
                # Close the dropdown by clicking body or escape
                page.keyboard.press("Escape")
                
                for opt in raw_options:
                    val = opt.get("value")
                    txt = opt.get("text")
                    if val and txt and val != "0" and val != "":
                        ipos.append(DiscoveredIpo(source_option_id=val, name=txt))
        except Exception:
            pass

        # 2. Fallback / supplementary: inspect console data object if available
        if not ipos:
            # Check if any options exist in hidden select or data
            hidden_options = page.eval_on_selector_all("select option", """
                elements => elements.map(el => ({
                    value: el.value,
                    text: el.textContent.trim()
                }))
            """)
            for opt in hidden_options:
                val = opt.get("value")
                txt = opt.get("text")
                if val and txt and val != "0":
                    ipos.append(DiscoveredIpo(source_option_id=val, name=txt))

        return ipos

    def check_allotment(self, page: Page, source_option_id: str, pan: str) -> AllotmentResult:
        """Sequential allotment lookup for KFintech."""
        page.goto(self.base_url, wait_until="networkidle", timeout=settings.default_timeout_ms)
        time.sleep(2)

        if "rejected" in page.title().lower():
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="ACCESS_REJECTED",
                sanitized_error="Access was rejected by the registrar server (WAF/security policy).",
                source_url=self.base_url
            )

        # Check for captcha or verification challenge
        if page.query_selector("iframe[src*='recaptcha'], iframe[src*='turnstile'], [id*='captcha' i]"):
            return AllotmentResult(
                status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                error_category="CAPTCHA_CHALLENGE",
                sanitized_error="Manual verification or CAPTCHA detected on KFin Technologies.",
                source_url=self.base_url
            )

        try:
            # 1. Click MUI Select dropdown
            select_el = page.wait_for_selector(".MuiSelect-select", timeout=10000)
            select_el.click()
            time.sleep(1)

            # 2. Select option matching source_option_id
            option_el = page.query_selector(f"li[role='option'][data-value='{source_option_id}']")
            if not option_el:
                # Try matching by index or first option if id is generic
                option_el = page.query_selector(f"li[role='option']:has-text('{source_option_id}')")
                
            if not option_el:
                page.keyboard.press("Escape")
                return AllotmentResult(
                    status=AllotmentStatus.CHECK_FAILED,
                    error_category="IPO_OPTION_NOT_FOUND",
                    sanitized_error=f"Selected IPO option ID '{source_option_id}' was not found in the registrar dropdown.",
                    source_url=self.base_url
                )
            option_el.click()
            time.sleep(0.5)

            # 3. Click PAN radio button
            pan_radio = page.wait_for_selector("input[type='radio'][value='PAN']", timeout=5000)
            pan_radio.click()
            time.sleep(0.5)

            # 4. Enter PAN into input field
            pan_input = page.wait_for_selector("#outlined-start-adornment", timeout=5000)
            pan_input.fill(pan)
            time.sleep(0.5)

            # 5. Click Submit button
            submit_btn = page.wait_for_selector("button.content-button", timeout=5000)
            submit_btn.click()

            # 6. Wait for response dialog or results container
            try:
                dialog = page.wait_for_selector("[role='dialog'], .MuiDialog-root", timeout=18000)
                dialog_text = dialog.inner_text().strip()
                dialog_lower = dialog_text.lower()

                # Dismiss dialog by clicking OK if button exists
                try:
                    ok_btn = dialog.query_selector("button")
                    if ok_btn:
                        ok_btn.click()
                except Exception:
                    pass

                # Classify response based on dialog content
                if "not found" in dialog_lower or "no record" in dialog_lower or "not allotted" in dialog_lower:
                    return AllotmentResult(
                        status=AllotmentStatus.NOT_ALLOTTED,
                        result_details=f"Official response: {dialog_text}",
                        source_url=self.base_url
                    )
                elif "under process" in dialog_lower or "pending" in dialog_lower:
                    return AllotmentResult(
                        status=AllotmentStatus.PENDING,
                        result_details=f"Official response: {dialog_text}",
                        source_url=self.base_url
                    )
                elif "allotted" in dialog_lower and "not allotted" not in dialog_lower:
                    return AllotmentResult(
                        status=AllotmentStatus.ALLOTTED,
                        result_details=dialog_text,
                        source_url=self.base_url
                    )
                else:
                    return AllotmentResult(
                        status=AllotmentStatus.UNKNOWN,
                        result_details=f"Dialog response: {dialog_text}",
                        source_url=self.base_url
                    )

            except PlaywrightTimeoutError:
                # If dialog didn't appear, check if result table or details rendered on the main page
                page_text = page.inner_text("body").lower()
                if "allotment details" in page_text or "shares allotted" in page_text:
                    return AllotmentResult(
                        status=AllotmentStatus.ALLOTTED,
                        result_details="Allotment details rendered on official page.",
                        source_url=self.base_url
                    )
                elif "not found" in page_text or "no record" in page_text:
                    return AllotmentResult(
                        status=AllotmentStatus.NOT_ALLOTTED,
                        result_details="Official response: Allotment status was not found for this PAN.",
                        source_url=self.base_url
                    )
                else:
                    return AllotmentResult(
                        status=AllotmentStatus.UNKNOWN,
                        error_category="UNEXPECTED_PAGE_STRUCTURE",
                        sanitized_error="Response from registrar could not be mapped to a known result format.",
                        source_url=self.base_url
                    )

        except PlaywrightTimeoutError as e:
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="TIMEOUT",
                sanitized_error="Timed out waiting for KFintech form controls or result response.",
                source_url=self.base_url
            )
        except Exception as e:
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="AUTOMATION_ERROR",
                sanitized_error=f"Error during KFintech check: {str(e)[:100]}",
                source_url=self.base_url
            )
