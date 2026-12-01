---
issue: "[handoff-extract-conversation: keep an earlier dequeue from taking the record that delivers a later dequeue's peer message](https://github.com/nedsnodes/nedsnodes/issues/6125)"
---

# handoff-extract-conversation: keep an earlier dequeue from taking the record that delivers a later dequeue's peer message

`scripts/handoff-extract-conversation.py` lists, in the conversation-tail a successor starts from, the user's queued messages that the agent never read. It works this out from the queue records of the agent-session's transcript: each `enqueue` adds a message to the queue, and each `dequeue`, which names no content, takes the message that a user record after it shows. `claim_delivery_record` finds that record for a dequeue; when it finds none, the fallback in `oldest_position_from_sender_of_first_delivery_record` takes the oldest queued message from the sender of the next unclaimed user record.

## What is wrong

`claim_delivery_record` goes through the queued texts in queue order, and for each one scans every record up to the next agent record. So it can claim a record that a later dequeue delivers, before it reaches the record its own dequeue delivers. For example:

1. A peer message, then the user's reply, are queued; the agent has read neither.
2. The user queues a local command, and a dequeue delivers it in a record that shows the command.
3. A second dequeue delivers the peer message as an `isMeta` user record, before any agent record.

For the first dequeue, `claim_delivery_record` tries the peer message first, because it was queued first, and claims the second dequeue's peer record; the peer message leaves the queue in the command's place. The second dequeue then finds its record already claimed, so the fallback takes the oldest message left in the queue, the user's reply, and the conversation-tail leaves that reply out as read. The extractor exits 0.

Codex reported this as finding e9423ccf69dd in [review 6128294972 of PR 4938](https://github.com/nedsnodes/nedsnodes/pull/4938#pullrequestreview-6128294972), and reproduced it with an in-memory transcript of this sequence: `claude_code_session_transcript_queued_user_messages_never_read_by_agent` returned `[]` on the origin/main merge base, where `['unread reply']` is right. PR 4938's frozen-head 083a55fc returned the right answer only because it dropped every `isMeta` record, a change that review round 1 blocked on. The fallback came from PR [handoff-extract-conversation: a dequeue whose delivery shows no queued text takes the oldest message from that delivery's sender](https://github.com/nedsnodes/nedsnodes/pull/4861).

The cause differs from those of three related issues:

- GHI [Handoff dialog: match a queued slash command typed without arguments to the record that delivers it](https://github.com/nedsnodes/nedsnodes/issues/4924) is about which record a command typed without arguments matches.
- GHI [The handoff's queue recovery loses an unread reply when an absorbed message is sent again after an interruption](https://github.com/nedsnodes/nedsnodes/issues/4423) is about a message Claude Code took in mid-turn, removing it from the queue with the reason `absorbed_mid_turn`, which the user then sends again.
- GHI [The handoff's queue recovery loses a user's unread reply when a peer message is delivered in a form that differs from its queued text](https://github.com/nedsnodes/nedsnodes/issues/4425), closed, is about a delivery whose form differs from its queued text.

Here, a dequeue claims a record that belongs to a later dequeue.

## What to do

Keep a dequeue from claiming a record that a later dequeue delivers, both in `claim_delivery_record` and in the fallback's scan. One way is to scan only up to the next `dequeue`; it holds only if Claude Code always writes a dequeue's delivering record before the next `dequeue` (unverified). Check it first, by counting, in the transcripts under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/`, each dequeue whose delivering record comes after the next `dequeue`. The cases in `scripts/handoff-extract-conversation-test.py` on absorbed removals, such as "an absorbed removal and its attachment remove one of two equal messages", must still pass. Add a case with the sequence above: the reply must stay unread.
