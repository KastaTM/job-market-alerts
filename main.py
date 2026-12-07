"""Job Market Alerts - command line entry point.

Examples:
    python main.py --mode dry-run
    python main.py --mode bootstrap
    python main.py --mode monitor --companies airbus,bbva
    python main.py --test-notification
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from src.database import JobStore, row_to_posting
from src.filters import FilterSet
from src.models import JobPosting
from src.notifier import NotificationError, TelegramNotifier
from src.pipeline import MODES, Pipeline, load_yaml

ROOT = Path(__file__).resolve().parent


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from a local .env file. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def send_test_notification(db: Path) -> int:
    """Send one real message (latest stored posting, or a sample) without touching the state."""
    posting = None
    if db.exists():
        with JobStore(db, read_only=True) as store:
            row = store.conn.execute("SELECT * FROM jobs ORDER BY first_seen_at DESC LIMIT 1").fetchone()
            posting = row_to_posting(row) if row else None
    posting = posting or JobPosting(
        company_key="test", company="Job Market Alerts", job_id="TEST", title="Mensaje de prueba",
        locations=("Madrid",), url="https://github.com/KastaTM/job-market-alerts",
    )
    try:
        TelegramNotifier.from_env().send(posting)
    except NotificationError as exc:
        logging.error("Test notification failed: %s", exc)
        return 1
    logging.info("Test notification sent: %s / %s", posting.company, posting.title)
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Monitor corporate job portals and notify via Telegram.")
    parser.add_argument("--mode", choices=MODES, default="dry-run")
    parser.add_argument("--config-dir", type=Path, default=ROOT / "config")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "jobs.db")
    parser.add_argument("--companies", help="comma-separated company keys (default: all enabled)")
    parser.add_argument("--max-notifications", type=int, default=25,
                        help="cap per run; the rest stay pending for the next run")
    parser.add_argument("--test-notification", action="store_true",
                        help="send one real Telegram message and exit (state is not modified)")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    load_env_file(ROOT / ".env")
    if args.test_notification:
        return send_test_notification(args.db)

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
