import sqlite3

import pytest

from src.database import JobStore, row_to_posting
from src.models import JobPosting


def job(job_id="JR1", company_key="airbus", title="Data Scientist"):
    return JobPosting(company_key=company_key, company="Airbus", job_id=job_id, title=title,
                      locations=("Getafe", "Hamburg"), url=f"https://x/{job_id}",
                      requisition_id=job_id, posted_date="2026-12-02", country="Spain", detailed=True)


@pytest.fixture
def store():
    s = JobStore(":memory:")
    yield s
    s.close()


def test_upsert_returns_only_new_and_keeps_first_seen(store):
    assert store.upsert([job()], "pending", now="2026-12-01T20:30:00+00:00") == [job()]
    assert store.upsert([job()], "pending", now="2026-12-02T20:30:00+00:00") == []
    row = store.conn.execute("SELECT * FROM jobs").fetchone()
    assert row["first_seen_at"] == "2026-12-01T20:30:00+00:00"
    assert row["last_seen_at"] == "2026-12-02T20:30:00+00:00"


def test_identity_is_company_plus_job_id(store):
    new = store.upsert([job("JR1", "airbus"), job("JR1", "bbva"), job("JR1", "airbus")], "pending")
    assert len(new) == 2


def test_baseline_is_never_pending(store):
    store.upsert([job()], "baseline")
    assert store.pending() == []


def test_failed_send_stays_pending_until_max_attempts(store):
    store.upsert([job()], "pending")
    assert store.mark_failed_attempt("airbus", "JR1", "HTTP 500", max_attempts=3) == "pending"
    assert len(store.pending()) == 1
    assert store.mark_failed_attempt("airbus", "JR1", "HTTP 500", max_attempts=3) == "pending"
    assert store.mark_failed_attempt("airbus", "JR1", "HTTP 500", max_attempts=3) == "failed"
    assert store.pending() == []


def test_mark_sent(store):
    store.upsert([job()], "pending")
    store.mark_sent("airbus", "JR1")
    assert store.pending() == []
    assert store.counts() == {"sent": 1}


def test_row_roundtrip(store):
    store.upsert([job()], "pending")
    assert row_to_posting(store.pending()[0]) == job()


def test_history_survives_reopen(tmp_path):
    path = tmp_path / "jobs.db"
    with JobStore(path) as s:
        s.upsert([job()], "pending")
        s.mark_bootstrapped("airbus")
    with JobStore(path) as s:
        assert s.known_ids("airbus") == {"JR1"}
        assert s.is_bootstrapped("airbus")


def test_read_only_store_cannot_write(tmp_path):
    path = tmp_path / "jobs.db"
    with JobStore(path) as s:
        s.upsert([job()], "pending")
    with JobStore(path, read_only=True) as ro:
        assert ro.known_ids("airbus") == {"JR1"}
        with pytest.raises(sqlite3.OperationalError):
            ro.upsert([job("JR2")], "pending")


def test_read_only_without_file_does_not_create_it(tmp_path):
    path = tmp_path / "missing.db"
    with JobStore(path, read_only=True) as ro:
        assert ro.known_ids("airbus") == set()
    assert not path.exists()
