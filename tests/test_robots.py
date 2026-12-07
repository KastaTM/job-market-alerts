"""Wildcard-aware robots.txt policy (real files seen on 2026-12-07)."""

import pytest

from src.providers.http import RobotsPolicy

UA = "job-market-alerts/0.1 (personal job alert POC)"

SAP = """User-Agent: *
Allow: /
Disallow: /*?search=
Disallow: /*&search=
Disallow: /*?q=
Disallow: /*&q=
Sitemap: https://jobs.sap.com/sitemap.xml
"""
SMARTRECRUITERS_API = """User-agent: LinkedInBot
Allow: /v1/companies/
User-agent: *
Disallow: /
"""
SF_CLASSIC = """User-agent: *
Disallow: /
Disallow: /*company
Allow: /login
"""
AVATURE = """User-agent: *
Allow: /$
# comment
Allow: /Careers
Disallow: /Careers/*qtvc=
Allow: /*/Careers
Disallow: /*/Careers/*qtvc=
Allow: /
"""


@pytest.mark.parametrize("robots, url, allowed", [
    (SAP, "https://jobs.sap.com/en/jobs/sitemap.xml", True),
    (SAP, "https://jobs.sap.com/en/jobs/744000165389449/senior-data-scientist/", True),
    (SAP, "https://jobs.sap.com/en/jobs/?q=data", False),
    (SMARTRECRUITERS_API, "https://api.smartrecruiters.com/v1/companies/SAPITBusinessSysteme/postings", False),
    (SF_CLASSIC, "https://career2.successfactors.eu/career?company=liganacion", False),
    (AVATURE, "https://mercadona.avature.net/es_ES/Careers/SearchJobs/?jobRecordsPerPage=6&jobOffset=6", True),
    (AVATURE, "https://mercadona.avature.net/es_ES/Careers/SearchJobs?qtvc=abc", False),
    ("", "https://example.com/anything", True),
    ("User-agent: *\nDisallow: /services/\n", "https://jobsearch.alstom.com/services/rss/job/", False),
    ("User-agent: *\nDisallow: /services/\n", "https://jobsearch.alstom.com/search/?q=&startrow=0", True),
])
def test_robots_policy(robots, url, allowed):
    assert RobotsPolicy(robots, UA).allows(url) is allowed


def test_specific_group_wins_over_star():
    robots = "User-agent: *\nDisallow: /\n\nUser-agent: job-market-alerts\nAllow: /\n"
    assert RobotsPolicy(robots, UA).allows("https://x.test/jobs")
