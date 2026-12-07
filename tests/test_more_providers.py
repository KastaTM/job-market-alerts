"""Teamtailor, Avature and sitemap/JSON-LD providers, driven by real excerpts."""

from __future__ import annotations

import pytest

from src.pipeline import build_provider
from src.providers.avature import AvatureProvider, parse_search_page
from src.providers.base import ProviderError
from src.providers.sitemap_jsonld import SitemapJsonLdProvider, job_locations, slug_to_title
from src.providers.teamtailor import TeamtailorProvider, parse_feed
from tests.conftest import FIXTURES, FakeResponse, FakeSession


def text(path: str) -> str:
    return (FIXTURES / path).read_text(encoding="utf-8")


def routed(routes: dict) -> FakeSession:
    def handler(method, url, body):
        for key, value in routes.items():
            if url == key or url.endswith(key):
                return value.pop(0) if isinstance(value, list) else value
        raise AssertionError(f"unexpected request {url}")
    return FakeSession(handler)


def ok(body: str) -> FakeResponse:
    return FakeResponse(200, text=body)


NO_ROBOTS = FakeResponse(404)


# ------------------------------------------------------------------ Teamtailor
def test_teamtailor_feed_is_parsed():
    items = parse_feed(text("teamtailor/vueling_jobs.rss"))
    assert items[0] == {
        "title": "NETWORK DATA ANALYST",
        "link": "https://careers.vueling.com/jobs/8635804-network-data-analyst",
        "posted_date": "2026-10-29",
        "locations": ("Viladecans - Barcelona, Viladecans, Spain",),
        "country": "Spain",
    }
    assert items[1]["locations"] == ("Amsterdam, Netherlands",)
    assert items[2]["title"] == "Customer Service Technology & Operations Manager"


def test_teamtailor_paginates_with_offset_until_nothing_new():
    feed = text("teamtailor/vueling_jobs.rss")
    session = routed({
        "/robots.txt": NO_ROBOTS,
        "/jobs.rss?offset=0": ok(feed),
        "/jobs.rss?offset=3": ok(feed.split("<item>")[0] + "</channel></rss>"),
    })
    sleeps = []
    provider = TeamtailorProvider("vueling", "Vueling", "https://careers.vueling.com", session=session,
                                  sleep=sleeps.append)
    postings = provider.list_postings()
    assert [p.job_id for p in postings] == ["8635804", "8760682", "8801098"]
    assert postings[0].detailed and postings[0].url.endswith("/jobs/8635804-network-data-analyst")
    assert provider.enrich(postings[0]) is postings[0]  # no extra request
    assert [u for _, u, _ in session.calls][-1].endswith("offset=3")
    assert sleeps == [0.5]


def test_teamtailor_rejects_non_rss():
    with pytest.raises(ProviderError, match="RSS"):
        parse_feed("<html><body>Maintenance</body></html>", "x")


def test_teamtailor_barcelona_alias_matches_shipped_filters():
    from src.filters import FilterSet
    from tests.conftest import ROOT
    flt = FilterSet.load(ROOT / "config" / "filters.yaml").default
    first = parse_feed(text("teamtailor/vueling_jobs.rss"))[0]
    assert flt.title_matches(first["title"]) and flt.location_matches(first["locations"])


# -------------------------------------------------------------------- Avature
def test_avature_search_page_mercadona():
    page = parse_search_page(text("avature/mercadona_search.html"))
    assert page.total == 299
    assert page.rows == [
        ("334165", "Operador de Loja - Faro",
         "https://mercadona.avature.net/es_ES/Careers/JobDetail/Operador-de-Loja/334165", "Contrato Fijo | Loulé"),
        ("334148", "Operador de Loja - Braga",
         "https://mercadona.avature.net/es_ES/Careers/JobDetail/Operador-de-Loja/334148", "Contrato Fijo | Braga"),
    ]


def test_avature_open_ended_count_is_unknown():
    page = parse_search_page(text("avature/siemens_search.html"))
    assert page.total is None  # "999+"
    assert page.rows[0][0] == "531935"
    assert page.rows[0][3].startswith("Beijing, Beijing Shi, China")


def test_avature_listing_adds_title_province_and_stops_at_total():
    page = text("avature/mercadona_search.html").replace(" 299 ", " 2 ")
    session = routed({"/robots.txt": NO_ROBOTS, "jobOffset=0": ok(page)})
    provider = AvatureProvider("mercadona", "Mercadona", "https://mercadona.avature.net/es_ES/Careers",
                               session=session, sleep=lambda s: None)
    postings = provider.list_postings()
    assert len(postings) == 2 and len(session.calls) == 2  # robots + 1 page
    assert postings[0].locations == ("Contrato Fijo | Loulé", "Faro")
    assert session.calls[1][1] == (
        "https://mercadona.avature.net/es_ES/Careers/SearchJobs/?jobRecordsPerPage=6&jobOffset=0")


def test_avature_unknown_total_stops_on_empty_page():
    session = routed({
        "/robots.txt": NO_ROBOTS,
        "jobOffset=0": ok(text("avature/siemens_search.html")),
        "jobOffset=1": ok('<div class="list-controls__text__legend">7 - 6 of 999+ results</div>'),
    })
    provider = AvatureProvider("siemens", "Siemens", "https://jobs.siemens.com/en_US/externaljobs",
                               session=session, sleep=lambda s: None)
    assert len(provider.list_postings()) == 1


def test_avature_unrecognised_page_fails_loudly():
    session = routed({"/robots.txt": NO_ROBOTS, "jobOffset=0": ok("<html>Maintenance</html>")})
    provider = AvatureProvider("m", "M", "https://m.avature.net/es_ES/Careers", session=session)
    with pytest.raises(ProviderError, match="not a recognised Avature"):
        provider.list_postings()


# ------------------------------------------------------------ sitemap/JSON-LD
SAP_SITEMAP = "https://jobs.sap.com/en/jobs/sitemap.xml"
SAP_ROBOTS = "User-Agent: *\nAllow: /\nDisallow: /*?q=\n"


def sap_provider(routes):
    return SitemapJsonLdProvider("sap", "SAP", SAP_SITEMAP, session=routed(routes), sleep=lambda s: None)


def test_sitemap_listing_derives_titles_from_slugs():
    provider = sap_provider({"/robots.txt": ok(SAP_ROBOTS), SAP_SITEMAP: ok(text("sitemap_jsonld/sap_jobs_sitemap.xml"))})
    postings = provider.list_postings()
    assert [(p.job_id, p.title) for p in postings] == [
        ("744000165789569", "working student fmd ai driven customer success for sap customer experience"),
        ("744000165763816", "product management lead"),
        ("744000165389449", "senior data scientist autonomous compliance foundation"),
    ]
    assert postings[2].detailed is False


def test_sitemap_title_prefilter_with_shipped_filters():
    from src.filters import FilterSet
    from tests.conftest import ROOT
    flt = FilterSet.load(ROOT / "config" / "filters.yaml").default
    titles = [slug_to_title(s) for s in ("senior-data-scientist-autonomous-compliance-foundation",
                                         "working-student-fmd-ai-data-engineer", "product-management-lead")]
    assert [flt.title_matches(t) for t in titles] == [True, False, False]


def test_jsonld_enrich():
    url = "https://jobs.sap.com/en/jobs/744000165389449/senior-data-scientist-autonomous-compliance-foundation/"
    provider = sap_provider({
        "/robots.txt": ok(SAP_ROBOTS),
        SAP_SITEMAP: ok(text("sitemap_jsonld/sap_jobs_sitemap.xml")),
        url: ok(text("sitemap_jsonld/sap_job.html")),
    })
    posting = provider.list_postings()[2]
    detailed = provider.enrich(posting)
    assert detailed.title == "Senior Data Scientist - Autonomous Compliance Foundation"
    assert detailed.locations == ("Sofia, Bulgaria",)
    assert detailed.posted_date == "2026-12-05"
    assert detailed.country == "BG"
    assert detailed.detailed and detailed.job_id == "744000165389449"


def test_jsonld_missing_is_an_error():
    url = "https://jobs.sap.com/en/jobs/744000165763816/product-management-lead/"
    provider = sap_provider({"/robots.txt": ok(SAP_ROBOTS), SAP_SITEMAP: ok(text("sitemap_jsonld/sap_jobs_sitemap.xml")),
                             url: ok("<html></html>")})
    with pytest.raises(ProviderError, match="JSON-LD"):
        provider.enrich(provider.list_postings()[1])


def test_robots_disallowing_the_sitemap_stops_the_provider():
    provider = sap_provider({"/robots.txt": ok("User-agent: *\nDisallow: /\n")})
    with pytest.raises(ProviderError, match="robots.txt disallows"):
        provider.list_postings()


@pytest.mark.parametrize("value, expected", [
    ([{"@type": "Place", "address": {"addressLocality": "Madrid", "addressRegion": "Madrid",
                                       "addressCountry": "ES", "postalCode": "28005"}}], (("Madrid, ES",), "ES")),
    ({"address": {"name": "Dubai, Dubai, United Arab Emirates", "addressLocality": "Dubai", "addressCountry": "AE"}},
     (("Dubai, Dubai, United Arab Emirates",), "AE")),
    ({"name": "Walldorf, Germany", "address": {"addressLocality": "St. Leon-Rot", "addressCountry": {"name": "DE"}}},
     (("St. Leon-Rot, Walldorf, Germany",), "DE")),
    (None, ((), None)),
])
def test_job_locations(value, expected):
    assert job_locations(value) == expected


def test_sitemap_requires_named_groups():
    with pytest.raises(ValueError):
        SitemapJsonLdProvider("x", "X", "https://x.test/sitemap.xml", job_pattern=r"/jobs/(\d+)")


# ------------------------------------------------------------------- factory
@pytest.mark.parametrize("company, cls", [
    ({"provider": "teamtailor", "base_url": "https://careers.vueling.com"}, TeamtailorProvider),
    ({"provider": "avature", "base_url": "https://mercadona.avature.net/es_ES/Careers"}, AvatureProvider),
    ({"provider": "sitemap_jsonld", "sitemap_url": SAP_SITEMAP}, SitemapJsonLdProvider),
])
def test_factory_builds_new_providers(company, cls):
    assert isinstance(build_provider({"key": "k", "name": "N", **company}, {}), cls)
