"""SAP SuccessFactors career-site adapter (Career Site Builder, public HTML).

Contract verified on 2026-12-07 against careers.esteve.com and
jobsearch.alstom.com (see docs/ATS_ANALYSIS.md):

* ``GET {base}/search/?q=&startrow=N`` returns server-rendered HTML with up to
  25 postings per page in one of two layouts: a table (``tr.data-row``) or
  tiles (``li.job-tile``). Both link every posting with
  ``<a class="jobTitle-link" href="/job/<slug>/<numeric id>/">``, often more
  than once (desktop / phone variants). The table layout also has
  ``<span class="jobLocation">``; the tile layout may not.
* The result count is in ``.paginationLabel`` ("Results 26 – 50 of 1749") or
  ``#tile-search-results-label`` ("Showing 1 to 10 of 10 Jobs").
* ``GET {base}/job/<slug>/<id>/`` carries schema.org ``JobPosting`` microdata
  as ``<meta itemprop=... content=...>``: either ``addressLocality`` /
  ``addressCountry`` (Esteve) or a single ``streetAddress`` ("Cairo, EG",
  Alstom), and ``datePosted`` in Java format ("Sat Dec 05 02:00:00 UTC 2026").
* ``robots.txt`` disallows ``/services/`` (RSS and JSON endpoints), so they are
  never used; robots.txt is read before crawling and honoured.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests

from src.filters import normalize
from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.http import DEFAULT_USER_AGENT, HttpClient

log = logging.getLogger(__name__)

MAX_PAGES = 200  # 25 postings per page -> 5000 postings; far above any configured site
JOB_HREF = re.compile(r"/job/[^?#]*?/(\d+)/?(?:[?#]|$)")
NUMBER = re.compile(r"\d{1,3}(?:[.,   ]\d{3})+|\d+")
JAVA_DATE = re.compile(r"^[A-Za-z]{3} ([A-Za-z]{3}) (\d{1,2}) [\d:]+ \S+ (\d{4})$")
MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}


class SuccessFactorsProvider(JobProvider):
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
        self.company_key = company_key
        self.company_name = company_name
        self.base_url = base_url.rstrip("/")  # may include a path: https://host/SEAT
        parts = urlsplit(self.base_url)
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError(f"{company_key}: base_url must be an https URL, got {base_url!r}")
        self.origin = f"{parts.scheme}://{parts.netloc}"
        self.user_agent = user_agent
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key,
            session=session,
            headers={
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US",
                "User-Agent": user_agent,
            },
            timeout=timeout,
            max_retries=max_retries,
            sleep=sleep,
        )
        self._sleep = sleep
        self._robots: RobotFileParser | None = None

    # ------------------------------------------------------------- robots
    def _check_robots(self, url: str) -> None:
        if self._robots is None:
            # RFC 9309: a 4xx robots.txt means "no restrictions"; 5xx is retried and then fails.
            response = self.http.send("GET", f"{self.origin}/robots.txt", accept=lambda s: s < 500)
            self._robots = RobotFileParser()
            self._robots.parse(response.text.splitlines() if response.status_code == 200 else [])
        if not self._robots.can_fetch(self.user_agent, url):
            raise ProviderError(f"{self.company_key}: robots.txt disallows {url}")

    def _get_html(self, url: str) -> str:
        self._check_robots(url)
        return self.http.send("GET", url).text

    # ------------------------------------------------------------- listing
    def search_url(self, startrow: int) -> str:
        return f"{self.base_url}/search/?q=&startrow={startrow}"

    def list_postings(self) -> list[JobPosting]:
        postings: dict[str, JobPosting] = {}
        total: int | None = None
        startrow = 0
        for page_number in range(MAX_PAGES):
            if page_number:
                self._sleep(self.page_delay)
            page = parse_search_page(self._get_html(self.search_url(startrow)))
            if total is None:
                total = page.total
            if not page.rows:
                if page_number == 0 and page.total is None:
                    raise ProviderError(
                        f"{self.company_key}: no postings and no result count in {self.search_url(0)}; "
                        "the page layout is not a recognised SuccessFactors search page"
                    )
                if page_number == 0 and page.total:
                    raise ProviderError(
                        f"{self.company_key}: {page.total} results reported but no posting could be parsed"
                    )
                break
            new = 0
            for job_id, title, href, location in page.rows:
                if job_id not in postings:
                    postings[job_id] = self._posting(job_id, title, href, location)
                    new += 1
            startrow += len(page.rows)
            if not new or (total is not None and startrow >= total):
                break
        else:
            log.warning("%s: stopped after %d pages; more postings may exist", self.company_key, MAX_PAGES)

        log.info("%s: %d postings listed (total reported %s, %d requests)",
                 self.company_key, len(postings), total, self.http.request_count)
        return list(postings.values())

    def _posting(self, job_id: str, title: str, href: str, location: str) -> JobPosting:
        return JobPosting(
            company_key=self.company_key,
            company=self.company_name,
            job_id=job_id,
            title=title,
            locations=(location,) if location else (),
            url=urljoin(self.base_url + "/", href),
            external_path=href,
            extra={"id_hints": (job_id,)},
        )

    # -------------------------------------------------------------- detail
    def enrich(self, posting: JobPosting) -> JobPosting:
        self._sleep(self.page_delay)
        detail = parse_job_page(self._get_html(posting.url))
        # Some sites put only the country in the microdata ("ES") while the
        # listing shows the city ("Madrid, MD, ES, 28050"): keep both.
        locations = _drop_contained(detail.locations + posting.locations)
        return posting.with_updates(
            title=detail.title or posting.title,
            locations=locations,
            posted_date=detail.posted_date,
            country=detail.country,
            detailed=True,
        )


# ---------------------------------------------------------------- parsing
class _Capture(HTMLParser):
    """HTMLParser that can collect the text of an element, nested tags included."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._tag: str | None = None
        self._depth = 0
        self._text: list[str] = []
        self._on_done: Callable[[str], None] | None = None

    def capture(self, tag: str, on_done: Callable[[str], None]) -> None:
        self._tag, self._depth, self._text, self._on_done = tag, 1, [], on_done

    @property
    def capturing(self) -> bool:
        return self._tag is not None

    def handle_starttag(self, tag, attrs):
        if self._tag == tag:
            self._depth += 1
        else:
            self.start(tag, dict(attrs))

    def handle_endtag(self, tag):
        if self._tag != tag:
            return
        self._depth -= 1
        if self._depth == 0:
            text = " ".join("".join(self._text).split())
            callback, self._tag, self._on_done = self._on_done, None, None
            callback(text)

    def handle_data(self, data):
        if self._tag is not None:
            self._text.append(data)

    def start(self, tag: str, attrs: dict) -> None:  # overridden
        pass


class SearchPage:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, str]] = []  # (job_id, title, href, location)
        self.total: int | None = None


class _SearchParser(_Capture):
    def __init__(self) -> None:
        super().__init__()
        self.page = SearchPage()
        self._seen: dict[str, int] = {}
        self._current: str | None = None  # job id of the last link seen

    def start(self, tag, attrs):
        if self.capturing:
            return
        classes = (attrs.get("class") or "").split()
        if tag == "a" and "jobTitle-link" in classes:
            match = JOB_HREF.search(attrs.get("href") or "")
            if match:
                self._current = match.group(1)
                href = attrs["href"]
                self.capture("a", lambda text: self._add_link(match.group(1), text, href))
        elif tag == "span" and "jobLocation" in classes and self._current:
            self.capture("span", self._add_location)
        elif "paginationLabel" in classes or attrs.get("id") == "tile-search-results-label":
            self.capture(tag, self._set_total)

    def _add_link(self, job_id: str, title: str, href: str) -> None:
        if job_id not in self._seen and title:
            self._seen[job_id] = len(self.page.rows)
            self.page.rows.append((job_id, title, href, ""))

    def _add_location(self, text: str) -> None:
        index = self._seen.get(self._current)
        if index is not None and text and not self.page.rows[index][3]:
            job_id, title, href, _ = self.page.rows[index]
            self.page.rows[index] = (job_id, title, href, text)

    def _set_total(self, text: str) -> None:
        numbers = NUMBER.findall(text)
        if numbers and self.page.total is None:
            self.page.total = int(re.sub(r"\D", "", numbers[-1]))


def parse_search_page(html: str) -> SearchPage:
    parser = _SearchParser()
    parser.feed(html)
    parser.close()
    return parser.page


class JobDetail:
    def __init__(self) -> None:
        self.title: str | None = None
        self.locations: tuple[str, ...] = ()
        self.posted_date: str | None = None
        self.country: str | None = None


class _DetailParser(_Capture):
    def __init__(self) -> None:
        super().__init__()
        self.addresses: list[dict] = []
        self.props: dict[str, str] = {}
        self.title: str | None = None

    def start(self, tag, attrs):
        prop = attrs.get("itemprop")
        if not prop:
            return
        if prop == "jobLocation":
            self.addresses.append({})
        elif tag == "meta":
            content = (attrs.get("content") or "").strip()
            if prop in ("streetAddress", "addressLocality", "addressCountry") and self.addresses:
                self.addresses[-1].setdefault(prop, content)
            else:
                self.props.setdefault(prop, content)
        elif prop == "title" and not self.capturing:
            self.capture(tag, self._set_title)

    def _set_title(self, text: str) -> None:
        self.title = self.title or text or None


def parse_job_page(html: str) -> JobDetail:
    parser = _DetailParser()
    parser.feed(html)
    parser.close()
    detail = JobDetail()
    detail.title = parser.title
    locations = []
    for address in parser.addresses:
        text = address.get("streetAddress") or ", ".join(
            part for part in (address.get("addressLocality"), address.get("addressCountry")) if part)
        if text and text not in locations:
            locations.append(text)
    detail.locations = tuple(locations)
    detail.country = next((a["addressCountry"] for a in parser.addresses if a.get("addressCountry")), None)
    detail.posted_date = parse_date(parser.props.get("datePosted"))
    return detail


def _drop_contained(locations: tuple[str, ...]) -> tuple[str, ...]:
    """Remove duplicates and entries contained in a more detailed one.

    ("Madrid, ES", "Madrid, MD, ES") -> ("Madrid, MD, ES",)
    """
    parts = {loc: frozenset(normalize(p) for p in loc.split(",") if p.strip()) for loc in locations}
    unique: list[str] = []
    for loc in locations:
        if parts[loc] and all(parts[loc] != parts[kept] for kept in unique):
            unique.append(loc)
    return tuple(
        loc for loc in unique
        if not any(other != loc and parts[loc] < parts[other] for other in unique)
    )


def parse_date(value: str | None) -> str | None:
    """'Sat Dec 05 02:00:00 UTC 2026' or '2026-12-05...' -> '2026-12-05'."""
    if not value:
        return None
    iso = re.match(r"(\d{4}-\d{2}-\d{2})", value)
    if iso:
        return iso.group(1)
    java = JAVA_DATE.match(value.strip())
    if java and java.group(1).lower() in MONTHS:
        return f"{java.group(3)}-{MONTHS[java.group(1).lower()]:02d}-{int(java.group(2)):02d}"
    log.debug("unrecognised datePosted %r", value)
    return None
