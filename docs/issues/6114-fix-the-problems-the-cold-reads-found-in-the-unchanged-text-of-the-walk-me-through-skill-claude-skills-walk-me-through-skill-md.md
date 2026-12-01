---
issue: "[Fix the problems the cold reads found in the unchanged text of the walk-me-through skill, `.claude/skills/walk-me-through/SKILL.md`](https://github.com/nedsnodes/nedsnodes/issues/6114)"
---

# Fix the problems the cold reads found in the unchanged text of the walk-me-through skill, `.claude/skills/walk-me-through/SKILL.md`

## What this is

The /walk-me-through skill, `.claude/skills/walk-me-through/SKILL.md`, tells an agent how to run an approval-walk. Draft pull request [Rename the glossary's ready to work-ready-to-start, in the glossary and in the texts and program messages that use it](https://github.com/nedsnodes/nedsnodes/pull/6108) changes two sentences of the skill's section "Each item": the one that says which approved work to start in the same turn, and the one that says what becomes a task instead. Its cold-read-fast-read of 2026-11-30 and its cold-read-full-run of 2026-12-01 raised several hundred findings about text that pull request does not change. Under step 8 of the /cold-read skill such findings are deferred, not declined. The skill has no open questions and no section headed `Deferred-decisions` to hold them, so this GHI holds them.

## Why

Every agent-seat that asks the user to decide something runs this skill, so each place where the skill contradicts itself, names something it never defines, or leaves a case open is a place where an agent can show the user a wrong item, record a wrong answer, or start work the user did not approve.

## Where the findings are

In the log-store on ned-box:

- The cold-read-full-run's cold-read-record, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-walk-me-through-2026-12-01/`. Its reports quote the frozen-copy of the skill at commit `d5f21b168`, and its `cold-read-triage.md` gives each finding's disposition on a line of its own. Findings come from `agy-hunt-gemini-4-neon-high.md` (65), `claude-hunt-deep.md` (68), `claude-hunt-second-strongest-model.md` (73), `codex-hunt-deep.md` (127), `codex-hunt-second-strongest-model.md` (18), `claude-terminology-deep.md` (39), `codex-terminology-deep.md` (56) and `question-4-what-should-be-code-answer.md` (15). Many findings repeat one another across reports.
- The cold-read-fast-read's cold-read-record, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-walk-me-through-2026-11-30/`, whose `cold-read-fast-read.md` holds findings about unchanged text, and two words, "fast read" and "check step", whose meaning a fresh reader guessed wrong from the word alone; this GHI holds both words as findings.

The list of what this GHI holds is the lines of the full run's `cold-read-triage.md` that say "deferred" to this GHI; that file covers the findings of both records. It records a few findings as already recorded instead: the ones GHI [Move approval-walk bookkeeping from the walk-me-through skill into the walk check program](https://github.com/nedsnodes/nedsnodes/issues/3896) already lists among its proposals. They are not part of this GHI, unless GHI 3896 is closed without building them; then they return to this GHI's list.

## Examples

Each was checked against the skill on main on 2026-12-01:

- The skill's section "Each item" lists the answers "A, AO, Aa, D, Z, O2 or O3", but says nowhere what O2 and O3 do, and neither the project glossary nor the skills glossary has an entry for them (`codex-terminology-deep.md` 25; fast read Q2.3).
- The summary item is said to ask for no decision ("An item that asks for no decision, the summary item included"), while the section "Advisor" has a step headed "Before the final item asks for approval" (`codex-terminology-deep.md` 16; fast read Q3.3).
- One sentence limits a message to the item and one of three kinds of line. Other sentences require more lines in a message: the line saying what work was started, the line saying a start failed, and the line saying an advisor call failed. Another sentence allows past events only when they change what the user is deciding (`claude-hunt-deep.md` 34 and 42, `agy-hunt-gemini-4-neon-high.md` 35, `codex-hunt-deep.md` 34; fast read Q2.2).
- "the goals-and-philosophy page" has no path, and no glossary defines the phrase (`claude-terminology-deep.md` 39; fast read Q2.5).

## The work

1. Once pull request 6108 has merged or closed, sort the findings this GHI holds into distinct defects against the skill as main then has it, drop each one main has settled since, and drop each one about text that GHI 3896's proposals would remove, unless GHI 3896 has been closed without building them. Write the list of defects, each with the findings it covers, in a supporting document beside this GHI-MD, whose file name begins with this GHI's number so that the ghi-write-tool links it from the issue.
2. Make every obvious-error-fix, as the project glossary defines it, together in one pull request, which also carries the supporting document of work item 1. A defect you are unsure is an obvious-error goes to work item 3 instead.
3. Bring the user every other defect, each with a proposed change, and each program the Question 4 findings propose that GHI 3896 does not hold, in one approval-walk. Once the pull request of work item 2 has merged, carry out the changes he approves to the skill in one pull request cut from main, and build each program he approves in a pull request of its own, which also carries any change to the skill that program needs. Record his rulings in this GHI-MD with edit-GHI. Close this GHI with close-GHI once those pull requests have merged.

## Next action

The agent-seat agent-instructions-editor, which makes changes to the files the instruction-file guard protects, does work item 1 once pull request 6108 has merged or closed, then work items 2 and 3.
