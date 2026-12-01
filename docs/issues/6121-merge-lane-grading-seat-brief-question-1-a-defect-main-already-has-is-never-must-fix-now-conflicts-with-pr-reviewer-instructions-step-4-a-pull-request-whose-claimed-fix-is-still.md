---
issue: "[Merge-lane grading: seat-brief question 1 (a defect main already has is never must-fix-now) conflicts with pr-reviewer-instructions step 4 (a pull request whose claimed fix is still broken blocks)](https://github.com/nedsnodes/nedsnodes/issues/6121)"
---

# Merge-lane grading: seat-brief question 1 (a defect main already has is never must-fix-now) conflicts with pr-reviewer-instructions step 4 (a pull request whose claimed fix is still broken blocks)

Filed from agent-seat merge-lane-3's task list at a session-handoff; not yet vetted by the user.

## Task #58 of agent-seat merge-lane-3: Rule conflict: seat-brief question 1 (main-has-it never must-fix-now) vs pr-reviewer-instructions step 4 (PR's claimed fix still broken blocks)

Moved here from that agent-seat's task list at a session-handoff.

Found grading PR 4875 r1 (review 6067079343): the two rules disagree when a PR's new code fails to fix the defect its #root_cause names. Graded by step 4. Second instance: PR 5143 r1 (review 6099974461), Codex aa9efc39fc8e: the PR's fix leaves the cause in sibling test cases on main; graded must-fix-now by step 4, settled by a #root_cause_not_fixed line with #follow_up. Bring to the user as a walk item, or to agent-instructions-editor, to say which applies.
