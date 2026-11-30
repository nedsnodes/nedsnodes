---
issue: "[Handoff dialog: match a queued slash command typed without arguments to the record that delivers it](https://github.com/nedsnodes/nedsnodes/issues/4924)"
---

# handoff-extract-conversation: match a queued slash command typed without arguments to the record that delivers it

`scripts/handoff-extract-conversation.py` lists, in the conversation-tail a successor starts from, the user's queued messages that the agent never read. It works this out from the queue records of the agent-session's transcript: each `enqueue` adds a message, and each `dequeue` removes the message that the next user record shows.

## What is wrong

`typed_slash_command` turns a slash command's record back into the text the user typed, so that the dequeue can match it to the queued text. It returns nothing for a command typed without arguments, such as `/explain`, because it requires a non-empty `<command-args>` element. So no delivery record is matched to such a queued command, and the dequeue falls back to the oldest queued message from the user. When the user has also queued a reply that the agent has not read, that reply can be the one removed, and the conversation-tail then leaves it out as read.

PR [handoff-extract-conversation: a dequeue whose delivery shows no queued text takes the oldest message from that delivery's sender](https://github.com/nedsnodes/nedsnodes/pull/4861), not yet merged, narrows this fallback to the delivery's sender, and its review named this case as Codex finding 2a78c41b7ab1. The pull request leaves the matching alone, so the case remains.

## What to do

Make `typed_slash_command`, or the code that matches a dequeue's delivery to a queued text, match a human-typed command record without arguments to a queued text that is exactly the command's name, such as `/explain`, both where a `dequeue` takes it and where a delivered record removes a queued copy without one. `typed_slash_command` also decides which user turns `dialog_turn_from_record` keeps, so a change there must keep the dialog's turns as they are, or say why they change. Add a test in `scripts/handoff-extract-conversation-test.py` in which the user queues a reply and then `/explain`, and only the command is delivered: the reply must stay unread.

## Provisional additions (not yet vetted by the user)

### Task #90 of agent-seat helper2: PR 5712 follow-up: fix GHI 4924 (argumentless slash command delivery records) per merge-lane-2's follow-up request

Moved here from that agent-seat's task list at its session-handoff of 2026-11-30.

merge-lane-2 (2026-11-30) sent #follow_up_request pull request 5712, finding 1, fix-next: scripts/handoff-extract-conversation.py:536. When an unread reply opens with "Another Claude session sent a message:" and a later argumentless /explain is dequeued, the sender fallback drops the reply. Fix GHI 4924 (https://github.com/nedsnodes/nedsnodes/issues/4924): recognize the command name in argumentless delivery records before the sender fallback, and add a test case for this reply. Route: dispatch a fork subagent (isolation worktree, background) that runs `python3 scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py 5712 next-step` until it prints Done; afterwards run `... 5712 remove-topic-branches-and-worktrees`. Left for the successor because the handoff-threshold rule forbids new subagents. Related: task 43, retitling GHI 4924.
