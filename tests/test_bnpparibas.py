"""BNP Paribas provider, driven by a real page excerpt (2026-12-08)."""

import pytest

from src.providers.base import ProviderError
from src.providers.bnpparibas import BnpParibasProvider, parse_listing
from tests.conftest import FIXTURES, FakeResponse, FakeSession

BASE = "https://group.bnpparibas/en/careers/all-job-offers"
ROBOTS = "User-agent: *\nDisallow: *?q=\nDisallow: *?domain=\nDisallow: *?NumPage*\nDisallow: *?$\n"
LISTING = (FIXTURES / "bnpparibas" / "search_data_analytics.html").read_text(encoding="utf-8")
JOB = (FIXTURES / "bnpparibas" / "job.html").read_text(encoding="utf-8")


def provider(routes, domains=(171,)):
    def handler(method, url, body):
        for key, value in routes.items():
            if url == key or url.endswith(key):
                return value
        raise AssertionError(f"unexpected request {url}")
    session = FakeSession(handler)
    return BnpParibasProvider("bnpparibas", "BNP Paribas", BASE, domains=list(domains),
                              session=session, sleep=lambda s: None), session


def page(slugs, last=None):
    cards = "".join(
        f'<li><article class="card-offer"><a href="/en/careers/job-offer/{s}" class="card-link">'
        f'<h3 class="title-4">Data Engineer {s}</h3><div class="offer-location"> Madrid, Spain </div></a></article></li>'
        for s in slugs)
    pager = f'<ul class="real-pagination"><li class="last"><a href="?page={last}" data-to="{last}">{last}</a></li></ul>' if last else ""
    return FakeResponse(200, text=f"<html><body><ul>{cards}</ul>{pager}</body></html>")


def test_listing_parsed():
    listing = parse_listing(LISTING)
    assert listing.last_page == 5
    assert listing.cards[1] == ("data-analyst-hr", "Data Analyst HR", "/en/careers/job-offer/data-analyst-hr",
                                "Madrid, Community of Madrid, Spain")
    assert len(listing.cards) == 3


def test_reads_pages_up_to_the_pager_and_not_beyond():
    p, session = provider({
        "/robots.txt": FakeResponse(200, text=ROBOTS),
        "form%5Bdomain%5D%5B%5D=171": page(["a", "b"], last=2),
        "form%5Bdomain%5D%5B%5D=171&page=2": page(["c"], last=2),
    })
    postings = p.list_postings()
    assert [x.job_id for x in postings] == ["a", "b", "c"]
    assert postings[0].url == "https://group.bnpparibas/en/careers/job-offer/a"
    assert len(session.calls) == 3  # robots + 2 pages (page 3 would repeat results)


def test_empty_layout_fails_loudly():
    p, _ = provider({"/robots.txt": FakeResponse(404), "form%5Bdomain%5D%5B%5D=171": FakeResponse(200, text="<html></html>")})
    with pytest.raises(ProviderError, match="layout changed"):
        p.list_postings()


def test_robots_q_parameter_would_be_refused():
    p, _ = provider({"/robots.txt": FakeResponse(200, text=ROBOTS)})
    p.robots.check(f"{BASE}?form%5Bdomain%5D%5B%5D=171&page=2")  # allowed
    with pytest.raises(ProviderError, match="robots.txt disallows"):
        p.robots.check(f"{BASE}?q=data")


def test_enrich_adds_date_and_requisition():
    p, _ = provider({
        "/robots.txt": FakeResponse(200, text=ROBOTS),
        "form%5Bdomain%5D%5B%5D=171": FakeResponse(200, text=LISTING),
        "&page=2": FakeResponse(200, text=LISTING),  # same cards: nothing new, stop
        "/job-offer/data-analyst-11": FakeResponse(200, text=JOB),
    })
    posting = p.list_postings()[0]
    detailed = p.enrich(posting)
    assert detailed.posted_date == "2026-12-08"
    assert detailed.extra["requisition"] == "1234567890100127649"
    assert detailed.locations == ("Lisbon, Lisbon, Portugal",)  # JSON-LD only as fallback
    assert detailed.detailed
