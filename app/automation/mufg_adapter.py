"""
MUFG Intime (Link Intime) Registrar Playwright Adapter.
Official Source: https://in.mpms.mufg.com/Initial_Offer/public-issues.html
"""
import time
from typing import List, Dict, Any, Optional
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from app.automation.base_adapter import BaseRegistrarAdapter, DiscoveredIpo, AllotmentResult, AllotmentStatus, parse_allotment_status
from app.config import settings

class MufgIntimeRegistrarAdapter(BaseRegistrarAdapter):
    slug = "mufg"
    name = "MUFG Intime"
    base_url = settings.mufg_base_url

    def validate_page(self, page: Page) -> bool:
        title = page.title()
        if "rejected" in title.lower() or "blocked" in title.lower():
            return False
        return page.query_selector("#ddlCompany") is not None

    def fetch_ipo_list(self, page: Page) -> List[DiscoveredIpo]:
        """Fetch available IPO options from MUFG Intime."""
        page.goto(self.base_url, wait_until="networkidle", timeout=settings.default_timeout_ms)
        time.sleep(2)

        if "rejected" in page.title().lower():
            raise RuntimeError("MUFG Intime returned 'Request Rejected'. Access restricted.")

        # Wait for #ddlCompany select dropdown
        page.wait_for_selector("#ddlCompany", timeout=10000)
        
        raw_options = page.eval_on_selector_all("#ddlCompany option", """
            elements => elements.map(el => ({
                value: el.value.trim(),
                text: el.textContent.trim()
            }))
        """)

        ipos: List[DiscoveredIpo] = []
        for opt in raw_options:
            val = opt.get("value")
            txt = opt.get("text")
            # Filter out default placeholder option (value 0 or "Select Company")
            if val and val != "0" and "select" not in txt.lower():
                ipos.append(DiscoveredIpo(source_option_id=val, name=txt))

        return ipos

    def check_allotment(self, page: Page, source_option_id: str, pan: str) -> AllotmentResult:
        """Sequential allotment lookup for MUFG Intime."""
        page.goto(self.base_url, wait_until="networkidle", timeout=settings.default_timeout_ms)
        time.sleep(2)

        if "rejected" in page.title().lower():
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="ACCESS_REJECTED",
                sanitized_error="Access was rejected by MUFG Intime registrar server.",
                source_url=self.base_url
            )

        # Check if captcha challenge is active or required
        captcha_visible = page.is_visible("#txtCaptch")
        if captcha_visible:
            return AllotmentResult(
                status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                error_category="CAPTCHA_REQUIRED",
                sanitized_error="CAPTCHA input is currently required by MUFG Intime.",
                source_url=self.base_url
            )

        try:
            # 1. Select company from #ddlCompany
            page.wait_for_selector("#ddlCompany", timeout=10000)
            page.select_option("#ddlCompany", value=source_option_id)
            time.sleep(1)

            # 2. Ensure PAN radio is checked
            pan_radio = page.query_selector("input[name='gender'][value='PAN']")
            if pan_radio:
                pan_radio.check()
                time.sleep(0.5)

            # 3. Enter PAN into #txtStat
            pan_input = page.wait_for_selector("#txtStat", timeout=5000)
            pan_input.fill(pan)
            time.sleep(0.5)

            # Handle native JS dialogs if triggered
            dialog_texts = []
            page.on("dialog", lambda d: (dialog_texts.append(d.message), d.accept()))

            # 4. Click Submit (#btnsearc)
            page.click("#btnsearc")
            time.sleep(3)

            # 5. Check if custom dialog opened (#lblMessage)
            lbl_msg = page.query_selector("#lblMessage")
            if lbl_msg and page.is_visible("#lblMessage"):
                msg_text = lbl_msg.inner_text().strip()
                # Dismiss dialog
                try:
                    page.click(".ui-dialog-buttonpane button")
                except Exception:
                    pass

                if "no record" in msg_text.lower() or "not found" in msg_text.lower():
                    return AllotmentResult(
                        status=AllotmentStatus.NOT_ALLOTTED,
                        result_details=f"Official response: {msg_text}",
                        source_url=self.base_url
                    )
                if "captcha" in msg_text.lower():
                    return AllotmentResult(
                        status=AllotmentStatus.MANUAL_VERIFICATION_REQUIRED,
                        error_category="CAPTCHA_CHALLENGE",
                        sanitized_error=f"Registrar prompt: {msg_text}",
                        source_url=self.base_url
                    )

                parsed_status, applied, allotted = parse_allotment_status(msg_text)
                return AllotmentResult(
                    status=parsed_status,
                    result_details=f"Official response: {msg_text}",
                    shares_applied=str(applied) if applied is not None else None,
                    shares_allotted=str(allotted) if allotted is not None else None,
                    source_url=self.base_url
                )

            # 6. Check if results table #tbl_DetSec is visible
            tbl = page.query_selector("#tbl_DetSec")
            if tbl and page.is_visible("#tbl_DetSec"):
                table_text = tbl.inner_text().strip()
                parsed_status, applied, allotted = parse_allotment_status(table_text)
                return AllotmentResult(
                    status=parsed_status if parsed_status != AllotmentStatus.UNKNOWN else AllotmentStatus.ALLOTTED,
                    result_details=table_text,
                    shares_applied=str(applied) if applied is not None else None,
                    shares_allotted=str(allotted) if allotted is not None else None,
                    source_url=self.base_url
                )

            # Check if any alert was caught
            if dialog_texts:
                alert_msg = " ".join(dialog_texts)
                parsed_status, applied, allotted = parse_allotment_status(alert_msg)
                return AllotmentResult(
                    status=parsed_status,
                    result_details=f"Official response: {alert_msg}",
                    shares_applied=str(applied) if applied is not None else None,
                    shares_allotted=str(allotted) if allotted is not None else None,
                    source_url=self.base_url
                )

            return AllotmentResult(
                status=AllotmentStatus.UNKNOWN,
                error_category="UNEXPECTED_PAGE_STRUCTURE",
                sanitized_error="Neither result table nor confirmation dialog was detected.",
                source_url=self.base_url
            )

        except PlaywrightTimeoutError:
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="TIMEOUT",
                sanitized_error="Timed out waiting for MUFG Intime controls or response.",
                source_url=self.base_url
            )
        except Exception as e:
            return AllotmentResult(
                status=AllotmentStatus.CHECK_FAILED,
                error_category="AUTOMATION_ERROR",
                sanitized_error=f"Error during MUFG check: {str(e)[:100]}",
                source_url=self.base_url
            )
