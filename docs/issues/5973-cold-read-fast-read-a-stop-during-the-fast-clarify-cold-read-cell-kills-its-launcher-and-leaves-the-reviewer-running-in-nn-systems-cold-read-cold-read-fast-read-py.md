---
issue: "[Cold-read-fast-read: a stop during the fast-clarify cold-read-cell kills its launcher and leaves the reviewer running, in `nn-systems/cold-read/cold-read-fast-read.py`](https://github.com/nedsnodes/nedsnodes/issues/5973)"
---

# Cold-read-fast-read: a stop during the fast-clarify cold-read-cell kills its launcher and leaves the reviewer running, in `nn-systems/cold-read/cold-read-fast-read.py`

## Reproduction

Codex reproduced this while reviewing PR [Many-input runner: a second stop ends the wait, a stop starts no further child, and an unreadable child gets SIGTERM first](https://github.com/nedsnodes/nedsnodes/pull/5950) (Codex finding 3b652f0c0a65, in merge-lane-3's review 6112728160). It stubbed the launcher of the fast-clarify cold-read-cell, the cold-read-cell that answers Questions 1 to 3 of a cold-read-fast-read, and made `subprocess.run()` raise while it waited, as a stop does. The invocation printed `runner exit=7; detached reviewer State: R (running)`: the cold-read-fast-read had ended, and the reviewer the launcher started was still running.

The defect is on main. That pull request does not trigger it.

## What is wrong

`run_one_fast_clarify_cell()` in `nn-systems/cold-read/cold-read-fast-read.py` runs the cold-read-cell's launcher, such as `nn-systems/cold-read/cold-read-agy-cell.py`, with `subprocess.run()`. The launcher starts the reviewer, the model run that answers the questions, in a process session of its own, and it stops that reviewer when it is stopped itself.

`cold-read-fast-read.py`'s `main()` turns SIGTERM and SIGHUP into `SystemExit` (`signal.signal(signal.SIGTERM, cell_common.exit_on_sigterm)`). When SIGTERM reaches the cold-read-fast-read while it waits for the fast-clarify cold-read-cell, the `SystemExit` is raised inside that `subprocess.run()`. `subprocess.run()` then kills the launcher with SIGKILL. A process killed with SIGKILL cannot clean up, so the launcher never stops its reviewer. Because the reviewer runs in its own process session, nothing else stops it either. It keeps running, and spending, after the cold-read-fast-read has ended.

A longer wait in the program that calls the cold-read-fast-read cannot help, because the kill happens inside `subprocess.run()`.

The Question 4 cold-read-cell does not have this defect: `what_should_be_code_cell_start()` starts it with `subprocess.Popen`, and the `finally` in `main()` stops it. GHI [The cold-read reviewer runner leaves agy running when a second SIGTERM lands during its stop, or a SIGINT lands inside Popen](https://github.com/nedsnodes/nedsnodes/issues/5405) is the nearest GHI, but it covers a different layer: the reviewer runner inside the launcher surviving a second SIGTERM, or a SIGINT inside `Popen`. Its fix, recording signals inside that runner, cannot help a launcher that is sent SIGKILL.

## What to do

Start the fast-clarify cold-read-cell's launcher the way the Question 4 cold-read-cell is started: with `subprocess.Popen`, and, when the cold-read-fast-read is stopped, send the launcher SIGTERM and wait for it to stop its reviewer and exit, instead of leaving `subprocess.run()` to kill it with SIGKILL. Add a case to `nn-systems/cold-read/tests/cold-read-fast-read-test.py` that stops the cold-read-fast-read during the fast-clarify cold-read-cell and checks that no reviewer is left running.
