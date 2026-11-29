---
issue: "[MD-placement guidance as symmetric pre-tool remind hooks on both runtimes (boss-directed design, build deferred)](https://github.com/nedsnodes/nedsnodes/issues/11)"
kind: design
---

# MD-placement guidance as symmetric pre-tool remind hooks on both runtimes (boss-directed design, build deferred)

## Context

Notes the user (called "the boss" in this issue's July text) requested were landing in arbitrary peer-local paths or not being written at all. The intake spot ruled on 2026-07-22 was `nc-queue/`, now `nn-queue/` (verbatim unreviewed drops, 90-day TTL, dispersal when the note was first walked with the user — rule of record: the founding plan's section "Project organization", `git show 22a2be1:docs/cross-project/nedschorus-founding-plan.md`; the plan was retired from main in commit 7e172e8c3); today `nn-queue/` takes no new notes, and a new requested note waits in `docs/drafts/`, as `nn-queue/README.md` says. The remaining question was how agents get *taught* the placement rule mechanically.

## Boss-directed design (2026-07-22, build deferred to a later boss pick)

- **Mechanism: a pre-tool hook on MD writes, symmetric across Claude Code and Codex.** Claude side: a PreToolUse hook on Write/Edit of `*.md` outside the approved homes. Codex side: the same shape — Codex supports PreToolUse hooks and the old fleet, the agents of the earlier `nedlern/nedlern` repository, already runs them (`features.hooks=true`, worktree-guard precedent, observed live 2026-07-22). The instruction-file route (an AGENTS.md/template line) was considered and rejected by the boss in favor of the hook.
- **Strength: remind, not block** — MD creation is overwhelmingly legitimate (handoffs, drafts, staging files), so a block would be a false-positive machine; the hook surfaces the approved-homes list, asks the agent to place deliberately, and proceeds.
- **Single-source path list:** the approved homes live in one conf file every hook reads. For nedsnodes the approved homes are the "Where things live" table in `docs/nedsnodes-wiki/nedsnodes-founding-principles-actors-and-repository-layout.md`, which was the charter README until 2026-11-16; the founding plan's separate check-in-time hygiene check is not built: the main-gatekeeper's design, `nn-systems/main-gatekeeper/main-gatekeeper.system.design.md`, defers its naming-hygiene check.
- **Known limit, accepted:** a write-hook cannot catch a note that was never written; the founding plan's rule that a note request is complete only when the file exists was to cover that failure mode, and no program checks it.

## Trigger to build

Boss pick. During the founding window the deployment surface is the hook points of that older `nedlern/nedlern` system (its code is under that repository's 2026-07-14 halt, so the pick is doubly the boss's); post-boot, the NN-side equivalent would be specified fresh if evidence demands it. Evidence that should prompt the pick: a boss-requested note going astray despite the queue rule being in place.

## Retargeted 2026-09-11, user-approved: the PreToolUse design is withdrawn, and split in two

**The layer was wrong.** All three existing write guards (`.claude/guard-hooks/instruction-file-guard.py`, `session-location-write-guard.py`, `backup-and-snapshot-write-guard.py`) match `Edit|Write|NotebookEdit`. A shell write passes through every one of them, and two of the three say so in their own docstrings. Seats are instructed to prefer the shell, so a remind hook built the same way would watch the tools agents are told not to use.

Demonstrated live, 2026-09-11: the user asked the cold-read-research seat to repair an Obsidian vault, which meant writing inside the reference checkout — exactly what `session-location-write-guard.py` refuses — and nothing stopped it, because the writes went through the shell. The user's instruction is what authorised that, not the guard.

**And the rule this would check does not exist.** The 2026-09-10 placement-rule enforcement survey (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/2026-09-10-placement-rule-enforcement-survey/RESULT.md`) found the homes tables stated twice and drifted, naming three homes absent from the worktree, omitting six directories that exist, and asserting three mechanisms nobody built. Consolidating the tables makes the rule single, not complete or correct. The user's sharper objection, which settled it: a watcher is only reasonable "if we know exactly which files are supposed to go to exactly which places and when, which I don't know if we do." The "and when" is lifecycle — draft to queue to home to archive — which no table can express.

### Half one, buildable now and needing no rule

A Stop-hook delta report that **reports and never judges**, reusing the proven code in `nn-systems/cold-read/cold-read-cell-common.py`: `working_tree_state()` (git status --porcelain --untracked-files=all), `stray_writes_since()` (the delta, subtracting the run's expected output), and `report_stray_writes()` (never raises, and says loudly when the check could not run, because a failure to look is not a clean result). That module has run on every cold-read cell since August. It exists because on 2026-08-21 a reviewer agent wrote a 25,170-byte file into the worktree root and the only notice anyone got was the agent confessing in its own report.

Known limit to state in the code rather than discover later: `git status --porcelain --untracked-files=all` does not list gitignored paths, which that module's docstring recorded at [lines 37-38](https://github.com/nedsnodes/nedsnodes/blob/d9bd94c9406d6baeec3aefe9bc04d13f5351654f/scripts/cold-read-cell-common.py#L37-L38) before it moved to `nn-systems/cold-read/`. A file misplaced into `docs/walk/` stays invisible.

Use plain stdout, not a block decision — see GHI [checkout-freshness catch-up's block decision overwrites the answer of a claude -p subprocess whose output a program reads](https://github.com/nedsnodes/nedsnodes/issues/334), where this repository's other Stop hook's block consumed a subagent's answer. The half against a block still holds. The half for plain stdout does not work: `flush_hook_output()` in `scripts/checkout-freshness-catch-up.py` records that a Stop hook's plain stdout reaches neither the user nor the agent, and the [Claude Code hooks reference](https://code.claude.com/docs/en/hooks) does not list Stop among the events whose plain stdout reaches the agent. What carries the report instead is in "Deferred-decisions".

### Half two, the missing precondition, user-directed

The user directed the rule built anyway, minimally: "It can be minimal to start, just the obvious cases." The framing that makes it tractable is **shape, not meaning** — whether a path matches the pattern its directory requires is decidable by code; whether a document is standing knowledge is not. Lifecycle is explicitly out of scope for version one.

Four obvious cases proposed to him and **not yet corrected by him**: the repository root accepts only a known list of files (the 2026-08-21 incident); `docs/issues/` accepts only `<number>-<slug>.md` plus its queue and archived subdirectories; `scripts/` accepts code, so a Markdown file there is reported; and every directory under `docs/` must have a row in the single homes table. The second case must also accept a filed design, which the file-naming page, `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md`, puts in `docs/issues/` as `<issue number>-<multi-part-name>.<kind>.design.md`.

The fourth is the valuable one, because it gives the homes table its **first consumer**. Both copies the survey found are prose nothing reads, which is why they drifted unnoticed. It depends on the table consolidation landing first: today the homes table is stated in the "Where things live" section of `docs/nedsnodes-wiki/nedsnodes-founding-principles-actors-and-repository-layout.md` and again in the "Project organization" section of `docs/nedsnodes-wiki/nedsnodes-ai-native-software-development-objective.md`. On 2026-09-30 the user approved a placing step for draft-md that waits until GHI 11, this document's issue, has consolidated a third statement, the file-naming page's table of homes (walk-minutes `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/ghi-md-reconciliation-disagreements-2026-09-30-minutes.md`, item 6; `docs/issues/142-draft-md-skill.tool.design.md` records it). The survey counted only the first two of these three.

## Deferred-decisions

- Where the Stop hook gets its baseline `working_tree_state()` and what it subtracts as expected output, such as a snapshot written per agent-session at SessionStart and refreshed at each Stop, to be set when Half one is built.
- Which of Claude Code and Codex get the Stop hook, where it is registered, which channel carries its report, in place of the plain stdout that reaches nobody, without changing a `claude -p` answer, and what the agent does with the paths it reports, to be set when Half one is built.
- Which program checks Half two's rules (the Stop hook, a pull request check or a git hook) and what each rule's failure does, to be set when Half two is built.
- Where the repository root's known list of files lives and who keeps it, to be set when Half two is built.
- Whether Half two waits until the user has corrected the four cases, and what `scripts/` accepts besides code, to be set when Half two is built.
- Which page keeps the homes, what the other two statements become, and whether the consolidation is part of Half two or a separate change before it, to be set when the homes tables are consolidated.
- Whether the homes are held as data, from which the table is generated, or the check reads the table in a fixed row format, to be set when Half two is built.
- Whether the check of the homes table also fails on a row that names a directory or a mechanism that does not exist, the drift the 2026-09-10 survey found by hand.
- Whether the check of the homes table fails when it finds no homes table or more than one, so that it cannot run before the consolidation lands.

Supersedes nedlern/nedlern#2159 (filed there first, moved here 2026-07-22 by boss direction: NN-related GHIs live on the NN repo).

Session: c3a1c7c5-9dd9-4d3f-9a92-602b37fff592 (new-vp)
