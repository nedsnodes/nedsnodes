---
issue: "[Hand the user only the cause of a review plan refusal, not its whole error text, in the merge-lane programs that ask an agent to tell the user](https://github.com/nedsnodes/nedsnodes/issues/6250)"
---

# Hand the user only the cause of a review plan refusal, not its whole error text, in the merge-lane programs that ask an agent to tell the user

## What is wrong

`scripts/pull-request-review-plan.py` decides how a pull request is reviewed. When it will not give a plan, it exits nonzero and writes why to standard error; this GHI-MD calls that a refusal of the review plan. Its first line states the cause. The lines after it can give instructions to a reader other than the user.

Several merge-lane programs end a failure message with "tell the user this message", and the agent that ran the program passes that message on to the user. When such a message quotes a refusal of the review plan whole, the user also gets instructions meant for someone else, such as a pull request's author.

The first case was `scripts/merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py`. It copied all of the review plan's standard error into the part of its message the agent passes to the user. When the plan refuses because an nn-architecture-overview is stale, that error says "Send this whole message to the pull request's author" and gives the author's commands. Codex reproduced this as finding 3aca217d2ab7 on [PR 6208](https://github.com/nedsnodes/nedsnodes/pull/6208), recorded in [issue 6227](https://github.com/nedsnodes/nedsnodes/issues/6227). [PR 6228, "Review plan refusal: the text for the user carries only the plan's cause line"](https://github.com/nedsnodes/nedsnodes/pull/6228), under review on 2026-12-01, fixes that one program: the agent's status line still quotes the whole refusal, and the part for the user quotes only the first line. Its fix-round also handles a plan that crashes at startup, whose first line is the traceback header: the user then gets the traceback's last line, the exception.

The same cause is in `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`. Its `review_tier_of_commit()` runs the same review plan. When the plan exits nonzero, it puts the plan's whole standard error, `completed.stderr.strip()`, into the message `REVIEW_TIER_UNREADABLE` (line 440 on main), which ends "Otherwise, tell the user this message." No one has reproduced this in that program (unverified).

## What else ends with "tell the user this message"

On origin/main on 2026-12-01 at about 17:50Z, "tell the user this message" appears 32 times in 7 programs. That count searched every `.py` file under `scripts/`, `nn-systems/` and `.claude/` whose name holds no `test`, and matched the phrase across joined string literals. A plain `git grep -n -i "tell the user this message" origin/main -- '*.py' ':!*test*'` finds 29 lines in the same 7 files. merge-lane-2's task list had counted 48 lines in 10 programs; that count does not hold.

| program | uses | what the message quotes from another program |
|---|---|---|
| `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py` | 19 | `git` or `gh` error text (`git_error()`, `gh_error()`, `{error}`) in 12; at line 1705, "Tell the user this message, with the output above", where the output above is all of `scripts/merge-gate.sh`'s standard output |
| `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py` | 3 | `REVIEW_TIER_UNREADABLE`: a refusal of the review plan, whole, the case above |
| `scripts/merge-lane-pull-request-head-and-merged-worktrees-rebuild.py` | 3 | at line 183, a `git` error |
| `scripts/merge-lane-code-review-codex-cell-run-on-pull-request-head.py` | 2 | at line 216, `gh pr view`'s error |
| `scripts/merge-lane-pull-request-helpers-common-options-paths-and-token.py` | 2 | nothing from another program |
| `scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts.py` | 2 | the text of the failure it caught, which may hold a `gh` error (unverified) |
| `scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py` | 1 | in the refusal at line 445, `git rev-parse`'s output |

`git` and `gh` write their own error text, which gives no instructions to another reader of this project, so quoting it only makes the message longer. The defect is quoting a program of this project whose output gives instructions to a reader other than the user. The review plan's refusals do. Whether `scripts/merge-gate.sh`'s output does, for example by telling the merge-lane what to post, has not been checked (unverified).

## What to do

Start after PR 6228 merges. If PR 6228 closes without merging, this work first makes the change it made, with its test.

1. Move the code in PR 6228 that picks the cause out of a refusal of the review plan into a function in a module both programs import, such as `scripts/merge-lane-pull-request-helpers-common-options-paths-and-token.py`, and have `scripts/merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py` call it.
2. In `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`, call that function: keep the whole refusal in the part of the message the agent reads, and put only the cause in the part that ends "tell the user this message". Add a test that runs the program with a stub review plan whose refusal gives an author's instructions, and checks that they stay out of the user's part, as PR 6228's test does.
3. Read `scripts/merge-gate.sh`'s messages. If any gives instructions to a reader other than the user, change the message at line 1705 of the merge program so that the user is not told to pass that output on, and record in this GHI-MD which messages they were. If none does, record that here instead, and leave line 1705 as it is.

The `git` and `gh` quotes in the table need no change.
