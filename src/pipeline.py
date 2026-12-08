"""Orchestration: extract -> filter -> enrich -> persist -> notify."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from src.database import JobStore, row_to_posting
from src.filters import FilterSet
from src.notifier import NotificationError, TelegramNotifier
from src.providers.base import JobProvider, ProviderError
from src.providers.avature import AvatureProvider
from src.providers.bnpparibas import BnpParibasProvider
from src.providers.combined import CombinedProvider
from src.providers.sitemap_jsonld import SitemapJsonLdProvider
from src.providers.successfactors import SuccessFactorsProvider
from src.providers.teamtailor import TeamtailorProvider
from src.providers.workday import WorkdayProvider

log = logging.getLogger(__name__)

MODES = ("bootstrap", "dry-run", "monitor")


@dataclass
class CompanyResult:
    key: str
    listed: int = 0
    title_matches: int = 0
    enriched: int = 0
    relevant: int = 0
    new: int = 0
    new_status: str | None = None
    errors: list[str] = field(default_factory=list)


@dataclass
class RunReport:
    mode: str
    companies: list[CompanyResult] = field(default_factory=list)
    sent: int = 0
    send_failures: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.send_failures and all(not c.errors for c in self.companies)

    def summary(self) -> str:
        lines = [f"mode={self.mode} sent={self.sent} send_failures={self.send_failures}"]
        for c in self.companies:
            lines.append(
                f"  {c.key}: listed={c.listed} title_matches={c.title_matches} enriched={c.enriched} "
                f"relevant={c.relevant} new={c.new} ({c.new_status}) errors={len(c.errors)}"
            )
        lines.extend(f"  error: {e}" for e in self.errors)
        return "\n".join(lines)


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def build_provider(company: dict, defaults: dict) -> JobProvider:
    common = {
        "company_key": company["key"],
        "company_name": company["name"],
        "timeout": defaults.get("timeout_seconds", 20),
        "page_delay": defaults.get("page_delay_seconds", 0.5),
        "max_retries": defaults.get("max_retries", 3),
    }
    provider = company.get("provider")
    if provider == "workday":
        sites = [company["site"], *company.get("extra_sites", [])]
        providers = [
            WorkdayProvider(
                host=company["host"],
                tenant=company["tenant"],
                site=site,
                facet_filter=company.get("facet_filter"),
                **common,
            )
            for site in sites
        ]
        return providers[0] if len(providers) == 1 else CombinedProvider(providers)
    if provider == "successfactors":
        return SuccessFactorsProvider(base_url=company["base_url"], **common)
    if provider == "teamtailor":
        return TeamtailorProvider(base_url=company["base_url"], **common)
    if provider == "avature":
        return AvatureProvider(base_url=company["base_url"], **common)
    if provider == "bnpparibas":
        return BnpParibasProvider(base_url=company["base_url"], domains=company.get("domains"), **common)
    if provider == "sitemap_jsonld":
        extra = {"job_pattern": company["job_pattern"]} if company.get("job_pattern") else {}
        return SitemapJsonLdProvider(sitemap_url=company["sitemap_url"], **extra, **common)
    raise ValueError(f"{company.get('key')}: unsupported provider {provider!r}")


class Pipeline:
    def __init__(
        self,
        companies_cfg: dict,
        filters: FilterSet,
        store: JobStore,
        provider_factory: Callable[[dict, dict], JobProvider] = build_provider,
        notifier_factory: Callable[[], TelegramNotifier] = TelegramNotifier.from_env,
        max_notifications_per_run: int = 25,
        max_send_attempts: int = 5,
        send_delay: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.companies_cfg = companies_cfg
        self.filters = filters
        self.store = store
        self.provider_factory = provider_factory
        self.notifier_factory = notifier_factory
        self.max_notifications_per_run = max_notifications_per_run
        self.max_send_attempts = max_send_attempts
        self.send_delay = send_delay
        self._sleep = sleep

    def enabled_companies(self, only: set[str] | None = None) -> list[dict]:
        companies = [c for c in self.companies_cfg.get("companies", []) if c.get("enabled", True)]
        if only:
            unknown = only - {c["key"] for c in companies}
            if unknown:
                raise ValueError(f"unknown or disabled companies: {', '.join(sorted(unknown))}")
            companies = [c for c in companies if c["key"] in only]
        return companies

    # ------------------------------------------------------------------ run
    def run(self, mode: str, only: set[str] | None = None) -> RunReport:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        report = RunReport(mode=mode)
        defaults = self.companies_cfg.get("defaults", {})
        for company in self.enabled_companies(only):
            report.companies.append(self._process_company(company, defaults, mode))
        if mode == "monitor":
            self._notify_pending(report)
        log.info("Run finished: ok=%s sent=%d send_failures=%d", report.ok, report.sent, report.send_failures)
        return report

    def _process_company(self, company: dict, defaults: dict, mode: str) -> CompanyResult:
        key = company["key"]
        result = CompanyResult(key=key)
        job_filter = self.filters.for_company(key)
        try:
            provider = self.provider_factory(company, defaults)
            postings = provider.list_postings()
        except (ProviderError, ValueError, KeyError) as exc:
            log.error("%s: extraction failed: %s", key, exc)
            result.errors.append(str(exc))
            return result
        result.listed = len(postings)

        known = self.store.known_ids(key)
        candidates = [p for p in postings if job_filter.title_matches(p.title)]
        result.title_matches = len(candidates)

        relevant = {}
        for posting in candidates:
            stored_id = next((h for h in posting.extra.get("id_hints", (posting.job_id,)) if h in known), None)
            if stored_id:  # already stored: no need to fetch the detail again
                relevant[stored_id] = posting.with_updates(job_id=stored_id)
                continue
            try:
                detailed = provider.enrich(posting)
            except ProviderError as exc:
                log.error("%s: detail failed for %s: %s", key, posting.job_id, exc)
                result.errors.append(str(exc))
                continue
            result.enriched += 1
            if job_filter.is_relevant(detailed):
                relevant.setdefault(detailed.job_id, detailed)
        result.relevant = len(relevant)

        bootstrapping = mode == "bootstrap" or not self.store.is_bootstrapped(key)
        result.new_status = "baseline" if bootstrapping else "pending"
        if mode == "monitor" and bootstrapping:
            log.warning("%s: first run for this company, storing baseline without notifications", key)

        if mode == "dry-run":
            new = [p for p in relevant.values() if p.job_id not in known]
            for p in new:
                log.info("[dry-run] %s new %s: %s | %s | %s", key, result.new_status, p.title,
                         "; ".join(p.locations), p.url)
        else:
            new = self.store.upsert(relevant.values(), status_for_new=result.new_status)
            if bootstrapping:
                # Listing succeeded. A posting whose detail failed will be notified
                # later as new: a small cost compared to never leaving bootstrap.
                self.store.mark_bootstrapped(key)
            for p in new:
                log.info("%s new (%s): %s | %s", key, result.new_status, p.title, p.url)
        result.new = len(new)
        return result

    # -------------------------------------------------------- notifications
    def _notify_pending(self, report: RunReport) -> None:
        pending = self.store.pending(limit=self.max_notifications_per_run)
        if not pending:
            log.info("No pending notifications")
            return
        try:
            notifier = self.notifier_factory()
        except NotificationError as exc:
            log.error("Notifier unavailable, %d notifications stay pending: %s", len(pending), exc)
            report.errors.append(str(exc))
            return
        for i, row in enumerate(pending):
            if i:
                self._sleep(self.send_delay)
            posting = row_to_posting(row)
            try:
                notifier.send(posting)
            except NotificationError as exc:
                status = self.store.mark_failed_attempt(
                    posting.company_key, posting.job_id, str(exc), self.max_send_attempts
                )
                report.send_failures += 1
                log.error("Notification failed for %s/%s (now %s): %s",
                          posting.company_key, posting.job_id, status, exc)
                continue
            self.store.mark_sent(posting.company_key, posting.job_id)
            report.sent += 1
            log.info("Notified %s/%s: %s", posting.company_key, posting.job_id, posting.title)
