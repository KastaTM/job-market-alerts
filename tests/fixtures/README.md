# Fixtures for the Teamtailor, Avature and sitemap/JSON-LD providers

Excerpts of real responses captured on 2026-12-07 with a same-origin `fetch`
(no cookies) from the built-in browser. Only the parts the adapters read were
kept; long descriptions, share buttons and styling attributes were removed.

| File | Source |
|---|---|
| `teamtailor/vueling_jobs.rss` | https://careers.vueling.com/jobs.rss (3 of 16 items, descriptions emptied) |
| `avature/mercadona_search.html` | https://mercadona.avature.net/es_ES/Careers/SearchJobs/?jobRecordsPerPage=6&jobOffset=0 (2 of 6 results) |
| `avature/siemens_search.html` | https://jobs.siemens.com/en_US/externaljobs/SearchJobs/ (1 result; legend text as shown, "999+") |
| `sitemap_jsonld/sap_jobs_sitemap.xml` | https://jobs.sap.com/en/jobs/sitemap.xml (3 of 1312 URLs) |
| `sitemap_jsonld/sap_job.html` | JSON-LD of https://jobs.sap.com/en/jobs/744000165389449/... (description and logos omitted) |
| `bnpparibas/search_data_analytics.html` | https://group.bnpparibas/en/careers/all-job-offers?form[domain][]=171 (2026-12-08; 3 of 10 cards, logos removed; real pager) |
| `bnpparibas/job.html` | JSON-LD of https://group.bnpparibas/en/careers/job-offer/analista-actuarial (2026-12-08; description omitted) |
