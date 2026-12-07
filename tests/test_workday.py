import pytest

from src.providers.base import ProviderError
from src.providers.workday import MAX_RESULTS, PAGE_SIZE, WorkdayProvider
from tests.conftest import FakeResponse, FakeSession


def make_provider(handler, **kwargs):
    session = FakeSession(handler)
    provider = WorkdayProvider(
        company_key=kwargs.pop("company_key", "airbus"),
        company_name=kwargs.pop("company_name", "Airbus"),
        host="ag.wd3.myworkdayjobs.com", tenant="ag", site="Airbus",
        session=session, sleep=lambda s: None, **kwargs,
    )
    return provider, session


def page(n_items, start=0, total=0):
    return {
        "total": total,
        "jobPostings": [
            {"title": f"Job {i}", "externalPath": f"/job/X/Job-{i}_JR{i:05d}",
             "locationsText": "Madrid", "postedOn": "Posted Today", "bulletFields": [f"JR{i:05d}"]}
            for i in range(start, start + n_items)
        ],
    }


def test_pagination_uses_first_page_total_only():
    # Real contract: later pages report total=0.
    def handler(method, url, body):
        off = body["offset"]
        remaining = 45 - off
        return FakeResponse(200, page(min(PAGE_SIZE, remaining), off, total=45 if off == 0 else 0))

    provider, session = make_provider(handler)
    postings = provider.list_postings()
    assert len(postings) == 45
    assert [c[2]["offset"] for c in session.calls] == [0, 20, 40]
    assert all(c[2]["limit"] == PAGE_SIZE for c in session.calls)


def test_pagination_stops_at_workday_cap_even_if_pages_keep_coming():
    # Real contract: offsets >= 2000 wrap around to the first page, never empty.
    def handler(method, url, body):
        off = body["offset"] % MAX_RESULTS
        return FakeResponse(200, page(PAGE_SIZE, off, total=MAX_RESULTS if body["offset"] == 0 else 0))

    provider, session = make_provider(handler)
    postings = provider.list_postings()
    assert len(session.calls) == MAX_RESULTS // PAGE_SIZE
    assert len(postings) == MAX_RESULTS


def test_summary_parsing_from_real_response(airbus_capture):
    provider, _ = make_provider(lambda m, u, b: FakeResponse(200, airbus_capture["searchSpain"]))
    postings = provider.list_postings()
    first = postings[0]
    assert first.job_id == first.external_path  # in-run identity; jobReqId comes from the detail
    assert first.extra["id_hints"][0] == "JR10459539"
    assert first.title == "ML Engineer, Model Development (m/f)"
    assert first.locations == ("6 Locations",)
    assert first.url == ("https://ag.wd3.myworkdayjobs.com/Airbus/job/Taufkirchen--Ottobrunn/"
                         "ML-Engineer--Model-Development--m-f-_JR10459539")
    assert not first.detailed


def test_facet_filter_resolves_nested_country_ids(airbus_capture):
    def handler(method, url, body):
        if body["appliedFacets"]:
            return FakeResponse(200, airbus_capture["searchSpain"])
        return FakeResponse(200, airbus_capture["list"])

    provider, session = make_provider(
        handler, facet_filter={"parameter": "locationCountry", "values": ["Spain", "Germany", "Narnia"]}
    )
    postings = provider.list_postings()
    assert len(postings) == 3
    applied = session.calls[1][2]["appliedFacets"]
    assert sorted(applied["locationCountry"]) == sorted(
        ["bd34c524a6a04ae6915f5d96fa086199", "dcc5b7608d8644b3a93716604e78e995"]
    )


def test_facet_filter_top_level_facet_like_repsol():
    listing = {"total": 1, "jobPostings": [], "facets": [
        {"facetParameter": "Country", "values": [{"descriptor": "Spain", "id": "es-id", "count": 21}]}]}

    def handler(method, url, body):
        if body["appliedFacets"]:
            assert body["appliedFacets"] == {"Country": ["es-id"]}
            return FakeResponse(200, page(1, total=1))
        return FakeResponse(200, listing)

    provider, _ = make_provider(handler, facet_filter={"parameter": "Country", "values": ["spain"]})
    assert len(provider.list_postings()) == 1


def test_facet_without_matching_values_returns_nothing(airbus_capture):
    provider, session = make_provider(
        lambda m, u, b: FakeResponse(200, airbus_capture["list"]),
        facet_filter={"parameter": "locationCountry", "values": ["Ireland"]},
    )
    assert provider.list_postings() == []
    assert len(session.calls) == 1


def test_unknown_facet_parameter_is_a_contract_error(airbus_capture):
    provider, _ = make_provider(
        lambda m, u, b: FakeResponse(200, airbus_capture["list"]),
        facet_filter={"parameter": "Country", "values": ["Spain"]},
    )
    with pytest.raises(ProviderError, match="facet 'Country'"):
        provider.list_postings()


def test_enrich_uses_detail_fields(airbus_capture):
    def handler(method, url, body):
        if method == "GET":
            assert url.endswith("/wday/cxs/ag/Airbus/job/Taufkirchen--Ottobrunn/"
                                "ML-Engineer--Model-Development--m-f-_JR10459539")
            return FakeResponse(200, airbus_capture["detail"])
        return FakeResponse(200, airbus_capture["searchSpain"])

    provider, _ = make_provider(handler)
    detailed = provider.enrich(provider.list_postings()[0])
    assert detailed.detailed
    assert detailed.posted_date == "2026-12-02"
    assert detailed.locations[0] == "Taufkirchen / Ottobrunn"
    assert "Getafe" in detailed.locations
    assert detailed.country == "Germany"
    assert detailed.requisition_id == "JR10459539"


@pytest.mark.parametrize("tenant, req_id", [
    ("bbva", "JR00121560"), ("repsol", "83957"), ("roche", "202612-130923"), ("bp", "RQ116588"),
])
def test_enrich_other_tenants_same_contract(other_details, tenant, req_id):
    detail = other_details[tenant]
    path = "/job/" + detail["jobPostingInfo"]["externalUrl"].split("/job/", 1)[1]
    provider, _ = make_provider(lambda m, u, b: FakeResponse(200, detail), company_key=tenant)
    from src.models import JobPosting
    stub = JobPosting(company_key=tenant, company=tenant, job_id="list-id", title="x",
                      locations=(), url="", external_path=path)
    detailed = provider.enrich(stub)
    assert detailed.job_id == req_id  # stable identity = requisition id, not the posting path
    assert detailed.url == detail["jobPostingInfo"]["externalUrl"]
    assert detailed.posted_date == detail["jobPostingInfo"]["startDate"]


def test_retries_transient_errors_then_succeeds():
    responses = iter([FakeResponse(503), FakeResponse(200, page(1, total=1))])
    provider, session = make_provider(lambda m, u, b: next(responses))
    assert len(provider.list_postings()) == 1
    assert len(session.calls) == 2


def test_non_retryable_error_raises_provider_error():
    provider, session = make_provider(lambda m, u, b: FakeResponse(400))
    with pytest.raises(ProviderError, match="HTTP 400"):
        provider.list_postings()
    assert len(session.calls) == 1


def test_missing_job_postings_is_a_contract_error():
    provider, _ = make_provider(lambda m, u, b: FakeResponse(200, {"total": 3}))
    with pytest.raises(ProviderError):
        provider.list_postings()


def test_sends_english_locale_and_identifying_user_agent():
    provider, session = make_provider(lambda m, u, b: FakeResponse(200, page(0)))
    assert session.headers["Accept-Language"] == "en-US"
    assert "job-market-alerts" in session.headers["User-Agent"]


def test_bullet_fields_that_are_not_requisitions_do_not_merge_postings():
    # Real Ferrovial listing (2026-12-07): bulletFields[0] is the site, not the requisition.
    listing = {"total": 2, "jobPostings": [
        {"title": "SOX IT Audit Senior Specialist (Temporary)", "locationsText": "Madrid",
         "externalPath": "/job/Madrid/SOX-IT-Audit-Senior-Specialist--Temporary-_JR17001",
         "bulletFields": ["Ferrovial Headquarters"]},
        {"title": "Transfer Pricing Specialist - (Temporary)", "locationsText": "Madrid",
         "externalPath": "/job/Madrid/Transfer-Pricing-Specialist---Temporary-_JR17002",
         "bulletFields": ["Ferrovial Headquarters"]},
    ]}
    provider, _ = make_provider(lambda m, u, b: FakeResponse(200, listing), company_key="ferrovial")
    postings = provider.list_postings()
    assert len(postings) == 2
    assert postings[0].extra["id_hints"][0] == "JR17001"


@pytest.mark.parametrize("path, expected", [
    ("/job/X/Data-Scientist_JR10446290", ("JR10446290",)),
    ("/job/X/Data-Analytics_RQ116588-1", ("RQ116588-1", "RQ116588")),
    ("/job/X/Senior-Data-Scientist_202612-130923", ("202612-130923", "202612")),
])
def test_id_hints(path, expected):
    from src.providers.workday import _id_hints
    assert _id_hints(path, [])[:len(expected)] == expected


def test_listing_without_locations_text_like_mango():
    # Real Mango listing (2026-12-07): no locationsText; bulletFields are city/region/contract.
    listing = {"total": 1, "jobPostings": [{
        "title": "Senior Data Scientist", "timeType": "Full time",
        "externalPath": "/job/Palau-solit-i-Plegamans-Catalonia-Spain/Senior-Data-Scientist_JR140170",
        "bulletFields": ["PALAU SOLITÀ I PLEGAMANS", "Barcelona", "Permanent"]}]}
    detail = {"jobPostingInfo": {"title": "Senior Data Scientist", "jobReqId": "JR140170",
              "location": "Palau-solità i Plegamans, Catalonia, Spain", "startDate": "2026-09-09",
              "country": {"descriptor": "Spain"},
              "externalUrl": "https://mango.wd3.myworkdayjobs.com/Mango_Work_Your_Passion/job/x_JR140170"}}
    provider, _ = make_provider(lambda m, u, b: FakeResponse(200, detail if m == "GET" else listing),
                                company_key="mango")
    listed = provider.list_postings()[0]
    assert listed.locations == ()
    assert listed.extra["id_hints"][0] == "JR140170"
    detailed = provider.enrich(listed)
    assert detailed.job_id == "JR140170"
    assert detailed.locations == ("Palau-solità i Plegamans, Catalonia, Spain",)
