from datetime import datetime, timezone

import pytest

from src.schedule import should_run

SUMMER_CRON, WINTER_CRON = "30 19 * * *", "30 20 * * *"


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


@pytest.mark.parametrize("now, summer, winter", [
    (utc(2026, 12, 7, 20, 35), False, True),    # winter (CET, UTC+1)
    (utc(2026, 7, 15, 19, 40), True, False),    # summer (CEST, UTC+2)
    (utc(2026, 3, 29, 19, 31), True, False),    # DST starts that morning
    (utc(2026, 10, 25, 20, 31), False, True),   # DST ends that morning
    (utc(2026, 12, 7, 22, 50), False, True),    # scheduler delayed >2h: still decided by the cron
])
def test_only_the_cron_matching_2130_madrid_runs(now, summer, winter):
    assert should_run(SUMMER_CRON, now) is summer
    assert should_run(WINTER_CRON, now) is winter


def test_manual_runs_always_go_ahead():
    assert should_run("", utc(2026, 1, 1, 3, 0))
    assert should_run(None, utc(2026, 1, 1, 3, 0))
