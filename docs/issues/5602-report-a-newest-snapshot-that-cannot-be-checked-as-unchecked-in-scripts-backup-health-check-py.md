---
issue: "[Report a newest snapshot or run log that cannot be checked as unchecked, in `scripts/backup-health-check.py`](https://github.com/nedsnodes/nedsnodes/issues/5602)"
---

# Report a newest snapshot or run log that cannot be checked as unchecked, in `scripts/backup-health-check.py`

## Reproduction

Run on ned-box on 2026-11-29, Python 3.14, on main at f2d7d7f76. The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/pr-5544-5547-5558-main-defects-repro/repro.py`; run it as `python3 repro.py <checkout>`. Its cases 1, 2 and 3 are the ones below. Each has a healthy hourly snapshot 30 minutes old beside a newer one, in temporary directories, with the mount check replaced by one that answers yes:

| Case | What is wrong with the newer snapshot | What `diagnose()` answers | What it should answer |
|---|---|---|---|
| 1 | reading its status with `os.stat` raises EIO | healthy, from the older snapshot: exit 0 | `BACKUP UNCHECKED <name>`: exit 2 |
| 2 | its `info.json` has no `tags` | healthy, from the older snapshot: exit 0 | `BACKUP UNCHECKED <name>`: exit 2 |
| 3 | its `info.json` holds `"created": true` | `BACKUP FAILING 20786d3h`: exit 1 | `BACKUP UNCHECKED <name>`: exit 2 |

| Case | What is wrong with the run log | What `diagnose()` answers | What it should answer |
|---|---|---|---|
| 4 | reading the status of the newest run log with `os.stat` raises `PermissionError`, and the only other log is 25 hours old | `BACKUP STALLED 1d1h`: exit 1 | `BACKUP UNCHECKED <name>`: exit 2 |

Case 4 was run on main at 873a019ab, with the script `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/backup-health-run-log-status-unreadable-and-handoff-queue-resend-repro/backup-health-run-log-status-unreadable-repro.py`, beside a healthy snapshot. A log directory of mode 644, which can be listed but whose entries' status cannot be read, answers `BACKUP STALLED never`, with the same cause. When an old log's status cannot be read and a newer readable log is 1 minute old, the program answers healthy, which is right: the newer log shows the scheduler ran.

The faults in all four were injected. No real run was searched for them. All 40 Timeshift snapshots on ned-box that day had both `tags` and `created` as strings.

## Why it happens

For a newer snapshot whose `info.json` cannot be read or parsed, `newest_scheduled_snapshot_age()` already returns the snapshot as unchecked, and `diagnose()` answers `BACKUP UNCHECKED`. Cases 1 to 3 go around that, and case 4 has no such answer to give:

1. It keeps only the entries for which `Path.is_dir()` is true. In Python 3.14 `is_dir()` answers False, and does not raise, when the entry's status cannot be read, so the entry is dropped.
2. `info.get("tags", "")` gives an empty string when `tags` is missing, so the snapshot looks like an on-demand one, which the function passes over on purpose.
3. `float(True)` is 1.0, which passes the check that `created` is a positive number.
4. `newest_run_log_age()` keeps only the entries for which `Path.is_file()` is true. In Python 3.14 `is_file()` answers False, and does not raise, when the entry's status cannot be read, so the log is dropped.

## Why it matters

The program exists to say whether backups are running, and the statusline shows its answer. In cases 1 and 2 it reports health it did not check. Cases 3 and 4 report a problem the program did not find. Codex found the first three in the review of pull request [Backup health check: report an unreadable newer snapshot, and skip one still being written](https://github.com/nedsnodes/nedsnodes/pull/5544), [review 6101256691](https://github.com/nedsnodes/nedsnodes/pull/5544#pullrequestreview-6101256691), as findings a9985b1ade2a, 79e7cd09a2ad and a0d952e7cae0. That pull request does not cause them: main had them before it. Case 4 is Codex's finding 8276c787010b, also found by the Claude reviewer, in the review of pull request [Codex batch three: 13 reproduced fixes for GHIs 1206, 4421, 4423, 1043 and 2476](https://github.com/nedsnodes/nedsnodes/pull/5567), [review 6101712657](https://github.com/nedsnodes/nedsnodes/pull/5567#pullrequestreview-6101712657); main had it before that pull request too.

## What to do

Change `scripts/backup-health-check.py` in one pull request. Steps 1 and 2 change `newest_scheduled_snapshot_age()`, and step 3 changes `newest_run_log_age()` and `diagnose()`:

1. Read each entry's status inside the loop, with a call that raises, such as `stat.S_ISDIR(entry.stat().st_mode)`, and return the entry as unchecked when that call raises `OSError`. Anything that is not a directory is still passed over, and so is an entry whose status raises `FileNotFoundError`, such as one that disappears after the listing or a dangling symbolic link.
2. Treat an `info.json` whose `tags` or `created` is missing or is not a string as malformed, and return the entry as unchecked, as the function does for JSON it cannot parse. This replaces the default for `tags`. An on-demand snapshot, one whose `tags` is a string naming no schedule, is passed over before `created` is read, as today.
3. Read each run log's status with a call that raises, and pass over an entry that is not a regular file, as today, or whose status raises `FileNotFoundError`. Return, beside the age, the first entry by name whose status raises any other `OSError`. When no readable log is recent enough and there is such an entry, `diagnose()` answers `BACKUP UNCHECKED <name>`, with a detail line that says the run log's status could not be read, in place of `BACKUP STALLED`. A recent readable log still settles the question.

Add one test case for each of the four to `scripts/backup-health-check-test.py`: exit 2, with the snapshot's or the run log's name in the output, in both output modes, as the existing cases for unreadable metadata do. Cause cases 1 and 4 by calling `main()` in the test's own process with `os.stat` patched, as the reproduction scripts patch it, and with the arguments and standard output replaced, because `main()` sets the exit code and the output mode. Case 4 also asserts that the full output says the run log's status could not be read. Test step 2's whole rule: `tags` missing or a list, and `created` missing, `true` or a number. Test too that what is passed over stays passed over: a newer plain file, a newer dangling symbolic link, and an on-demand snapshot with no `created`, each beside a healthy snapshot, exit 0; a dangling symbolic link among the run logs beside a 25-hour-old one still answers `BACKUP STALLED`; and an unreadable old log beside a 1-minute-old one exits 0. Change any existing test case that writes `created` as a number to write a string.

Not part of this: an unlistable log directory answers `BACKUP STALLED never`. GHI [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](https://github.com/nedsnodes/nedsnodes/issues/2476) covers it, in the `scripts/backup-health-check.py` row of its survey, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/reboot-test/exit-code-and-output-stream-survey-2026-10-21/survey.tsv`. Its group G22, in `fix-plan-defects.md` beside that file, was the unreadable `info.json`, which pull request [Backup health check: report an unreadable newer snapshot, and skip one still being written](https://github.com/nedsnodes/nedsnodes/pull/5544) answers; G22 does not name these four cases.
