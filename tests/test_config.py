"""Sanity checks on the shipped configuration (no network)."""

import pytest

from src.filters import FilterSet
from src.pipeline import build_provider, load_yaml
from src.providers.combined import CombinedProvider
from src.providers.successfactors import SuccessFactorsProvider
from src.providers.workday import WorkdayProvider
from tests.conftest import ROOT

CFG = load_yaml(ROOT / "config" / "companies.yaml")


def test_companies_are_complete_and_unique():
    companies = CFG["companies"]
    keys = [c["key"] for c in companies]
    assert len(keys) == len(set(keys))
    for c in companies:
        assert c["provider"] in ("workday", "successfactors", "teamtailor", "avature", "sitemap_jsonld", "bnpparibas"), c["key"]
        if c["provider"] == "workday":
            assert {"key", "name", "host", "tenant", "site"} <= c.keys(), c["key"]
            assert c["host"].split(".")[0] == c["tenant"], c["key"]
            assert c["host"].endswith(".myworkdayjobs.com"), c["key"]
            if "facet_filter" in c:
                assert c["facet_filter"]["parameter"] and c["facet_filter"]["values"], c["key"]
        elif c["provider"] == "sitemap_jsonld":
            assert c["sitemap_url"].startswith("https://"), c["key"]
        else:
            assert {"key", "name", "base_url"} <= c.keys(), c["key"]
            assert c["base_url"].startswith("https://") and "/search" not in c["base_url"].lower(), c["key"]


def test_every_company_builds_a_provider():
    for c in CFG["companies"]:
        provider = build_provider(c, CFG.get("defaults", {}))
        if c["provider"] == "workday":
            subs = provider.providers if isinstance(provider, CombinedProvider) else [provider]
            assert all(isinstance(p, WorkdayProvider) for p in subs)
            assert [p.api_base for p in subs] == [
                f"https://{c['host']}/wday/cxs/{c['tenant']}/{site}"
                for site in [c["site"], *c.get("extra_sites", [])]
            ]
        elif c["provider"] == "successfactors":
            assert isinstance(provider, SuccessFactorsProvider)
            assert provider.search_url(0) == f"{c['base_url'].rstrip('/')}/search/?q=&startrow=0"


def test_unknown_provider_is_rejected():
    with pytest.raises(ValueError, match="unsupported provider"):
        build_provider({"key": "x", "name": "X", "provider": "taleo"}, {})


def test_filters_load():
    assert FilterSet.load(ROOT / "config" / "filters.yaml").default.roles is not None


@pytest.mark.parametrize("title, expected", [
    ("Ingeniero/a de Datos Senior", True),
    ("Ingeniera de datos - Azure", True),
    ("Científico de Datos", True),
    ("CIENTIFICO/A DE DATOS", True),
    ("Analista de Datos y Business Intelligence (Salesforce)", True),
    ("Arquitecto/a de Datos Cloud", True),
    ("Ingeniero de IA Generativa", True),
    ("Ingeniero/a de Machine Learning", True),
    ("Responsable de Inteligencia Artificial", True),
    ("Especialista en Gobierno del Dato", True),
    ("Analista de Dados", True),
    ("Beca Ingeniero de Datos", False),         # exclusion wins
    ("Ingeniero de Datos en prácticas", False),
    ("Ingeniero de Diagnosis", False),         # "IA" only as a whole word
    ("Técnico de Base de Datos", False),
])
def test_shipped_title_filters(title, expected):
    flt = FilterSet.load(ROOT / "config" / "filters.yaml").default
    assert flt.title_matches(title) is expected
