---
issue: "[Follow-up request block asks for a fix that a later review dropped under another category, in `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py`](https://github.com/nedsnodes/nedsnodes/issues/6092)"
---

# Follow-up request block asks for a fix that a later review dropped under another category, in `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py`

## What goes wrong

The subcommand `print-follow-up-request-block-from-merge-lane-2-reviews` of `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py` prints the `#follow_up_request` block that merge-lane-2 puts at the end of its notice to an author that their pull request merged. The block lists the fix-next, fix-in-maintenance and file-for-later findings of the merge-lane's reviews of that pull request, and prints once a finding that a later review restates. A finding a review drops is posted as a comment opening with `**fix-in-maintenance, dropped** `, the `DROPPED_MARK` of `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`, and is asked of no one.

When an earlier review posts a finding as fix-next and a later review drops it, posting the same path, text and Codex finding id under `**fix-in-maintenance, dropped**`, the block still asks the author to fix it. These two comments, in the merge-lane's reviews of one pull request:

- review 1, a request for changes: `**fix-next** Rename it (Codex finding aaaaaaaaaaaa).` at `scripts/thing.py:3`;
- review 2, the approval: `**fix-in-maintenance, dropped** Rename it (Codex finding aaaaaaaaaaaa).` at line 3;

make the subcommand exit 0 and print:

```
#follow_up_request pull request 1964
1. fix-next: `scripts/thing.py:3`: Rename it (Codex finding aaaaaaaaaaaa).
```

The author is then asked to fix a finding the merge-lane withdrew, and spends a follow-up pull request on it or has to argue it away with merge-lane-2.

## Why

In `print_follow_up_request_block_from_merge_lane_2_reviews`, every key a comment is paired by includes its category: `"compared": (category, comment["path"], <text without the Codex finding mark>)`, on main at 9e0d2601e line 1212, and `same_finding`, which every pairing pass calls, first requires `one["compared"] == other["compared"]`. A drop always carries the category fix-in-maintenance, so it can pair only with an earlier fix-in-maintenance finding. A drop of an earlier fix-next or file-for-later finding changes the category, so it pairs with nothing and the earlier finding stays in the block.

On main, lines 1207 to 1209 skip a dropped comment before any pairing, so main prints the earlier finding for any later drop, whatever its category. Open [pull request 6036](https://github.com/nedsnodes/nedsnodes/pull/6036), "Review posting: a later dropped restatement drops the earlier finding, and a dropped finding's findings record row is decided", sends a dropped comment through the pairing instead, which fixes a drop that keeps the earlier finding's category, the case [pull request 5871](https://github.com/nedsnodes/nedsnodes/pull/5871)'s finding 38a2997f0f61 asked for. It keeps the category in the keys, so the cross-category drop above still fails at its head.

## Evidence

Reproduced on main at 9e0d2601e and on pull request 6036's head 9f73deda5, by running the subcommand in process with the helpers of `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step-test.py`, loaded without the test file's last lines, the loop from `for test in (` to `sys.exit`, which runs every test:

```python
reviews = [merge_lane_review(1, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\nRound 1."), merge_lane_review(2)]
comments = [
    merge_lane_comment(10, 1, "**fix-next** Rename it (Codex finding aaaaaaaaaaaa).", line=3),
    merge_lane_comment(11, 2, "**fix-in-maintenance, dropped** Rename it (Codex finding aaaaaaaaaaaa).", line=3),
]
code, out, err = print_block(reviews, comments)
```

Both print the block above and exit 0. With review 1's comment as `**fix-in-maintenance** Rename it (Codex finding aaaaaaaaaaaa).` instead, main prints that finding and pull request 6036's head prints no block, which shows the category is what stops the pairing.

## Source

The Codex review cell found this as finding dd8eafe80907 (P2), "Honor drops when a later review changes the category", in merge-lane-1's round-1 review of pull request 6036, [review 6125886601](https://github.com/nedsnodes/nedsnodes/pull/6036#pullrequestreview-6125886601), at the follow-up program's lines 1283 to 1287 on that head; row 230 of the merge-lane's findings record, its store of review findings. The review graded it file-for-later, because main has the defect and that pull request does not cause it. It is a different defect from that review's blocking finding 841b28f7fc38, in which a failed decide on a rerun leaves that finding's row in the findings record open.

[Follow-up request block drops a new finding worded as an earlier finding that a later review rewords under its Codex finding id](https://github.com/nedsnodes/nedsnodes/issues/4778) changes the same pairing code for restatements that keep their category. Its planned rule pairs by shared Codex finding id only within one category, so a fix for this issue must keep working alongside it.

## Next action

overall-cleanup, which wrote the pairing, fixes this after pull request 6036 merges, in a new pull request on the pairing code main then has; until then the drop is not paired at all on main, so the fix would land on code that pull request replaces. If pull request 6036 closes without merging, the fix also sends a dropped comment through the pairing, as that pull request does.

The fix: when a comment is a drop, compare it with the earlier findings by the pairing rules every other comment uses, an equal text or a shared Codex finding id, and text alone only when one side has no Codex finding id, but with the category left out of the comparison, and leave the earlier finding it pairs with out of the block. A drop pairs only with a fix-next, fix-in-maintenance or file-for-later finding, never with a must-fix-now finding, which the block never holds. When a drop could pair with more than one earlier finding, or shares an earlier finding's Codex finding id on the same path but is worded differently, raise `Refused` and print no block, as the subcommand already does for those cases among comments that are not drops. Keep the category in the comparison for comments that are not drops. Add test cases that each pair a drop with an earlier finding of the categories fix-next and file-for-later, worded as the two comments above, and expect no block.

Another fix the fixer may choose instead: the posting program writes the dropped finding's own category into its drop mark, such as `**fix-next, dropped**`, so that the follow-up program pairs a drop with the category still in the comparison. That changes the mark other programs read, such as the fix-round program's, so it needs each reader changed too.

When the test cases pass on main, record that as this issue's outcome and close it as completed.
