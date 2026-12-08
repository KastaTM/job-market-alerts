"""Two portals of one company read as one source (Deutsche Bank + DWS)."""

from src.models import JobPosting
from src.providers.base import JobProvider
from src.providers.combined import CombinedProvider


class Fake(JobProvider):
    def __init__(self, name, items):
        self.name, self.items, self.enriched = name, items, []

    def list_postings(self):
        return [JobPosting(company_key="deutsche_bank", company="Deutsche Bank / DWS", job_id=path, title=t,
                           locations=(), url=f"https://db/{self.name}{path}", external_path=path,
                           extra={"id_hints": hints}) for path, t, hints in self.items]

    def enrich(self, posting):
        self.enriched.append(posting.job_id)
        return posting.with_updates(detailed=True)


def test_requisitions_seen_on_the_first_site_are_skipped():
    db = Fake("DBWebsite", [("/job/Madrid/Data-Architect_R0436797", "Data Architect", ("R0436797",))])
    dws = Fake("DWSWebsite", [
        ("/job/Madrid/Data-Architect_R0436797", "Data Architect", ("R0436797",)),          # on both sites
        ("/job/Frankfurt/DWS-Senior-Team-Manager_R0454170", "DWS - Senior Team Manager", ("R0454170",)),  # DWS only
    ])
    combined = CombinedProvider([db, dws])
    postings = combined.list_postings()
    assert [p.url for p in postings] == [
        "https://db/DBWebsite/job/Madrid/Data-Architect_R0436797",
        "https://db/DWSWebsite/job/Frankfurt/DWS-Senior-Team-Manager_R0454170",
    ]
    combined.enrich(postings[1])
    assert dws.enriched == ["/job/Frankfurt/DWS-Senior-Team-Manager_R0454170"] and db.enriched == []
