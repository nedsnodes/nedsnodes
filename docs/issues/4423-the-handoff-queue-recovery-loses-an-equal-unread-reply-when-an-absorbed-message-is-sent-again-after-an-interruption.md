---
issue: "[The handoff's queue recovery loses an equal unread reply when an absorbed message is sent again after an interruption](https://github.com/nedsnodes/nedsnodes/issues/4423)"
---

# The handoff's queue recovery loses an equal unread reply when an absorbed message is sent again after an interruption

## Reproduction

The program is `scripts/handoff-extract-conversation.py`, at main commit 4274d142d. Its function `claude_code_session_transcript_queued_user_messages_never_read_by_agent` tells a successor agent-session which messages the user queued that the agent never read. Given a transcript with these records, in order, it returns an empty list, so the second `A` is lost:

1. A queue operation `enqueue` with the content `A`.
2. A queue operation `enqueue` with the content `A`.
3. A queue operation `remove` with the content `A`.
4. An attachment record of type `queued_command` with the prompt `A`.
5. A user record `[Request interrupted by user]`.
6. A queue operation `dequeue`.
7. A user record `A`.
8. An assistant record.

The user typed `A` twice and the agent was shown it once, sent again after the interruption, so the correct result is `["A"]`.

## What goes wrong

An absorbed message is a queued message Claude Code delivers during a turn, as a `queued_command` attachment. Claude Code can then send the same message again as a user prompt after an interruption. `read_dialog_turns` in the same program already treats that second record as a resend. The function does not. [PR 4415, handoff-extract-conversation: tie each queued message's delivery records together and keep a short question an unread reply answers](https://github.com/nedsnodes/nedsnodes/pull/4415), merged on 2026-11-24, makes a removal with the reason `absorbed_mid_turn` and its attachment one delivery, but the resend's dequeue still takes the second `A`. Run again on main at 873a019ab on 2026-11-29, with that reason on the removal and without it, the sequence still returns an empty list.

The loss is the same when a record that is not dialog stands between the interruption and the resend: a harness reminder, or an assistant record that holds only a tool call. Both return an empty list on main at 873a019ab. Codex reported this as finding 709ea2a69608 in the review of [PR 5567, Codex batch three: 13 reproduced fixes for GHIs 1206, 4421, 4423, 1043 and 2476](https://github.com/nedsnodes/nedsnodes/pull/5567), [review 6101712657](https://github.com/nedsnodes/nedsnodes/pull/5567#pullrequestreview-6101712657), because the fix in that pull request, commit 5ad6c1675, looks only at adjacent records. The script for all these runs is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/backup-health-run-log-status-unreadable-and-handoff-queue-resend-repro/handoff-queue-resend-repro.py`; on ned-box, run `python3 /home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/backup-health-run-log-status-unreadable-and-handoff-queue-resend-repro/handoff-queue-resend-repro.py <checkout>`. Without the reason on the removal, the second `A` is lost even when the sequence ends at the attachment and an assistant record, with no interruption, because the removal and the attachment each take away one copy; with the reason, that shorter sequence returns `["A"]`.

## How often it has happened

No real case is known. A read-only search on 2026-11-23 of the 21,530 ned-box transcripts with queue records, by the reviewer of [PR 4415, handoff-extract-conversation: tie each queued message's delivery records together and keep a short question an unread reply answers](https://github.com/nedsnodes/nedsnodes/pull/4415), found equal copies pending at only 2 removals that delivered a message, and both were messages from another sender, not a user's reply. The Claude reviewer of PR 5567 ran its fix over 27,680 real transcripts with queue records, ned-box's and the copies of the Mac's, and it found no resend to leave out ([review 6101546311](https://github.com/nedsnodes/nedsnodes/pull/5567#pullrequestreview-6101546311)).

## What to do

Apply the resend rule of `read_dialog_turns` to this function, so that a user record equal to an absorbed message, after an interruption and with no dialog between them, takes no second copy, and neither does the `dequeue` before it. Add a test with the record sequence above, with the reason `absorbed_mid_turn` on the removal, that expects `["A"]`, and one each with a harness reminder and with a tool-only assistant record between the interruption and the `dequeue`, as the script has them. Because no real case is known, a smaller fix that names this case as not handled in the function's docstring is also acceptable.
