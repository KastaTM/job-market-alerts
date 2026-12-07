# SuccessFactors (Career Site Builder) fixtures

Excerpts of real pages captured on 2026-12-07 (same-origin `fetch` from the
built-in browser, no cookies). Whitespace and styling attributes (inline `style`, colour classes) were
removed, and only the parts the
adapter reads were kept. The only edited values are the result counters
("Results 1 – 3 of 3", "Showing 1 to 2 of 2 Jobs"), changed so that they match
the number of postings kept in the excerpt (the real pages reported 1749 and 10).

| File | Source | Layout |
|---|---|---|
| `alstom_search.html` | https://jobsearch.alstom.com/search/?q=&startrow=25 and ?q=data | table (`tr.data-row`) |
| `alstom_job.html` | https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/ | `streetAddress`, `h1 itemprop=title` |
| `esteve_search.html` | https://careers.esteve.com/search/?q=&startrow=0 | tiles (`li.job-tile`), no location column |
| `esteve_job.html` | https://careers.esteve.com/job/BARCELONA-MSL-Rare-Diseases-%28Barcelona%29-B-08038/1435233933/ | `addressLocality` + `addressCountry` |
| `alstom_robots.txt` | https://jobsearch.alstom.com/robots.txt | full file |
