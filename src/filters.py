"""Configurable relevance filters (role, location, exclusions)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.models import JobPosting


def normalize(text: str) -> str:
    """Lower-case, strip accents and collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_accents.casefold().split())


def _compile(terms: list[str]) -> re.Pattern | None:
    """Whole-word, accent/case-insensitive alternation of ``terms``."""
    cleaned = sorted({normalize(t) for t in terms if t and normalize(t)}, key=len, reverse=True)
    if not cleaned:
        return None
    alternation = "|".join(r"\s+".join(map(re.escape, t.split())) for t in cleaned)
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)")


@dataclass(frozen=True)
class JobFilter:
    roles: re.Pattern | None
    locations: re.Pattern | None
    exclusions: re.Pattern | None

    @classmethod
    def from_config(cls, cfg: dict) -> "JobFilter":
        aliases: list[str] = []
        for canonical, names in (cfg.get("locations") or {}).items():
            aliases.append(canonical)
            aliases.extend(names or [])
        return cls(
            roles=_compile(cfg.get("roles") or []),
            locations=_compile(aliases),
            exclusions=_compile(cfg.get("exclusions") or []),
        )

    def title_matches(self, title: str) -> bool:
        """Role present and no exclusion. Cheap check done before fetching details."""
        text = normalize(title)
        if self.roles is None or not self.roles.search(text):
            return False
        return not (self.exclusions and self.exclusions.search(text))

    def location_matches(self, locations: tuple[str, ...] | list[str]) -> bool:
        if self.locations is None:
            return True  # no location constraint configured
        return any(self.locations.search(normalize(loc)) for loc in locations)

    def is_relevant(self, posting: JobPosting) -> bool:
        return self.title_matches(posting.title) and self.location_matches(posting.locations)


class FilterSet:
    """Global filter plus optional per-company overrides."""

    def __init__(self, cfg: dict) -> None:
        base = {k: v for k, v in cfg.items() if k != "company_overrides"}
        self.default = JobFilter.from_config(base)
        self._by_company = {
            key: JobFilter.from_config({**base, **(override or {})})
            for key, override in (cfg.get("company_overrides") or {}).items()
        }

    def for_company(self, company_key: str) -> JobFilter:
        return self._by_company.get(company_key, self.default)

    @classmethod
    def load(cls, path: Path) -> "FilterSet":
        with open(path, encoding="utf-8") as fh:
            return cls(yaml.safe_load(fh) or {})
