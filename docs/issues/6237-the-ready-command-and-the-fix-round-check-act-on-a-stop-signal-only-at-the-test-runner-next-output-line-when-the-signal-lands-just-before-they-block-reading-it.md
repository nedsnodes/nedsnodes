---
issue: "[The ready command and the fix-round check act on a stop signal only at the test runner's next output line when the signal lands just before they block reading it](https://github.com/nedsnodes/nedsnodes/issues/6237)"
---

# The ready command and the fix-round check act on a stop signal only at the test runner's next output line when the signal lands just before they block reading it

Two programs run the test suites through the function `run_passing_on_each_output_line` in `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py`:

- that script, which marks a pull request ready for review once its test suites pass; this GHI-MD calls it the ready command;
- `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py --check`, which checks a fix-round's commit before it is pushed; this GHI-MD calls it the fix-round check.

Both turn SIGTERM and SIGHUP into `SystemExit` with the shared module `nn-systems/general-tools/stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py`. `run_passing_on_each_output_line` reads the test runner's standard output with `for line in process.stdout`, and stops the runner in the `except BaseException` handler around that loop.

CPython runs a signal handler only between bytecodes of the main thread. When SIGTERM or SIGHUP arrives after the loop has checked for pending signals but before the `read()` system call blocks, the handler is left pending, and the read is not interrupted. The `SystemExit` is raised only when the runner writes its next line to standard output. Until then the program neither stops the runner nor removes its scratch worktree. This GHI-MD calls that stretch of time, from the signal to the runner's next line, the delay.

How long the delay lasts depends on what the runner is doing:

- Both programs pass `--wait-for-lock-seconds 3600`. A runner waiting for the machine's test lock writes nothing to standard output, for up to an hour. The runner takes that lock only where its suites do not run in nn-test-sandboxes, which need Linux with bwrap; today that is the Mac. See the section "RUNS THAT OVERLAP, AND ONE RUN AT A TIME WITHOUT NN-TEST-SANDBOXES" of `scripts/run-all-test-suites.py`'s docstring.
- On ned-box, where suites run in nn-test-sandboxes, the runner prints a line as each suite ends, and starts a suite only when the machine has room for it (the docstring's section "ADMISSION"). The delay lasts until the next suite ends. On 2026-12-01 suites on ned-box waited up to 28 minutes to start.

## Reproduction

A stand-alone script was run on ned-box on 2026-12-01. It has the same handler and the same read loop. Its child prints one line and then sleeps without output, and SIGHUP is sent once that line has been read. In 1 run of 3,000 the script did not end within 8 s; the stuck parent was asleep in `anon_pipe_read` with no signal pending at the kernel. With a child that prints every 0.1 s, none of 3,000 runs stuck. The scripts and the result are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/test-systems-master/fix-round-check-stop-signal-case-stress-2026-12-01/signal-before-blocking-read-toy/`. Step 1 reproduced it with the ready command itself; see "Step 1 results" below.

## How the signals arrive, and what is not measured

Both programs are run as background commands. A Claude agent-session that ends sends its background commands SIGTERM, and SIGKILL about 1.4 seconds later; the comment above `TEST_RUNNER_STOP_GRACE_SECONDS` in the ready command says so, and that constant, 1.0 s, is the program's own grace period for the runner. The Bash tool's timeout and the TaskStop tool, which stops a background command, send SIGTERM. A closed terminal sends SIGHUP.

What the delay costs is not measured:

- Under SIGTERM or SIGHUP alone, the program and its runner go on for the whole delay, and may run suites nobody will read.
- Under SIGTERM followed by SIGKILL, the program dies without removing its scratch worktree, which stays listed in `git worktree list`, as step 1 measured. The runner then dies on its next write to the closed pipe, as GHI [The ready command and the fix-round check leave the test runner running in a removed scratch worktree when SIGTERM or SIGHUP arrives inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5843) measured after a signal inside `Popen()`.

No case has been found in a real test run; the 1 in 3,000 is from the stand-alone script.

GHI 5843 is the neighbouring defect in the same function: a signal that lands inside `Popen()`. It was closed as not planned on 2026-11-29, because its measured harm was a runner that lived about a second and held the lock for at most 0.1 s. The delay here can last until the runner's next line, up to an hour.

## Step 1 results

Measured on ned-box on 2026-12-01, against main at 5f6d2513f, by running the ready command as a command on a real git clone, with a fake `gh` and a fake runner that prints one line, stays silent for 30 s, then prints its last line. A wrapper blocked SIGTERM and SIGHUP in the reading thread just before the program's second blocking read, so a signal sent then was held until that read returned: the window above, made certain. The evidence is in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/test-systems-master/ghi-6237-step-1-2026-12-01/`.

| Case | Exit | Seconds from the signal to the end | Runner went on running | `git worktree list` entries | Threshold |
|---|---|---|---|---|---|
| SIGTERM alone | 143 | 29.83 | yes | 1 | over 10 s: met |
| SIGHUP alone | 129 | 29.83 | yes | 1 | over 10 s: met |
| SIGTERM, then SIGKILL 1.4 s later | killed | 29.93 | yes | 2: the scratch worktree is left behind | worktree left: met |

Both thresholds are met, so the defect is fixed. The fix-round check was not measured on its own, since it reads the runner through the same function, and the Mac was not measured, since ned-box alone meets both thresholds.

## What to do

1. Write the test cases of step 3 first, and run them on main on both machines: on ned-box, where the runner waits for admission, and on the Mac, where it waits for the lock. Each case records how long the program takes to end, whether the runner ran a suite in that time, and what is left behind: the scratch worktree, its `git worktree list` entry, a runner process. Record the results in this GHI-MD. Fix the defect when, under SIGTERM or SIGHUP alone, the program runs on for more than 10 s, or when, under SIGTERM followed by SIGKILL 1.4 s later, a scratch worktree is left behind. Otherwise close this GHI as not planned, under CLAUDE.md's rule on guards, and keep no cases that only show the delay.
2. To fix it, make the read wake on a signal, for example by reading the runner's output in a thread while the main thread waits in short timed waits, or with `signal.set_wakeup_fd` and `select` on the pipe and the wakeup fd. The shared module's docstring explains why it does not defer the `SystemExit` around subprocess calls; a fix must keep that docstring true, or change it. GHI 5843's step 2 proposed one context manager in that module for the `Popen()` window. Since GHI 5843 was closed, that proposal binds nothing, but a fix here can still build a helper in the module that closes both windows; when it does, test the helper in the module's own test. GHI [The cold-read reviewer runner leaves agy running when a second SIGTERM lands during its stop, or a SIGINT lands inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5405) designs signal recording for another runner; reuse its code where it fits, rather than writing another copy.
3. The test cases: in `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check-test.py` and `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check-test.py`, send SIGTERM, and in a second case SIGHUP, just before the read, for example by wrapping `process.stdout`'s iterator so that it signals its own process before each read, with a fake runner that then stays silent. Build them on the ready command's test case "run as a command, … during the test run stops the runner", which already runs the program with real git and a fake runner and checks `git worktree list`. Each case checks that the program ends and stops the runner without waiting for another line, and fails on main.
