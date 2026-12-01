---
issue: "[The merge program merges over a `HOLD-` line appended to the merge queue file after it starts](https://github.com/nedsnodes/nedsnodes/issues/5928)"
---

# The merge program merges over a `HOLD-` line appended to the merge queue file after it starts

## What is wrong

The merge queue program, `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py`, chooses a pull request from the merge queue file. It then starts the merge program, `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py`, for that pull request. A lane holds a queued pull request by appending a line for it that begins `HOLD-`. The queue reads the last line for each pull request.

The merge program never reads the merge queue file. It runs `scripts/merge-gate.sh`, retrying in `merge_gate_after_retries`. It retargets the pull requests stacked on this one in `stacked_pull_requests_retarget`, and merges, retrying in `merge_after_retries`. Those steps make GitHub calls and wait between tries. A `HOLD-` line appended during any of them is not read, and the pull request merges anyway.

Example: merge-lane-3 approves and queues a pull request. Then the user asks for one more change, and merge-lane-3 appends `HOLD-user-change <number> ...` while the merge program waits between gate tries. The merge program goes on and merges the pull request without the change.

Codex reported this as finding a233515c5eae, in merge-lane-3's review 6109108970 of [PR 5095, "Merge queue: the chosen line is read again before its merge starts, and a stop changes the batch's files only under the lock, never replacing a stop file"](https://github.com/nedsnodes/nedsnodes/pull/5095).

## How this differs from GHI 4985

[GHI 4985](https://github.com/nedsnodes/nedsnodes/issues/4985) covers a `HOLD-` line appended before the merge program starts. PR 5095 fixes that window: the merge queue program reads the pull request's last line again, under the queue file's lock, just before it starts the merge program. PR 5095 closes GHI 4985. This issue covers the time from the merge program's start to its merge call.

## What to do

Have the merge queue program pass the merge program the exact line it chose for the pull request. Before each try in `merge_after_retries`, the merge program reads the pull request's last line in the merge queue file under the file's lock. It does not merge when that line is not the one it was passed, such as a `HOLD-` line, or when it cannot read the file; it exits with an outcome that makes the merge queue program choose again, as PR 5095's own re-read does. Say in the fix what happens to stacked pull requests the merge program has already retargeted.

Move the queue-file reading that PR 5095 adds to the merge queue program into a module both programs import, so that there is one reader of the file. Add test cases that append a `HOLD-` line during the gate's retry wait and during a merge retry wait, and check that neither merges.

[GHI 5445](https://github.com/nedsnodes/nedsnodes/issues/5445) asks for a check in the merge program at the same point, just before the merge call, for main moving after the head test run. Consider the two together.

The fix is expected in PR 5095's after-merge follow-up, which the merge-lane-2 agent-seat sends to the overall-cleanup agent-seat; its pull request closes this issue.
