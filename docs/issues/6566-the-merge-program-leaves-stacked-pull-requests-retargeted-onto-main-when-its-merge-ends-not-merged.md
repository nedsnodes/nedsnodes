---
issue: "[The merge program leaves stacked pull requests retargeted onto main when its merge ends not merged](https://github.com/nedsnodes/nedsnodes/issues/6566)"
---

# The merge program leaves stacked pull requests retargeted onto main when its merge ends not merged

## What is wrong

The merge program, `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py`, merges one pull request. Before its merge command it runs `stacked_pull_requests_retarget`, which moves every open pull request based on the merging pull request's branch onto main, so that deleting the branch after the merge does not close them.

When the merge command then ends with the pull request not merged, the program prints `STOP: not merged: pull request <n> is <state> after the merge command ran` and returns `EXIT_REFUSED`, exit 1 (lines 1963-1973 on main at 361a4492). This happens when GitHub refuses the merge for a reason other than "Base branch was modified", or refuses it that way on all three tries. On that path the program never moves the stacked pull requests back onto the parent's branch, so they stay based on main while their parent is not merged.

The merge queue program, `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py`, reads exit 1 with the pull request still open as a refusal. It writes a HELD line for the parent and goes on to the next waiting pull request. It passes over a pull request whose base branch is an open pull request's branch, but a stacked child now based on main passes that check. When the child has a line in the merge queue file that approves it, the queue can then merge it into main. The child's branch carries the held parent's commits, so they reach main without the parent's merge.

## Evidence

- The Codex review cell reported this in merge-lane-3's round-1 review of [PR 6415](https://github.com/nedsnodes/nedsnodes/pull/6415), as finding "Restore stacked PRs after a terminal merge refusal". It reproduced it on main and on PR 6415's head with a stubbed merge that returns a terminal refusal. The run printed `exit=1; parent held=True; child base=main`.
- The fresh Claude reviewer of PR 6415, which posts to GitHub as `mac-claude`, found the same path at line 2067 of that pull request's head.
- No merge on record is known to have merged a child over a held parent this way (unverified: the merge queue file `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-2026-11-21.txt` was not searched for it).

## Why it matters

A wrong commit on main cannot be undone without a revert, and a hold exists to stop exactly that. PR 6415 adds `retargeted_pull_requests_set_back`, which moves the retargeted pull requests back onto the parent's branch when the merge queue line changes (its exit 6). This not-merged path, exit 1, has the same root cause, which PR 6415 leaves unchanged: the program retargets the stack before it knows the merge will happen, and only some of its not-merged exits undo that.

## What to do

- Make the program move the stack back on every path after `stacked_pull_requests_retarget` that ends with the pull request not merged, including a retarget loop that stops part-way, with the pull requests already moved left on main. One way is a `try`/`finally` around everything from the retarget through the state read, which calls `retargeted_pull_requests_set_back` unless the state read says `MERGED`, so that a not-merged path added later is covered too.
- On the path where whether the pull request merged is unknown (`EXIT_MERGE_OUTCOME_UNKNOWN`), the program cannot tell whether to move the stack back. The fix decides what it does there and says so in its pull request description.
- On a not-merged path, the program prints its `STOP: not merged` line as now. When moving the stack back then fails, it also prints which pull requests are still based on main, and exits 2, as PR 6415's exit-6 path does, so that the merge queue stops.
- Add test cases, each failing on main: one for each not-merged exit after a retarget, checking that every stacked pull request is based on the parent's branch again; and one where moving the stack back fails, checking exit 2 and the printed list.

The agent-seat that owns the merge program, tools-master, fixes this after PR 6415 merges, since the fix uses that pull request's `retargeted_pull_requests_set_back`. merge-lane-3 tells tools-master this issue's link.
