from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

import requests
from bs4 import BeautifulSoup

from .config import config
from .logger import get_logger
from .parser import ParserOptions, parse_products
from .utils import build_page_url, polite_delay

logger = get_logger(__name__)

ScrapeMode = Literal["static", "dynamic", "auto"]
ProgressCallback = Callable[[str, float], None]


@dataclass
class ScrapeResult:
    records: list[dict]
    pages_scraped: int
    failed_urls: list[str]
    diagnostics: list[dict]


class WebScraper:
    def __init__(self, timeout: int | None = None) -> None:
        self.timeout = timeout or config.request_timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": config.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )

    def scrape(
        self,
        url: str,
        pages: int = 1,
        mode: ScrapeMode = "auto",
        parser_options: ParserOptions | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> ScrapeResult:
        records: list[dict] = []
        failed_urls: list[str] = []
        diagnostics: list[dict] = []
        pages = max(1, pages)

        for page_index in range(1, pages + 1):
            page_url = build_page_url(url, page_index)
            self._progress(progress_callback, f"Scraping page {page_index}: {page_url}", page_index / (pages + 2))

            try:
                html = self.fetch_html(page_url, mode)
                diagnostic = diagnose_html(html, page_url, mode)
                soup = BeautifulSoup(html, "lxml")
                page_records = parse_products(soup, page_url, parser_options)
                if not page_records and mode == "auto":
                    self._progress(
                        progress_callback,
                        f"No static products found on page {page_index}; trying dynamic render",
                        page_index / (pages + 2),
                    )
                    html = self.fetch_dynamic_html(page_url)
                    diagnostic = diagnose_html(html, page_url, "dynamic")
                    soup = BeautifulSoup(html, "lxml")
                    page_records = parse_products(soup, page_url, parser_options)
                diagnostic["records_found"] = len(page_records)
                if not page_records and diagnostic["status"] == "ok":
                    diagnostic["status"] = "no_products_detected"
                    diagnostic["message"] = "The page loaded, but product cards were not detected with the current parser settings."
                diagnostics.append(diagnostic)
                records.extend(page_records)
                logger.info("Scraped %s records from %s", len(page_records), page_url)
            except Exception as exc:  # noqa: BLE001 - log and continue to later pages
                logger.exception("Failed to scrape %s: %s", page_url, exc)
                failed_urls.append(page_url)
                diagnostics.append(
                    {
                        "url": page_url,
                        "mode": mode,
                        "status": "request_failed",
                        "message": str(exc),
                        "records_found": 0,
                    }
                )

            if page_index < pages:
                polite_delay()

        return ScrapeResult(
            records=records,
            pages_scraped=pages - len(failed_urls),
            failed_urls=failed_urls,
            diagnostics=diagnostics,
        )

    def fetch_html(self, url: str, mode: ScrapeMode = "auto") -> str:
        if mode == "dynamic":
            return self.fetch_dynamic_html(url)

        try:
            return self.fetch_static_html(url)
        except requests.RequestException:
            if mode == "auto":
                logger.info("Static request failed for %s; falling back to Selenium", url)
                return self.fetch_dynamic_html(url)
            raise

    def fetch_static_html(self, url: str) -> str:
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def fetch_dynamic_html(self, url: str, scrolls: int = 4) -> str:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--window-size=1440,1200")
        options.add_argument(f"--user-agent={config.user_agent}")

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        try:
            driver.get(url)
            driver.implicitly_wait(8)
            for _ in range(scrolls):
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                polite_delay()
            return driver.page_source
        finally:
            driver.quit()

    @staticmethod
    def _progress(callback: ProgressCallback | None, message: str, progress: float) -> None:
        if callback:
            callback(message, min(max(progress, 0.0), 1.0))


def diagnose_html(html: str, url: str, mode: str) -> dict:
    lowered = html.lower()
    blocked_markers = [
        "captcha",
        "robot check",
        "enter the characters you see below",
        "sorry, we just need to make sure you're not a robot",
        "automated access",
        "access denied",
        "forbidden",
        "unusual traffic",
        "cloudflare",
        "are you a human",
    ]
    if any(marker in lowered for marker in blocked_markers):
        return {
            "url": url,
            "mode": mode,
            "status": "blocked_or_captcha",
            "message": "This website appears to be showing a bot check, CAPTCHA, or access restriction.",
            "html_length": len(html),
        }
    if len(html.strip()) < 500:
        return {
            "url": url,
            "mode": mode,
            "status": "thin_html",
            "message": "The response was very small, which often means the site requires JavaScript rendering or blocked the request.",
            "html_length": len(html),
        }
    return {
        "url": url,
        "mode": mode,
        "status": "ok",
        "message": "The page loaded successfully.",
        "html_length": len(html),
    }
