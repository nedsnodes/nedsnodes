---
issue: "[Merge-lane grading: seat-brief question 1 (a defect main already has is never must-fix-now) conflicts with pr-reviewer-instructions step 4 (a pull request whose claimed fix is still broken blocks)](https://github.com/nedsnodes/nedsnodes/issues/6121)"
---

# Merge-lane grading: seat-brief question 1 (a defect main already has is never must-fix-now) conflicts with pr-reviewer-instructions step 4 (a pull request whose claimed fix is still broken blocks)

Filed by agent-seat merge-lane-3 from its task #58 at a session-handoff. The user ruled on it on 2026-12-02 (UTC); see "What is decided". Until merge-lane-2's seat-brief takes the approved edit, the two rules below still disagree there.

## The conflict

merge-lane-1, merge-lane-2 and merge-lane-3 grade every reviewer finding with the numbered questions in the section "How each reviewer finding is graded" of merge-lane-2's seat-brief, `nedlern@ned-box:/home/nedlern/agents/merge-lane-2/CLAUDE.local.md`, a machine-local file that is not in this repository; merge-lane-1's and merge-lane-3's seat-briefs tell them to follow that file, so one edit there changes all three lanes. Only the grade fix-now blocks a merge; a fix-later finding is fixed after the merge, through the pull request's follow-up issue. PR [6112](https://github.com/nedsnodes/nedsnodes/pull/6112), merged 2026-12-01, gave the seat-brief these two grade names; before it, the blocking grade was called must-fix-now, the name this issue's title and the PR 5143 case below use. Question 1 there reads: "1. A problem main already has, which this pull request does not trigger, is never fix-now. It is handled under "Findings that outlive a pull request"." The section "Findings that outlive a pull request" of the same file repeats it, in a bullet about a finding on code main already has, where "it" is the pull request making the defect happen: "When it does not, the finding never blocks this pull request, as question 1 of that section says."

Step 4 of the section "A pull request that fixes a defect" in `docs/agents/pr-reviewer-instructions.md` reads: "4. If you can show that a cause of the defect is still in the code after this change, report a finding that blocks the merge, unless the description already settles it as step 6 or step 8 says."

The two disagree when a pull request fixes a defect that main has and part of that defect's cause is still in the code after the change. The leftover cause was on main before, and the pull request does not trigger it, so question 1 says the finding never blocks; step 4 says it blocks.

## Cases

- PR [4875](https://github.com/nedsnodes/nedsnodes/pull/4875), round 1, review 6067079343: the pull request's new code did not fix the defect its `#root_cause` line names. merge-lane-3 graded the finding by step 4, so it blocked, though question 1's words would have made it non-blocking.
- PR [5143](https://github.com/nedsnodes/nedsnodes/pull/5143), round 1, review 6099974461, Codex finding aa9efc39fc8e: the pull request fixed two walk-check test cases that passed when the read they test exited 1, but other cases on main, such as `test_read_step_offers_a_row_that_lacks_only_an_evidence_line_with_the_line_to_add_and_its_command`, still passed that way, because each case checked the exit status by hand or forgot to. merge-lane-3 graded the finding must-fix-now by step 4, so it blocked. The author fixed the cause in code, not with a `#root_cause_not_fixed` line: commit 8e583099e put the exit-status check in the shared `no_answer_rows_printed` helper, and, after rounds 2 and 3 found further cases (Codex findings 06ed8c73ec65 and 96cc4b003d3d), commits 1448b1a41 and d276d2501 moved it into `Case.run`, the runner every case uses, with no value that skips it. Round 4 (review 6101060510) approved, and the pull request merged on 2026-11-29. Its description carries a `#root_cause` line, and none of its versions carries a `#root_cause_not_fixed` line. Under question 1's words the finding would have been posted as non-blocking and the pull request would have merged with the cause in place.

## What is decided

The user approved item 1 of merge-lane-3's approval-walk merge-lane-3-ghi-6121-grading-question-1-versus-root-cause-step-4-approval-walk-2026-12-01 on 2026-12-02 at 05:14Z (UTC), answering "A"; the walk opened on 2026-12-01. Item 2 was moved on with no decision, and item 3 only summarizes item 1, so item 1 is the walk's one ruling. The walk-minutes are `merge-lane-3-ghi-6121-grading-question-1-versus-root-cause-step-4-approval-walk-2026-12-01-minutes.md`, line 25 ("item 1 of 2: the user answered approved"), and the walk-document is `merge-lane-3-ghi-6121-grading-question-1-versus-root-cause-step-4-approval-walk-2026-12-01.md`. On 2026-12-02 both are in `nedlern@ned-box:/home/nedlern/agents/merge-lane-3/docs/walk/` until the walk closes, when `nn-systems/skills/walk-me-through/walk-files-ship.py` moves them to `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/`.

The ruling: a finding that a cause of the defect a pull request fixes is still in the code is graded by steps 4 to 8 of "A pull request that fixes a defect" in `docs/agents/pr-reviewer-instructions.md`, even when main already has that cause. It is fix-now, and blocks the merge, unless the description settles it as step 6 or step 8 says; a finding so settled is graded fix-later. Step 4 is unchanged; merge-lane-2's seat-brief changes to agree with it.

The approved change replaces two passages in merge-lane-2's seat-brief. The new texts below are quoted exactly from the walk-document's item 1.

1. In "How each reviewer finding is graded", question 1, old: "1. A problem main already has, which this pull request does not trigger, is never fix-now. It is handled under "Findings that outlive a pull request"."

   New: "1. A finding that a cause of the defect this pull request fixes is still in the code is graded by steps 4 to 8 of the section "A pull request that fixes a defect" in `docs/agents/pr-reviewer-instructions.md`, even when main already has that cause. It is fix-now unless the description settles it as step 6 or step 8 says. A finding so settled does not block: it is graded fix-later, and the `#follow_up` link on the description's `#root_cause_not_fixed` line tracks it. Any other problem main already has, which this pull request does not trigger, is never fix-now. It is handled under "Findings that outlive a pull request"."

2. In "Findings that outlive a pull request", old: "When it does not, the finding never blocks this pull request, as question 1 of that section says."

   New: "When it does not, and the finding is not that a cause of the defect this pull request fixes is still in the code, the finding never blocks this pull request, as question 1 of that section says. A finding that such a cause is still in the code is graded by question 1 alone, and nothing else in this section applies to it."

A reading note by merge-lane-3, not part of the ruling: in the second new text, "question 1 alone" means question 1's new text, which hands the finding to steps 4 to 8, and "this section" is "Findings that outlive a pull request".

## Next action

merge-lane-2 replaces the two old passages in its seat-brief, `nedlern@ned-box:/home/nedlern/agents/merge-lane-2/CLAUDE.local.md`, with the new texts above, word for word; merge-lane-2 makes the edit because the seat-brief is that agent-seat's own. On 2026-12-02 the seat-brief still holds both old passages, and merge-lane-2 is asking the user for permission to edit it, because Claude Code's permission check refused its first edit, as item 3 of the walk-document says. When merge-lane-2 reports the edit made, merge-lane-3 checks that both new texts are in the seat-brief, records the edit's date here, and closes this issue as completed. The issue stays open until then.
