"""Provider contract: every job-portal adapter implements these two calls."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models import JobPosting


class ProviderError(RuntimeError):
    """Raised when a portal cannot be queried or answers with an unexpected contract."""


class JobProvider(ABC):
    """Two-step extraction keeps request volume low.

    1. ``list_postings`` returns lightweight postings (title, summary location).
    2. ``enrich`` fetches the detail of a single posting; the pipeline only calls
       it for postings whose title already matched the filters.
    """

    company_key: str
    company_name: str

    @abstractmethod
    def list_postings(self) -> list[JobPosting]:
        ...

    @abstractmethod
    def enrich(self, posting: JobPosting) -> JobPosting:
        ...
