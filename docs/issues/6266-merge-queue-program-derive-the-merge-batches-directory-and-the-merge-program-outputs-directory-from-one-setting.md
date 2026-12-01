---
issue: "[Merge queue program: derive the merge batches directory and the merge program outputs directory from one setting](https://github.com/nedsnodes/nedsnodes/issues/6266)"
---

# Merge queue program: derive the merge batches directory and the merge program outputs directory from one setting

## What is wrong

`scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py` takes two options, `--merge-batches-directory` and `--merge-program-outputs-directory`. They are one setting: a queue run's batches and the merge program's outputs belong to the same run. Because they are two options, a pair that does not match can be given.

On `main`, `parse_arguments()` checks only that both options or neither are given. [Pull request 5914, "Merge queue directories: refuse a pair with one default, and print no runnable command for another outputs directory"](https://github.com/nedsnodes/nedsnodes/pull/5914) also refuses a pair with one default directory, but it still accepts two non-default directories that do not belong together.

The case, Codex finding 63d1285263db, quoted in [review comment r4759411596 on pull request 5914](https://github.com/nedsnodes/nedsnodes/pull/5914#discussion_r4759411596): a queue run with custom directories is given the right `--merge-batches-directory` and a mistyped `--merge-program-outputs-directory`, both non-default. `parse_arguments()` accepts the pair. `stopped()` removes the queue's in-progress marker but writes the stop file in the wrong directory. The next run with the right pair finds no stop file and can start merging while main is untested. Codex reproduced it on both the base and the head of pull request 5914 with `python3 -B`, a mocked filesystem and a mocked launch: both printed `DIED MID-MERGE` for the mismatched pair, then `STARTED` for the correct pair, and both calls exited 0.

Only tests use non-default directories today, so no live run is known to have hit this; no log was searched for one (unverified).

## Why it matters

The stop file is what keeps the merge queue from merging onto an untested main. A stop file written where the next run does not look lets that run merge anyway.

## What to do

Replace the two options with one setting from which the program derives both directories, such as one base directory holding a fixed batches subdirectory and a fixed outputs subdirectory, so no mismatched pair can be given. Update the program's callers and its tests, among them `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py`, which receives the outputs directory from it. Build this on top of pull request 5914 once it has merged, since that pull request changes the same check in `parse_arguments()`. Add a test that reproduces Codex's case above and shows the stop file is read by the next run.
