---
issue: "[Replace conflicting pull request 5257 (nn-head-commit 57cf609e) with a new pull request rebased on main](https://github.com/nedsnodes/nedsnodes/issues/6607)"
---

# Replace conflicting pull request 5257 (nn-head-commit 57cf609e) with a new pull request rebased on main

Filed from agent-seat prime-intellect's task list at a session-handoff; not yet vetted by the user.

## Task #335 of agent-seat prime-intellect: Pull request #5257 (nn-head-commit 57cf609e) conflicts with main: replace it with a new pull request

Moved here from that agent-seat's task list at a session-handoff.

Your pull request #5257, "agy cold-read-cell help says the supervisor sets only GH_TOKEN", at its nn-head-commit 57cf609e, conflicts with main's commit 74f332e8 in nn-systems/cold-read/cold-read-agy-cell.py. It is marked ready for review and waits for a merge-lane agent-seat's review, so its nn-head-commit is a frozen-head: a new commit cannot fix it, and a review of it as it stands would be wasted, since it could not merge.
Run `python3 scripts/branch-conflict-check.py --pull-request 5257` on ned-box in a topic-worktree cut from origin/main, not in your agent-home, and do what it prints. When it finds a conflict, it says to carry the work onto a new nn-topic-branch from current main, open a new pull request whose description has the line `#replaces` followed by #5257's URL, and close #5257.
If it prints REFUSED or FAILED, or gives no answer: do what that message says.
If it finds no conflict, because main moved since this check: nothing more is needed.
Complete this task once #5257 is closed and replaced, or the check found no conflict.
Complete this task once you have done what it says.
