"""BNP Paribas career site adapter (group.bnpparibas, server-rendered HTML).

Contract verified on 2026-12-08 (see docs/ATS_ANALYSIS.md, section 9):

* ``GET /en/careers/all-job-offers?form[domain][]=<id>...&page=N`` returns 10
  ``<article class="card-offer">`` per page: ``a.card-link`` (href
  ``/en/careers/job-offer/<slug>``), ``h3`` title and ``.offer-location``.
  The filters travel in the URL (no session), and ``li.last a[data-to]``
  gives the last page. Pages past the last one do NOT come back empty (they
  repeat results), so the pager is the stop condition.
* Unfiltered there are ~278 pages; the configured job domains (Data
  Analytics, Data Management, IT...) keep it to a few dozen.
* robots.txt disallows ``*?q=``, ``*?domain=``, ``*?NumPage*`` and other
  query parameters, but not ``form[...]`` or ``page``; it is checked on every
  URL with the wildcard-aware ``RobotsPolicy``.
* The applicant tracking system behind it (Avature, bwelcome.hr.bnpparibas)
  has no public search page (404), so the group site is the only listing.
* Each job page carries a schema.org ``JobPosting`` JSON-LD with the date.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from urllib.parse import urlencode, urljoin

import requests

from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.htmltext import TextCapture
from src.providers.http import DEFAULT_USER_AGENT, HttpClient, RobotsGuard
from src.providers.sitemap_jsonld import find_job_posting, job_locations

log = logging.getLogger(__name__)

MAX_PAGES = 150
SLUG = re.compile(r"/job-offer/([^/?#]+)")


class BnpParibasProvider(JobProvider):
    def __init__(
        self,
        company_key: str,
        company_name: str,
        base_url: str = "https://group.bnpparibas/en/careers/all-job-offers",
        domains: list[int] | None = None,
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
        self.domains = [int(d) for d in (domains or [])]
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key, session=session,
            headers={"Accept": "text/html", "Accept-Language": "en-US", "User-Agent": user_agent},
            timeout=timeout, max_retries=max_retries, sleep=sleep,
        )
        self.robots = RobotsGuard(self.http, user_agent)
        self._sleep = sleep

    def page_url(self, page: int) -> str:
        params = [("form[domain][]", d) for d in self.domains]
        if page > 1:
            params.append(("page", page))
        return f"{self.base_url}?{urlencode(params)}" if params else self.base_url

    def list_postings(self) -> list[JobPosting]:
        postings: dict[str, JobPosting] = {}
        last_page = 1
        page = 1
        while page <= min(last_page, MAX_PAGES):
            if page > 1:
                self._sleep(self.page_delay)
            result = parse_listing(self.robots.get_text(self.page_url(page)))
            if page == 1:
                if not result.cards and result.last_page is None:
                    raise ProviderError(f"{self.company_key}: no job cards in {self.page_url(1)}; layout changed?")
                last_page = result.last_page or 1
            new = 0
            for slug, title, href, location in result.cards:
                if slug not in postings:
                    postings[slug] = JobPosting(
                        company_key=self.company_key, company=self.company_name, job_id=slug, title=title,
                        locations=(location,) if location else (), url=urljoin(self.base_url, href),
                        extra={"id_hints": (slug,)},
                    )
                    new += 1
            if not new:
                break
            page += 1
        if last_page > MAX_PAGES:
            log.warning("%s: %d pages reported, only %d read", self.company_key, last_page, MAX_PAGES)
        log.info("%s: %d postings listed (%d pages reported, %d requests)",
                 self.company_key, len(postings), last_page, self.http.request_count)
        return list(postings.values())

    def enrich(self, posting: JobPosting) -> JobPosting:
        self._sleep(self.page_delay)
        job = find_job_posting(self.robots.get_text(posting.url))
        if job is None:
            return posting.with_updates(detailed=True)  # listing already has title and location
        locations, country = job_locations(job.get("jobLocation"))
        ident = (job.get("identifier") or {}).get("value") if isinstance(job.get("identifier"), dict) else None
        return posting.with_updates(
            # The listing text ("Madrid, Community of Madrid, Spain") is more
            # complete than the JSON-LD ("Madrid, ES"): use the latter only as fallback.
            locations=posting.locations or locations,
            posted_date=(str(job.get("datePosted") or "")[:10] or None),
            country=country,
            detailed=True,
            extra={**posting.extra, "requisition": ident} if ident else posting.extra,
        )


class Listing:
    def __init__(self) -> None:
        self.cards: list[tuple[str, str, str, str]] = []  # (slug, title, href, location)
        self.last_page: int | None = None


class _ListingParser(TextCapture):
    def __init__(self) -> None:
        super().__init__()
        self.listing = Listing()
        self._href: str | None = None
        self._title = ""
        self._in_last = False

    def start(self, tag, attrs):
        if self.capturing:
            return
        classes = (attrs.get("class") or "").split()
        if tag == "a" and "card-link" in classes and SLUG.search(attrs.get("href") or ""):
            self._flush()
            self._href, self._title = attrs["href"], ""
        elif tag == "h3" and self._href and not self._title:
            self.capture("h3", self._set_title)
        elif "offer-location" in classes and self._href:
            self.capture(tag, self._set_location)
        elif tag == "li" and "last" in classes:
            self._in_last = True
        elif tag == "a" and self._in_last and attrs.get("data-to", "").isdigit():
            self.listing.last_page = int(attrs["data-to"])
            self._in_last = False

    def _set_title(self, text: str) -> None:
        self._title = text

    def _set_location(self, text: str) -> None:
        self._add(text)

    def _add(self, location: str) -> None:
        if self._href and self._title:
            self.listing.cards.append((SLUG.search(self._href).group(1), self._title, self._href, location))
        self._href, self._title = None, ""

    def _flush(self) -> None:
        if self._href and self._title:
            self._add("")

    def close(self):
        super().close()
        self._flush()


def parse_listing(html: str) -> Listing:
    parser = _ListingParser()
    parser.feed(html)
    parser.close()
    return parser.listing
