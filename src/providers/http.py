"""HTTP access shared by every provider: timeouts, bounded retries, request count."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from urllib.parse import urlsplit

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


class RobotsPolicy:
    """robots.txt rules for one host, with the ``*`` and ``$`` wildcards.

    ``urllib.robotparser`` ignores wildcards, so a rule such as
    ``Disallow: /*?q=`` (jobs.sap.com) would be missed. Semantics follow
    RFC 9309: the group for our user agent if any, else ``*``; the longest
    matching rule wins and ``Allow`` wins a tie.
    """

    def __init__(self, robots_txt: str, user_agent: str) -> None:
        token = user_agent.split("/")[0].strip().lower()
        groups: list[tuple[set[str], list[tuple[bool, str]]]] = []
        agents: set[str] = set()
        rules: list[tuple[bool, str]] = []
        last_was_agent = False
        for raw in robots_txt.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            field, value = (part.strip() for part in line.split(":", 1))
            field = field.lower()
            if field == "user-agent":
                if not last_was_agent and (agents or rules):
                    groups.append((agents, rules))
                    agents, rules = set(), []
                agents.add(value.lower())
                last_was_agent = True
            elif field in ("allow", "disallow"):
                last_was_agent = False
                if value:
                    rules.append((field == "allow", value))
            else:
                last_was_agent = False
        if agents or rules:
            groups.append((agents, rules))
        mine = [r for a, r in groups if token in a]
        self.rules = [rule for group in (mine or [r for a, r in groups if "*" in a]) for rule in group]

    @staticmethod
    def _matches(pattern: str, path: str) -> bool:
        regex = re.escape(pattern).replace(r"\*", ".*")
        if regex.endswith(r"\$"):
            regex = regex[:-2] + "$"
        return re.match(regex, path) is not None

    def allows(self, url: str) -> bool:
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: tuple[int, bool] | None = None
        for allow, pattern in self.rules:
            if self._matches(pattern, path):
                candidate = (len(pattern), allow)
                if best is None or candidate[0] > best[0] or (candidate[0] == best[0] and allow):
                    best = candidate
        return True if best is None else best[1]


class RobotsGuard:
    """Reads robots.txt once per host and refuses disallowed URLs."""

    def __init__(self, http: HttpClient, user_agent: str = DEFAULT_USER_AGENT) -> None:
        self.http = http
        self.user_agent = user_agent
        self._policies: dict[str, RobotsPolicy] = {}

    def check(self, url: str) -> None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._policies:
            # RFC 9309: a 4xx robots.txt means "no restrictions"; 5xx is retried and then fails.
            response = self.http.send("GET", f"{origin}/robots.txt", accept=lambda s: s < 500)
            text = response.text if response.status_code == 200 else ""
            self._policies[origin] = RobotsPolicy(text, self.user_agent)
        if not self._policies[origin].allows(url):
            raise ProviderError(f"{self.http.company_key}: robots.txt disallows {url}")

    def get_text(self, url: str) -> str:
        self.check(url)
        return self.http.send("GET", url).text
