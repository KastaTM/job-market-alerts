"""Normalized domain model shared by providers, filters, database and notifier."""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class JobPosting:
    """A job posting normalized across providers.

    ``job_id`` is the stable identity inside a company (requisition id when
    available). Together with ``company_key`` it forms the deduplication key.
    ``detailed`` tells whether the posting was enriched with its detail page
    (full locations, absolute posting date, official URL).
    """

    company_key: str
    company: str
    job_id: str
    title: str
    locations: tuple[str, ...]
    url: str
    requisition_id: str | None = None
    posted_date: str | None = None  # ISO 8601 date (YYYY-MM-DD) when known
    country: str | None = None
    external_path: str | None = None
    detailed: bool = False
    extra: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def key(self) -> tuple[str, str]:
        return (self.company_key, self.job_id)

    def with_updates(self, **changes) -> "JobPosting":
        return replace(self, **changes)
