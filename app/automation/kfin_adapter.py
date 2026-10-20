"""
KFin Technologies Registrar Playwright Adapter.
Official Source: https://ipostatus.kfintech.com/
"""
import time
import json
from typing import List, Dict, Any, Optional
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from app.automation.base_adapter import BaseRegistrarAdapter, DiscoveredIpo, AllotmentResult, AllotmentStatus, parse_allotment_status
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

        # Check for active, visible CAPTCHA challenge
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

                # Classify response using parse_allotment_status (strictly enforces that 0 allotted is NOT_ALLOTTED)
                parsed_status, applied, allotted = parse_allotment_status(dialog_text)
                return AllotmentResult(
                    status=parsed_status,
                    result_details=dialog_text,
                    shares_applied=str(applied) if applied is not None else None,
                    shares_allotted=str(allotted) if allotted is not None else None,
                    source_url=self.base_url
                )

            except PlaywrightTimeoutError:
                # If dialog didn't appear, check if result table or details rendered on the main page
                page_text = page.inner_text("body")
                parsed_status, applied, allotted = parse_allotment_status(page_text)
                if parsed_status != AllotmentStatus.UNKNOWN:
                    return AllotmentResult(
                        status=parsed_status,
                        result_details=page_text[:300].strip(),
                        shares_applied=str(applied) if applied is not None else None,
                        shares_allotted=str(allotted) if allotted is not None else None,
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
