---
issue: "[The merge queue command takes `--merge-program-outputs-directory` without `--merge-batches-directory`, so a stop can be written where the next default run does not look](https://github.com/nedsnodes/nedsnodes/issues/5700)"
---

# The merge queue command takes `--merge-program-outputs-directory` without `--merge-batches-directory`, so a stop can be written where the next default run does not look

## Reproduction

Reproduced on ned-box on 2026-11-29, with main at ffb4d83231c741cf9db664e36dd27df16625141f, by loading `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py` with its default directories and default queue file replaced by scratch ones, and the launch of the merge batch replaced by a print:

1. Put the in-progress file, `merge-batch-merge-in-progress.txt`, in the default batches directory, as a merge batch that died during a merge leaves it.
2. Run `python3 scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py --merge-program-outputs-directory <another directory> merge-batch-start`. It prints DIED MID-MERGE and exits 0. The in-progress file is gone from the default batches directory, the stop file `merge-queue-stopped.txt` is in the other outputs directory, and the default outputs directory has none.
3. Run the same program's `merge-batch-start` with no options. It prints STARTED and launches a merge batch on the default directories, although the merge that died left main untested and nobody has handled that.

Codex reported it on [pull request 5585](https://github.com/nedsnodes/nedsnodes/pull/5585) as finding 07f177afff75 and reproduced it with mocked files: the report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5585-de09a610/codex-code-review-report.md`. No real run with a nondefault directory is known to have done this; no search was made for one.

## What is wrong

Two options name directories that only work as a pair: the in-progress file is in one and the stop file in the other, and each option's default belongs to the other option's default. The program takes them separately. The merge program's own message asks for the mismatch: when the merge queue is stopped, `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py` prints a `merge-batch-start` command that passes `--merge-program-outputs-directory`, default or not, and never `--merge-batches-directory`: the merge program has no such option and cannot know which batches directory goes with its outputs directory.

## What to do

overall-cleanup, the agent-seat that owns the merge queue program, fixes it. Refuse either option given without the other where the options enter the queue program, with exit 2 and nothing written, as the watcher, `scripts/merge-lane-open-prs-watch-and-reviewer-assign.py`, does on main since [pull request 5585](https://github.com/nedsnodes/nedsnodes/pull/5585) merged. Make the merge program's message print a command that the queue program accepts: with neither option when its outputs directory is the default, and otherwise one that says the batches directory belonging to that outputs directory must be given too, since the merge program cannot name it. A fix that makes a half-given pair impossible, such as one option from which both directories follow, is better if it costs no more than that. Add tests that run each option alone with the in-progress file in place and check that the file is still there, no stop file was written and nothing was launched, and that put the printed command through the queue program's argument parser, with the default outputs directory and with another. [GHI 5080](https://github.com/nedsnodes/nedsnodes/issues/5080) and [GHI 5083](https://github.com/nedsnodes/nedsnodes/issues/5083) are other defects in the in-progress file and stop file of this program, and do not cover this one.
