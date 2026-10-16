"""
Playwright Browser Lifecycle Manager.
Provides managed Chromium instances, fresh contexts, and safe resource cleanup.
"""
from typing import Optional
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page, Playwright

CHROME_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"

class BrowserManager:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None

    def start(self):
        if not self._playwright:
            self._playwright = sync_playwright().start()
        if not self._browser or not self._browser.is_connected():
            self._browser = self._playwright.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"]
            )

    def new_context(self) -> BrowserContext:
        self.start()
        return self._browser.new_context(
            user_agent=CHROME_USER_AGENT,
            viewport={"width": 1366, "height": 768},
            locale="en-US",
            ignore_https_errors=True
        )

    def close(self):
        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
