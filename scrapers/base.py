"""
Base scraper classes shared by all data sources.

BaseScraper            — plain HTTP (free public sites)
AuthenticatedScraper   — session-based login (WordPress / simple form auth)
PlaywrightScraper      — headless Chromium for JS-heavy login flows
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from config import get_settings


class BaseScraper(ABC):
    """
    HTTP scraper with polite delays, configurable User-Agent, and retry logic.
    Subclasses implement fetch_* methods.
    """

    BASE_HEADERS = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
    }

    def __init__(self) -> None:
        settings = get_settings()
        self._delay = settings.request_delay_seconds
        self._timeout = settings.request_timeout
        headers = {**self.BASE_HEADERS, "User-Agent": settings.user_agent}
        self.client = httpx.Client(
            headers=headers,
            timeout=self._timeout,
            follow_redirects=True,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.client.close()

    def _sleep(self) -> None:
        time.sleep(self._delay)

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def fetch_html(self, url: str, params: Optional[dict] = None) -> BeautifulSoup:
        """Fetch a URL and return a parsed BeautifulSoup document."""
        self._sleep()
        response = self.client.get(url, params=params)
        response.raise_for_status()
        return BeautifulSoup(response.text, "lxml")

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def fetch_json(self, url: str, params: Optional[dict] = None) -> Any:
        """Fetch a URL and return parsed JSON."""
        self._sleep()
        response = self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()


class AuthenticatedScraper(BaseScraper):
    """
    Extends BaseScraper with session-based login support.
    Used for sites with simple HTML form authentication (WordPress, etc.).
    Subclasses must implement authenticate() and _is_authenticated().
    """

    def __init__(self, username: str, password: str) -> None:
        super().__init__()
        self.username = username
        self.password = password
        self._authenticated = False

    def ensure_authenticated(self) -> None:
        """Call before any scrape — authenticates if not already done."""
        if not self._authenticated or not self._is_authenticated():
            self.authenticate()
            self._authenticated = True

    @abstractmethod
    def authenticate(self) -> None:
        """Perform login and populate self.client's cookie jar."""
        ...

    def _is_authenticated(self) -> bool:
        """
        Override in subclasses to check if the current session is still valid
        (e.g. check for a specific cookie name).
        """
        return self._authenticated

    def post_form(self, url: str, data: dict[str, str]) -> httpx.Response:
        """POST a form with retry logic."""
        @retry(
            retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=10),
            reraise=True,
        )
        def _post():
            return self.client.post(url, data=data)

        return _post()


class BaseAPIClient:
    """
    Thin wrapper around httpx for REST API clients (e.g. The Odds API).
    No HTML parsing — just JSON.
    """

    def __init__(self, base_url: str, api_key: str, api_key_param: str = "apiKey") -> None:
        settings = get_settings()
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._api_key_param = api_key_param
        self.client = httpx.Client(
            headers={"User-Agent": settings.user_agent},
            timeout=settings.request_timeout,
            follow_redirects=True,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.client.close()

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def get(self, endpoint: str, params: Optional[dict] = None) -> Any:
        merged = {self._api_key_param: self._api_key, **(params or {})}
        url = f"{self._base_url}/{endpoint.lstrip('/')}"
        response = self.client.get(url, params=merged)
        response.raise_for_status()
        return response.json()


class PlaywrightScraper:
    """
    Headless Chromium browser scraper for JS-heavy sites.
    Uses Playwright to perform login, then exports cookies to an httpx.Client
    for subsequent efficient HTTP requests.

    Requires: playwright install chromium
    """

    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password
        self._cookies: list[dict] = []
        self._http_client: Optional[httpx.Client] = None

    def _get_playwright_cookies_as_httpx(self) -> dict[str, str]:
        return {c["name"]: c["value"] for c in self._cookies}

    def login(self, login_url: str, username_selector: str, password_selector: str,
              submit_selector: str, success_check: str = "") -> None:
        """
        Navigate to login page, fill credentials, submit, and capture cookies.

        Args:
            login_url: Full URL of the login page
            username_selector: CSS selector for the username input
            password_selector: CSS selector for the password input
            submit_selector: CSS selector for the submit button
            success_check: Text that should appear after successful login (optional)
        """
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            context = browser.new_context(
                user_agent=get_settings().user_agent,
            )
            page = context.new_page()

            page.goto(login_url, wait_until="networkidle")
            page.fill(username_selector, self.username)
            page.fill(password_selector, self.password)
            page.click(submit_selector)
            page.wait_for_load_state("networkidle")

            if success_check and success_check not in page.content():
                raise RuntimeError(
                    f"Login to {login_url} may have failed — "
                    f"'{success_check}' not found in page after submit."
                )

            self._cookies = context.cookies()
            browser.close()

        settings = get_settings()
        cookie_dict = self._get_playwright_cookies_as_httpx()
        self._http_client = httpx.Client(
            headers={"User-Agent": settings.user_agent},
            cookies=cookie_dict,
            timeout=settings.request_timeout,
            follow_redirects=True,
        )

    def fetch_html(self, url: str) -> BeautifulSoup:
        if self._http_client is None:
            raise RuntimeError("Call login() before fetch_html()")
        time.sleep(get_settings().request_delay_seconds)
        response = self._http_client.get(url)
        response.raise_for_status()
        return BeautifulSoup(response.text, "lxml")

    def fetch_json(self, url: str, params: Optional[dict] = None) -> Any:
        if self._http_client is None:
            raise RuntimeError("Call login() before fetch_json()")
        time.sleep(get_settings().request_delay_seconds)
        response = self._http_client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def close(self) -> None:
        if self._http_client:
            self._http_client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
