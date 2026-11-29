---
issue: "[Report a newest snapshot that cannot be checked as unchecked, in `scripts/backup-health-check.py`](https://github.com/nedsnodes/nedsnodes/issues/5602)"
---

# Report a newest snapshot that cannot be checked as unchecked, in `scripts/backup-health-check.py`

## Reproduction

Run on ned-box on 2026-11-29, Python 3.14, on main at f2d7d7f76. The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/pr-5544-5547-5558-main-defects-repro/repro.py`; run it as `python3 repro.py <checkout>`. Its cases 1, 2 and 3 are the ones below. Each has a healthy hourly snapshot 30 minutes old beside a newer one, in temporary directories, with the mount check replaced by one that answers yes:

| Case | What is wrong with the newer snapshot | What `diagnose()` answers | What it should answer |
|---|---|---|---|
| 1 | reading its status with `os.stat` raises EIO | healthy, from the older snapshot: exit 0 | `BACKUP UNCHECKED <name>`: exit 2 |
| 2 | its `info.json` has no `tags` | healthy, from the older snapshot: exit 0 | `BACKUP UNCHECKED <name>`: exit 2 |
| 3 | its `info.json` holds `"created": true` | `BACKUP FAILING 20786d3h`: exit 1 | `BACKUP UNCHECKED <name>`: exit 2 |

The faults in all three were injected. No real run was searched for them. All 40 Timeshift snapshots on ned-box that day had both `tags` and `created` as strings.

## Why it happens

For a newer snapshot whose `info.json` cannot be read or parsed, `newest_scheduled_snapshot_age()` already returns the snapshot as unchecked, and `diagnose()` answers `BACKUP UNCHECKED`. These three cases go around that:

1. It keeps only the entries for which `Path.is_dir()` is true. In Python 3.14 `is_dir()` answers False, and does not raise, when the entry's status cannot be read, so the entry is dropped.
2. `info.get("tags", "")` gives an empty string when `tags` is missing, so the snapshot looks like an on-demand one, which the function passes over on purpose.
3. `float(True)` is 1.0, which passes the check that `created` is a positive number.

## Why it matters

The program exists to say whether backups are running, and the statusline shows its answer. In cases 1 and 2 it reports health it did not check. Case 3 names the wrong cause. Codex found all three in the review of pull request [Backup health check: report an unreadable newer snapshot, and skip one still being written](https://github.com/nedsnodes/nedsnodes/pull/5544), [review 6101256691](https://github.com/nedsnodes/nedsnodes/pull/5544#pullrequestreview-6101256691), as findings a9985b1ade2a, 79e7cd09a2ad and a0d952e7cae0. That pull request does not cause them: main had them before it.

## What to do

Change `newest_scheduled_snapshot_age()` in `scripts/backup-health-check.py`, in one pull request:

1. Read each entry's status inside the loop, with a call that raises, such as `stat.S_ISDIR(entry.stat().st_mode)`, and return the entry as unchecked when that call raises `OSError`. Anything that is not a directory is still passed over, and so is an entry whose status raises `FileNotFoundError`, such as one that disappears after the listing or a dangling symbolic link.
2. Treat an `info.json` whose `tags` or `created` is missing or is not a string as malformed, and return the entry as unchecked, as the function does for JSON it cannot parse. This replaces the default for `tags`. An on-demand snapshot, one whose `tags` is a string naming no schedule, is passed over before `created` is read, as today.

Add one test case for each of the three to `scripts/backup-health-check-test.py`: exit 2, with the snapshot's name in the output, in both output modes, as the existing cases for unreadable metadata do. Cause case 1 by calling `diagnose()` in the test's own process with `os.stat` patched, as the reproduction script does. Change any existing test case that writes `created` as a number to write a string.

Not part of this: an unlistable log directory answers `BACKUP STALLED never`. GHI [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](https://github.com/nedsnodes/nedsnodes/issues/2476) covers it, in the `scripts/backup-health-check.py` row of its survey, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/reboot-test/exit-code-and-output-stream-survey-2026-10-21/survey.tsv`. Its group G22, in `fix-plan-defects.md` beside that file, was the unreadable `info.json`, which pull request [Backup health check: report an unreadable newer snapshot, and skip one still being written](https://github.com/nedsnodes/nedsnodes/pull/5544) answers; G22 does not name these three cases.
