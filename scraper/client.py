import time
import requests
from scraper.config import SCRAPE_DELAY_SECONDS, USER_AGENT


class HowlerClient:
    def __init__(self, delay_seconds: float = None, max_retries: int = 3):
        self.delay_seconds = delay_seconds if delay_seconds is not None else SCRAPE_DELAY_SECONDS
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self._last_request_time = 0.0

    def fetch_page(self, url: str) -> str:
        """Fetch a page with retry logic and rate limiting."""
        self._rate_limit()
        for attempt in range(self.max_retries):
            response = self.session.get(url, timeout=30)
            if response.status_code == 200:
                return response.text
            if attempt < self.max_retries - 1:
                time.sleep(min(2 ** attempt, 10))
        raise Exception(f"Failed to fetch {url} after {self.max_retries} attempts (status: {response.status_code})")

    def _rate_limit(self):
        """Enforce minimum delay between requests."""
        if self.delay_seconds <= 0:
            return
        elapsed = time.time() - self._last_request_time
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request_time = time.time()
