import asyncio
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class BrowserManager:
    """
    Manages connection to an existing Chrome browser via CDP.

    Chrome must be launched with:
        /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome \\
            --remote-debugging-port=9222 \\
            --user-data-dir=./chrome_profile
    """

    def __init__(self, cdp_url: str = "http://localhost:9222"):
        self.cdp_url = cdp_url
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    async def connect(self) -> Page:
        """Connect to Chrome via CDP and return the active page."""
        logger.info(f"Connecting to Chrome at {self.cdp_url}")

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.connect_over_cdp(self.cdp_url)

        # Get the default context (the one with the user's session)
        contexts = self._browser.contexts
        if not contexts:
            raise RuntimeError("No browser contexts found. Is Chrome running?")

        self._context = contexts[0]

        # Get the active page or first page
        pages = self._context.pages
        if not pages:
            raise RuntimeError("No pages found. Please open a tab in Chrome.")

        self._page = pages[0]
        logger.info(f"Connected to page: {self._page.url}")

        return self._page

    @property
    def page(self) -> Page:
        """Get the current page."""
        if self._page is None:
            raise RuntimeError("Not connected. Call connect() first.")
        return self._page

    async def get_page_html(self) -> str:
        """Get the full HTML content of the current page."""
        return await self.page.content()

    async def get_element_html(self, selector: str) -> Optional[str]:
        """Get the outer HTML of a specific element."""
        element = await self.page.query_selector(selector)
        if element:
            return await element.evaluate("el => el.outerHTML")
        return None

    async def click(self, selector: str, timeout: int = 5000):
        """Click an element by selector."""
        logger.debug(f"Clicking: {selector}")
        await self.page.click(selector, timeout=timeout)

    async def wait_for_selector(self, selector: str, timeout: int = 10000):
        """Wait for an element to appear."""
        await self.page.wait_for_selector(selector, timeout=timeout)

    async def wait_for_navigation(self, timeout: int = 10000):
        """Wait for page navigation to complete."""
        await self.page.wait_for_load_state("networkidle", timeout=timeout)

    async def screenshot(self, path: str):
        """Take a screenshot of the current page."""
        await self.page.screenshot(path=path)

    async def close(self):
        """Disconnect from the browser (does not close Chrome)."""
        if self._playwright:
            await self._playwright.stop()
            logger.info("Disconnected from Chrome")
