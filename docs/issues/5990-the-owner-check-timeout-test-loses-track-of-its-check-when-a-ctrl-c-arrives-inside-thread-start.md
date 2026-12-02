---
issue: "[The owner check timeout test loses track of its check when a Ctrl-C arrives inside Thread.start()](https://github.com/nedsnodes/nedsnodes/issues/5990)"
---

# The owner check timeout test loses track of its check when a Ctrl-C arrives inside Thread.start()

The test file `nn-systems/handoff/tests/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-test.py` runs the owner check on a thread in its helper `claude_that_does_not_finish_case_failure`. When a Ctrl-C (KeyboardInterrupt) reaches `threading.Thread.start()` after CPython has launched the native thread but before that thread marks itself started, the helper's cleanup stops tracking the owner check while the owner check goes on to run. Line numbers below are on main at [40b47a041](https://github.com/nedsnodes/nedsnodes/blob/40b47a0413ad54e92abb031d4bee20e102366c02/nn-systems/handoff/tests/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-test.py).

## Reproduction

Codex reproduced this as finding 8448345c1a46, in the Codex review cell's review of PR [Owner check timeout test: clean up until the check ends, and see its own leftovers](https://github.com/nedsnodes/nedsnodes/pull/5717) at nn-head-commit 76bc2331b690 against base 386bc3b74d64. merge-lane-3 carried it, graded fix-in-maintenance (a grade defined in `docs/nedsnodes-wiki/queue/nedsnodes-goals-and-philosophy-founding-statement-and-agent-working-principles.md`), in [review 6113459011](https://github.com/nedsnodes/nedsnodes/pull/5717#pullrequestreview-6113459011), as a defect already on main that this pull request does not trigger. The Codex review cell's report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5717-386bc3b7/codex-code-review-report.md`. Codex's finding, quoted:

> On CPython, Ctrl-C can interrupt `Thread.start()` after the native thread has been launched but before it marks itself started. In that window `is_alive()` returns false, so cleanup restores the launch and wait functions and exits; the worker can then run the check without the helper's tracking. The new test only interrupts before a native thread exists. Make worker entry honor cancellation and test the interval after native launch.
>
> #defect_evidence reproduction `python3 -B -` with SIGINT delivered during delayed CPython thread bootstrap printed `base raised RuntimeError` and `head raised KeyboardInterrupt`, followed by `worker ran after return` for both

"Base" is main before that pull request and "head" is its nn-head-commit; the worker ran after the helper returned on both. Codex's reproduction script was not saved; the report holds only the evidence line above.

## What goes wrong

- The helper starts the owner check with `the_check.start()` ([line 317](https://github.com/nedsnodes/nedsnodes/blob/40b47a0413ad54e92abb031d4bee20e102366c02/nn-systems/handoff/tests/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-test.py#L317)) inside a `try` whose `finally` kills what the owner check launched.
- That cleanup loop decides whether the owner check is still running by `the_check.is_alive()` ([line 332](https://github.com/nedsnodes/nedsnodes/blob/40b47a0413ad54e92abb031d4bee20e102366c02/nn-systems/handoff/tests/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-test.py#L332)). In the window above it reads False, so the loop ends at once.
- The `finally` then restores `owner_check.start_claude`, `owner_check.wait_for_claude`, the module `print` and `os.environ`, and the helper returns with the interruption.
- The worker thread then runs `owner_check.main` with none of the helper's patches or tracking. What it then launches is not killed by the helper (unverified: whether a fake claude it starts outlives the suite, since the thread is a daemon and the suite is exiting).
- The test `test_a_timeout_case_interrupted_before_its_check_starts_restores_what_it_patched` covers only an interruption raised before any native thread exists, so the suite does not catch this window.

## Why it matters

The harm needs a real Ctrl-C of the suite inside a window of microseconds. At worst a fake claude process is left running until someone kills it by hand; a rerun of the suite does not kill it, but it can be found and killed (unverified: that the fake outlives the suite at all). Review 6113459011 graded it fix-in-maintenance for that reason. A similar race, a stop signal inside `Popen` skipping cleanup in two programs, was closed as not planned in GHI [The ready command and the fix-round check leave the test runner running in a removed scratch worktree when SIGTERM or SIGHUP arrives inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5843) under CLAUDE.md's rule on guards. Weigh this one against the same rule before building a fix.

## What to do

The agent-seat that owns this test, ned-box-helper, which wrote the helper in PR [Owner check test: start the 1 s deadline only once the fake claude has written its process ids](https://github.com/nedsnodes/nedsnodes/pull/5434), PR [Owner check timeout test: kill the fake by its handle on any exit, and keep the suite's output](https://github.com/nedsnodes/nedsnodes/pull/5494) and the pull request above, first settles the unverified point above: wrap `Thread.start` so that it raises KeyboardInterrupt after the native thread has launched, let the suite exit, and see whether the fake claude's recorded process id is still alive. It then picks one of the two remedies the review asked for:

1. Name this window in the docstring of `claude_that_does_not_finish_case_failure` as a case the helper does not handle. This is the remedy CLAUDE.md's rule on guards points to when the case does not meet both of its conditions.
2. Or make the worker honor a cancellation on entry: the helper sets a flag at the start of its `finally`, before its first `the_check.is_alive()` read, and `run_the_check` returns without running the owner check when the flag is set. Setting the flag any later leaves a gap in which the worker finishes starting and reads the flag as unset after `is_alive()` has read False. Add a test case that delivers the interruption after the native thread has launched, injected through a wrapper around `Thread.start`, and asserts that the interruption propagates, that `owner_check.main` never ran, that no fake claude was launched, and that every patch was restored.

Either remedy's pull request closes this GHI.
