"""HTTP access shared by every provider: timeouts, bounded retries, request count."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import requests

from src.providers.base import ProviderError

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}
DEFAULT_USER_AGENT = "job-market-alerts/0.1 (personal job alert POC)"


class HttpClient:
    """Thin wrapper over ``requests.Session``.

    Retries only transient failures (network errors and ``RETRY_STATUSES``)
    with exponential backoff (1 s, 2 s, 4 s...). Any other status ends the
    call at once with a ``ProviderError``.
    """

    def __init__(
        self,
        company_key: str,
        session: requests.Session | None = None,
        headers: dict | None = None,
        timeout: float = 20.0,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.company_key = company_key
        self.session = session or requests.Session()
        self.session.headers.update(headers or {})
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        self.request_count = 0

    def send(
        self,
        method: str,
        url: str,
        json_body: dict | None = None,
        accept: Callable[[int], bool] = lambda status: status == 200,
    ) -> requests.Response:
        last_error = "unknown error"
        for attempt in range(1, self.max_retries + 1):
            self.request_count += 1
            try:
                response = self.session.request(method, url, json=json_body, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if accept(response.status_code):
                    return response
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in RETRY_STATUSES:
                    break
            if attempt < self.max_retries:
                backoff = 2 ** (attempt - 1)
                log.warning("%s: %s on %s (attempt %d), retrying in %ss",
                            self.company_key, last_error, url, attempt, backoff)
                self._sleep(backoff)
        raise ProviderError(f"{self.company_key}: {method} {url} failed: {last_error}")
