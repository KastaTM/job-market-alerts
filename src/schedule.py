"""DST-aware gate for the GitHub Actions schedule.

GitHub cron runs in UTC. To run at 21:30 Europe/Madrid all year, the workflow
declares two crons (19:30 UTC for summer time, 20:30 UTC for winter time) and
this gate lets only the one that corresponds to 21:30 local time on the
current date go ahead. The decision depends on the *scheduled* cron, not on
the actual start time, so GitHub scheduler delays do not cause skipped runs.
"""

from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo


def should_run(cron: str | None, now_utc: datetime, tz: str = "Europe/Madrid",
               local_time: time = time(21, 30)) -> bool:
    if not cron or not cron.strip():
        return True  # manual run (workflow_dispatch)
    minute, hour = cron.split()[:2]
    scheduled_utc = datetime.combine(now_utc.astimezone(timezone.utc).date(),
                                     time(int(hour), int(minute)), tzinfo=timezone.utc)
    local = scheduled_utc.astimezone(ZoneInfo(tz))
    return (local.hour, local.minute) == (local_time.hour, local_time.minute)


if __name__ == "__main__":
    # Used by the workflow before installing dependencies (stdlib only):
    #   python3 -m src.schedule "30 20 * * *"   -> prints true/false
    import sys

    print("true" if should_run(sys.argv[1] if len(sys.argv) > 1 else "", datetime.now(timezone.utc)) else "false")
