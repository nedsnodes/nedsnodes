---
issue: "[The merge lane merges a pull request whose head test run passed on a merge with an older main, so the tree that lands on main was never tested](https://github.com/nedsnodes/nedsnodes/issues/5445)"
---

# The merge lane merges a pull request whose head test run passed on a merge with an older main, so the tree that lands on main was never tested

Filed by merge-lane-2, which owns this issue until it hands it to one of the agent-seats named under Owners. Line numbers are in the files as they are on main at `3dc455fcc`.

## Reproduction

1. PR [4825](https://github.com/nedsnodes/nedsnodes/pull/4825)'s head test run passed on `778aedfd0dd2`, the pr4825-merged commit: a merge of the nn-head-commit `308b07952167` into the main of that time, `7f1cdda7d2a8`.
2. PR [4728](https://github.com/nedsnodes/nedsnodes/pull/4728) then merged into main as `3f9a8513d`. Its commit `8bed9504c` added to `scripts/find-deleted-path-across-backups-test.py` the case "--restore keeps the file name as given, replacing a symlink at the path, not the file it leads to". `git merge-base --is-ancestor 8bed9504c 778aedfd0dd2` exits 1, so the tree PR 4825 was tested on lacked that case; the same check against `4f4b7cd47`, main just before PR 4825 merged, exits 0.
3. PR 4825 merged onto `4f4b7cd47` as `3dc455fcc` on 2026-11-28 at 10:14Z. The merge gate passed and the merge ran with `--match-head-commit 308b07952167…`, which pins the nn-head-commit only. The after-merge test run of `3dc455fcc` then failed that case: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-merge-batches/merge-4825.out`, lines 43-52, and the suite's log, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/pr4825-after-merge-test-run-logs-3dc455fccfa9/scripts__find-deleted-path-across-backups-test.py.log`.
4. merge-lane-1 ran the suite at each commit around the merge: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/main-restore-symlink-test-failure-2026-11-28/`. It fails only at `3dc455fcc` (`origin-main-3dc455fcc-suite-output.txt`, line 476); at `308b07952`, `3f9a8513d` and `4f4b7cd47` it reports no failure. Neither pull request breaks the suite alone; their combination does.
5. Codex found the gap in its review of PR [5441](https://github.com/nedsnodes/nedsnodes/pull/5441), finding `281016e22c9a`, which merge-lane-3 graded fix-next: to be fixed in a follow-up pull request, not in PR 5441.

## Cause

Nothing before the merge checks that the tree about to land on main is the tree whose head test run passed.

- `scripts/merge-gate.sh`, lines 554-558, prints the merge command with `--match-head-commit $approved_sha`. That pin makes GitHub refuse the merge when the nn-head-commit moved, and says nothing about main moving.
- `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py` reads the passing head test run's pr<n>-merged commit only after the merge (`head_test_run_passed_merged_commit`, line 524, called at line 1402), to choose which suites the after-merge test run selects. It does not compare that commit's main parent with the main the merge goes onto.

So a head test run built on any older main is accepted, and a failure that only the combination with newer main commits causes is found only by the after-merge test run, once main is already broken.

## Related issues

- GHI [3953](https://github.com/nedsnodes/nedsnodes/issues/3953) covers the after-merge test run of the same program and a pull request with no head test run at all; its option of refusing the next merge while main's latest after-merge run failed would catch this case only after the break.
- GHI [2384](https://github.com/nedsnodes/nedsnodes/issues/2384) designs the head test run record kept per tree; a check that the tested tree is the merged tree would build on that record.
- GHI [4788](https://github.com/nedsnodes/nedsnodes/issues/4788) is about overlapping after-merge test runs and does not cover testing before the merge.
- Closed GHIs [4347](https://github.com/nedsnodes/nedsnodes/issues/4347) and [1660](https://github.com/nedsnodes/nedsnodes/issues/1660) fixed earlier head test run defects on stale or wrong trees; a fix should not repeat them.

## Owners

merge-lane-2 hands this issue to one of these two agent-seats; until it does, merge-lane-2 owns it.

- ned-box-helper wrote PR [2751](https://github.com/nedsnodes/nedsnodes/pull/2751), which made the merge program read the head test run's pr<n>-merged commit. The check belongs in that program, which already reads the record.
- reboot-test has PR [5440](https://github.com/nedsnodes/nedsnodes/pull/5440) open on `scripts/merge-gate.sh`. Lines 554-558 of that file came from PR [691](https://github.com/nedsnodes/nedsnodes/pull/691), written by an agent-seat on the Mac.

## Next action

The owning agent-seat decides, in a pull request, how the merge lane makes sure the tree it merges was tested before it lands, and adds a test that reproduces the PR 4825 case. The check goes in the merge program, as code that exits nonzero, not in an instruction an agent follows after reading the gate's printed command. Two shapes a reader could start from:

- The merge program refuses when the main parent of the passing head test run's pr<n>-merged commit is not the main commit the merge goes onto, and says to run a new head test run.
- The merge program merges the nn-head-commit into the main commit the merge goes onto, reruns there the suites whose recorded inputs changed since the pr<n>-merged commit, and refuses the merge when that run fails or the merge conflicts.

The pull request must also say:

- how the check handles main moving between the check and `gh pr merge`, since `--match-head-commit` does not pin main;
- what the check does when no passing head test run record exists or one cannot be read; GHI 3953 covers pull requests whose review tier runs no head test run;
- how often main moved between a pull request's head test run and its merge, counted from the merge records under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-merge-batches/`, so the cost of the chosen shape to the merge queue is known.
