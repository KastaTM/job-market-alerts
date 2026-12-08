"""Several portals of one company read as a single source.

Deutsche Bank publishes DWS jobs on a second Workday site (DWSWebsite) of the
same tenant. About 3 in 4 also appear on DBWebsite, but not all (verified
2026-12-08: of 91 DWS postings, ~18 were only on DWSWebsite). Reading both
under one company key avoids duplicate alerts: a posting whose identifiers
(requisition id) were already seen on an earlier site is skipped.
"""

from __future__ import annotations

from src.models import JobPosting
from src.providers.base import JobProvider


class CombinedProvider(JobProvider):
    def __init__(self, providers: list[JobProvider]) -> None:
        self.providers = providers
        self._owner: dict[str, JobProvider] = {}

    def list_postings(self) -> list[JobPosting]:
        seen: set[str] = set()
        result: list[JobPosting] = []
        for provider in self.providers:
            for posting in provider.list_postings():
                hints = set(posting.extra.get("id_hints", ())) | {posting.job_id}
                if hints & seen:
                    continue
                seen |= hints
                self._owner[posting.job_id] = provider
                result.append(posting)
        return result

    def enrich(self, posting: JobPosting) -> JobPosting:
        return self._owner.get(posting.job_id, self.providers[0]).enrich(posting)
