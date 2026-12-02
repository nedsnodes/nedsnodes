---
issue: "[The ready command and the fix-round check leave the test runner running in a removed scratch worktree when SIGTERM or SIGHUP arrives inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5843)"
---

# The ready command and the fix-round check leave the test runner running in a removed scratch worktree when SIGTERM or SIGHUP arrives inside Popen

Two programs run the test suites in a scratch worktree, a `git worktree` made inside a `tempfile.TemporaryDirectory`, and remove it when they end:

- `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py`, which marks a pull request ready for review, called the ready command below, in its function `test_run_status_and_log_directory_in_scratch_worktree`;
- `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py --check`, which checks a fix-round's commit before it is pushed, called the fix-round check below, in its function `failing_suites_in_scratch_worktree`.

Both start the test runner, `scripts/run-all-test-suites.py`, through the ready command's `run_passing_on_each_output_line`. That function stops the runner only in the `except BaseException` handler of the `try` that follows `with subprocess.Popen(...)`. Both programs turn SIGTERM and SIGHUP into `SystemExit` with the shared module `nn-systems/general-tools/stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py`, called the stop-signal module below. When the signal arrives after Popen has forked the runner, but before execution enters that `try`, the `SystemExit` skips the handler. The runner is never stopped. The `finally` blocks around it then remove the scratch worktree, while the runner still runs in it. The program exits 143 (SIGTERM) or 129 (SIGHUP), the same as an ordinary stop.

Line numbers below are on main at [f8b5f63d7](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py). The window is between the Popen call at [lines 165-166](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py#L165-L166) and the `try` at [line 167](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py#L167). The ready command removes the worktree at [lines 212-214](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py#L212-L214), and the fix-round check at [lines 1461-1470](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py#L1461-L1470).

## Reproduction

Reproduced on ned-box on 2026-11-29, on main at 48d2f3e75. The ready command, the fix-round check and the stop-signal module are the same at f8b5f63d7. The reproduction script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-popen-stop-signal-gap-repro-2026-11-29/popen-gap-repro.py`, kept in the log-store and not committed. It does four things:

- it loads the ready command, and, for the fix-round check, that program too;
- it makes a throwaway git repository and runs the program's scratch-worktree function on its commit, inside `stop_signals_raise_system_exit_so_cleanup_runs()`, as both programs' `main` do;
- in place of the test runner it starts a fake runner that sleeps 4 seconds and then calls `os.getcwd()`;
- it wraps `subprocess.Popen._execute_child`, which runs inside `Popen.__init__`, so that once the real call has forked the fake runner, the script sends itself SIGTERM.

With `REPRO_CONTROL=1` the script sends the SIGTERM one second later instead, while the `try` is running.

The commands, run on ned-box, with `<checkout>` a checkout at 48d2f3e75 and `<new directory>` a path that does not exist yet:

```
R=/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-popen-stop-signal-gap-repro-2026-11-29/popen-gap-repro.py
python3 $R <checkout> <new directory>                                    # ready command, injected
REPRO_PROGRAM=fix-round-check python3 $R <checkout> <new directory>      # fix-round check, injected
REPRO_CONTROL=1 python3 $R <checkout> <new directory>                    # ready command, control
```

The output is in `output-injected.txt`, `output-fix-round-check-injected.txt` and `output-control.txt` beside the script. The main lines:

| Run | Program exit | Fake runner still running after the program returned | Scratch worktree |
|---|---|---|---|
| Ready command, SIGTERM inside Popen | 143 | yes | removed: not in `git worktree list` |
| Fix-round check, SIGTERM inside Popen | 143 | yes | removed: not in `git worktree list` |
| Ready command, SIGTERM inside the `try` (control) | 143 | no | removed: not in `git worktree list` |

In both injected test runs the fake runner, which was still alive, later failed in `os.getcwd()` with `FileNotFoundError: [Errno 2] No such file or directory`. That is how it shows that its working directory, the scratch worktree, had been deleted under it. In the control test run the fake runner was stopped and recorded nothing.

Codex reported the same defect, by its own reproduction, as finding 133a920479d1 in the review of PR [Ready command and fix-round check remove their scratch worktree on SIGTERM or SIGHUP](https://github.com/nedsnodes/nedsnodes/pull/5769). Its report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5769-b8f19266/codex-code-review-report.md`. Merge-lane-1's [review 6105116744](https://github.com/nedsnodes/nedsnodes/pull/5769#pullrequestreview-6105116744) graded the finding fix-next: to be fixed in a later pull request, not blocking this one. The defect's cause, the gap before the `try`, was on main before that pull request; the next section says what that pull request changed.

A signal that arrives after Popen has started the runner, but before the `with` statement has entered its block, also leaves the runner running, and with its output pipe still open. Codex reproduced this in its review of PR [Ready-for-review mark: stop the test runner even when the stop signal lands as it starts, and say when it is killed (replaces PR 5850)](https://github.com/nedsnodes/nedsnodes/pull/5992), on 430f68bce, the main commit that pull request branches from. There `run_passing_on_each_output_line` is the same as on main at ad2c74242, where the window is between the Popen call at lines 171-172 and the `try` at line 173. Its test sent SIGTERM at the end of the `__init__` of a `Popen` subclass, once the runner had started, and printed `exit=143, live during caller cleanup=True, stdout open=True`: the runner was still running, with its output pipe open, while the scratch worktree was being removed. The `SystemExit` comes out of the `Popen(...)` call, so the `with` block is never entered and `Popen.__exit__` does not run. The standard library's `Popen.__init__` closes the pipe only when its call to `_execute_child`, which starts the runner, raises; the measurement under Outcome sent its signal inside `_execute_child`, so it found the pipe closed and did not cover this window. On Python 3.14.4 on ned-box, the window with the pipe left open runs from the return of `_execute_child` to the return of `Popen.__enter__`. A signal in the two bytecodes after that and before the `try` goes to `Popen.__exit__`, which closes the pipe and waits for the runner; the function's exception table shows this, but no test run has tried it. Its report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5992-c3a72d3e/codex-code-review-report.md`.

## When it can happen, and what a case would leave behind

The `with Popen` / `try` structure came from PR [Ready command: recorded failures are judged without the traceback rule, and the run's output is copied as it arrives](https://github.com/nedsnodes/nedsnodes/pull/5676), merged 2026-11-29 at 11:11Z. PR [Ready command and fix-round check remove their scratch worktree on SIGTERM or SIGHUP](https://github.com/nedsnodes/nedsnodes/pull/5769), merged 2026-11-29 at 22:25Z, added the stop-signal handler to both programs. Before that, SIGTERM or SIGHUP ended either program at once and removed nothing: at b8f192669, the main commit that pull request was reviewed against, `git show b8f192669:<each program>` finds no `signal` in either. So this failure has been possible on main only since 22:25Z on 2026-11-29, minutes before this GHI was written. A search over the last 30 days could not find a case.

A case would leave no lasting trace that sets it apart from an ordinary stop. The program exits 143 or 129 in both. Its message that the worktree was not removed is not printed, because the removal succeeds. The runner whose working directory is gone lasts only until it ends; the measurement under Outcome shows how long. On the Mac, where it takes the machine's test lock, it may first wait for that lock, and its log directory, if it makes one, is deleted two days after the test run (`FINISHED_RUN_LOG_RETENTION_SECONDS` in `scripts/run-all-test-suites.py`). On 2026-11-29 at 22:30Z, no running `run-all-test-suites.py` process on ned-box had a deleted working directory: `readlink /proc/<pid>/cwd` was checked for every process `pgrep -f run-all-test-suites.py` found.

## How the signals arrive

Both programs are run as background commands, because each can wait up to an hour for the machine's test lock; the ready command's usage text and the fix-round brief the fix-round check prints say so. A Claude agent-session that ends sends its background commands SIGTERM, and the Bash tool's timeout and TaskStop also stop a command with SIGTERM. A terminal that closes sends SIGHUP. Each can arrive at any moment, so the window inside Popen is hit only rarely. That window lasts from the fork until Popen has read the exec result from the child (unverified).

## Why it matters

The runner outlives the program that started it, and nothing reports that it is still running. It might run suites against a deleted checkout, or take or keep the machine's test lock for a test run whose result nobody reads, delaying the other agent-seats' test runs; the measurement under Outcome shows it does neither for longer than about 0.1 s. Before fixing this, check it against CLAUDE.md's rule on guards: the harm may be only a short-lived process, which would not justify the change.

## What to do

1. Measure what a runner in this state does: how long it lives after its working directory and its output pipe are gone, and whether it takes or holds the machine's test lock. Do it with the reproduction script above, replacing its fake runner with the real `scripts/run-all-test-suites.py`, and with the runner's lock and log paths pointed at a throwaway directory so the test run touches nothing shared. Fix the defect when the runner holds the test lock or keeps running suites for more than a few seconds; otherwise record the measurement here and close this GHI as not planned.
2. To fix it, record SIGTERM and SIGHUP in `run_passing_on_each_output_line` instead of raising, from before Popen until the `try` is active, and act on them once the runner can be stopped. A signal recorded before Popen forks means Popen should not start the runner at all. Cover both windows: inside `Popen.__init__`, and between Popen's return and the `try`. `run_reviewer_program_in_own_process_group_until_timeout` in `nn-systems/cold-read/cold_read_cell__common.py` already does this for SIGTERM during Popen ([lines 727-737](https://github.com/nedsnodes/nedsnodes/blob/f8b5f63d72d85d4ae5c6bcbcbe3efd05eb5cca7f/nn-systems/cold-read/cold-read-cell-common.py#L727-L737)). GHI [The cold-read reviewer runner leaves agy running when a second SIGTERM lands during its stop, or a SIGINT lands inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5405) designs the same repair for that runner's SIGINT. Rather than write a third copy of this logic, consider one context manager in the stop-signal module that starts Popen with the signals recorded and raises any recorded signal once the caller's handler is active. The stop-signal module's docstring explains why it does not defer the `SystemExit` around subprocess calls: a caller blocked once in `subprocess.run()` almost never meets the gap in `Popen._wait()` where a raise leaves the wait lock held. A fix that defers the `SystemExit` here must keep that docstring true, or change it.
3. Add test cases, in `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check-test.py` and `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check-test.py`, that inject SIGTERM and SIGHUP inside `Popen.__init__`, as the reproduction script does, and after Popen returns. The cases inside `Popen.__init__` fail on f8b5f63d7.

## Outcome

Closed as not planned on 2026-11-29: step 1's measurement shows no harm that CLAUDE.md's rule on guards counts, so step 1 says not to fix it. The runner ran no suite in any case, and held the machine's test lock for about 0.1 s at most. The measurement was run on ned-box at 763f2d86b with the real `scripts/run-all-test-suites.py`, with its lock and log paths in a throwaway directory. Its notes, scripts and output are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/overall-cleanup/ghi-5843/`, starting at `measurement-notes-2026-11-29.md`.

| Run | Program returned (exit 143) | Runner ended | Suites run | How the runner ended |
|---|---|---|---|---|
| ned-box, signal inside Popen (4 runs) | 0.53–0.75 s | 0.8–1.2 s | none | could not import a module from the deleted checkout |
| ned-box, worktree removal delayed 5 s (worst case) | 5.54 s | before 5.5 s | none | broken pipe on its first report line, because Popen had already closed its output pipe |
| The Mac's path, another run holding the lock for 10 s | 0.45 s | 0.7 s | none | the same import failure, before it reached the lock |
| The Mac's path, removal delayed 5 s, lock held for 15 s (worst case) | 5.51 s | 15.1 s | none | waited for the lock, then died about 0.1 s after getting it, on its first command under the lock |

On ned-box the runner never takes the lock, because suites run in nn-test-sandboxes. The Mac's path was run on ned-box with a wrapper that skips the sandboxes, as the Mac's runner does. There, in the worst case, the runner waits blocked for the lock, using no CPU, for up to an hour. When it gets the lock it holds it for about 0.1 s, so the run behind it waits that much longer. The fix-round check's `--check` starts the runner through the same `run_passing_on_each_output_line`, so it was not measured separately.

Codex's result under Reproduction leaves the decision to close this GHI as not planned unchanged, because the window is a few bytecodes, from the return of `_execute_child` to the return of `Popen.__enter__`, no case has been found in the last 30 days, though the search under When it can happen came minutes after the failure became possible and a case leaves no lasting trace, and the harm is a runner that stops once its checkout is removed, as the import failures in the first and third rows above show, wasting a few CPU-seconds with no work lost; while a slow removal is still under way, the open pipe lets the runner start suites, which fail with the checkout and whose results nothing reads.

## Related, not part of this GHI

mac-claude, the Claude reviewer that runs on the Mac, names two more programs in its [review 6105097122](https://github.com/nedsnodes/nedsnodes/pull/5769#pullrequestreview-6105097122) of PR [Ready command and fix-round check remove their scratch worktree on SIGTERM or SIGHUP](https://github.com/nedsnodes/nedsnodes/pull/5769). It says each makes a scratch worktree with `TemporaryDirectory` and `git worktree add` and sets no stop handler: `nn-systems/handoff/uncommitted-work-snapshots.py` and `nn-systems/skills/overview-write/overview-write-architecture-overview-claim-check-by-fresh-agent.py`. On main at f8b5f63d7, `grep -n signal` finds no `signal.signal` call and no use of the stop-signal module in either file. The claim check makes its worktree inside a `TemporaryDirectory` (lines 826-830). Whether `uncommitted-work-snapshots.py` makes its worktree (line 899) inside one was not checked (unverified), nor whether either program's leftover worktree would do harm.
