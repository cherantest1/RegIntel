"""
APScheduler wrapper to run backend.run_daily on a schedule (default: once a
day at 06:00 IST / Asia-Kolkata time). This process must stay running (e.g.
in a background terminal) for the schedule to fire — closing the terminal
stops it. For a "set and forget" alternative that survives reboots without
keeping a window open, use Windows Task Scheduler instead (see README).

Run:
    python -m backend.scheduler

For a one-off manual run instead, just use `python -m backend.run_daily`.
"""
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apscheduler.schedulers.blocking import BlockingScheduler  # noqa: E402
from backend.run_daily import run  # noqa: E402

DAILY_HOUR = 6
DAILY_MINUTE = 0
TIMEZONE = ZoneInfo("Asia/Kolkata")  # IST


def main():
    scheduler = BlockingScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        run,
        trigger="cron",
        hour=DAILY_HOUR,
        minute=DAILY_MINUTE,
        id="regintel_daily_run",
        misfire_grace_time=3600,
    )
    print(
        f"Scheduler started — daily run at {DAILY_HOUR:02d}:{DAILY_MINUTE:02d} IST. "
        "Keep this terminal open. Ctrl+C to stop."
    )

    # Run once immediately on startup so the dashboard has data right away.
    run()

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("Scheduler stopped.")


if __name__ == "__main__":
    main()
