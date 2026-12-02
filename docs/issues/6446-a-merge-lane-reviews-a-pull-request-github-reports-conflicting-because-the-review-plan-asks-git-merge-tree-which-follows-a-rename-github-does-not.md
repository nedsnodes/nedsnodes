---
issue: "[A merge lane reviews a pull request GitHub reports conflicting, because the review plan asks git merge-tree, which follows a rename GitHub does not](https://github.com/nedsnodes/nedsnodes/issues/6446)"
---

# A merge lane reviews a pull request GitHub reports conflicting, because the review plan asks git merge-tree, which follows a rename GitHub does not

## What is wrong

A merge lane reviews a pull request by running `scripts/merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py`, called the review program below. Before it starts its Codex review, its Claude reviewer and its head test run, it runs `scripts/pull-request-review-plan.py --json`, the review plan. The review plan's function `merged_tree_against_origin_main` asks only `git merge-tree --write-tree origin/main <head>` whether the pull request merges into main. When git exits 0, the plan's `merged tree:` line shows the merged tree's hash. The review program never reads that answer: it starts all three steps whether the merged tree is clean or not.

The merge itself is decided by GitHub, not by git. The merge gate, `scripts/merge-gate.sh`, reads the pull request's `mergeStateStatus` from GitHub and refuses one that reads DIRTY. The merge batch, `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py`, which merges approved pull requests through that gate, then holds it with "conflicts with main (mergeStateStatus DIRTY): its author merges main in, then the new nn-head-commit needs a new review".

git and GitHub disagree when main renamed a file the pull request edits. `git merge-tree` detects the rename and applies the pull request's edit to the renamed file, so it reports no conflict. GitHub reports the pull request's `mergeable` as CONFLICTING and its `mergeStateStatus` as DIRTY. In all ten cases listed below, GitHub's answer matched `git merge-tree -X no-renames`, which turns rename detection off. That match is observed; how GitHub computes mergeability is not documented here.

One such case costs a whole review run on ned-box's shared CPU, a reviewer's approval the merge gate cannot use, a hold in the merge batch, and a second review run after the author merges main in.

`scripts/branch-conflict-check.py` already gets this right when given `--pull-request`. After its own `git merge-tree` (function `merge_tree_answer`), it reads GitHub's `mergeable` with its function `github_mergeable`, which reads again while GitHub answers UNKNOWN. When git finds no conflict but GitHub says CONFLICTING, it prints "DISCLOSURE: git finds no conflict but GitHub reports CONFLICTING" and reports a conflict. Given `--head` without `--pull-request`, it answers from git alone.

## The case

[Pull request 5442](https://github.com/nedsnodes/nedsnodes/pull/5442), head `1023b1677fe50c8b81dc6118ebe8b577c590700a`, edits `nn-systems/general-tools/saved-copy-put-back-at-path-staged-beside-and-swapped-in-whole-common.py` and its test `nn-systems/general-tools/tests/saved-copy-put-back-at-path-staged-beside-and-swapped-in-whole-common-test.py`. Commit `7075dc7d5` on main ("Shared Python modules end __common.py and their tests __common__test.py", merged in [pull request 6304](https://github.com/nedsnodes/nedsnodes/pull/6304) on 2026-12-01) renamed them to `nn-systems/general-tools/saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common.py` and `nn-systems/general-tools/tests/saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common__test.py`.

merge-lane-1 commissioned its review run at 2026-12-02T08:55:14Z, after that rename was on main, and approved the head in review 6147594669. The merge batch held the pull request at 2026-12-02T09:01:57Z. The hold is recorded in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-merge-batches/merge-batch.log` and in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-merge-batches/merge-5442.out`, which says "GATE REFUSED (#5442): mergeStateStatus is DIRTY".

Replayed on 2026-12-02 against main at `2934236873`, the main of the hold:

- `git merge-tree --write-tree origin/main 1023b1677fe5` exited 0.
- `git merge-tree --write-tree -X no-renames origin/main 1023b1677fe5` exited 1, with conflicts in both renamed files.
- `gh pr view 5442 --json mergeable,mergeStateStatus` gave CONFLICTING and DIRTY at that head.
- `scripts/branch-conflict-check.py --pull-request 5442 --no-fetch` gave `VERDICT: CONFLICT`, with the DISCLOSURE line above; `scripts/branch-conflict-check.py --head 1023b1677fe5 --no-fetch` gave `VERDICT: CLEAN`.

## The 30-day search

The merge queue file `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-2026-11-21.txt`, which starts on 2026-11-21, holds every merge-batch hold for DIRTY: 72 lines of the form `HELD <number> conflicts with main (mergeStateStatus DIRTY)`. For each, the head approved on that pull request's last queue line before the hold was merged with main as main stood at that queue line's commission time, once with rename detection on and once with it off:

- 70 merged cleanly both ways. Main changed while they waited in the queue, which no check made before the review can catch.
- 1, [pull request 5915](https://github.com/nedsnodes/nedsnodes/pull/5915) at head `4c4d0932c7`, conflicted both ways at its commission time, 2026-12-01T16:55:01Z. Its review ran although the review plan's own merged tree would have shown the conflict, because the review program does not read it.
- 1, pull request 5442, merged cleanly only with rename detection on. It is the one case of this defect in the queue file.

The other records name no DIRTY hold the queue file lacks: the merge batch's per-pull-request outputs under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-merge-batches/` (11 of them mention DIRTY), and its hold notices `merge-batch-outcome-notices-for-merge-lane-2/held-*.txt` in that directory. None of the `scripts/branch-conflict-check.py` outputs saved under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/` (5 files) and `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/` (118 files) holds the DISCLOSURE line, so none recorded this disagreement. The open pull request watcher's events log, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/open-pull-request-watcher-poll-once-state-events-and-lock/pull-request-events.log`, records no mergeability. From 2026-11-02 to 2026-11-20 there was no merge queue file, and that window was not searched.

## Why more cases are coming

On 2026-12-02, `gh pr list --state open --limit 300` listed 136 open pull requests that GitHub reports CONFLICTING. Nine of them merge cleanly with `git merge-tree` against origin/main and conflict with `-X no-renames`; each has base `main` and `mergeStateStatus` DIRTY. They are 5260, 5493, 5542, 5975, 5987, 5995, 6062, 6073 (a draft) and 6261. With 5442, these are the ten cases above. Eight of the nine edit a file that `7075dc7d5` renamed; 5260 edits `scripts/ghi-guide-agent-ask.py`, which [pull request 6065](https://github.com/nedsnodes/nedsnodes/pull/6065) renamed to `scripts/ghi-guide-ask.py`. `python3 scripts/merge-lane-open-prs-watch-and-reviewer-assign.py --merge-lane-pr-review-assignments-list-for merge-lane-1` listed four of them, 5975, 5987, 5995 and 6261, as WAITS-FOR-VERDICT, that is, waiting for merge-lane-1 to review their newest commit, so the next review run on any of them repeats the 5442 cost. From 2026-11-02 to 2026-12-02, 30 first-parent commits on main included a rename.

## What to do

Make the review plan's merge verdict the one GitHub gives, and make the review program act on it:

- The review plan reads GitHub's `mergeable` in the same `gh pr view` call that reads the pull request's `headRefOid`, so the verdict is about the head being reviewed. It reads `mergeable` rather than `mergeStateStatus` because `mergeStateStatus` also carries states that have nothing to do with a conflict, such as BLOCKED, the state the merge gate reads when a branch rule on main blocks the merge, and which 39 of the open pull requests GitHub reported MERGEABLE read on 2026-12-02; `mergeable` answers only whether the merge conflicts, and in every case above it read CONFLICTING where the gate's `mergeStateStatus` read DIRTY. It reuses `github_mergeable` from `scripts/branch-conflict-check.py`, moved to a shared module if the plan cannot import it as it is.
- The plan's JSON `merged_tree` object gains one field holding exactly one of CLEAN, CONFLICT, UNKNOWN or UNREADABLE: CONFLICT when git or GitHub reports a conflict; UNKNOWN when GitHub still answers UNKNOWN after `github_mergeable`'s reads; UNREADABLE when `gh` fails. The plan's `merged tree:` text line shows that field beside the tree hash, so the line no longer states git's answer as if it were the merge's.
- The review program branches on that field before it starts its Codex review, its Claude reviewer or its head test run. On CLEAN it goes on. On CONFLICT it starts nothing, exits nonzero, and prints that the pull request's author merges main in first and the new head is then reviewed; the merge lane tells the author, as it does for a merge-batch hold. On UNKNOWN or UNREADABLE it starts nothing, exits nonzero, and prints which of the two it was and to run it again in a minute, since both pass.

This changes the one verdict the plan already gives. It adds no second check beside the plan's git-only one: a separate check would leave the plan's line still stating git's answer as the merge's, and two answers for one question.

The change carries tests that inject, for a head `git merge-tree` merges cleanly, a GitHub CONFLICTING, an UNKNOWN that stays UNKNOWN, and a failing `gh`, and show in each case that the review program starts no step and prints the matching message.
