"""Avature career-site adapter (server-rendered search pages).

Contract verified on 2026-12-07 against mercadona.avature.net and
jobs.siemens.com (see docs/ATS_ANALYSIS.md):

* ``GET {base}/SearchJobs/?jobRecordsPerPage=6&jobOffset=N`` returns 6
  ``<article>`` results per page (larger page sizes are ignored). The title
  link is ``<h3 class="article__header__text__title"><a href=".../JobDetail/<slug>/<id>">``
  and ``.article__header__text__subtitle`` holds contract type and town
  (Mercadona) or city, state, country and job id (Siemens).
* The total is in ``.list-controls__text__legend`` ("Mostrando 1-6 de 299
  resultados"); Siemens shows "999+", which is treated as unknown.
* An offset past the end returns no results.
* ``robots.txt`` allows ``/*/Careers`` and only disallows ``*qtvc=`` URLs.
  The RSS feed ``/SearchJobs/feed/`` exists but always returns the same 20
  items, so it cannot replace the search pages.
* Mercadona's job pages have no JSON-LD: listing data is all there is, so
  ``enrich`` makes no request.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from urllib.parse import urljoin

import requests

from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.htmltext import TextCapture
from src.providers.http import DEFAULT_USER_AGENT, HttpClient, RobotsGuard

log = logging.getLogger(__name__)

PAGE_SIZE = 6
MAX_PAGES = 120  # 720 postings; Mercadona has ~300
JOB_HREF = re.compile(r"/JobDetail/(?:[^/?#]*/)?(\d+)/?(?:[?#]|$)")


class AvatureProvider(JobProvider):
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
        self.base_url = base_url.rstrip("/")  # e.g. https://mercadona.avature.net/es_ES/Careers
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key, session=session,
            headers={"Accept": "text/html,application/xhtml+xml", "User-Agent": user_agent},
            timeout=timeout, max_retries=max_retries, sleep=sleep,
        )
        self.robots = RobotsGuard(self.http, user_agent)
        self._sleep = sleep

    def search_url(self, offset: int) -> str:
        return f"{self.base_url}/SearchJobs/?jobRecordsPerPage={PAGE_SIZE}&jobOffset={offset}"

    def list_postings(self) -> list[JobPosting]:
        postings: dict[str, JobPosting] = {}
        total: int | None = None
        offset = 0
        for page_number in range(MAX_PAGES):
            if page_number:
                self._sleep(self.page_delay)
            page = parse_search_page(self.robots.get_text(self.search_url(offset)))
            if page_number == 0:
                total = page.total
                if not page.rows and not page.legend_found:
                    raise ProviderError(
                        f"{self.company_key}: no results and no result count in {self.search_url(0)}; "
                        "not a recognised Avature search page"
                    )
            new = 0
            for job_id, title, href, location in page.rows:
                if job_id not in postings:
                    postings[job_id] = self._posting(job_id, title, href, location)
                    new += 1
            offset += len(page.rows)
            if not page.rows or not new or (total is not None and offset >= total):
                break
        else:
            log.warning("%s: stopped after %d pages; more postings may exist", self.company_key, MAX_PAGES)
        log.info("%s: %d postings listed (total reported %s, %d requests)",
                 self.company_key, len(postings), total, self.http.request_count)
        return list(postings.values())

    def _posting(self, job_id: str, title: str, href: str, location: str) -> JobPosting:
        locations = [location] if location else []
        # Mercadona appends the province to the title ("Operador de Loja - Faro")
        # while the subtitle only names the town ("Loulé").
        if " - " in title:
            locations.append(title.rsplit(" - ", 1)[1].strip())
        return JobPosting(
            company_key=self.company_key,
            company=self.company_name,
            job_id=job_id,
            title=title,
            locations=tuple(dict.fromkeys(loc for loc in locations if loc)),
            url=urljoin(self.base_url + "/", href),
            detailed=True,
            extra={"id_hints": (job_id,)},
        )

    def enrich(self, posting: JobPosting) -> JobPosting:
        return posting  # job pages add no structured data


class SearchPage:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, str]] = []  # (job_id, title, href, location)
        self.total: int | None = None
        self.legend_found = False


class _SearchParser(TextCapture):
    def __init__(self) -> None:
        super().__init__()
        self.page = SearchPage()
        self._in_title = 0
        self._current: str | None = None
        self._seen: dict[str, int] = {}

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "h3" and "article__header__text__title" in classes:
            self._in_title += 1
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag == "h3" and self._in_title:
            self._in_title -= 1

    def start(self, tag, attrs):
        if self.capturing:
            return
        classes = (attrs.get("class") or "").split()
        if tag == "a" and self._in_title:
            match = JOB_HREF.search(attrs.get("href") or "")
            if match:
                href = attrs["href"]
                self.capture("a", lambda text: self._add(match.group(1), text, href))
        elif "article__header__text__subtitle" in classes and self._current:
            self.capture(tag, self._add_location)
        elif "list-controls__text__legend" in classes:
            self.page.legend_found = True
            self.capture(tag, self._set_total)

    def _add(self, job_id: str, title: str, href: str) -> None:
        self._current = job_id
        if job_id not in self._seen and title:
            self._seen[job_id] = len(self.page.rows)
            self.page.rows.append((job_id, title, href, ""))

    def _add_location(self, text: str) -> None:
        index = self._seen.get(self._current)
        if index is not None and not self.page.rows[index][3]:
            job_id, title, href, _ = self.page.rows[index]
            self.page.rows[index] = (job_id, title, href, text.replace("\xa0", " ").strip(" |•"))

    def _set_total(self, text: str) -> None:
        match = re.search(r"(\d[\d.,]*)\s*(\+)?\s*\D*$", text)
        if match and not match.group(2) and self.page.total is None:
            self.page.total = int(re.sub(r"\D", "", match.group(1)))


def parse_search_page(html: str) -> SearchPage:
    parser = _SearchParser()
    parser.feed(html)
    parser.close()
    return parser.page
