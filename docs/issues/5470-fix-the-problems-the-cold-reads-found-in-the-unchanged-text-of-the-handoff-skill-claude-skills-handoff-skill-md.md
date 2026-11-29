---
issue: "[Fix the problems the cold reads found in the unchanged text of the handoff skill, `.claude/skills/handoff/SKILL.md`](https://github.com/nedsnodes/nedsnodes/issues/5470)"
---

# Fix the problems the cold reads found in the unchanged text of the handoff skill, `.claude/skills/handoff/SKILL.md`

## What this is

The /handoff skill, `.claude/skills/handoff/SKILL.md`, tells an agent-session how to write its session-handoff when it is about to be replaced. Pull request [#5390](https://github.com/nedsnodes/nedsnodes/pull/5390) changes the trigger sentences in the skill's description and one sentence of the skill's body, so that both name hashtags. That pull request also names, with the hashtag `#handoff_now#`, the instruction that tells an agent-session to run the /handoff skill now, which the threshold-hook `scripts/handoff-context-threshold-hook.py` and the restart program `nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py` print; the findings quote the skill as that pull request leaves it. That pull request's cold-read-full-run of 2026-11-28 found 16 groups of real problems in text the pull request does not change. Under step 8 of the /cold-read skill such problems are deferred, not declined; the skill has no open questions and no section headed `Deferred-decisions` to hold them, so this GHI holds them.

## Why

Below, "the writer" is `nn-systems/handoff/handoff-write-and-check-supervisor.py`, the program step 3 of the skill runs to write and check the session-handoff. Each group names a case in which an agent following the skill cannot tell what to do, or in which the skill and the handoff-system's code or design disagree. A handoff that goes wrong loses the work in flight or leaves the successor without its first action, and nobody may notice until the successor starts.

## Where the findings are

In the log-store on ned-box:

- The cold-read-record `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-handoff-2026-11-28/`. Its reports quote the sentence each finding is about, and its `cold-read-triage.md` gives each finding's disposition. The prefixes below name its reports: CH `claude-hunt-deep.md`, C2 `claude-hunt-second-strongest-model.md`, XH `codex-hunt-deep.md`, X2 `codex-hunt-second-strongest-model.md`, AG `agy-hunt-gemini-4-neon-high.md`, XT `codex-terminology-deep.md`, CT `claude-terminology-deep.md`, Q4 `question-4-what-should-be-code-answer.md`.
- The cold-read-fast-read of pull request 5390's new entry for the get-ready-notice in `nn-systems/handoff/handoff-system-glossary.md`, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/handoff-system-glossary-2026-11-28/`, cited below as GN.
- The list of deferred findings, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/reboot-test/hashtag-prs-full-run-triage-2026-11-28/hashtag-prs-deferred-5390.md`, which the groups below follow.

## The findings, by topic

1. **Running work before the handoff.** The first paragraph asks the user only about a running subagent. It says nothing of a background Bash task, a Workflow run or a detached job, which the handoff also stops. With several subagents running, "it" picks none of them (CH 9, C2 5, XH 8, 9, 11, AG 4).
2. **"how long it has been running"** names no source for the duration (CH 6, C2 6, XH 10, AG 5; Q4 3 proposes that the writer print it).
3. **The "wait" answer** has no end, no rule for resuming the handoff afterwards, and no rule for a `#handoff_now#` that arrives during the wait (CH 7, C2 7, XH 12, X2 2, AG 6).
4. **Chat or approval-walk.** The skill does not say whether the wait-or-hand-off question is asked in chat or in an approval-walk, which CLAUDE.md requires for every question to the user (CH 8, AG 7).
5. **An unset `CLAUDE_CODE_TASK_LIST_ID`.** Without it the task list does not reach the successor, but step 2 still leaves out what a task holds (CH 11, C2 9, XH 16, 29, X2 3, AG 10).
6. **An idle handoff.** When the user waits on nothing and no task is open, step 2 allows nothing to be written, and the writer refuses an empty next-step file (CH 12, C2 13, XH 27, X2 4, AG 12).
7. **Detached jobs.** Step 2 says to write "running work that must be restarted now …, such as a detached `claude -p` job, with its command". Line 45 of `nn-systems/handoff/handoff.system.design.md` says instead that a detached job survives the reincarnate-seat, and that the next step names it with its session id and output path. "no record shows" can also be read as leaving out work that step 1 put in a task (CH 14, C2 14, XH 30, 31, 32, AG 13, XT 9, CT 4).
8. **What step 2 leaves out.** "Leave out … what this agent-session did" drops work that nothing else records, and step 2's two lists of what holds the left-out material differ (CH 16, C2 16, XH 37, X2 5, AG 16).
9. **"SendMessage references to other agent-seats"** is undefined, and leaving them out may drop a pointer the successor needs (CH 17, C2 17, XH 38, X2 6, AG 17, XT 10, CT 8).
10. **Step 4's refusals.** "If it refuses, fix what it names and rerun" has no limit on attempts and no case for a refusal the agent cannot fix, such as the choice between `--agent` and `--claim`. Exit code 2 means both `VERDICT: nothing written` and the verdict that the writer could not tell (CH 20, C2 20, XH 42, 52, 53, X2 8, AG 20, 21, XT 12, CT 9; Q4 5 proposes one exit code per verdict).
11. **Step 4's outcomes.** "keep working" leaves a session-handoff that goes stale. "stop and wait" has no end when no handoff-supervisor takes over. The writer publishes the file before it prints its reports, so a handoff-supervisor can end the session before the agent reads a "name them by hand" line. A roster entry can be too thin to restart its work from (CH 21, C2 19, XH 34, 46, 47, 48, 50, 51, AG 19, 22).
12. **`--ask-user-before-restart`.** Step 3 says to add the flag when the user wants to be asked before his successor starts, but the restart program's line tells the agent-session to write its session-handoff without the flag. The skill also does not say what the flag does when nobody watches the terminal (XH 43, 44, 45).
13. **The description.** "the handoff-system supplies the rest; you write its first action and anything open it cannot see" has pronouns whose nouns are unclear, and promises a successor that an agent-session with no handoff-supervisor does not get (CH 4, C2 4, XH 6, 7, AG 3, CT 5).
14. **Work code could do instead of the skill.** The writer lists this agent-seat's worktrees, branches and pull requests that no task names (Q4 1). It refuses a handoff while the handoff-deferral lasts, unless `--user-asked` is given (Q4 2). A check-only mode lists the running subagents with their run times (Q4 3). It checks the next-step file's task ids, walk names and paths (Q4 4). It gives each verdict its own exit code (Q4 5). It checks for running work when the agent runs /handoff before the reincarnation threshold, as the get-ready-notice allows (GN Q4.3).
15. **Naming an approval-walk.** The handoff-supervisor matches the walk-minutes' file stem, not the walk's title. A walk that is not the first action, or a question left in a closed walk, reaches the successor nowhere (C2 10, XH 20, 28).
16. **The shell's directory.** Steps 2 and 3 depend on it. From a topic-worktree, step 3 runs that branch's copy of the writer, and an agent-session with no handoff-supervisor takes its agent-seat name from the directory. Leftover next-step files are never cleaned up (C2 12, XH 24).

## Other GHIs on the same code

Group 14 changes `nn-systems/handoff/handoff-write-and-check-supervisor.py`, which these GHIs already plan to change. Build on them rather than adding a second checker:

- GHI [One shared reader of a transcript's subagent start, resume and finish events](https://github.com/nedsnodes/nedsnodes/issues/3546) designs the one reader of running subagents for the writer and for `scripts/handoff-context-threshold-hook.py`. The check-only mode and the early-/handoff check of group 14 use that reader.
- GHI [Move mechanical agent chores into programs and hooks](https://github.com/nedsnodes/nedsnodes/issues/1036), its chore 3, moves step 2's naming of the next-step file into the writer, which group 16 also touches.
- GHI [The session-handoff writer misses background tasks started before the handoff-deferral](https://github.com/nedsnodes/nedsnodes/issues/3096) covers background tasks the writer misses, and its reports printed only after it writes, which groups 1 and 11 also touch.
- GHI [A session-handoff's next step carries forward a step that a later ruling or skill change removed](https://github.com/nedsnodes/nedsnodes/issues/2412) designs the writer's check of the next-step text, which group 14's check of task ids, walk names and paths extends.
- GHI [The handoff-system design's statements have drifted from the code](https://github.com/nedsnodes/nedsnodes/issues/4058) holds the deferred findings on `nn-systems/handoff/handoff.system.design.md`. Read GHI 4058 before settling group 7, which compares the skill with that design.

## Deferred-decisions

- The cold-read-fast-read of this GHI-MD of 2026-11-28, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/5470-fix-the-problems-the-cold-reads-found-in-the-unchanged-text-of-the-handoff-skill-claude-skills-handoff-skill-md-2026-11-28/`, its findings Q2.4, Q3.2, Q3.3 and Q4.1 to Q4.11: more that code could do in the groups above, one finding group 7 left out (XT 4, Q4.2), and the order of the steps in the next action.

## Next action

Changing what the skill or the writer does needs the user's approval. The agent-seat that takes this GHI waits until pull request 5390 has merged or closed. It then rereads each finding against the skill as main has it, and drops those main has settled. It puts the rest to the user in one approval-walk, its items grouped by the topics above. That walk includes the three proposals of group 14 no other GHI plans, Q4 1, Q4 2 and Q4 5. The other proposals of group 14 go into the GHI-MD of the GHI above that plans their code, with edit-GHI, and not into the walk.

The agent-seat makes every approved change to the skill in one pull request, and builds the approved proposals of group 14 in a pull request of its own. It then records the user's rulings in this GHI-MD with edit-GHI, the declined findings with them, and closes this GHI with close-GHI. When main has already settled every finding, or the user approves none, it records that outcome and closes this GHI the same way.
