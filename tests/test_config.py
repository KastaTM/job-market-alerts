"""Sanity checks on the shipped configuration (no network)."""

from src.filters import FilterSet
from src.pipeline import build_provider, load_yaml
from tests.conftest import ROOT

CFG = load_yaml(ROOT / "config" / "companies.yaml")


def test_companies_are_complete_and_unique():
    companies = CFG["companies"]
    keys = [c["key"] for c in companies]
    assert len(keys) == len(set(keys))
    for c in companies:
        assert {"key", "name", "provider", "host", "tenant", "site"} <= c.keys(), c["key"]
        assert c["host"].split(".")[0] == c["tenant"], c["key"]
        assert c["host"].endswith(".myworkdayjobs.com"), c["key"]
        if "facet_filter" in c:
            assert c["facet_filter"]["parameter"] and c["facet_filter"]["values"], c["key"]


def test_every_company_builds_a_provider():
    for c in CFG["companies"]:
        provider = build_provider(c, CFG.get("defaults", {}))
        assert provider.api_base == f"https://{c['host']}/wday/cxs/{c['tenant']}/{c['site']}"


def test_filters_load():
    assert FilterSet.load(ROOT / "config" / "filters.yaml").default.roles is not None
