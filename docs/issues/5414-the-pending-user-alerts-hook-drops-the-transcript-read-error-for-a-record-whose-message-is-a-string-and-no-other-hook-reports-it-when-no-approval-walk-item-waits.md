---
issue: "[The pending-user-alerts hook drops the transcript read error for a record whose message is a string, and no other hook reports it when no approval-walk item waits](https://github.com/nedsnodes/nedsnodes/issues/5414)"
---

# The pending-user-alerts hook drops the transcript read error for a record whose message is a string, and no other hook reports it when no approval-walk item waits

## Reproduction

On main at [09e50fda6](https://github.com/nedsnodes/nedsnodes/commit/09e50fda6b6d27cc63179ae120383d25e9a6458b), write a transcript whose newest record is `{"type": "user", "turnOrigin": "human", "message": "hello"}`, so its `message` is a string, not an object. Close every approval-walk in the checkout. Then give the prompt `hello` to two UserPromptSubmit hooks:

- `nn-systems/skills/walk-me-through/walk-me-through-pending-user-alerts-claim-and-insert-as-approval-walk-items-user-prompt-submit-hook.py`, the pending-user-alerts hook;
- `nn-systems/skills/walk-me-through/walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py`, the short-answer hook.

Both hooks exit 0. When an alert is pending, the pending-user-alerts hook claims it, and its output does not name the read error. When no alert is pending, it prints nothing. The short-answer hook prints nothing either way. Whatever the case, neither hook's output mentions the transcript or the error.

[PR 5419](https://github.com/nedsnodes/nedsnodes/pull/5419), the open pull request that fixes this, has six cases in `nn-systems/skills/walk-me-through/tests/walk-me-through-pending-user-alerts-claim-and-insert-as-approval-walk-items-user-prompt-submit-hook-test.py`: the record above with an alert pending, and with none; a background-task notice, which does not count as typed; a failed read together with a failed claim; a line that is not UTF-8; and a transcript the hook may not open. They expect the read error in additionalContext alone, where "What to do" below says systemMessage too: the wiki page on tool-messages-to-agent keeps systemMessage for a fact when no agent turn follows. The outcome that closes this issue records which was built. Run against the hook on main, all six fail: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/MD-skills-2/task-595-string-message-scan/red-test-output-on-main-09e50fda6.txt` holds the output.

## What is wrong

`record_text` in the pending-user-alerts hook raises AttributeError for a record whose `message` is not an object. The hook's `output_for` catches it and decides who wrote the prompt from how it opens, as for any prompt it cannot match to a transcript record, and it reports the error nowhere. The comment on that `except` says the short-answer hook reports the error. For a short answer, such as `A`, or a bump, a prompt such as `bump item 4`, it does, whether or not an approval-walk is open: since [PR 5249](https://github.com/nedsnodes/nedsnodes/pull/5249), merged on 2026-11-28, it discards the prompt and names the error. For any other prompt it reports the error only while an approval-walk item waits: its `own_words_output` returns None when no approval-walk is open.

So for a prompt that is neither a short answer nor a bump, when no item waits, the pending-user-alerts hook decides who wrote the prompt from its opening alone, and nothing anyone reads records that the transcript could not be read.

## How often it happens

None of the 55,144 records that carry `turnOrigin`, in the 35,375 ned-box transcripts under `~/.claude/projects/` changed in the 30 days to 2026-11-27, has a `message` that is not an object. The scan is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/MD-skills-2/task-595-string-message-scan/transcript-turn-origin-record-message-type-count-last-30-days.py`, and its output is beside it. The fallback came in [PR 4525](https://github.com/nedsnodes/nedsnodes/pull/4525). Codex found this defect in round 2 of [PR 4555](https://github.com/nedsnodes/nedsnodes/pull/4555). Part 4 of item 20 of merge-lane-2's approval-walk, whose walk-document is `nedlern@ned-box:/home/nedlern/agents/merge-lane-2/docs/walk/merge-lane-2-maintenance-fix-agent-seat-brief-finding-grading-and-judged-main-findings-approval-walk-2026-11-25.md`, which the user approved on 2026-11-28, sent it to its author to reproduce.

## What to do

The cause is that the decision of who wrote the prompt and the fallback after a failed transcript read are written twice, once in each hook, and the pending-user-alerts hook's copy drops the error. Make one function in the pending-user-alerts hook, `typed_by_user_and_transcript_read_error`, that returns whether the user typed the prompt together with the read error or None. It catches OSError and ValueError while reading the transcript, and `record_text` raises ValueError for a `message` that is not an object. The short-answer hook calls that function instead of its own copy.

Whenever that function returns an error, the pending-user-alerts hook shows the error, with the transcript's path, to the user as a systemMessage and to the agent as additionalContext. It does so whether or not the prompt counts as typed, and whether or not it claimed an alert. When the hook has other output for the same prompt, the read error's sentence comes first in each field. A prompt that counts as typed still claims alerts. While an approval-walk item waits, or when the prompt is a short answer or a bump, both hooks show the error.

## Outcome

Fixed by [PR 6387, Pending-user-alerts hook reports a transcript read error it falls back from, on every prompt](https://github.com/nedsnodes/nedsnodes/pull/6387), merged on 2026-12-02, which replaced PR 5419. Its follow-up, [PR 6420, Pending-user-alerts hook: one remedy per read error, claim lines first, quoted paths, and names that say what they hold](https://github.com/nedsnodes/nedsnodes/pull/6420), merged the same day. It gives each kind of read error its own remedy, and it looks the transcript up with `os.stat`, so that a directory the hook may not enter is reported rather than taken as no transcript. The function is named `prompt_typed_by_user_and_transcript_read_error`, and the short-answer hook calls it.

What was built departs from "What to do" in three ways:
- The read error goes to the agent in additionalContext only, not to the user as a systemMessage, because the wiki page on tool-messages-to-agent keeps systemMessage for a fact when no agent turn follows.
- `record_text` still raises AttributeError for a `message` that is not an object, and the function catches AttributeError along with OSError and ValueError.
- The read error comes after the claim's lines, not first. When many alerts are claimed, the error can fall outside Claude Code's 2,000-character preview. [GHI 6590, Follow-ups of PR 6420](https://github.com/nedsnodes/nedsnodes/issues/6590) holds that finding, which asks for a one-line summary of each failure before the alert details.
