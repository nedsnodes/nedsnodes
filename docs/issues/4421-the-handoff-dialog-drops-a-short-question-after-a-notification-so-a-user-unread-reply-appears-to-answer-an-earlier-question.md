---
issue: "[The handoff dialog drops a short question after a notification, so a user's unread reply appears to answer an earlier question](https://github.com/nedsnodes/nedsnodes/issues/4421)"
---

# The handoff dialog drops a short question after a notification, so a user's unread reply appears to answer an earlier question

## Reproduction

The program is `scripts/handoff-extract-conversation.py`, at main commit 4274d142d. Its function `read_dialog_turns` builds the dialog a successor agent-session reads. Given a transcript with these records, in order, it keeps the long question and drops the short one, and the function `claude_code_session_transcript_queued_user_messages_never_read_by_agent` returns `["A"]`:

1. A user record `start`.
2. An assistant record holding a long question that ends `Approve item 1?`.
3. A user record `<task-notification>done</task-notification>`.
4. An assistant record `Tests passed. Approve the change?`.
5. A queue operation `enqueue` with the content `A`.

The successor sees the unread reply `A` directly after `Approve item 1?`, although the user typed it after `Tests passed. Approve the change?`. The successor can then take `A` as approval of item 1.

## What goes wrong

`read_dialog_turns` treats a short agent message right after a notification as an acknowledgement and drops it. It reads no queue operations, so it cannot see that an unread reply followed that message.

## How often it has happened

No real case is known. A read-only search on 2026-11-23 of the 9 ned-box transcripts with unread messages, by the reviewer of [PR 4415, handoff-extract-conversation: tie each queued message's delivery records together and keep a short question an unread reply answers](https://github.com/nedsnodes/nedsnodes/pull/4415), found 0 cases.

## What to do

Build on PR 4415 once it merges, because it changes how the tail keeps a short final question. Keep the last agent message before an unread user reply, even when it is short and comes right after a notification, so that the reply stays next to the message it answers. Add a test with the record sequence above that expects `Tests passed. Approve the change?` in the dialog.

## Outcome

Fixed by commit 95d879227 in [PR 5567, Codex batch three: 10 reproduced fixes](https://github.com/nedsnodes/nedsnodes/pull/5567), merged on 2026-11-29 as 247627052e57. The handoff now reads the queue before the dialog and passes the lines of the unread replies to `read_dialog_turns`, which keeps the short agent message that an unread reply follows.

The record sequence above was run on ned-box on 2026-11-29. On main at 603d9effe, just before that merge, the dialog ended at `Approve item 1?`. On main at a77532633, after it, the dialog holds `Tests passed. Approve the change?` after `Approve item 1?`, and the handoff the whole program writes shows `A` after it, under the heading for a message queued before the handoff and never read. The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/ghi-4421-short-question-kept-repro/repro.py`; run it as `python3 repro.py <checkout>`. The test `the unread reply keeps the short question it followed, while earlier acknowledgements stay out` in `scripts/handoff-extract-conversation-test.py` covers the case, and passes on main at a77532633.
