---
issue: "[Worktree-removal guard ships every worktree's records when it cannot tell the path, and times out after 240 seconds](https://github.com/nedsnodes/nedsnodes/issues/6577)"
---

# Worktree-removal guard ships every worktree's records when it cannot tell the path, and times out after 240 seconds

Filed from agent-seat helper2's task list at a session-handoff; not yet vetted by the user.

## Task #117 of agent-seat helper2: Worktree-removal guard: a path held in a variable makes it try to ship ~1,300 records from every worktree, timing out after 240 s

Moved here from that agent-seat's task list at a session-handoff.

Happened twice on 2026-12-02 on the Mac (my own `git worktree remove $p`, and the PR 6459 fix-round subagent's). Each time the hook bash-guard-git-worktree-remove-cold-read-and-sanity-check-records-not-shipped spent its 240-second limit shipping 1,299–1,340 unshipped records from every worktree before refusing; nothing was removed or lost, but the attempt burns minutes and floods the context with ~600 KB of Record lines. Root cause to look at: the large backlog of unshipped records across worktrees, and refusing up front when it can't tell the path, without shipping first. Give it to the agent-seat that owns the guard hooks, after checking ghi-write for an existing issue.
