---
issue: "[PR reviewer instructions: check every claim a new message makes about what the code does against the code](https://github.com/nedsnodes/nedsnodes/issues/6222)"
---

# PR reviewer instructions: check every claim a new message makes about what the code does against the code

Filed from agent-seat merge-lane-1's task list at a session-handoff; not yet vetted by the user.

## Task #707 of agent-seat merge-lane-1: Propose for docs/agents/pr-reviewer-instructions.md (via its owner, user vets): check every claim a new message makes about what the code does against the code

Moved here from that agent-seat's task list at a session-handoff.

PR 6199 was approved (6133678813) with the false text "Rerunning this step now would not help" although the spec asked to check it; PR 6210 withdrew it. The review-queue helper's state file holds this as a lane rule only. Also consider: an approving review confirms the description carries #root_cause, #root_cause_not_fixed or #no_defect_fixed (PR 6198 approved without it; merge gate refused 14:16Z 2026-12-01) — the gate already enforces this, so likely leave it out.
