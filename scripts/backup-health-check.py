#!/usr/bin/env python3
"""Report whether this machine's backups are actually running (user-walked 2026-08-14).

Timeshift fails silently. If the drive unmounts, cron breaks, or the disk dies,
nothing announces it — snapshots simply stop, and the loss surfaces when a
restore is attempted. This check makes that visible in the status line, which is
where the user already looks.

Read-only by construction: it stats directories and reads two small JSON files.
Agents never write backup state (the backup-and-snapshot-write-guard hook holds
the tool path), and a health check that could corrupt what it measures would be
a poor advertisement for the rule.

WHY THE LOG DIRECTORY AND NOT JUST SNAPSHOT AGE. Timeshift is time-driven, not
content-driven: `--check` means "create a snapshot if one is scheduled", so it
never skips because nothing changed — it skips because the level is not yet due.
A manual snapshot therefore resets the hourly clock, and a perfectly healthy
machine can go nearly two hours with no new scheduled snapshot. Observed 2026-08-14:
an on-demand snapshot at 11:35 took the H, W and M tags, so the 12:00 run
correctly created nothing. Snapshot age alone would have cried wolf.

Timeshift writes a log for EVERY run, including runs that create nothing and runs
that fail, so the log directory answers "did the scheduler fire" while snapshot
age answers "did the run succeed". Checking both separates a dead scheduler from
a scheduler that is alive but failing — different problems, different fixes.

Usage:
  python3 scripts/backup-health-check.py                 full diagnosis, always prints
  python3 scripts/backup-health-check.py --status-line   one terse line, SILENT when healthy

Exit code is 0 when healthy, 1 when a backup problem is found, and 2 when
the check cannot determine backup health.
"""

# The status line imports this module under the Mac's system Python 3.9.
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

BACKUP_MOUNT = Path(os.environ.get("NEDSNODES_BACKUP_MOUNT", "/mnt/backup"))
TIMESHIFT_LOG_DIRECTORY = Path(
    os.environ.get("NEDSNODES_TIMESHIFT_LOG_DIRECTORY", "/var/log/timeshift"))
TIMESHIFT_SNAPSHOT_DIRECTORY = Path(
    os.environ.get("NEDSNODES_TIMESHIFT_SNAPSHOT_DIRECTORY",
                   "/mnt/backup/timeshift/snapshots"))

# /etc/cron.d/timeshift-hourly runs Timeshift hourly; this limit lets four runs in a row go missing.
MAXIMUM_LOG_AGE_SECONDS = 4 * 60 * 60 + 30 * 60

# Manual snapshots can take the hourly tag and legitimately delay the next scheduled snapshot.
MAXIMUM_SNAPSHOT_AGE_SECONDS = 9 * 60 * 60


def format_age(seconds: float) -> str:
    """Format an age compactly, such as 47m or 4h12m."""
    seconds = max(0, int(seconds))
    minutes, hours = seconds // 60, seconds // 3600
    if hours < 1:
        return f"{minutes}m"
    if hours < 24:
        return f"{hours}h{minutes - hours * 60:02d}m"
    days = hours // 24
    return f"{days}d{hours - days * 24}h"


def is_mounted(path: Path) -> bool:
    """Return whether a device is mounted at the path."""
    # The backup directory still exists when the drive is absent.
    try:
        return os.path.ismount(path)
    except OSError:
        return False


def newest_run_log_age(log_directory: Path):
    """Return seconds since the newest run log, or None when there is no log."""
    try:
        entries = list(log_directory.iterdir())
    except FileNotFoundError:
        return None
    stamps = [entry.stat().st_mtime for entry in entries if entry.is_file()]
    return time.time() - max(stamps) if stamps else None


def newest_scheduled_snapshot_age(snapshot_directory: Path):
    """Return (age in seconds, path that prevented checking), newest first."""
    # A purely on-demand snapshot says nothing about scheduler health.
    try:
        entries = sorted((entry for entry in snapshot_directory.iterdir()
                          if entry.is_dir()), reverse=True)
    except FileNotFoundError:
        return None, None
    except OSError:
        return None, snapshot_directory
    for entry in entries:
        try:
            info = json.loads((entry / "info.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            # Timeshift writes info.json last, so this snapshot is still being written.
            continue
        except (OSError, ValueError):
            return None, entry
        try:
            if not isinstance(info, dict):
                return None, entry
            tags = str(info.get("tags", "")).split()
            if not any(tag in ("hourly", "daily", "weekly", "monthly") for tag in tags):
                continue
            created = float(info["created"])
        except (ValueError, TypeError, KeyError, OverflowError):
            return None, entry
        if math.isfinite(created) and created > 0:
            return time.time() - created, None
        return None, entry
    return None, None


def diagnose():
    """Return (headline, detail lines), with headline None when healthy."""
    # Timeshift runs only on ned-box; the environment override permits simulated layouts elsewhere.
    if sys.platform != "linux" and "NEDSNODES_BACKUP_MOUNT" not in os.environ:
        return None, []

    detail = []

    if not is_mounted(BACKUP_MOUNT):
        detail.append(f"{BACKUP_MOUNT} is not a mount point — the backup drive is absent.")
        snapshot_age, _ = newest_scheduled_snapshot_age(TIMESHIFT_SNAPSHOT_DIRECTORY)
        age_text = format_age(snapshot_age) if snapshot_age is not None else "unknown"
        detail.append(f"Last scheduled snapshot: {age_text} ago.")
        detail.append("Check the drive's connection, then remount it.")
        return f"BACKUP DRIVE GONE {age_text}", detail

    try:
        log_age = newest_run_log_age(TIMESHIFT_LOG_DIRECTORY)
    except OSError as error:
        return (f"BACKUP UNCHECKED {TIMESHIFT_LOG_DIRECTORY.name}",
                [f"Could not read Timeshift run logs at {TIMESHIFT_LOG_DIRECTORY} ({error})."])
    if log_age is None or log_age > MAXIMUM_LOG_AGE_SECONDS:
        age_text = format_age(log_age) if log_age is not None else "never"
        detail.append(f"Timeshift last ran {age_text} ago; /etc/cron.d/timeshift-hourly "
                      "runs it hourly.")
        detail.append("The scheduler is not firing. Check that file and whether cron is running.")
        return f"BACKUP STALLED {age_text}", detail

    snapshot_age, unchecked = newest_scheduled_snapshot_age(TIMESHIFT_SNAPSHOT_DIRECTORY)
    if unchecked is not None:
        return f"BACKUP UNCHECKED {unchecked.name}", [f"Could not read snapshot metadata at {unchecked}."]
    if snapshot_age is None or snapshot_age > MAXIMUM_SNAPSHOT_AGE_SECONDS:
        age_text = format_age(snapshot_age) if snapshot_age is not None else "never"
        detail.append(f"Timeshift is running (last run {format_age(log_age)} ago) but the "
                      f"newest scheduled snapshot is {age_text} old.")
        detail.append(f"Runs are failing rather than not happening. Read the newest log in "
                      f"{TIMESHIFT_LOG_DIRECTORY} for the reason.")
        return f"BACKUP FAILING {age_text}", detail

    detail.append(f"Drive mounted at {BACKUP_MOUNT}.")
    detail.append(f"Timeshift last ran {format_age(log_age)} ago.")
    detail.append(f"Newest scheduled snapshot {format_age(snapshot_age)} ago.")
    return None, detail


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status-line", action="store_true",
                        help="print one terse line, and nothing at all when healthy")
    arguments = parser.parse_args()

    headline, detail = diagnose()

    if headline:
        print(f"⚠ {headline}")
    elif not arguments.status_line:
        print("Backups healthy.")
    if not arguments.status_line:
        for line in detail:
            print(f"  {line}")
    if headline and headline.startswith("BACKUP UNCHECKED "):
        return 2
    return 1 if headline else 0


if __name__ == "__main__":
    sys.exit(main())
