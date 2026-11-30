---
issue: "[Walk short-answer hook says the user answered without checking who wrote the prompt](https://github.com/nedsnodes/nedsnodes/issues/4494)"
---

# Walk short-answer hook says the user answered without checking who wrote the prompt

## Reproduction

The hook `nn-systems/skills/walk-me-through/walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py` turns a short answer to an approval-walk item, such as `a`, into instructions for the agent.

On main at commit dc70497da1d8, give the hook the prompt `a` while item 4 of 9 of an approval-walk waits, with a transcript whose newest record has `"turnOrigin": "peer"`, which marks a message from another agent-seat. The hook exits 0, and its context includes these two lines:

`[rule walk-me-through-short-answer-expanded-into-instructions] The user answered "a" to item 4 of 9 of approval-walk reboot-test-older-open-items-2026-10-15.`

`A means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out). Do what the recommendation says.`

The hook on main never reads `turnOrigin`, so every opening line that says "The user answered" is written without knowing who wrote the prompt. The same happens when the walk-minutes cannot be read: the hook then uses `WALK_UNKNOWN_OPENING_LINE`, at line 310, from `context_for`, at line 1742, and still says the user answered.

The two probes and the output of the second are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/claude-reviews/pr4438-1cb11d1e3a18b420cacfa6f9c303f7400aff8a60-2/`, as `main-hook-peer-short-answer-probe.py`, `main-hook-unreadable-files-probe.py` and `main-hook-unreadable-files-probe-output.txt`. They name scratch paths that no longer exist, so a rerun must first point them at a checkout.

## Why it matters

If another agent-seat's message were exactly `a`, the receiving agent would be told that the user approved the waiting item, and could make the change as if the user had approved it.

## How likely it is

No occurrence is known. In the 3,000 newest transcripts under `~/.claude/projects` on ned-box, none of the 826 records marked as peer messages was a bare short answer. The Mac's transcripts were not scanned.

## How it was found

The review of [Walk answer hook shows the approved #new sentence while an item waits](https://github.com/nedsnodes/nedsnodes/pull/4438) found it. That pull request does not cause it, and adds an author check only for the one line it adds.

## Options

1. When the prompt's author is not the user, or cannot be read, the hook records nothing and tells the agent to act on none of the answer.
2. Do nothing, because the case has not happened, and close this GitHub issue as not planned.

## Next action

The agent-seat reboot-test wrote these opening lines, in [walk-me-through: answer letters A, AO, Aa, D, Z, R, E, O, O2 and O3, a hook that expands each answer, and a program that fast-reads an answered item's texts and records the answer](https://github.com/nedsnodes/nedsnodes/pull/1867) and [Every registered hook's message for a rule starts with its rule ID, and a weekly job reports the rules never seen](https://github.com/nedsnodes/nedsnodes/pull/3792), so it decides this GitHub issue. On the Mac, search `~/.claude/projects/` for peer records whose text is a bare short answer. If one exists, take option 1. If none does, take option 2.

## Outcome

The hook no longer says the user answered when the transcript shows that someone else wrote the prompt. [Walk short-answer hook expands a short answer only when the user typed the prompt](https://github.com/nedsnodes/nedsnodes/pull/5249) takes option 1, with the limit named below. It merged on 2026-11-28 as `c8cb98cded729828035b1fbe7e14de5ce57b67c0`, and GitHub's closed event for this GitHub issue names that pull request as the closer.

On main, `output_for` in the hook now checks who wrote the prompt before it expands a short answer or a bump:

- In a session no user attends, or when the prompt's transcript record has a `turnOrigin` other than `human`, the hook prints nothing. That covers this GitHub issue's reproduction. Option 1 would also have told the agent to act on none of the answer; no such message is given here.
- When the transcript cannot be read, the hook tells the agent to record nothing and act on none of the prompt, under the rule `walk-me-through-short-answer-discarded-because-prompt-author-unknown`.
- Limit: when the hook finds no record of the prompt yet, it goes by how the prompt opens, so a bare `a` still counts as typed by the user.

The next action above was not followed as written. No record was found that the search of the Mac's `~/.claude/projects/` was run: `scripts/log-store-past-discussions-regex-search-newest-first.py '\b4494\b' --kind session-dialogs --seat reboot-test --since 2026-11-22` gave four hits, none about that search. On 2026-11-24 reboot-test dispatched a subagent to fix the hook, whose task named no option (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/session-dialogs/ned-box/-home-nedlern-agents-reboot-test/6387109a-23ea-4b4a-935d-4ae73c1fd814-dialog-complete.md`, line 513). The pull request's description says why the fix was still needed: every one of 1,476 peer messages on ned-box was wrapped, so none parses as a short answer, but bare short answers do come from `sdk` and `scheduled` prompts, and a headless `claude -p "a"` was told "The user answered". It says no answer was found wrongly recorded as the user's in reboot-test's walk-minutes, though 49 of their 145 answers record no words and could not be matched. This GitHub issue left the choice to reboot-test, and no ruling of the user's on it was found: the same program with `--kind walk --since 2026-11-20`, and with `--kind user-messages --since 2026-11-20` and the pattern `4494|who wrote the prompt|short.answer hook`, gave no hits.

## Work left elsewhere

The reviewers' findings on that pull request are handled in the open pull request [Short-answer hook: match a prompt to its own record by prompt id, say when its author is unconfirmed, and keep its discard instructions in view](https://github.com/nedsnodes/nedsnodes/pull/5495). For a prompt with no record yet, it still expands the answer and adds a line saying that the author is unconfirmed. Its finding 8 asks for more, that such an approval not be acted on. That waits for the user, as the item "The short-answer hook keeps acting on an answer whose author it cannot yet confirm, and says so" of approval-walk `reboot-test-open-items-approval-walk-2026-11-26`, which he had not answered at 2026-11-29 03:05Z. That item concerns the limit above, has its own next action and does not need this GitHub issue open.
