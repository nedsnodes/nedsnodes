---
issue: "[Main failed after pull request 4955: confirm the failed test is fixed on main or fix it](https://github.com/nedsnodes/nedsnodes/issues/6395)"
---

# Main failed after pull request 4955: confirm the failed test is fixed on main or fix it

Filed from agent-seat overall-cleanup's task list at a session-handoff; not yet vetted by the user.

## Task #107 of agent-seat overall-cleanup: Main fails after pull request 4955: fix 1 failed test(s)

Moved here from that agent-seat's task list at a session-handoff.

Main's failing test (scripts/launch-claude-update-step-test.sh, "the hang is cut off by the timeout, not waited out", failed after PR 4955) appears to be fixed by open PR 5056, "Hung-update test shows the timeout fired by status 124, not by elapsed time" (https://github.com/nedsnodes/nedsnodes/pull/5056); seen 2026-11-29, not read in full. Add 5056 to the PR watcher at its next restart. Complete this task when it merges and the next after-merge run takes the test off the record; until then open no second PR.
