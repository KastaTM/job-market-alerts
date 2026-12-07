"""Generic adapter for career sites that publish a sitemap of job pages and
schema.org ``JobPosting`` JSON-LD on each page.

Used for SAP (jobs.sap.com, verified 2026-12-07; see docs/ATS_ANALYSIS.md):

* ``robots.txt`` allows everything except search URLs (``/*?q=``,
  ``/*?keyword=``...), and SmartRecruiters' own API (the platform behind
  jobs.sap.com) is disallowed for every crawler but LinkedIn's, so the API is
  not used.
* ``GET /en/jobs/sitemap.xml`` lists every open job (~1300) as
  ``/en/jobs/<numeric id>/<english-slug>/`` in a single request.
* Each job page has ``<script type="application/ld+json">`` with
  ``"@type": "JobPosting"``: ``title``, ``datePosted`` and ``jobLocation``.

The listing has no title, so it is derived from the URL slug
("senior-data-scientist-..." -> "senior data scientist ..."), which is enough
for the title pre-filter; ``enrich`` then reads the real title, location and
date from the JSON-LD of the few postings that pass it.
"""

from __future__ import annotations

import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from urllib.parse import unquote

import requests

from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.http import DEFAULT_USER_AGENT, HttpClient, RobotsGuard

log = logging.getLogger(__name__)

DEFAULT_JOB_PATTERN = r"/jobs/(?P<id>\d+)/(?P<slug>[^/?#]+)/?$"
LD_JSON = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


class SitemapJsonLdProvider(JobProvider):
    def __init__(
        self,
        company_key: str,
        company_name: str,
        sitemap_url: str,
        job_pattern: str = DEFAULT_JOB_PATTERN,
        timeout: float = 20.0,
        page_delay: float = 0.5,
        max_retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not sitemap_url.startswith("https://"):
            raise ValueError(f"{company_key}: sitemap_url must be an https URL, got {sitemap_url!r}")
        self.company_key = company_key
        self.company_name = company_name
        self.sitemap_url = sitemap_url
        self.job_pattern = re.compile(job_pattern)
        if {"id", "slug"} - set(self.job_pattern.groupindex):
            raise ValueError(f"{company_key}: job_pattern needs the named groups 'id' and 'slug'")
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key, session=session,
            headers={"Accept": "text/html,application/xml", "Accept-Language": "en-US", "User-Agent": user_agent},
            timeout=timeout, max_retries=max_retries, sleep=sleep,
        )
        self.robots = RobotsGuard(self.http, user_agent)
        self._sleep = sleep

    def list_postings(self) -> list[JobPosting]:
        try:
            root = ET.fromstring(self.robots.get_text(self.sitemap_url))
        except ET.ParseError as exc:
            raise ProviderError(f"{self.company_key}: invalid sitemap: {exc}") from exc
        if root.tag != f"{SITEMAP_NS}urlset":
            raise ProviderError(f"{self.company_key}: {self.sitemap_url} is not a <urlset> sitemap")
        postings: dict[str, JobPosting] = {}
        for loc in root.iter(f"{SITEMAP_NS}loc"):
            url = (loc.text or "").strip()
            match = self.job_pattern.search(url)
            if not match or match.group("id") in postings:
                continue
            job_id = match.group("id")
            postings[job_id] = JobPosting(
                company_key=self.company_key,
                company=self.company_name,
                job_id=job_id,
                title=slug_to_title(match.group("slug")),
                locations=(),
                url=url,
                extra={"id_hints": (job_id,)},
            )
        log.info("%s: %d postings listed (%d requests)", self.company_key, len(postings), self.http.request_count)
        return list(postings.values())

    def enrich(self, posting: JobPosting) -> JobPosting:
        self._sleep(self.page_delay)
        job = find_job_posting(self.robots.get_text(posting.url))
        if job is None:
            raise ProviderError(f"{self.company_key}: no JobPosting JSON-LD in {posting.url}")
        locations, country = job_locations(job.get("jobLocation"))
        return posting.with_updates(
            title=" ".join(str(job.get("title") or posting.title).split()),
            locations=locations,
            posted_date=(str(job.get("datePosted") or "")[:10] or None),
            country=country,
            detailed=True,
        )


def slug_to_title(slug: str) -> str:
    return " ".join(re.split(r"[-_+]+", unquote(slug)))


def find_job_posting(html: str) -> dict | None:
    for block in LD_JSON.findall(html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def job_locations(value) -> tuple[tuple[str, ...], str | None]:
    places = value if isinstance(value, list) else [value] if value else []
    locations, country = [], None
    for place in places:
        if not isinstance(place, dict):
            continue
        address = place.get("address") if isinstance(place.get("address"), dict) else {}
        locality, ctry = address.get("addressLocality"), address.get("addressCountry")
        if isinstance(ctry, dict):
            ctry = ctry.get("name")
        text = address.get("name") or place.get("name") or ", ".join(p for p in (locality, ctry) if p)
        if locality and locality not in (text or ""):
            text = f"{locality}, {text}" if text else locality
        if text:
            locations.append(str(text))
        country = country or ctry
    return tuple(dict.fromkeys(locations)), country
