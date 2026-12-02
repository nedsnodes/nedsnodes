---
issue: "[run-agent: one CLI to invoke a Claude or Codex agent headlessly from any caller (Python, shell, either runtime)](https://github.com/nedsnodes/nedsnodes/issues/41)"
kind: design
---

# run-agent: one CLI to invoke a Claude or Codex agent headlessly from any caller (Python, shell, either runtime)

## Problem

Cross-checking by a different agent-binary is a standing pattern (d-review's clarity matrix; the sparring pair, GHI [Dynamic agent-team model: sparring pairs, on-tap domain experts, spy-triaged oversight (design capture; research pending)](https://github.com/nedsnodes/nedsnodes/issues/26)): reviewers from one model family share blind spots, so second reads come from the other family — proven live 2026-08-03, when the Codex cell caught a defect both Claude cells missed and vice versa. The working agent is usually a Claude, which composes Claude subagents natively but has no uniform way to buy a Codex read. The team patterns (a Claude-led team with a Codex reviewer, a Codex-led team with a Claude reviewer, dual-candidate teams with a third team cherry-picking the best of both) need agents on BOTH Claude Code and Codex invocable from Python orchestration, shell scripts, or a Claude Code or Codex agent-session.

## The primitive

One CLI — working name `scripts/run-agent.py` — `--runtime claude|codex --tier good|floor --prompt-file <f> --cd <dir> [--context-pack <f>] [--model <id>]`, printing the agent's final message to stdout. That single artifact is callable from all four contexts: shell natively, Python by subprocess, and Claude Code or Codex through its shell-command tool, Bash in Claude Code and the shell tool in Codex (the interface both are best trained on).

Headless halves: `codex exec` (MEASURED live 2026-08-03: read-only sandbox, `-C`, `--output-last-message` verified working — see `scripts/d-review-codex-cell.py`, the first special-case caller, which collapses onto this primitive when built) and `claude -p` (UNMEASURED — needs the same smoke test; the user's measured trap that `--allowedTools` silently discards a positional prompt says every headless-Claude flag combination gets verified, never assumed).

**Correction, 2026-10-01.** Both halves run headless today, and `scripts/d-review-codex-cell.py` is no longer on main: the cells `nn-systems/cold-read/cold-read-claude-cell.py`, `nn-systems/cold-read/cold-read-codex-cell.py` and `nn-systems/cold-read/cold-read-agy-cell.py` run `claude`, `codex` and `agy` headless and share `nn-systems/cold-read/cold_read_cell__common.py`, which `scripts/sanity-check-attacks.py` also calls.

**Correction, 2026-11-26.** Three names in this document have since moved. `scripts/sanity-check-attacks.py` is now `scripts/sanity-check-adversarial-prompts.py` (commit b3b9a8bf7, 2026-10-13). d-review was renamed md-review (commit 9afe3c91a, 2026-08-05) and then cold-read (commit cb8b569cb, pull request 178, 2026-08-28), so "d-review" here names today's cold-read, and the `d-review/prompts/` directory of design point 4 is `.claude/skills/cold-read/prompts/`. The `claude -p` half marked UNMEASURED above is the Claude half that the 2026-10-01 correction reports running headless, in `nn-systems/cold-read/cold-read-claude-cell.py`; that paragraph's rule, that every headless-Claude flag combination is verified before it is relied on, still applies to the combinations run-agent will pass. The Relations line "First caller: d-review" means d-review's Codex-cell script, `scripts/d-review-codex-cell.py`, which was renamed rather than removed: commit 9afe3c91a made it `scripts/md-review-codex-cell.py`, and it is now `nn-systems/cold-read/cold-read-codex-cell.py`. Read "no longer on main" in the 2026-10-01 correction as "renamed".

## Design points (user-ruled 2026-08-03)

1. **Instruction files are the context floor, selected by working directory.** The `--cd` choice decides which CLAUDE.md / AGENTS.md rides along under the prompt. Probe matrix owed at build: which invocation modes load which instruction files, per agent-binary (currently assumed, not measured).
2. **Questions by stateless retry — and the question contract is load-bearing, not a convenience (user-ruled 2026-08-03).** Output contract: the RESULT, or a block starting `QUESTION:` instead of a partial answer. The invoker reads the question, revises the prompt, and asks a FRESH agent — no threading, no session plumbing; every attempt stays a clean single-shot, and the fixed prefix is machine-branchable from orchestration code. The contract implements the phase-boundary sanity check ruled on GHI [Dynamic agent-team model: sparring pairs, on-tap domain experts, spy-triaged oversight (design capture; research pending)](https://github.com/nedsnodes/nedsnodes/issues/26) open item 5: the incoming agent's FIRST duty at context load is to challenge an ill-defined or hopeless brief — return the question, never the attempt. The worst observed multi-phase failure class is a later phase inheriting such a task unquestioned; prompt templates for phased work carry this duty explicitly.
3. **Context dial: naive / briefed — with shadowing composing on top.** Naive = instruction floor + task prompt only (right for fresh-eyes review). Briefed = floor + an invoker-curated `--context-pack` file. The former third rung, "mirrored by a generated brief," is superseded (user-ruled 2026-08-03): near-identical context is achieved by **shadowing** — a standing observer continuously reading the working agent's session transcript (JSONL), a mechanism the legacy fleet ran live for weeks (a transcript-follow pipeline, simple and reliable across context resets). Shadowing is an arrangement between two agents, not a spawn mode, so it is out of this CLI's interface and lives in the team patterns (GHI [Dynamic agent-team model: sparring pairs, on-tap domain experts, spy-triaged oversight (design capture; research pending)](https://github.com/nedsnodes/nedsnodes/issues/26)).
4. **Shared per-role prompt templates remain the no-drift layer** — one prompt source for the Claude Code and Codex cells, the `d-review/prompts/` pattern.

## Relations

- First caller: d-review (its Codex-cell script becomes a thin template-selecting wrapper or is absorbed; recorded at that commit).
- Team patterns consuming this: GHI [Dynamic agent-team model: sparring pairs, on-tap domain experts, spy-triaged oversight (design capture; research pending)](https://github.com/nedsnodes/nedsnodes/issues/26) (sparring pair; N-version competing mode with the third-team cherry-pick).

Written in the agent-session bba1b075 of new-vp, a founding-era agent-seat on the Mac; transcript `nedlern@ned-box:/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/recovered/from-time-machine-2026-09-05/from-time-machine/-Users-el-Projects-nedlern-new-vp/bba1b075-965b-4388-af2c-57b115ac668d.jsonl`.

## Provisional additions (not yet vetted by the user)

- agent-seat prime-intellect, 2026-10-14: when run-agent sandboxes the agent it launches, a second bubblewrap sandbox cannot start inside a first on ned-box (`kernel.apparmor_restrict_unprivileged_userns = 1`), and `scripts/run-all-test-suites.py` starts one per test suite; inside a sandbox, set `RUN_ALL_TEST_SUITES_INSIDE_SIGNAL_SANDBOX` so the runner starts no second one, and keep Claude Code's own sandbox off. Measured in the benchmark pilot, GHI-MD `docs/issues/1505-a-pilot-of-three-past-bug-fixes-redone.md`, which states it in its sandbox paragraph.

## Deferred-decisions

- What `--tier good` and `--tier floor` select, model and reasoning effort for each agent-binary, and whether they become the cold-read-tier labels, to be set when run-agent is built.
- How `--model` and `--tier` interact when both are given, and run-agent's exit codes, stderr and timeout when the agent fails or hangs, when a required flag is missing or when a path cannot be read, and where the agent's progress output goes on a run that succeeds, to be set when run-agent is built.
- How a `--context-pack` file reaches the agent (prepended to the prompt, appended, or passed as a path), and whether more than one is allowed, to be set when run-agent is built.
- Whether run-agent always runs the agent read-only, how a write-capable team role is launched, and how the sandbox is set for each agent-binary, to be set when run-agent is built.
- Whether `--runtime` also takes `agy`, which the cold-read cells already run headless, to be set when run-agent is built.
- Whether run-agent detects the `QUESTION:` prefix itself and exits with one code for RESULT, another for QUESTION, and a failure code for output that is neither; what marks a RESULT; where the prefix may appear, what a reply holding both an answer and `QUESTION:` counts as, the limit on fresh attempts, and what an automated invoker does with a question it cannot answer, to be set when run-agent is built.
- Whether run-agent itself sets `RUN_ALL_TEST_SUITES_INSIDE_SIGNAL_SANDBOX` in the child's environment and turns Claude Code's own sandbox off when it sandboxes the agent, so that no caller has to, to be set when run-agent is built.
- Whether run-agent appends the QUESTION contract to every prompt it sends, or a test fails any shared prompt template that lacks it, to be set when run-agent is built.
- Whether each flag combination run-agent passes to `claude -p` and `codex exec` gets an nn-scheduled-canary-test that checks the prompt arrives and the final message comes back, to be set when run-agent is built.
- Whether the probe matrix of design point 1 is an nn-canary-test: a marker phrase in a temporary `CLAUDE.md` and `AGENTS.md` under the `--cd` directory, checked in each agent-binary's reply; and what run-agent does when an agent-binary does not load the file, to be set when run-agent is built.
- Whether run-agent takes a role name and resolves the shared template itself, or a test checks that each caller passes the same template whatever `--runtime` it chooses, to be set when run-agent is built.
- Whether run-agent itself keeps the launching agent-seat's `CLAUDE.local.md`, auto-memory and task list out of a naive agent's context, as `nn-systems/cold-read/cold-read-claude-cell.py` does for a cell, to be set when run-agent is built.
- Whether `cold-read-claude-cell.py` and `cold-read-agy-cell.py`, which share `cold_read_cell__common.py` with `cold-read-codex-cell.py`, also move onto run-agent, to be set when run-agent is built.
