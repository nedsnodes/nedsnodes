---
issue: "[Refuse a deadline too large for a subprocess timeout, in `scripts/run-codex-task-from-brief.py`](https://github.com/nedsnodes/nedsnodes/issues/5554)"
---

# Refuse a deadline too large for a subprocess timeout, in `scripts/run-codex-task-from-brief.py`

## What is wrong

`scripts/run-codex-task-from-brief.py` takes as `--deadline-minutes` any float that is positive and finite in seconds. With `--prefetch-github`, `prefetch_github_data()` runs each `gh` command with `subprocess.run(..., capture_output=True, timeout=<seconds left>)`. With captured output, Python waits through a selector whose timeout is in milliseconds, and a timeout over about 2,147,483 seconds, about 35,791 minutes, raises `OverflowError: timeout is too large`. On ned-box, Python 3.14.4 raises it for `timeout=2147484` and not for `timeout=2147483.647`; the Mac's limit was not tried (unverified there).

By then `main()` has already deleted the previous report and its last-message file, so the run crashes with a traceback, Codex never starts, and the previous run's report is gone.

Pull request [Codex batch two: 25 reproduced fixes for GHIs 2476 and 1206](https://github.com/nedsnodes/nedsnodes/pull/5398), merged 2026-11-29, added the function that `--deadline-minutes` uses as its argparse `type`, `positive_deadline_minutes()`, which refuses a deadline that is not positive or whose seconds are not finite. It still accepts 43200 minutes, so it does not fix this. Open pull request [Rename the deadline-minutes argparse type of the Codex and Gemini task runners](https://github.com/nedsnodes/nedsnodes/pull/5588) renames that function. `scripts/run-gemini-task-from-brief.py` uses it too, so the bound that "What to do" adds reaches that program as well.

## Why it matters

The program is how agent-seats run a Codex task. A crash after the old report is deleted loses that report, and a traceback is not the refusal with a remedy that the program gives for its other bad arguments.

## Evidence

Codex reproduced it during the review of pull request 5398, whose changes do not cause it: [review comment](https://github.com/nedsnodes/nedsnodes/pull/5398#discussion_r4729197778) in [review 6100499110](https://github.com/nedsnodes/nedsnodes/pull/5398#pullrequestreview-6100499110). The review comment says that pull request 5398's `positive_deadline_minutes()`, and the `type=float` it replaced, both accepted 43200.0, and that `subprocess.run(timeout=2592000)` raised `OverflowError`. On main after pull request 5398 merged, the program accepts `--deadline-minutes 43200`, and on ned-box `subprocess.run(["true"], capture_output=True, timeout=2592000)` raises `OverflowError`. Real runs were not searched for so large a deadline.

## What to do

Refuse, when the arguments are parsed, a deadline whose seconds exceed what a subprocess timeout accepts: give the largest accepted deadline a named constant below the overflow, such as 24 days (34,560 minutes, 2,073,600 seconds), and say in the refusal what the limit is, why, and what to pass instead: a deadline of at most that many minutes. Add the upper bound to the function that `--deadline-minutes` uses as its `type`. Test that `--deadline-minutes 43200` exits 2 with that refusal and leaves an existing report and its `.last-message` file in place, and that the constant itself is accepted. Add a test that runs `subprocess.run(["true"], capture_output=True, timeout=<the constant in seconds>)` and fails on `OverflowError`, so each machine's test run checks the bound on its own Python, the Mac's included. GHI [Long jobs report each finished step, and callers stop a job only when no step comes for a set time, in place of fixed time limits](https://github.com/nedsnodes/nedsnodes/issues/5040) would replace fixed time limits with step reports and a stall timeout; if it has landed, check what the deadline means before setting the bound.
