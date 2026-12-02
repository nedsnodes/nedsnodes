---
issue: "[One blocker and priority system for GHIs, approval-walk items, tasks and pull requests, with fix-rounds first and the existing backlog marked before any program orders by it](https://github.com/nedsnodes/nedsnodes/issues/6356)"
---

# One blocker and priority system for GHIs, approval-walk items, tasks and pull requests, with fix-rounds first and the existing backlog marked before any program orders by it

## Why

Five kinds of work wait on one another and compete for attention: GHIs, approval-walk items, tasks, pull requests at review, and pull requests at merge. Each records "this waits on that" and "this is important" in its own way, or not at all, so no program can order work across them, and a blocker of important work is not done first.

The user asked for one system, in three messages typed to agent-seat tools-master on ned-box, all on 2026-12-01. tools-master is the agent-seat formerly named overall-cleanup, whose agent-home is still `~/agents/overall-cleanup/`. He typed them while items 35 and 36 of approval-walk overall-cleanup-refreshed-open-items-2026-11-26 were waiting:

> "so we have blockers to ghis, walk items, tasks, PRs, and merges. And we also should have high priority or important for all of these tool. I've been using the term prerequisite, but blockers is clearer. And blockers need to be handled before the items they block, so if the item is high-priority, the blockers become higher priority, as they must come first. I think we agree on that. So I think the next walk item is to make the terminology and the block/high-priority system consistent through ghis, wals, tasks, PRs and mergers."

> "There are tags, which should be a hashtag blocker and hashtag high priority. That'll make it much easier to grep, and also make it clear that it's a defined word. And the hashtags someday will have or should have a wiki page which describes them all, which will be kind of like yet another kind of glossary thing, which seems to work really well. So assuming I think we've got it, that we're going to use hashtag blocker, hashtag high priority, all sorts of places, and we can and then they stack correctly. I think that's the right word. And all right, so I think assuming you agree with the hashtag thing, let's do it."

He typed the third after talking with agent-seat test-systems-master about review order; the voice transcription begins mid-sentence:

> "agent about a similar problem they're having. You can find them probably in the session dialogues, but we were talking about reviews and merges and fix rounds, and they pointed out that fix rounds probably need, if one of our rules is that we fix things before we add new features, fix rounds probably want to take priority even above high priority, so they can get fixed. And that we will need a way of going through essentially all the walk items, tasks, GHIs, PRs, and merge queue stuff to make sure that they have correct, whether they're marked fixed rounds or high priority or blocked by, I guess, correctly, because otherwise we're going to sit this new stuff on top of a bunch of crap and it won't work very well. So we'll need a whole bunch of stuff to clean up what we got before we can really do this stuff. Anyway, so I think we're pretty close to being in agreement now. Yeah, we're going to have a lot of work to do here, but it'll be great. So I think we're almost in agreement here. We're almost ready to move on to the walk. Back to you."

The user then approved filing this GHI on 2026-12-02 UTC, answer "A" to item 36 of 79 of that approval-walk, whose recommendation was: "I file one GHI that designs `#blocked_by`, `#high_priority` and fix-rounds first for all five kinds of work, with a cleanup pass of the backlog before any program orders by them, and bring it to you as a walk item before anything is built." Its walk-document is `nedlern@ned-box:/home/nedlern/agents/overall-cleanup/docs/walk/overall-cleanup-refreshed-open-items-2026-11-26.md` and its minutes `nedlern@ned-box:/home/nedlern/agents/overall-cleanup/docs/walk/overall-cleanup-refreshed-open-items-2026-11-26-minutes.md`.

## How each kind records blockers and priority today

| Kind | How a blocker is recorded | How priority is recorded | Does a blocker get its item's priority? |
|---|---|---|---|
| GHI | Free prose under headings such as "Depends on", "Waits on" or "Prerequisite", which no program reads; and GitHub's own "Blocked by" relationship, which [GHI 2082](https://github.com/nedsnodes/nedsnodes/issues/2082)'s approved rule reads but no program yet does. | Nothing. When the user answered "A mark these this important" on 2026-11-29, [GHI 5659](https://github.com/nedsnodes/nedsnodes/issues/5659)'s GHI-MD could only say so in prose: "The `high-priority` label is not on the issue, because that label is for pull requests." | No |
| Approval-walk item | A line `#approval_walk_item_waits_on <title>`: the item is shown only after that one. `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py` reads it. | One of four category lines, such as `#approval_walk_item_in_category_must_fix_now`. The same program orders by it. | Yes. The program shows a blocker just ahead of the item it blocks, however early that item would come. |
| Task | `blockedBy` for another task, and a `prerequisites` list in the task's metadata for a pull request, a GHI or an approval-walk item, as [GHI 940](https://github.com/nedsnodes/nedsnodes/issues/940) designs. `scripts/agent-seat-due-task-raise-hook.py` reads both. | Only words in a subject, such as "PRIORITY (user, 2026-11-25 ~16:20Z via merge-lane-1): faster after-merge test runs" on tools-master's task list. No program reads them. | No |
| Pull request, at review | Stacking only: its base is another pull request's branch. The review assignment program reviews a stack's bottom first. | The `high-priority` label. The review assignment program ignores it, and the lanes review the newest first. | No |
| Pull request, at merge | Stacking only. `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py` skips a stacked pull request until its base merges. | The `high-priority` label (`HIGH_PRIORITY_LABEL` in that program), which it merges first. | No. A high-priority pull request on an unmerged base is skipped, and the base is not moved up. |

So the same idea has five names (blocked by, prerequisite, waits on, depends on, stacked on) and three ways to mark priority, and only the approval-walk check program passes priority to blockers. The project glossary, `docs/nedsnodes-wiki/nedsnodes-glossary.md`, already uses "block" for a program refusing an agent's action, as in hard-block, so "blocker" needs its own entry saying it is not that.

## What the design is to settle

For all five kinds:

1. **One word, blocker,** in the glossary, in every program and in every document.
2. **One hashtag line, `#blocked_by`,** in each kind, naming one blocker of the item it is on; an item with several blockers has one line for each. It replaces the free prose headings, the `#approval_walk_item_waits_on` line and a task's `prerequisites` list. A stacked pull request's base still counts as its blocker without the line. An example is a GHI-MD line naming [PR 6036](https://github.com/nedsnodes/nedsnodes/pull/6036) as a blocker. The user asked for `#blocker`; the hashtag glossary, `docs/nedsnodes-wiki/nedsnodes-hashtag-glossary.md`, says "no new hashtag is one word", so this GHI proposes `#blocked_by`, which goes on the blocked item and names what blocks it, so one grep finds every blocker.
3. **One hashtag, `#high_priority`,** that each kind can carry.
4. **Fix-rounds first,** at review and at merge, ahead of high-priority work, as the user asked. Work then falls in three levels, highest first: fix-rounds, high-priority, and the rest. Whether a pull request is in a fix-round is read from GitHub, from its reviews (unverified: the design names the exact test), so it needs no hashtag.
5. **One shared program that answers "is this item high-priority?".** The answer is yes when the item carries `#high_priority`, or when it is a blocker of a high-priority item, through any number of blockers and across kinds, such as a task that blocks a high-priority pull request. Among items at the same level, a blocker still goes ahead of the item it blocks.
6. **Every program that orders work asks that shared program:** the approval-walk check program named in the table above; the due-task hook, `scripts/agent-seat-due-task-raise-hook.py`; the lanes' review list program, `scripts/merge-lane-open-prs-watch-and-reviewer-assign.py`; and the merge queue program, `scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py`.
7. **A cleanup pass before any program orders by the new marks.** Once the user approves the design, tools-master goes through every open approval-walk item, task, GHI, open pull request and merge queue line, asks each owning agent-seat, and gives each item its `#blocked_by` and `#high_priority` lines. Cleanup is tools-master's job.

The design must also answer, in code wherever no judgment is needed:

- how a `#blocked_by` line names its blocker in each kind (GHI number, pull request number, task id, approval-walk item), and which program rejects a malformed line or one naming nothing, where the line is written;
- that a blocker which is done (a closed GHI, a merged pull request, a completed task, a decided approval-walk item) stops counting, and that the shared program reports a cycle of blockers instead of looping;
- whether a blocker of a fix-round pull request, such as its stacked base, rises to the fix-round level;
- how the cleanup pass converts marks that are already structured (`#approval_walk_item_waits_on` lines, task `blockedBy` and `prerequisites`, GitHub's "Blocked by" relationship, stacked bases, the `high-priority` label) by program, leaving only free prose to a model and the owning agent-seats, and what it does with items made during the pass and owners that do not answer;
- that the ordering programs keep their present rules until the cleanup pass is recorded done;
- a test that fails on the retired forms once the pass is done;
- that the seat-briefs tell each lane to review the pull request the list program names, rather than restating the order.

The design is written into this GHI-MD and brought back to the user as an approval-walk item before anything is built, with the three glossary entries below and the open questions under "Questions for the user".

## Proposed glossary entries

The first goes in the project glossary, the other two in the hashtag glossary, word for word. Both hashtags are written without a closing `#`, as the user ruled in item 21 of 23 of approval-walk dispatcher-merge-test-systems-seat-brief-and-session-renames-approval-walk-2026-11-28 on 2026-12-01: "If all hashtags do not allow spaces, then I don't see how the closing # helps."

"**blocker** — of a GHI, an approval-walk item, a task or a pull request: another of these that must be done before it can be done; the item it holds up is blocked by it. Not a program refusing an agent's action, such as a hard-block."

"`#blocked_by` — the line on a GHI-MD, an approval-walk item, a task or a pull request description that names one blocker of that item."

"`#high_priority` — the line on a GHI-MD, an approval-walk item, a task or a pull request description that marks the item high-priority: to be done before work that is not. A blocker of an item that carries it counts as high-priority too, without the line."

## Work this GHI takes in or must fit

- [GHI 2082, "A process that turns each unblocked open GitHub issue into a task"](https://github.com/nedsnodes/nedsnodes/issues/2082). Its rule, approved by the user on 2026-10-28, reads a GHI's blockers from GitHub's "Blocked by" relationship. This GHI takes it in; question 1 below asks how the two meet.
- [GHI 6273, "Until a high-priority mark is built, ask merge-lane-2 to take work the user calls high priority next"](https://github.com/nedsnodes/nedsnodes/issues/6273). It says agent-seat agent-instructions-editor's task 462, which it calls "the H answer / high-priority mark", owns that mark, by a user-ruling of 2026-11-24. Question 2 below asks who owns it now.
- [GHI 940](https://github.com/nedsnodes/nedsnodes/issues/940), which built the task `prerequisites` field and the due-task hook this design would change, and [GHI 4091](https://github.com/nedsnodes/nedsnodes/issues/4091), a known defect in that hook's `blockedBy` handling.
- [GHI 2505](https://github.com/nedsnodes/nedsnodes/issues/2505), which holds pull requests, their reviews and approval-walks as one state machine over one store. The review and merge order of this design belongs in that state machine once it exists, not in a second store.
- Item 35 of approval-walk overall-cleanup-refreshed-open-items-2026-11-26, the first piece of this design for pull requests: the lanes' list program names the one pull request each lane reviews next, fix-rounds first, then high-priority ones and their stacked bases, then the rest; within each of those levels the oldest first, oldest meaning marked ready for review earliest. The user approved that item on 2026-12-02 at 18:56Z, after asking for oldest first so that old pull requests are not left waiting forever; the walk-minutes named above record it. Agent-seat test-systems-master builds it.
- Items 9 to 15 of merge-lane-2's approval-walk merge-lane-2-seat-brief-and-lane-rules-loose-ends-approval-walk-2026-11-29, which reword the review order in the seat-briefs of merge-lane-1, merge-lane-2 and merge-lane-3.
- Item 7 of 8 of test-systems-master's approval-walk test-systems-master-part-1-count-and-head-run-recheck-approval-walk-2026-11-30, which tells whoever must act when a waiting pull request conflicts with main or with another open pull request. It stays with test-systems-master; this design links it.
- Item 3 of 7 of merge-lane-1's approval-walk merge-lane-1-walk-items-blocking-a-pull-request-shown-first-approval-walk-2026-11-30, "Count an item that blocks a pull request as important, and keep it important until the block ends", which the user approved, answer "a", on 2026-12-01 at 05:55Z. Its recommendation was: "count an item that blocks a pull request or an agent-seat's work as important, and keep each important item important as Part 2 says." Its Part 1 says: "An item that blocks a pull request, or other work an agent-seat is waiting on, is important even if you never called it so." Its Part 2 says: "An item stays important when you defer it: it goes to the end of the important items, not the end of the walk. An item you called important stays so until you say otherwise, as in "item 7 is not important". An item that is important only under Part 1, or only because it blocks an important item, stops being important once no pull request, agent-seat's work or important item waits on it. You can still say any important item is not important." The approval-walk's "important" is what the user called "high priority or important" in the message that opened it on 2026-11-30, this GHI's high-priority. The design keeps this user-ruling. Its walk-document is `nedlern@ned-box:/home/nedlern/agents/merge-lane-1/docs/walk/merge-lane-1-walk-items-blocking-a-pull-request-shown-first-approval-walk-2026-11-30.md` and its walk-minutes, lines 28 to 31, `nedlern@ned-box:/home/nedlern/agents/merge-lane-1/docs/walk/merge-lane-1-walk-items-blocking-a-pull-request-shown-first-approval-walk-2026-11-30-minutes.md`.
- Item 2 of 7 of the same approval-walk, "Keep an item you said to do next ahead of a blocks-work item that arrives after it, and tell you the blocked work waits", which the user approved, answer "a", on 2026-12-02 at 05:55Z. Its recommendation was: "keep an item you put next ahead of a blocks-work item that arrives after it, and tell you once, in one line, which work waits." Agent-seat user-interaction-master is building it in [PR 6426, "Show an approval-walk item that blocks an agent-seat's work as the next item"](https://github.com/nedsnodes/nedsnodes/pull/6426). A blocks-work item there is an approval-walk item whose question stops a pull request or an agent-seat's work until the user answers it, marked by the `#approval_walk_item_blocks_work` line that pull request adds. The design must not undo this user-ruling. The walk-document and walk-minutes are the ones named in the item above; the walk-minutes record it in lines 34 to 47.

## Questions for the user

1. GHIs already have GitHub's "Blocked by" relationship, which the approved rule of [GHI 2082, "A process that turns each unblocked open GitHub issue into a task"](https://github.com/nedsnodes/nedsnodes/issues/2082) reads. Where is a GHI's blocker recorded: (a) only in GitHub's relationship; (b) only as a `#blocked_by` line in its GHI-MD; or (c) as a `#blocked_by` line, with a program copying it to GitHub's relationship?
2. [GHI 6273, "Until a high-priority mark is built, ask merge-lane-2 to take work the user calls high priority next"](https://github.com/nedsnodes/nedsnodes/issues/6273) records that agent-instructions-editor owns the high-priority mark, as its task 462, "the H answer / high-priority mark", by a user-ruling of 2026-11-24. Does this GHI take that work over, or does agent-instructions-editor build `#high_priority` to this design?
3. Which approval-walk categories count as high-priority: only `#approval_walk_item_in_category_must_fix_now`, or `#approval_walk_item_in_category_fix_next` too?
4. Do pull requests keep the `high-priority` label beside a `#high_priority` line in their description, or does the line replace the label?
5. Does any kind other than a pull request in a fix-round get the fix-round level, the one above high-priority, such as a repair task for a failing main?

## Case against

The cleanup pass covers about 950 tasks, over 300 open pull requests and every open GHI and approval-walk item, and no program orders by the new marks until it is done; only item 35's review order for pull requests, which reads GitHub state and labels already there, comes sooner. A task's `blockedBy` and `prerequisites` also move from fields a program reads to a text line it must parse. The alternative the user was shown was this GHI without the cleanup pass, fixing each kind's marks as items come up; he chose the cleanup pass.

## Next action

tools-master writes the design into this GHI-MD, answering each item under "What the design is to settle" with the programs and file formats it changes, and brings it to the user as an approval-walk item with the questions above. Nothing is built before he approves it.
