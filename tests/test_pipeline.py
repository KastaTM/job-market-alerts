"""End-to-end pipeline behaviour with fake providers and notifier (no network)."""

import pytest

from src.database import JobStore
from src.filters import FilterSet
from src.models import JobPosting
from src.notifier import NotificationError
from src.pipeline import Pipeline, load_yaml
from src.providers.base import JobProvider, ProviderError
from tests.conftest import ROOT

COMPANIES = {"companies": [
    {"key": "airbus", "name": "Airbus", "provider": "workday"},
    {"key": "bbva", "name": "BBVA", "provider": "workday"},
    {"key": "off", "name": "Disabled", "provider": "workday", "enabled": False},
]}


class FakeProvider(JobProvider):
    def __init__(self, key, postings, details=None, fail=False):
        self.company_key = self.company_name = key
        self.postings, self.details, self.fail = postings, details or {}, fail
        self.enriched = []

    def list_postings(self):
        if self.fail:
            raise ProviderError(f"{self.company_key}: HTTP 503")
        return list(self.postings)

    def enrich(self, posting):
        self.enriched.append(posting.job_id)
        return posting.with_updates(locations=self.details.get(posting.job_id, posting.locations),
                                    posted_date="2026-12-02", detailed=True)


class FakeNotifier:
    def __init__(self, fail_times=0):
        self.sent, self.fail_times = [], fail_times

    def send(self, posting):
        if self.fail_times:
            self.fail_times -= 1
            raise NotificationError("HTTP 502: Bad Gateway")
        self.sent.append(posting.job_id)


def p(job_id, title="Data Scientist", location="Madrid", company="airbus"):
    return JobPosting(company_key=company, company=company, job_id=job_id, title=title,
                      locations=(location,), url=f"https://x/{job_id}", external_path=f"/job/{job_id}")


class World:
    """Mutable portal state shared across runs."""

    def __init__(self):
        self.portal = {"airbus": [], "bbva": []}
        self.details = {}
        self.failing = set()
        self.notifier = FakeNotifier()
        self.providers = {}
        self.store = JobStore(":memory:")
        self.filters = FilterSet(load_yaml(ROOT / "config" / "filters.yaml"))

    def factory(self, company, defaults):
        prov = FakeProvider(company["key"], self.portal[company["key"]], self.details,
                            fail=company["key"] in self.failing)
        self.providers[company["key"]] = prov
        return prov

    def run(self, mode, notifier_factory=None, **kw):
        pipeline = Pipeline(COMPANIES, self.filters, self.store, provider_factory=self.factory,
                            notifier_factory=notifier_factory or (lambda: self.notifier),
                            sleep=lambda s: None, **kw)
        return pipeline.run(mode)


@pytest.fixture
def world():
    w = World()
    w.portal["airbus"] = [p("A1"), p("A2", "Payroll Administrator"), p("A3", "Data Analyst Intern"),
                          p("A4", "Data Engineer", "Toulouse Area"),
                          p("A5", "AI Engineer", "3 Locations")]
    w.details["A5"] = ("Toulouse Area", "Getafe")
    w.portal["bbva"] = [p("B1", "Data Architect", "28050, MADRID, Madrid", "bbva")]
    return w


def test_bootstrap_stores_history_without_notifications(world):
    report = world.run("bootstrap")
    assert report.ok
    assert world.notifier.sent == []
    assert world.store.counts() == {"baseline": 3}  # A1, A5 (multi-location), B1
    assert world.providers["airbus"].enriched == ["A1", "A4", "A5"]  # only title matches get details


def test_new_relevant_posting_is_notified_once(world):
    world.run("bootstrap")
    world.portal["airbus"].append(p("A6", "Senior Data Scientist", "Lisbon (Airbus Portugal)"))
    report = world.run("monitor")
    assert world.notifier.sent == ["A6"] and report.sent == 1
    world.run("monitor")
    world.run("monitor")
    assert world.notifier.sent == ["A6"]  # no duplicates on later runs


def test_known_postings_are_not_enriched_again(world):
    world.run("bootstrap")
    world.run("monitor")
    assert world.providers["airbus"].enriched == ["A4"]  # only the non-stored title match


def test_first_monitor_run_auto_bootstraps(world):
    report = world.run("monitor")
    assert world.notifier.sent == []
    assert all(c.new_status == "baseline" for c in report.companies)


def test_new_company_added_later_does_not_flood(world):
    world.run("bootstrap")
    world.store.conn.execute("DELETE FROM bootstrapped_companies WHERE company_key = 'bbva'")
    world.portal["bbva"].append(p("B2", "Data Engineer", "Madrid", "bbva"))
    world.run("monitor")
    assert world.notifier.sent == []


def test_failed_notification_is_retried_next_run(world):
    world.run("bootstrap")
    world.portal["bbva"].append(p("B2", "Data Engineer", "Madrid", "bbva"))
    world.notifier.fail_times = 1
    report = world.run("monitor")
    assert report.send_failures == 1 and not report.ok
    assert world.notifier.sent == []
    world.run("monitor")
    assert world.notifier.sent == ["B2"]


def test_missing_credentials_keep_notifications_pending(world):
    world.run("bootstrap")
    world.portal["bbva"].append(p("B2", "Data Engineer", "Madrid", "bbva"))

    def no_creds():
        raise NotificationError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")

    report = world.run("monitor", notifier_factory=no_creds)
    assert not report.ok
    assert len(world.store.pending()) == 1


def test_notification_cap_per_run(world):
    world.run("bootstrap")
    world.portal["airbus"] += [p(f"N{i}", "Data Engineer", "Madrid") for i in range(5)]
    world.run("monitor", max_notifications_per_run=2)
    assert len(world.notifier.sent) == 2
    world.run("monitor", max_notifications_per_run=10)
    assert len(world.notifier.sent) == 5


def test_dry_run_changes_nothing(world):
    world.run("bootstrap")
    world.portal["airbus"].append(p("A6", "Data Engineer", "Getafe Area"))
    before = world.store.counts()
    report = world.run("dry-run")
    assert report.companies[0].new == 1
    assert world.store.counts() == before
    assert world.notifier.sent == []


def test_provider_failure_is_isolated(world):
    world.run("bootstrap")
    world.failing.add("airbus")
    world.portal["bbva"].append(p("B2", "Data Engineer", "Madrid", "bbva"))
    report = world.run("monitor")
    assert not report.ok
    assert report.companies[0].errors and not report.companies[1].errors
    assert world.notifier.sent == ["B2"]


def test_failed_listing_does_not_mark_company_bootstrapped(world):
    world.failing.add("airbus")
    world.run("bootstrap")
    assert not world.store.is_bootstrapped("airbus")
    assert world.store.is_bootstrapped("bbva")


def test_disabled_companies_are_skipped(world):
    report = world.run("bootstrap")
    assert [c.key for c in report.companies] == ["airbus", "bbva"]


def test_known_posting_recognised_by_id_hint_is_not_duplicated(world):
    """Listing ids are posting paths; stored ids are requisitions (e.g. bp '..._RQ1-1' -> 'RQ1')."""
    world.run("bootstrap")
    listed = p("/job/Madrid/Data-Engineer_RQ1-1", "Data Engineer", "Madrid", "bbva")
    listed = listed.with_updates(extra={"id_hints": ("RQ1-1", "RQ1")})
    world.store.upsert([listed.with_updates(job_id="RQ1")], "sent")
    world.portal["bbva"] = [listed]
    world.run("monitor")
    assert world.providers["bbva"].enriched == []
    assert world.store.known_ids("bbva") == {"B1", "RQ1"}
    assert world.notifier.sent == []
