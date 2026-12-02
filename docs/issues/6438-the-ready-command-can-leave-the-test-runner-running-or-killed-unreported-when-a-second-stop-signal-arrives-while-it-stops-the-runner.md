---
issue: "[The ready command can leave the test runner running, or killed unreported, when a second stop signal arrives while it stops the runner](https://github.com/nedsnodes/nedsnodes/issues/6438)"
---

# The ready command can leave the test runner running, or killed unreported, when a second stop signal arrives while it stops the runner

Two programs run the test suites through the function `run_passing_on_each_output_line`:

- `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py`, which marks a pull request ready for review, called the ready command below, where the function is defined;
- `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py --check`, which checks a fix-round's commit before it is pushed, called the fix-round check below.

Both turn SIGTERM and SIGHUP into `SystemExit` with `nn-systems/general-tools/stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py`. When a stop reaches `run_passing_on_each_output_line`, its `except BaseException` handler calls `test_runner_stop_outcome`. That function sends the test runner SIGTERM, waits a grace period, sends SIGKILL if the runner has not ended, waits again, and returns how the runner ended. The handler then writes that outcome to stderr, the message this GHI calls the stop report: when the runner was killed, it says so and tells the reader how to find a suite's process group the runner may have left suspended.

A second stop signal that arrives during `test_runner_stop_outcome` raises a second `SystemExit` in it, and that exception leaves the function at once:

- **Inside `process.terminate()`, before the SIGTERM reaches the runner:** no SIGTERM, no SIGKILL, no reaping and no stop report. The runner may go on running in a scratch worktree that the callers then remove.
- **During the first grace wait:** no SIGKILL and no stop report. A runner that ignores SIGTERM, or is slow to act on it, keeps running.
- **During the grace wait after the SIGKILL:** the runner dies of the SIGKILL, but no stop report says it was killed, so nothing tells the reader to look for a suspended process group it left behind.

## Where it was found

Codex found the first case as finding 51bea1294b83 in merge-lane-3's round-4 review of PR [Ready mark: a stop while the runner's output reader is made or started still stops the runner](https://github.com/nedsnodes/nedsnodes/pull/6337), and reproduced it on that pull request's merge base too (`runner still alive: True`). Merge-lane-2's follow-up request put it in GHI [6427](https://github.com/nedsnodes/nedsnodes/issues/6427) as that issue's first finding, and asked for this GHI. During round 3 of the same pull request, test-systems-master reproduced the two cases during the grace waits on main's `test_runner_stop_outcome`, with a runner that ignores SIGTERM. The pull request did not cause any of the three: main's `test_runner_stop_outcome` has the same code.

## What to do next

1. Search before building anything, as `CLAUDE.md`'s rule on guards asks. Look for a case in the last 30 days: a ready command or fix-round check that exited 143 or 129 after two stop signals, and left a test runner running, or killed one without a stop report. Look where a case would leave a trace:
   - the session dialogs in the log-store, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/session-dialogs/`, which hold the output of the background commands that ran these programs; `scripts/log-store-past-discussions-regex-search-newest-first.py` searches them;
   - the test runner's log directories under `~/.cache/run-all-test-suites-temporary-log-directories/` on each machine, though the test runner deletes each two days after its test run.
2. Record the search in this GHI-MD with edit-GHI, `python3 scripts/ghi-issue-write.py edit <this file>`: what was searched, over which dates, and how many cases were found.
3. If no case is found, and a case would have left a trace there, close this GHI as not planned, as GHI [5843](https://github.com/nedsnodes/nedsnodes/issues/5843), the window inside `Popen` in the same function, was closed.
4. If no case is found, but a case might have left no trace there, ask the user whether to fix it anyway.
5. If cases are found, fix the root cause rather than each window: once the stop path has begun, a further stop signal must not interrupt it. Before writing new code, read the two designs that GHI [5405](https://github.com/nedsnodes/nedsnodes/issues/5405) and GHI 5843 point to: the cold-read runner's handling in `nn-systems/cold-read/cold_read_cell__common.py`, and one context manager in the stop-signal module. Reuse whichever needs less new code. Give each window a test that sends the second signal inside it.
