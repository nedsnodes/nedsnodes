---
issue: "[The walk read step never shows an unnumbered sub-step that follows an item's numbered sub-steps](https://github.com/nedsnodes/nedsnodes/issues/5330)"
---

# The walk read step never shows an unnumbered sub-step that follows an item's numbered sub-steps

## What is wrong

The walk-me-through skill's answer program, `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, has a read step, the subcommand `approval-walk-waiting-item-cold-read-fast-read`. It gives the approval-walk item that the walk-minutes' last `#next_to_present` line names its cold-read-fast-read before the agent shows that item to the user. When that item is split into numbered `###` sub-steps, such as `### Item 3.1 of 9` and `### Item 3.2 of 9`, the read step moves the `#next_to_present` line to the first sub-step the walk-minutes record no answer to, so the user is shown one sub-step at a time.

The defect: when the item also has an unnumbered `###` heading after its last numbered sub-step, such as `### A trailing unnumbered sub-step`, the read step reads 3.1, then 3.2, and exits 0 each time. No read covers the text under the trailing heading. The user is never shown that text, so it is never decided, and nothing warns the agent.

The same happens when the `#next_to_present` line already names a numbered sub-step, such as `#next_to_present item 3.2 of 9`: the read step reads that sub-step alone and never looks at the headings after it.

This matters because a `#new` text under the trailing heading is a change the user is meant to approve. The walk then goes on as though the item were fully decided.

### A second layout: a malformed sub-step heading, then a numbered sub-step with another total

The read step also never reads some of an item's text in this layout: `## Item 2 of 4` is followed first by a malformed sub-step heading, `### Items 2.4 to 2.3 of 4`, whose range runs backwards and so names no item, and then by `### Item 2.2 of 3`, a numbered sub-step whose total, 3, differs from the item's 4. The read step reads only the item's introduction. Once that is answered, the `close` step moves on to `### Item 2.2 of 3`, and the read step reads it, but the text under the malformed heading is never read, so the user is never shown it.

The cause is in the walk-document item finder. `item_unit_spans` takes the malformed heading as the start of a unit that names no item, so item 2's unit ends there. `approval_walk_item_sub_step_units_below_item_in_walk_document` then passes over `### Item 2.2 of 3`: a sub-step that comes after a unit naming no item is taken only when it gives the item's total. So the item has no numbered sub-steps, and its unit holds only its introduction.

Run on ned-box on 2026-11-29 in a worktree of main at commit `a13cd7883`, the script `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/MD-skills/ghi-drafts/walk-finder-malformed-sub-step-heading-before-numbered-sub-step-with-other-total-repro/repro.py` calls the finder on that layout. Run it from the root of a checkout of main as `python3 -B <script> nn-systems/skills/walk-me-through/walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`. It printed:

```
(['1'], '4', None, 2, 6)
(['2'], '4', None, 6, 10)
([], '4', "its walk-document's heading `Items 2.4 to 2.3 of 4` names no item: its range `2.4 to 2.3` runs backwards; a range runs from the lower number to the higher, such as `items 2.3 to 2.4`", 10, 14)
(['2.2'], '3', None, 14, 18)
(['3'], '4', None, 18, 22)
item 2 unit: [(['2'], '4', None, 6, 10)]
sub-steps of item 2: []
```

Item 2's unit runs from line 6 to line 10 only, and it has no sub-steps. The same happens after a numbered sub-step: `### Item 2.1 of 4`, then `### Items 2.4 to 2.3 of 4`, then `### Item 2.2 of 5`. `walk-finder-misses-second-numbered-sub-step-with-different-total-after-malformed-sub-step-heading-repro.py`, in the same directory and run the same way at the same commit, printed `sub-steps of item 2: [(['2.1'], '4', None, 10, 14)]`, so item 2 has sub-step 2.1 and not 2.2. merge-lane-1 reported this layout as Codex finding ff2acc5ad31d, https://github.com/nedsnodes/nedsnodes/pull/5454#discussion_r4729855006, where `approval_walk_item_unnumbered_sub_step_headings_numbered` returned `False`, so refused nothing, at the merge base and at two heads of that pull request.

These scripts check the finder alone. `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/walk-read-step-malformed-sub-step-heading-repro/walk-me-through-answer-program-malformed-sub-step-heading-which-text-is-read-repro.py` runs the read, check and close steps over both forms, with the item numbered 3 of 9 and the other total 8: its layout B has no sub-step before the malformed heading, and its layout C has sub-step 3.1 there, which the read step reads first. Run from the root of a checkout as `python3 -B <script> nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py`, on ned-box on 2026-11-29 on main at commit `b7c8e0c54`, every read, check and close exited 0 until the walk closed. The numbered sub-step with the other total was read in both. The text under the malformed heading was in 0 of the 12 files the reads of each wrote. In the script's one control layout, where item 3 has well-formed sub-steps 3.1, 3.2 and 3.3 of 9, 2 of the 16 files written held the text.

That the read step goes on with the item's introduction is also Codex's reproduction, in Codex finding c4a399f4b964 on pull request [Walk read step: keep a kept version's sub-steps inside its Withdrawn section, and refuse empty or unreadable sub-step headings](https://github.com/nedsnodes/nedsnodes/pull/5454), https://github.com/nedsnodes/nedsnodes/pull/5454#discussion_r4729549718. Codex found both that pull request's head and its merge base printed `next sub-step=None, text includes LOST=False`, so main has the defect and that pull request does not cause it. Codex also found that with the malformed heading removed, the read step refuses the item for mixing heading kinds.

The function `approval_walk_item_unnumbered_sub_step_headings_numbered`, in the answer program, names both forms of this layout as not handled in its docstring on main, since that pull request merged in `9e6dfdc22`: "a malformed sub-step heading followed by a numbered sub-step whose total differs from the item's". When every numbered sub-step gives the item's total, the read step now refuses a malformed heading between two of them, which fixes Codex finding 21d1bbfce452 of https://github.com/nedsnodes/nedsnodes/pull/3937#pullrequestreview-6091162260. The fix belongs in the walk-document item finder, as "What to do" says.

## Why it happens

`item_unit_spans`, in the walk-document item finder `nn-systems/skills/walk-me-through/walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`, ends a numbered sub-step's unit at the next `###` heading. So the trailing unnumbered heading belongs to no numbered sub-step. The answer program's `approval_walk_item_first_numbered_sub_step_without_answer` picks only from numbered sub-steps, so it never picks the trailing heading either. When `#next_to_present` names a sub-step number such as 3.2, that function looks only for sub-steps below 3.2, so it returns None.

## Reproduction

Run on ned-box on 2026-11-27 in a detached worktree of main at commit `8e16dabab`. The script is kept at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/walk-read-step-trailing-unnumbered-sub-step-repro/repro.py`. It loads the answer program's test file, `nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py`, and uses its `Case` harness, as the test `test_the_waiting_item_read_step_names_and_reads_the_first_undecided_numbered_sub_step_of_the_item_named` does. It splits item 3 into `### Item 3.1 of 9` and `### Item 3.2 of 9`, then adds `### A trailing unnumbered sub-step` holding the line `#new TRAILINGTEXT must be shown to the user.` at the item's end. From the root of a checkout of main, run `python3 /home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/walk-read-step-trailing-unnumbered-sub-step-repro/repro.py nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py`.

Output:

```
read1 rc 0 #next_to_present item 3.1 of 9
close1 0 #next_to_present item 3.2 of 3
read2 rc 0 #next_to_present item 3.2 of 3 False
read records holding TRAILINGTEXT: [] of 7
items read: ['item 3.1 of 9', 'item 3.2 of 9']
```

Both read steps exit 0. The items read are 3.1 and 3.2 only, and none of the 7 files the reads wrote holds the trailing text. The script's second `check` and `close` exit 1 only because the script does not give that check an answer in the form the harness needs; that failure is not part of this defect.

Two reviewers of pull request [Walk read step numbers an item's unnumbered sub-steps, so an answer decides only the waiting sub-step](https://github.com/nedsnodes/nedsnodes/pull/3937) found the same defect, in merge-lane-1's review of 2026-11-27, https://github.com/nedsnodes/nedsnodes/pull/3937#pullrequestreview-6088814235:
- Codex finding 435244c63a60, which the review reports Codex reproduced in memory, without the test harness, for both the trailing heading and the `#next_to_present` line naming a sub-step.
- mac-claude's finding on line 3680 of that pull request's version of the answer program, in review https://github.com/nedsnodes/nedsnodes/pull/3937#pullrequestreview-6088765817, which mac-claude reproduced through the same `Case` harness.

That pull request adds a check for an unnumbered heading between two numbered sub-steps. Its check stops at the end of the last numbered sub-step's unit, so it does not reach a heading after it, and the pull request does not cause this defect.

## A case in a real approval-walk, where the close step skipped the sub-step

In the approval-walk cold-read-research-refreshed-open-items-2026-11-26, item 32 had the numbered sub-steps `### Item 32.1 of 40`, `### Item 32.2 of 40` and `### Item 32.3 of 40`. From 2026-11-29 15:56Z, the unnumbered heading `### The two passages whose status carries a reason` followed 32.3's withdrawn versions. The walk-document copies on ned-box show when it appeared: it is in none of the copies up to `2026-11-29T15-56-11.467928Z-153e902667cfb39c.md` and in every copy from `2026-11-29T15-56-40.655648Z-dd67b3049d557acf.md`, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk-document-copies/cold-read-research-refreshed-open-items-2026-11-26/`. So the read step on item 32.3, with the `#next_to_present` line naming that sub-step, had the heading after it and did not see it, as "What is wrong" says.

The `close` step then skipped it. The user answered A to item 32.3 at 2026-11-29 23:58Z, and the close step wrote `#next_to_present item 33 of 47`, numbering the next unnumbered `##` item instead of the sub-step. A copy of the walk-minutes is at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/cold-read-research/ghi-drafts/walk-item-32-sub-step-skipped-and-rewrite-brief-2026-11-30/walk-minutes-copy-2026-11-30.md`. Its line 231 records the answer, line 234 is the `#next_to_present item 33 of 47` line, and line 236 is the agent's re-plan note of 2026-11-30, which put the sub-step back.

Running `item_unit_spans`, in the walk-document item finder, on the copy saved just before that close, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk-document-copies/cold-read-research-refreshed-open-items-2026-11-26/2026-11-29T23-58-24.966234Z-79f4761e34ef16ec.md`, gives units for `## Item 32 of 40`, 32.1, 32.2, 32.3 and the unnumbered `##` items after them. The heading on line 2769, `### The two passages whose status carries a reason`, is in no unit. The close step's `walk_document_order` builds its order from those units, so `next_item` never sees the sub-step. `items_decided_through_sub_steps` also counts item 32 as decided once 32.3 is decided, so the close step can post, on a pull request held on item 32, a comment saying the user has decided item 32, while one of its sub-steps is still unanswered (unverified: the comments that close posted were not checked). The script that printed the units is `units.py` in the ghi-drafts directory above. From the root of a checkout, run `python3 -I <path to units.py> <walk-document copy>`; it loads the answer program from that checkout.

This layout also tripped step 3's rule as it read before this case was added. Item 32's first version, kept under `#### Withdrawn version 1 of item 32`, holds three `###` headings of its own, `### What I told you at item 21 was wrong`, `### What your two rulings on designs say` and `### The five passages`. They sit between `## Item 32 of 40` and the next `##` heading, and none is marked `Withdrawn:` at its start. Step 3 counted them as headings item 32 owns and would have refused them, though they belong to a withdrawn version; step 3 now leaves out the headings of a withdrawn version.

## What to do

1. First write two tests for the first layout: one with the trailing unnumbered heading, and one with the `#next_to_present` line naming sub-step 3.2 and a trailing heading after it. Then write two for the second layout, each with a `#new` line under its malformed heading, whose text is the text lost: `## Item 2 of 4`, `### Items 2.4 to 2.3 of 4`, `### Item 2.2 of 3`; and `## Item 2 of 4`, `### Item 2.1 of 4`, `### Items 2.4 to 2.3 of 4`, `### Item 2.2 of 5`. All four tests assert what step 4 says the read step does: it exits 1, names each owned unnumbered or malformed heading, and leaves the walk-document and the walk-minutes unchanged. The reproduction script above shows how to build them with the `Case` harness.
2. Pull request 3937 merged on 2026-11-28 and pull request 5454 on 2026-11-29. On main at `b7c8e0c54`, which holds both, the scripts above still reproduce both layouts. Run the four tests first. If all four pass, the defect is fixed: land the tests alone, record that in this file, and close the issue.
3. Otherwise make one rule in one place, beside `item_unit_spans` in the walk-document item finder: once an item has a numbered `###` sub-step, every `###` heading that item owns in the walk-document must be numbered. A heading the item owns is one inside the item that is not marked `Withdrawn:` at its start and does not stand inside a version kept under a `#### Withdrawn version <n> of item <N>` heading, `<N>` being the item's number or one of its sub-steps', such as 32 or 32.3. Such a version ends where `versions_kept_below_live_version_and_their_end` in the answer program says; move that function's rule into the finder, which the answer program already loads, so the finder does not load the answer program. another item's headings are not the item's own. Ownership runs from the item's `##` heading to the next `##` heading or the end of the file, and is decided before the item's numbered sub-steps are found. So a `###` heading whose item number the finder cannot read, such as `### Items 2.4 to 2.3 of 4`, is an owned unnumbered heading and does not end the item's unit. A numbered sub-step inside those bounds that gives the item's number is the item's sub-step whatever total it gives, as `### Item 2.2 of 3` is when the malformed heading is removed. The rule then covers an unnumbered heading in any position: before the first numbered sub-step, between two, or after the last. Check the item's own headings, rather than the lines between two line numbers, which is how pull request 3937's round-3 check misses the trailing heading.
4. Make the read step apply that rule before it writes anything, whether the `#next_to_present` line names the item or one of its sub-steps. When the rule fails, the read step refuses, writes nothing, names every unnumbered heading the item owns, and prints for each the numbered heading line to put in its place, such as `### Item 3.3 of 9: A trailing unnumbered sub-step`. In the second layout it names the malformed heading `### Items 2.4 to 2.3 of 4`, and prints for it a numbered line as for any other owned unnumbered heading; a total that differs is not itself refused.
5. Make the `close` step apply the same rule, before it writes anything, to the item it closes or whose sub-step it closes: when an unnumbered heading the item owns remains, it refuses as step 4 says, so it neither names the next item nor counts the item as decided through its sub-steps. Test it with the case above: sub-steps 3.1 to 3.3 numbered, an unnumbered `###` heading after 3.3, and an answer to 3.3; the close step exits 1 and leaves the walk-minutes' `#next_to_present` line naming 3.3.

#open_question Whether the read step writes the numbers of unnumbered headings among numbered sub-steps itself, renumbering the later unanswered sub-steps, instead of refusing as step 4 says.
