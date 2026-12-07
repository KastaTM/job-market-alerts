"""Workday career-site adapter (public CXS JSON API).

Contract verified on 2026-12-07 against Airbus, BBVA, Repsol, Roche and bp
(see docs/P0_source_discovery.md):

* ``POST https://{host}/wday/cxs/{tenant}/{site}/jobs`` with
  ``{"appliedFacets": {...}, "limit": <=20, "offset": n, "searchText": ""}``.
* ``total`` is only reported on the first page (later pages report 0).
* The result window is capped at 2000: offsets >= 2000 wrap around to the
  first page instead of returning an empty list, so pagination must stop at
  ``min(total, 2000)``.
* ``GET https://{host}/wday/cxs/{tenant}/{site}{externalPath}`` returns the
  detail (``jobPostingInfo``) with the absolute ``startDate``, every location
  and the official ``externalUrl``.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import requests

from src.models import JobPosting
from src.providers.base import JobProvider, ProviderError
from src.providers.http import DEFAULT_USER_AGENT, HttpClient

log = logging.getLogger(__name__)

PAGE_SIZE = 20  # larger values are rejected with HTTP 400
MAX_RESULTS = 2000  # Workday result window; offsets beyond it wrap around


class WorkdayProvider(JobProvider):
    def __init__(
        self,
        company_key: str,
        company_name: str,
        host: str,
        tenant: str,
        site: str,
        facet_filter: dict | None = None,
        timeout: float = 20.0,
        page_delay: float = 0.5,
        max_retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.company_key = company_key
        self.company_name = company_name
        self.host = host
        self.site = site
        self.api_base = f"https://{host}/wday/cxs/{tenant}/{site}"
        self.public_base = f"https://{host}/{site}"
        self.facet_filter = facet_filter
        self.timeout = timeout
        self.page_delay = page_delay
        self.http = HttpClient(
            company_key,
            session=session,
            headers={
                "Accept": "application/json",
                "Accept-Language": "en-US",  # stable English descriptors
                "User-Agent": user_agent,
            },
            timeout=timeout,
            max_retries=max_retries,
            sleep=sleep,
        )
        self.session = self.http.session
        self._sleep = sleep

    @property
    def request_count(self) -> int:
        return self.http.request_count

    # ------------------------------------------------------------------ HTTP
    def _request(self, method: str, url: str, json_body: dict | None = None) -> dict:
        response = self.http.send(method, url, json_body)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError(f"{self.company_key}: invalid JSON from {url}") from exc

    def _search(self, offset: int, applied_facets: dict) -> dict:
        body = {"appliedFacets": applied_facets, "limit": PAGE_SIZE, "offset": offset, "searchText": ""}
        data = self._request("POST", f"{self.api_base}/jobs", body)
        if not isinstance(data.get("jobPostings"), list):
            raise ProviderError(f"{self.company_key}: response without 'jobPostings' list")
        return data

    # ---------------------------------------------------------------- facets
    def _resolve_facets(self) -> dict | None:
        """Translate configured facet descriptors (e.g. country names) into Workday ids.

        Returns ``None`` when no facet filter is configured, ``{}``-like dict
        with ids otherwise. An empty id list means the tenant currently has no
        postings for any of the configured values.
        """
        if not self.facet_filter:
            return None
        parameter = self.facet_filter["parameter"]
        wanted = {v.casefold() for v in self.facet_filter["values"]}
        data = self._search(0, {})
        values = _find_facet_values(data.get("facets", []), parameter)
        if values is None:
            raise ProviderError(
                f"{self.company_key}: facet '{parameter}' not offered by the portal; "
                "check facet_filter in config/companies.yaml"
            )
        ids = [v["id"] for v in values if str(v.get("descriptor", "")).casefold() in wanted and v.get("id")]
        log.info("%s: facet %s resolved %d/%d values", self.company_key, parameter, len(ids), len(wanted))
        return {parameter: ids}

    # ------------------------------------------------------------- listing
    def list_postings(self) -> list[JobPosting]:
        applied = self._resolve_facets()
        if applied is not None and not next(iter(applied.values())):
            log.info("%s: no postings in the configured facet values", self.company_key)
            return []
        applied = applied or {}

        first = self._search(0, applied)
        total = int(first.get("total") or 0)
        limit = min(total, MAX_RESULTS)
        if total >= MAX_RESULTS:
            log.warning(
                "%s: %d results reported, Workday only serves the first %d; "
                "configure a narrower facet_filter", self.company_key, total, MAX_RESULTS,
            )

        postings: dict[str, JobPosting] = {}
        page = first
        offset = 0
        while True:
            items = page["jobPostings"]
            for item in items:
                posting = self._parse_summary(item)
                if posting is not None:
                    postings.setdefault(posting.job_id, posting)
            offset += PAGE_SIZE
            if not items or offset >= limit:
                break
            self._sleep(self.page_delay)
            page = self._search(offset, applied)

        log.info("%s: %d postings listed (total reported %d, %d requests)",
                 self.company_key, len(postings), total, self.request_count)
        return list(postings.values())

    def _parse_summary(self, item: dict) -> JobPosting | None:
        path = item.get("externalPath")
        title = item.get("title")
        if not path or not title:
            log.debug("%s: skipping posting without path/title: %s", self.company_key, item)
            return None
        location = item.get("locationsText") or ""
        # The listing has no reliable requisition id: bulletFields[0] is the
        # requisition in most tenants but a site name in others (Ferrovial:
        # "Ferrovial Headquarters"). The posting path is unique, so it is the
        # in-run identity; the real jobReqId comes from the detail (enrich).
        # id_hints are only used to recognise already-stored postings cheaply.
        return JobPosting(
            company_key=self.company_key,
            company=self.company_name,
            job_id=path,
            title=title.strip(),
            locations=(location,) if location else (),
            url=f"{self.public_base}{path}",
            external_path=path,
            extra={"id_hints": _id_hints(path, item.get("bulletFields") or [])},
        )

    # -------------------------------------------------------------- detail
    def enrich(self, posting: JobPosting) -> JobPosting:
        if not posting.external_path:
            raise ProviderError(f"{self.company_key}: posting {posting.job_id} has no externalPath")
        self._sleep(self.page_delay)
        data = self._request("GET", f"{self.api_base}{posting.external_path}")
        info = data.get("jobPostingInfo")
        if not isinstance(info, dict):
            raise ProviderError(f"{self.company_key}: detail without 'jobPostingInfo'")
        locations = [info.get("location")] + list(info.get("additionalLocations") or [])
        requisition_id = info.get("jobReqId") or posting.requisition_id
        return posting.with_updates(
            job_id=requisition_id or posting.job_id,
            requisition_id=requisition_id,
            title=(info.get("title") or posting.title).strip(),
            locations=tuple(loc for loc in locations if loc) or posting.locations,
            posted_date=info.get("startDate"),
            url=info.get("externalUrl") or posting.url,
            country=(info.get("country") or {}).get("descriptor"),
            detailed=True,
        )


def _id_hints(path: str, bullets: list) -> tuple[str, ...]:
    """Possible requisition ids of a listed posting, most likely first.

    ``.../Data-Scientist_JR10446290``   -> JR10446290
    ``.../Data-Analytics_RQ116588-1``   -> RQ116588-1, RQ116588 (re-posting suffix)
    ``.../Senior-Data-Scientist_202612-130923`` -> 202612-130923 (Roche ids contain '-')
    """
    suffix = path.rsplit("_", 1)[-1]
    hints = [suffix, suffix.rsplit("-", 1)[0]]
    if bullets:
        hints.append(str(bullets[0]))
    return tuple(dict.fromkeys(h for h in hints if h))


def _find_facet_values(facets: list, parameter: str) -> list | None:
    """Depth-first search of a facet by ``facetParameter`` (facets can be nested)."""
    for facet in facets or []:
        if facet.get("facetParameter") == parameter:
            return facet.get("values") or []
        children = facet.get("values") or []
        if any("facetParameter" in child for child in children):
            found = _find_facet_values(children, parameter)
            if found is not None:
                return found
    return None
