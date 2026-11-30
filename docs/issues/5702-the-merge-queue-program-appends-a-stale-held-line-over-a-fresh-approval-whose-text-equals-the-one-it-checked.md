---
issue: "[The merge queue program appends a stale HELD line over a fresh approval whose text equals the one it checked](https://github.com/nedsnodes/nedsnodes/issues/5702)"
---

# The merge queue program appends a stale HELD line over a fresh approval whose text equals the one it checked

## Reproduction

Reproduced on ned-box on 2026-11-29, with main at ffb4d83231c741cf9db664e36dd27df16625141f, by loading `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py` on a scratch queue file and calling `one_pull_request` with a stubbed read of GitHub:

1. The queue file holds one approved line for pull request 7, and the program starts checking that line.
2. While the check reads GitHub, append `HOLD-x ` followed by that line, then the identical line again, as a merge-lane agent-seat does when it holds a pull request and approves it again.
3. The stubbed read of GitHub then returns a base branch that is neither main nor an open pull request's branch. The program appends `HELD 7 base branch old-base is not main and is not the branch of exactly one open pull request` after the new approval, and writes a HELD notice. No pull request is waiting any more.

Codex reported it on [pull request 5585](https://github.com/nedsnodes/nedsnodes/pull/5585) as finding 101bb543b0c0 and reproduced it with an in-memory queue file: the report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5585-de09a610/codex-code-review-report.md`. The merge queue file in use since 2026-11-21 holds 66 approved lines equal to an earlier line of the same pull request, 11 of them followed next by a HELD line, all for a conflict with main; the file does not show when a check began, so none is shown to be this defect.

## What is wrong

`append_while_still_last` appends only while the line it checked is still the pull request's last line, but it compares the two lines' text. A hold and an identical approval appended meanwhile leave the text the same, so the outcome of a check made before them is put behind the new approval. The new approval, which nothing has checked, is held until its merge-lane agent-seat appends another. [Pull request 5095](https://github.com/nedsnodes/nedsnodes/pull/5095), which is open, moves the comparison into a `last_line` function that still returns text, so it does not fix this (read from its diff, not run).

## What to do

overall-cleanup, the agent-seat that owns the merge queue program, fixes it. Let the parser of the queue file give each line its place in the file, and have `append_while_still_last` compare the line's place and text under the queue file's lock, instead of text alone. The place tells a new approval from an earlier one with equal text. The text tells a line that a merge-lane agent-seat held in place, by writing `HOLD-x ` before it, from the line as it was checked: the held line keeps its place, so comparing places alone would take the held line for the line that was checked, and put a HELD line after it. `append_while_still_last`, called only from `held`, is the one place on main where an outcome depends on the line still being last. Pull request 5095 adds a second, in `merged`: it reads the chosen line again before it starts the merge, by the same text. When 5095 is on main first, change its `last_line` so both use it; otherwise 5095's author makes that check compare place and text too, and adds its tests. With places alone, that check would merge a pull request whose line was held in place. Add the reproduction, and a case where the checked line is held in place, to `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left-test.py`, and the same two for the reading before a merge in whichever of the two changes reaches main second.
