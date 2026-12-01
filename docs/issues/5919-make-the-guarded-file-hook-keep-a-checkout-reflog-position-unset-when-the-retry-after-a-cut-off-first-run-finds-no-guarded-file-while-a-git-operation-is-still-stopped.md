---
issue: "[Make the guarded-file hook keep a checkout's reflog position unset when the retry after a cut-off first run finds no guarded file while a git operation is still stopped](https://github.com/nedsnodes/nedsnodes/issues/5919)"
---

# Make the guarded-file hook keep a checkout's reflog position unset when the retry after a cut-off first run finds no guarded file while a git operation is still stopped

## What is wrong

In `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook.py` on main (commit 2136121c0, lines 1458-1499), the hook can approve a guarded file's version as git's own work without asking the user, under this condition:

1. A checkout's first run is cut off while a rebase, merge, cherry-pick or revert is stopped. Before it copies the versions it found into the backup store, the first run saves the checkout's state with the default `"reflog": None` and `"stopped": False` (lines 1481-1487), so the saved state does not record that git was stopped.
2. The only guarded file in the checkout is removed before the next run, the retry.
3. The retry finds no changed file, no file whose content its path's approved set lacks, and no reflog entries newer than a stored position, since none is stored, and its saved `stopped` is False, so the condition on line 1462 is false and it never calls `git_operation_in_progress()`. `quiet` stays False, so the retry does not keep its previous position, and the `nothing_to_do` branch (lines 1491-1499) saves the newest reflog entry as the checkout's position while the operation is still stopped.
4. The agent then aborts the operation and switches branch. The next run reads the abort and the switch as reflog entries after that saved position, and approves a guarded version the switch brings in as git's own work, without asking.

This breaks the rule of GHI [Catch a guarded file changed without the user's approval, ask him, and keep every version](https://github.com/nedsnodes/nedsnodes/issues/1268), in `docs/issues/1268-catch-a-guarded-file-changed-without-the-user.md` line 52 on main: "Each hook run then stores the newest reflog entry as its new position, whether or not the stored position matched, except while a rebase, merge, cherry-pick or revert is in progress, when it keeps its previous position." A version the user never saw becomes approved, which is what that hook exists to prevent.

## Where it was found

The Codex reviewer found it as finding eee78546b560 (priority P2) in merge-lane-1's round-3 review of PR [Guarded-file backup hook: a cut-off first run keeps the versions it found, and the long run reads its own run's result](https://github.com/nedsnodes/nedsnodes/pull/5757), review [6108265969](https://github.com/nedsnodes/nedsnodes/pull/5757#pullrequestreview-6108265969), at nn-head-commit 8caef8a5, in the inline comment on line 1484. Codex reproduced it with `python3 -B -` and an in-memory `run_hook` fixture: at the pull request's earlier nn-head-commit a5caf87e the hook kept the reflog position unset and did not approve the version the branch switch brought in; at nn-head-commit 8caef8a5 and on main before the merge, it saved the position and approved that version. The review gives the fixture's command but not its text, so the reproduction must be written again. The defect was already on main before that pull request, which merged on 2026-11-30 as commit 2136121c0; it was graded fix-next and is row 179 of the nn-shared-database's `findings_record_row` table, which holds the defects reviewers found on main.

## What to do

The agent-seat ned-box-helper, which merge-lane-1 named as this finding's owner, fixes it. The cause is that the condition on line 1462 skips the in-progress check exactly when the checkout has no stored reflog position, so fix it there rather than only on the retry path: whenever the run would store a position where none is stored, call the hook's existing `git_operation_in_progress()` first, even when no guarded file remains. While git is stopped, the run then keeps its previous position, which is none, and records in the checkout's state that it saw the checkout stopped, as line 52 of that design's GHI-MD requires; check that the `nothing_to_do` branch saves that record too, since today it saves only the position. Add a test case to `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook-test.py` that reproduces the four steps above, fails on main, and passes after the fix.
