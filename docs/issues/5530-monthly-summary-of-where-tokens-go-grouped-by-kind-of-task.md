---
issue: "[Monthly summary of where tokens go, grouped by kind of task](https://github.com/nedsnodes/nedsnodes/issues/5530)"
---

# Monthly summary of where tokens go, grouped by kind of task

## What this GHI asks for

Once a month, produce a summary of the month's token usage, grouped into buckets of similar tasks, such as cold-read-full-runs, fix-rounds and approval-walks, so that the biggest users can be found and looked at. A step that uses many tokens is not wrong for that reason alone; the summary shows where to look, not what to cut.

How to group tasks into buckets is not yet decided, and the first few summaries may be rough.

**Priority: no work is planned yet.** When the work is picked up, the first step is the one under Next action below.

## Why

Nothing today reports where the fleet's tokens go. The one measurement so far was made by hand: the 2026-11-21 review `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/helper2/nedsnodes-token-and-speed-efficiency-review-2026-11-21.md` found that cold-read-fast-read cells used 16% of the fleet's tokens, and that 256 forked subagents a week each start with a median of 196k tokens inherited from the agent-session that forked them. A monthly summary would let a program find such heavy users, where today they are found only by a one-off review.

The user approved filing this GHI, and building nothing now, on 2026-11-28, answering "A" to item 17 of 20 of the approval-walk efficiency-workstream-refreshed-approval-walk-2026-11-26. Its walk-minutes are `docs/walk/efficiency-workstream-refreshed-approval-walk-2026-11-26-minutes.md` in helper2's checkout on the user's Mac, `/Users/el/agents/helper2`; before answering, he wrote there: "I guess a summary of where it all went would be useful, but I wouldn't work on it now".

## What exists today

- GHI [A script that summarizes, per agent-seat, the time spent waiting on tests, on reviews, on the user and idle, from the agents' JSONL transcripts](https://github.com/nedsnodes/nedsnodes/issues/2257) is open and plans a script that reads the same JSONL transcripts, whose records carry the token usage fields. That script is not built. The token summary should share its transcript reader rather than build a second one.
- ghi-guide-agent, asked on 2026-11-28 with closed issues included, found no other issue, open or closed, about measuring or reporting where the fleet's tokens go.

## Questions the design answers

These are open; none is decided by this GHI.

- The bucket rule: how a transcript is assigned to a bucket. Grouping, counting and ranking are steps that need no judgment, so they go in code: a program assigns each transcript to a bucket by a fixed rule read from the transcript, such as the skill or program that started the agent-session or the cold-read-cell, and puts every transcript no rule matches in an "unmatched" bucket, so that the totals stay complete. A model does not sort transcripts into buckets. Only deciding whether a heavy bucket is waste needs judgment.
- Which transcripts are in scope: which machines, ned-box, the user's Mac or both, and which agent-binaries.
- What starts the monthly run, such as a scheduled job on ned-box, where the summary is written, and who reads it.
- Whether this work waits for the transcript reader planned in the GHI above, or builds that reader first, for both GHIs to share.

## Next action

Decide the bucket rule, the first question above, and write that decision into this GHI-MD before any code is written.
