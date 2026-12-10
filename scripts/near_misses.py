"""Find postings the filters are discarding that may still fit the profile.

Read-only: it lists every enabled company (listing pages only, no detail
requests), touches no database and sends no notification. Output:

* ``data/near_misses.csv`` with one row per candidate;
* a summary on screen.

Two kinds of near misses:

* ``titulo``: in one of your cities (or the city is unknown at listing time)
  and the title looks like data/AI work, but no configured role matches it.
* ``ciudad``: the title matches a role, but the listing location is not one of
  your cities. Shows which other cities (or "Remote") come up most.

Usage (from the project folder, ~15 minutes):

    .venv\\Scripts\\python.exe scripts\\near_misses.py
"""

from __future__ import annotations

import csv
import logging
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.filters import FilterSet, normalize  # noqa: E402
from src.pipeline import build_provider, load_yaml  # noqa: E402
from src.providers.base import ProviderError  # noqa: E402

# Words that suggest data / AI work in a title (normalized: lower case, no accents).
DATA_HINT = re.compile(
    r"(?<!\w)(data|datos|dados|dato|analytics|analytic|analitica|analitico|analyst|analista|insights?|"
    r"machine learning|deep learning|ml|nlp|llm|llms|quant|quantitative|cuantitativo|statistics?|"
    r"statistician|estadistic[oa]s?|bi|power bi|tableau|modell?ing|modelos?|scientist|cientific[oa]|"
    r"research scientist|reporting|big data|databricks|snowflake|spark|computer vision)(?!\w)"
)
UNKNOWN_LOCATION = re.compile(r"^\d+\s+(locations|ubicaciones)$")


def classify(title: str, locations: tuple[str, ...], flt) -> str | None:
    """Return 'titulo', 'ciudad' or None for one listed posting."""
    norm = normalize(title)
    if flt.exclusions and flt.exclusions.search(norm):
        return None  # internships etc.: excluded on purpose
    known_locations = [loc for loc in locations if loc and not UNKNOWN_LOCATION.match(normalize(loc))]
    in_city_or_unknown = not known_locations or flt.location_matches(known_locations)
    if flt.title_matches(title):
        return None if in_city_or_unknown else "ciudad"
    if in_city_or_unknown and DATA_HINT.search(norm):
        return "titulo"
    return None


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    companies_cfg = load_yaml(ROOT / "config" / "companies.yaml")
    filters = FilterSet.load(ROOT / "config" / "filters.yaml")
    defaults = companies_cfg.get("defaults", {})
    rows: list[dict] = []
    companies = [c for c in companies_cfg.get("companies", []) if c.get("enabled", True)]
    started = time.monotonic()
    for index, company in enumerate(companies, 1):
        print(f"[{index}/{len(companies)}] {company['name']}...", flush=True)
        try:
            postings = build_provider(company, defaults).list_postings()
        except (ProviderError, ValueError) as exc:
            print(f"   error: {exc}")
            continue
        flt = filters.for_company(company["key"])
        for posting in postings:
            kind = classify(posting.title, posting.locations, flt)
            if kind:
                rows.append({
                    "tipo": kind,
                    "empresa": company["name"],
                    "titulo": posting.title,
                    "ubicacion": "; ".join(posting.locations),
                    "url": posting.url,
                })

    out = ROOT / "data" / "near_misses.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["tipo", "empresa", "titulo", "ubicacion", "url"])
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["tipo"], r["empresa"], r["titulo"])))

    titles = [r for r in rows if r["tipo"] == "titulo"]
    cities = [r for r in rows if r["tipo"] == "ciudad"]
    stop = {"and", "the", "for", "with", "de", "del", "la", "el", "en", "y", "e", "of", "in", "to", "a",
            "senior", "junior", "lead", "manager", "head", "vp", "avp", "associate", "director", "m/f/d",
            "f/m/d", "all", "genders", "h/f", "-", "&", "ii", "iii", "i"}
    words = Counter(
        w for r in titles for w in set(re.findall(r"[a-z0-9/+&]+", normalize(r["titulo"]))) if w not in stop
    )
    places = Counter(r["ubicacion"].split(";")[0].split(",")[0].strip() for r in cities)
    print(f"\nDone in {time.monotonic() - started:.0f}s -> {out}")
    print(f"titulo (in your cities, title not recognised): {len(titles)}")
    print(f"ciudad (title recognised, other city): {len(cities)}")
    print("Most frequent words/pairs in the 'titulo' group:", words.most_common(40))
    print("Most frequent places in the 'ciudad' group:", places.most_common(25))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
