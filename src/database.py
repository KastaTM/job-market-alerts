"""SQLite persistence: history of relevant postings, deduplication and notification state.

Notification status lifecycle::

    baseline  -> stored during bootstrap, never notified
    pending   -> new relevant posting waiting to be notified (also after a failed send)
    sent      -> notification delivered
    failed    -> gave up after ``max_attempts`` failed sends
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path

from src.models import JobPosting

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    company_key      TEXT NOT NULL,
    job_id           TEXT NOT NULL,
    company          TEXT NOT NULL,
    title            TEXT NOT NULL,
    locations        TEXT NOT NULL,          -- JSON array
    country          TEXT,
    posted_date      TEXT,                   -- YYYY-MM-DD
    url              TEXT NOT NULL,
    requisition_id   TEXT,
    first_seen_at    TEXT NOT NULL,          -- UTC ISO 8601
    last_seen_at     TEXT NOT NULL,
    notification_status   TEXT NOT NULL
        CHECK (notification_status IN ('baseline', 'pending', 'sent', 'failed')),
    notification_attempts INTEGER NOT NULL DEFAULT 0,
    last_error       TEXT,
    notified_at      TEXT,
    PRIMARY KEY (company_key, job_id)
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (notification_status);

CREATE TABLE IF NOT EXISTS bootstrapped_companies (
    company_key     TEXT PRIMARY KEY,
    bootstrapped_at TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class JobStore:
    def __init__(self, path: str | Path, read_only: bool = False) -> None:
        """``read_only`` (dry-run) opens an existing file without writing to it,
        or an empty in-memory database when the file does not exist yet."""
        self.path = str(path)
        if read_only and self.path != ":memory:" and Path(self.path).exists():
            self.conn = sqlite3.connect(f"file:{Path(self.path).resolve()}?mode=ro", uri=True)
        elif read_only:
            self.conn = sqlite3.connect(":memory:")
            self.conn.executescript(SCHEMA)
        else:
            if self.path != ":memory:":
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.path)
            self.conn.executescript(SCHEMA)
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "JobStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------ bootstrap
    def is_bootstrapped(self, company_key: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM bootstrapped_companies WHERE company_key = ?", (company_key,)
        ).fetchone()
        return row is not None

    def mark_bootstrapped(self, company_key: str, now: str | None = None) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO bootstrapped_companies VALUES (?, ?)", (company_key, now or utc_now())
        )
        self.conn.commit()

    # --------------------------------------------------------------- upsert
    def known_ids(self, company_key: str) -> set[str]:
        rows = self.conn.execute("SELECT job_id FROM jobs WHERE company_key = ?", (company_key,))
        return {r["job_id"] for r in rows}

    def upsert(self, postings: Iterable[JobPosting], status_for_new: str, now: str | None = None) -> list[JobPosting]:
        """Insert unseen postings with ``status_for_new``; refresh ``last_seen_at`` of known ones.

        Returns the postings that were new.
        """
        now = now or utc_now()
        new: list[JobPosting] = []
        with self.conn:
            for p in postings:
                cur = self.conn.execute(
                    """INSERT INTO jobs (company_key, job_id, company, title, locations, country,
                                         posted_date, url, requisition_id, first_seen_at,
                                         last_seen_at, notification_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT (company_key, job_id) DO NOTHING""",
                    (p.company_key, p.job_id, p.company, p.title, json.dumps(list(p.locations), ensure_ascii=False),
                     p.country, p.posted_date, p.url, p.requisition_id, now, now, status_for_new),
                )
                if cur.rowcount:
                    new.append(p)
                else:
                    self.conn.execute(
                        "UPDATE jobs SET last_seen_at = ? WHERE company_key = ? AND job_id = ?",
                        (now, p.company_key, p.job_id),
                    )
        return new

    # -------------------------------------------------------- notifications
    def pending(self, limit: int | None = None) -> list[sqlite3.Row]:
        sql = "SELECT * FROM jobs WHERE notification_status = 'pending' ORDER BY first_seen_at, company_key, job_id"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        return list(self.conn.execute(sql))

    def mark_sent(self, company_key: str, job_id: str, now: str | None = None) -> None:
        with self.conn:
            self.conn.execute(
                """UPDATE jobs SET notification_status = 'sent', notified_at = ?, last_error = NULL,
                       notification_attempts = notification_attempts + 1
                   WHERE company_key = ? AND job_id = ?""",
                (now or utc_now(), company_key, job_id),
            )

    def mark_failed_attempt(self, company_key: str, job_id: str, error: str, max_attempts: int) -> str:
        """Record a failed send. Stays 'pending' (retried next run) until ``max_attempts``."""
        with self.conn:
            self.conn.execute(
                """UPDATE jobs SET notification_attempts = notification_attempts + 1, last_error = ?,
                       notification_status = CASE WHEN notification_attempts + 1 >= ? THEN 'failed'
                                                  ELSE 'pending' END
                   WHERE company_key = ? AND job_id = ?""",
                (error[:500], max_attempts, company_key, job_id),
            )
        row = self.conn.execute(
            "SELECT notification_status FROM jobs WHERE company_key = ? AND job_id = ?", (company_key, job_id)
        ).fetchone()
        return row["notification_status"]

    def counts(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT notification_status, COUNT(*) n FROM jobs GROUP BY 1")
        return {r["notification_status"]: r["n"] for r in rows}


def row_to_posting(row: sqlite3.Row) -> JobPosting:
    return JobPosting(
        company_key=row["company_key"],
        company=row["company"],
        job_id=row["job_id"],
        title=row["title"],
        locations=tuple(json.loads(row["locations"])),
        url=row["url"],
        requisition_id=row["requisition_id"],
        posted_date=row["posted_date"],
        country=row["country"],
        detailed=True,
    )
