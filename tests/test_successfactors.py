"""SuccessFactors (Career Site Builder) adapter, driven by real page excerpts."""

from __future__ import annotations

import pytest

from src.providers.base import ProviderError
from src.providers.successfactors import (
    _drop_contained,
    SuccessFactorsProvider,
    parse_date,
    parse_job_page,
    parse_search_page,
)
from tests.conftest import FIXTURES, FakeResponse, FakeSession

SF = FIXTURES / "successfactors"
ROBOTS = (SF / "alstom_robots.txt").read_text(encoding="utf-8")


def html(name: str) -> str:
    return (SF / name).read_text(encoding="utf-8")


def make_provider(routes: dict, base_url="https://jobsearch.alstom.com", sleeps=None):
    """routes: url (or url suffix) -> FakeResponse or list of FakeResponses (consumed in order)."""
    def handler(method, url, body):
        for key, value in routes.items():
            if url == key or url.endswith(key):
                if isinstance(value, list):
                    return value.pop(0)
                return value
        raise AssertionError(f"unexpected request {url}")

    session = FakeSession(handler)
    provider = SuccessFactorsProvider(
        "alstom", "Alstom", base_url, session=session,
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    )
    return provider, session


def ok(text: str) -> FakeResponse:
    return FakeResponse(200, text=text)


def table_page(ids: list[int], total: int | None) -> str:
    label = f'<span class="paginationLabel">Results <b>x</b> of <b>{total}</b></span>' if total is not None else ""
    rows = "".join(
        f'<tr class="data-row"><td><a href="/job/Madrid-Data-Engineer-{i}/{i}/" class="jobTitle-link">Data Engineer {i}</a>'
        f'<span class="jobLocation">Madrid, ES</span></td></tr>' for i in ids)
    return f"<html><body>{label}<table><tbody>{rows}</tbody></table></body></html>"


# ------------------------------------------------------------------ parsing
def test_table_layout_is_parsed_and_phone_duplicates_ignored():
    page = parse_search_page(html("alstom_search.html"))
    assert page.total == 3
    assert page.rows == [
        ("1461570633", "Data Analyst", "/job/Cairo-Data-Analyst/1461570633/", "Cairo, EG"),
        ("1462708133", "Data Analyst Intern (WINTER 2027)",
         "/job/Toronto-Data-Analyst-Intern-%28WINTER-2027%29-ON/1462708133/", "Toronto, ON, CA"),
        ("1405267033", "Testing Engineer", "/job/West-Mifflin-Testing-Engineer-PA/1405267033/",
         "West Mifflin, PA, US"),
    ]


def test_tile_layout_without_location_column():
    page = parse_search_page(html("esteve_search.html"))
    assert page.total == 2
    assert [(r[0], r[1], r[3]) for r in page.rows] == [
        ("1435233933", "MSL Rare Diseases (Barcelona)", ""),
        ("1461006633", "Electrical Maintenance Operator", ""),
    ]


@pytest.mark.parametrize("label, expected", [
    ("Results <b>26 – 50</b> of <b>1749</b>", 1749),
    ("Resultados <b>1 – 25</b> de <b>1.749</b>", 1749),
    ("Showing 1 to 10 of 10 Jobs", 10),
])
def test_result_count_formats(label, expected):
    page = parse_search_page(f'<span class="paginationLabel">{label}</span>')
    assert page.total == expected


def test_detail_with_street_address_and_title():
    detail = parse_job_page(html("alstom_job.html"))
    assert detail.title == "Data Analyst"
    assert detail.locations == ("Cairo, EG",)
    assert detail.posted_date == "2026-11-29"
    assert detail.country is None


def test_detail_with_locality_and_country():
    detail = parse_job_page(html("esteve_job.html"))
    assert detail.title is None
    assert detail.locations == ("BARCELONA, ES",)
    assert detail.country == "ES"
    assert detail.posted_date == "2026-12-05"


@pytest.mark.parametrize("value, expected", [
    ("Sat Dec 05 02:00:00 UTC 2026", "2026-12-05"),
    ("Mon Mar 2 10:00:00 CET 2026", "2026-03-02"),
    ("2026-11-29T00:00:00Z", "2026-11-29"),
    ("29/11/2026", None),
    (None, None),
])
def test_parse_date(value, expected):
    assert parse_date(value) == expected


# ------------------------------------------------------------------ listing
def test_list_postings_builds_absolute_urls():
    provider, session = make_provider({
        "/robots.txt": ok(ROBOTS),
        "/search/?q=&startrow=0": ok(html("alstom_search.html")),
    })
    postings = provider.list_postings()
    assert [p.job_id for p in postings] == ["1461570633", "1462708133", "1405267033"]
    first = postings[0]
    assert first.url == "https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/"
    assert first.locations == ("Cairo, EG",)
    assert first.extra["id_hints"] == ("1461570633",)
    assert first.detailed is False
    assert [u for _, u, _ in session.calls] == [
        "https://jobsearch.alstom.com/robots.txt",
        "https://jobsearch.alstom.com/search/?q=&startrow=0",
    ]


def test_pagination_follows_total_and_pauses_between_pages():
    sleeps: list[float] = []
    provider, session = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(table_page(list(range(1, 26)), total=60)),
        "startrow=25": ok(table_page(list(range(26, 51)), total=60)),
        "startrow=50": ok(table_page(list(range(51, 61)), total=60)),
    }, sleeps=sleeps)
    postings = provider.list_postings()
    assert len(postings) == 60
    assert len(session.calls) == 4  # robots + 3 pages
    assert sleeps == [0.5, 0.5]


def test_pagination_stops_when_a_page_brings_nothing_new():
    provider, session = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(table_page([1, 2], total=None)),
        "startrow=2": ok(table_page([1, 2], total=None)),  # portal repeats the last page
    })
    assert len(provider.list_postings()) == 2
    assert len(session.calls) == 3


def test_zero_results_is_not_an_error():
    provider, _ = make_provider({"/robots.txt": ok(ROBOTS), "startrow=0": ok(table_page([], total=0))})
    assert provider.list_postings() == []


def test_unrecognised_page_fails_loudly():
    provider, _ = make_provider({"/robots.txt": ok(ROBOTS), "startrow=0": ok("<html><body>Maintenance</body></html>")})
    with pytest.raises(ProviderError, match="not a recognised"):
        provider.list_postings()


def test_count_without_parsable_rows_fails_loudly():
    page = '<span class="paginationLabel">Results 1 – 25 of 80</span><div class="new-layout">Data Engineer</div>'
    provider, _ = make_provider({"/robots.txt": ok(ROBOTS), "startrow=0": ok(page)})
    with pytest.raises(ProviderError, match="80 results reported"):
        provider.list_postings()


def test_transient_errors_are_retried():
    sleeps: list[float] = []
    provider, _ = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": [FakeResponse(503), ok(html("alstom_search.html"))],
    }, sleeps=sleeps)
    assert len(provider.list_postings()) == 3
    assert sleeps == [1]


# ------------------------------------------------------------------- robots
def test_robots_disallow_stops_the_crawl():
    provider, session = make_provider({"/robots.txt": ok("User-agent: *\nDisallow: /search/\n")})
    with pytest.raises(ProviderError, match="robots.txt disallows"):
        provider.list_postings()
    assert len(session.calls) == 1


def test_missing_robots_means_no_restriction_and_is_read_once():
    provider, session = make_provider({
        "/robots.txt": FakeResponse(404),
        "startrow=0": ok(html("alstom_search.html")),
        "/job/Cairo-Data-Analyst/1461570633/": ok(html("alstom_job.html")),
    })
    posting = provider.list_postings()[0]
    provider.enrich(posting)
    assert [u for _, u, _ in session.calls].count("https://jobsearch.alstom.com/robots.txt") == 1


def test_services_paths_are_never_requested():
    provider, session = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(html("alstom_search.html")),
    })
    provider.list_postings()
    assert not any("/services/" in u for _, u, _ in session.calls)


# ------------------------------------------------------------------- detail
def test_enrich_uses_microdata_and_keeps_listing_title_when_missing():
    provider, _ = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(html("esteve_search.html")),
        "/1435233933/": ok(html("esteve_job.html")),
    }, base_url="https://careers.esteve.com")
    posting = provider.list_postings()[0]
    detailed = provider.enrich(posting)
    assert detailed.job_id == "1435233933"
    assert detailed.title == "MSL Rare Diseases (Barcelona)"
    assert detailed.locations == ("BARCELONA, ES",)
    assert detailed.posted_date == "2026-12-05"
    assert detailed.country == "ES"
    assert detailed.detailed is True
    assert detailed.url == (
        "https://careers.esteve.com/job/BARCELONA-MSL-Rare-Diseases-%28Barcelona%29-B-08038/1435233933/")


def test_enrich_keeps_listing_locations_when_detail_has_none():
    provider, _ = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(html("alstom_search.html")),
        "/1461570633/": ok("<html><body><h1 itemprop='title'>Data Analyst</h1></body></html>"),
    })
    detailed = provider.enrich(provider.list_postings()[0])
    assert detailed.locations == ("Cairo, EG",)
    assert detailed.posted_date is None


# ------------------------------------------------------------------- config
def test_base_url_with_path():
    provider, session = make_provider({
        "/robots.txt": ok(ROBOTS),
        "/SEAT/search/?q=&startrow=0": ok(table_page([7], total=1).replace("/job/", "/SEAT/job/")),
    }, base_url="https://jobs.volkswagen-group.com/SEAT/")
    postings = provider.list_postings()
    assert session.calls[0][1] == "https://jobs.volkswagen-group.com/robots.txt"
    assert postings[0].url == "https://jobs.volkswagen-group.com/SEAT/job/Madrid-Data-Engineer-7/7/"


def test_base_url_must_be_https():
    with pytest.raises(ValueError):
        SuccessFactorsProvider("x", "X", "http://careers.example.com")


def test_enrich_merges_listing_city_with_country_only_microdata():
    # Telefonica / Tecnicas Reunidas: microdata streetAddress is just "ES".
    listing = table_page([5], total=1)
    provider, _ = make_provider({
        "/robots.txt": ok(ROBOTS),
        "startrow=0": ok(listing),
        "/5/": ok('<span itemprop="jobLocation"><meta itemprop="streetAddress" content="ES"></span>'),
    })
    detailed = provider.enrich(provider.list_postings()[0])
    assert detailed.locations == ("Madrid, ES",)


@pytest.mark.parametrize("given, expected", [
    (("Madrid, ES", "Madrid, MD, ES"), ("Madrid, MD, ES",)),            # Indra, real run
    (("Madrid alcobendas, ES", "Madrid alcobendas, Madrid, ES"), ("Madrid alcobendas, Madrid, ES",)),
    (("MADRID, ES", "Madrid, ES"), ("MADRID, ES",)),
    (("Barcelona, ES", "Madrid, ES"), ("Barcelona, ES", "Madrid, ES")),
    (("", "Cairo, EG"), ("Cairo, EG",)),
])
def test_contained_locations_are_dropped(given, expected):
    assert _drop_contained(given) == expected
