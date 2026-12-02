---
issue: "[Make the walk-me-through answer program release a held part answer as its parts, not as the whole item's outcome](https://github.com/nedsnodes/nedsnodes/issues/6179)"
---

# Make the walk-me-through answer program release a held part answer as its parts, not as the whole item's outcome

## What is wrong

`nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, the walk-me-through answer program, lets the user answer each part of an item on its own, as in the part answers 1=D, 2=A and 3=A given with `check --part-answer`. When a fast-read finding on the text that answer adds raises a new item, `close --hold-answer-until-new-item-answered` holds the answer: it writes a walk-minutes line such as `item 3 of 9: answer held: item 8 of 9, raised by a fast-read finding, waits for the user's answer. <open>`. A later `close` releases the hold once the user answers the new item.

On main at commit 7b0911ddf, the function that releases a hold, `held_items_decided_with`, gives the held item one outcome, the new item's, and writes it for the whole item, as in `item 3 of 9: already decided by the user's answer to item 8 of 9 … <accepted>`. The part answers are not used. So if the user answered part 1 D and parts 2 and 3 A, and then approves the new item, the walk-minutes record the whole item `<accepted>`, part 1 included, and `close` exits 0. The walk-minutes are the record of what the user decided, so the agent is then told to make part 1's change, which he disapproved.

Codex found this as finding 22d47c83fb04 in merge-lane-1's review of [PR 6156, Walk check --already-decided records a ruling that decides some of an item's parts](https://github.com/nedsnodes/nedsnodes/pull/6156), in its comment [r4754208055](https://github.com/nedsnodes/nedsnodes/pull/6156#discussion_r4754208055). The comment reproduces the variant where a ruling, given with `check --already-decided`, decides the parts; the agent-seat mac-claude reproduced that variant with real `check` and `close` calls on a test walk. The comment says main has the same failure for the user's own held part answer, which this issue covers.

## Whether it has happened

No real walk is known to have hit it (unverified: no walk-minutes were searched for a held answer whose item has parts).

## Root cause

The hold line records which item is held, not each part's answer, so the release has only the new item's single outcome to write.

## What to do

PR 6156's fix-round 4, running as this is written, is asked by merge-lane-1 to keep the part numbers on every hold, including one whose parts complete the item, and to record only those parts on release, for rulings and part answers alike. That change may fix this issue too.

Next action: after PR 6156 merges, or closes unmerged, add a test to `nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py` that runs, on a test walk, `check` with the part answers 1=D, 2=A and 3=A, `close --hold-answer-until-new-item-answered`, then an approval of the new item and its `close`. It asserts that the walk-minutes record part 1 disapproved and parts 2 and 3 approved, and no whole-item `<accepted>` line. If the test passes on main, add it in a pull request and close this issue as completed by PR 6156. If it fails, change the release so that the hold line keeps each held part's own answer and the release records each part with it, and add the test with the fix.
