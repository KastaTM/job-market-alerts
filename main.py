"""Job Market Alerts - command line entry point.

Examples:
    python main.py --mode dry-run
    python main.py --mode bootstrap
    python main.py --mode monitor --companies airbus,bbva
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.database import JobStore
from src.filters import FilterSet
from src.pipeline import MODES, Pipeline, load_yaml

ROOT = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Monitor corporate job portals and notify via Telegram.")
    parser.add_argument("--mode", choices=MODES, default="dry-run")
    parser.add_argument("--config-dir", type=Path, default=ROOT / "config")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "jobs.db")
    parser.add_argument("--companies", help="comma-separated company keys (default: all enabled)")
    parser.add_argument("--max-notifications", type=int, default=25,
                        help="cap per run; the rest stay pending for the next run")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    companies_cfg = load_yaml(args.config_dir / "companies.yaml")
    filters = FilterSet.load(args.config_dir / "filters.yaml")
    only = {c.strip() for c in args.companies.split(",")} if args.companies else None

    with JobStore(args.db, read_only=args.mode == "dry-run") as store:
        pipeline = Pipeline(companies_cfg, filters, store, max_notifications_per_run=args.max_notifications)
        try:
            report = pipeline.run(args.mode, only=only)
        except ValueError as exc:  # configuration / CLI errors
            logging.error("%s", exc)
            return 2
        logging.info("Database status counts: %s", store.counts())
    print(report.summary())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
