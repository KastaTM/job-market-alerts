"""Teamtailor career-site adapter (public RSS feed).

Contract verified on 2026-12-07 against empleo.sanitas.es and
careers.vueling.com (see docs/ATS_ANALYSIS.md):

* ``GET {base}/jobs.rss?offset=N`` returns up to 100 ``<item>`` per call
  (Sanitas: 100 at offset 0, the remaining 59 at offset 100). Each item has
  ``title``, ``link`` (``/jobs/<numeric id>-<slug>``), ``pubDate`` (RFC 2822)
  and ``tt:locations/tt:location`` with ``tt:name``, ``tt:city`` and
  ``tt:country``.
* ``robots.txt`` only disallows /app/, /messages/, /messenger/,
  /facebook/tab/ and /jobs/internal/.

The feed already carries every field the pipeline needs, so ``enrich`` makes
no request.
"""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from email.utils import parsedate_to_datetime

import requests

from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.http import DEFAULT_USER_AGENT, HttpClient, RobotsGuard

log = logging.getLogger(__name__)

TT = "{https://teamtailor.com/locations}"
JOB_ID = re.compile(r"/jobs/(\d+)")
MAX_PAGES = 50


class TeamtailorProvider(JobProvider):
    def __init__(
        self,
        company_key: str,
        company_name: str,
        base_url: str,
        timeout: float = 20.0,
        page_delay: float = 0.5,
        max_retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not base_url.startswith("https://"):
            raise ValueError(f"{company_key}: base_url must be an https URL, got {base_url!r}")
        self.company_key = company_key
        self.company_name = company_name
        self.base_url = base_url.rstrip("/")
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key, session=session,
            headers={"Accept": "application/rss+xml, application/xml", "User-Agent": user_agent},
            timeout=timeout, max_retries=max_retries, sleep=sleep,
        )
        self.robots = RobotsGuard(self.http, user_agent)
        self._sleep = sleep

    def feed_url(self, offset: int) -> str:
        return f"{self.base_url}/jobs.rss?offset={offset}"

    def list_postings(self) -> list[JobPosting]:
        postings: dict[str, JobPosting] = {}
        offset = 0
        for page in range(MAX_PAGES):
            if page:
                self._sleep(self.page_delay)
            items = parse_feed(self.robots.get_text(self.feed_url(offset)), self.company_key)
            new = 0
            for item in items:
                posting = self._posting(item)
                if posting and posting.job_id not in postings:
                    postings[posting.job_id] = posting
                    new += 1
            if not items or not new:
                break
            offset += len(items)
        log.info("%s: %d postings listed (%d requests)", self.company_key, len(postings), self.http.request_count)
        return list(postings.values())

    def _posting(self, item: dict) -> JobPosting | None:
        match = JOB_ID.search(item["link"])
        if not match or not item["title"]:
            return None
        return JobPosting(
            company_key=self.company_key,
            company=self.company_name,
            job_id=match.group(1),
            title=item["title"],
            locations=item["locations"],
            url=item["link"],
            posted_date=item["posted_date"],
            country=item["country"],
            detailed=True,
            extra={"id_hints": (match.group(1),)},
        )

    def enrich(self, posting: JobPosting) -> JobPosting:
        return posting  # the feed already has locations and date


def parse_feed(xml_text: str, company_key: str = "") -> list[dict]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ProviderError(f"{company_key}: invalid RSS feed: {exc}") from exc
    if root.find("channel") is None:
        raise ProviderError(f"{company_key}: not an RSS feed (no <channel>)")
    items = []
    for node in root.iter("item"):
        locations, country = [], None
        for loc in node.iter(f"{TT}location"):
            name, city, ctry = (" ".join((loc.findtext(f"{TT}{tag}") or "").split())
                                for tag in ("name", "city", "country"))
            text = ", ".join(dict.fromkeys(part for part in (name, city, ctry) if part))
            if text:
                locations.append(text)
            country = country or ctry or None
        items.append({
            "title": " ".join((node.findtext("title") or "").split()),
            "link": (node.findtext("link") or "").strip(),
            "posted_date": _rfc2822_date(node.findtext("pubDate")),
            "locations": tuple(dict.fromkeys(locations)),
            "country": country,
        })
    return items


def _rfc2822_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError):
        return None
