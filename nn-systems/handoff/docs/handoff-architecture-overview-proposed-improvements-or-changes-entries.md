# Proposed improvements or changes: nedsnodes-handoff-architecture-overview.md

Each entry proposes a change to the nn-architecture-overview docs/nedsnodes-wiki/nedsnodes-handoff-architecture-overview.md or to the system it describes. An entry with a Claim: line is an assertion of the overview that the overview claim check found contradicted or unsupported and ranked fix later: loose, incomplete or badly worded, but no agent would act wrongly on it.

## E1 — possible problem: the handoff-supervisor's refresh-due rule misses most of this system's code

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Goes wrong when: a commit changes only a component outside `nn-systems/handoff/`, such as either launcher, the three hooks, the extractor or the recovery programs. The handoff-supervisor counts only non-Markdown commits under `nn-systems/<system>/`; the how-to page also makes a refresh due for a change to any path the overview lists as a component, the hooks in `.claude/settings.json`, `nn-systems/general-tools/scheduled-jobs-on-each-machine.json`, or the page itself. More than half of this system's programs are in `scripts/`, so the overview can fall behind with no reminder. Gain from aligning the two rules: an overview refreshed whenever its system changes. GHI [Rationalize the repository layout: group components by owning system under nn-systems/](https://github.com/nedsnodes/nedsnodes/issues/224) plans to move these programs under `nn-systems/`, which would shrink the gap to the shared scripts; that move must plan for running handoff-supervisors, which resolve the extractor's path when they start.
Rests on: `nn-systems/handoff/handoff-supervisor.py:890` (`pathspecs = [f"nn-systems/{system}/", f":(exclude)nn-systems/{system}/*.md"]`), `:166-167` (`# Live supervisors resolve this path at import; moving the extractor would break those processes.`, `EXTRACTOR_PATH = SCRIPTS_DIRECTORY / "handoff-extract-conversation.py"`); `.claude/settings.json:21,42,157` (the hook paths); the how-to page, "A refresh is due when a commit ... changes a file under `nn-systems/<system>/`, a path the overview lists as a component, ...".
State: open

## E2 — possible problem: on the Mac, `resupervise-seat.py` and a by-hand `launch-claude-mac` start the handoff-supervisor from whatever checkout they run in

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Goes wrong when: a person or agent runs `scripts/resupervise-seat.py <seat> --machine mac`, or `scripts/launch-claude-mac <seat>`, from a worktree. `launch-claude-mac` takes the handoff-supervisor from its own checkout, so the agent-seat's handoff-supervisor runs that worktree's code and stops at its first session-handoff after the worktree is removed, because it runs the extractor from its own checkout. `scripts/recover-crashed-seats.py` avoids this with its `--checkout` default of `~/Projects/nedsnodes`; `resupervise-seat.py` could take the same default, and `launch-claude-mac` could warn when it is not run from `~/Projects/nedsnodes`.
Rests on: `scripts/resupervise-seat.py:218` (`return SCRIPT_DIRECTORY / f"launch-claude-{machine}"`); `scripts/launch-claude-mac:76-77` (`REPOSITORY_ROOT=$(cd "$SCRIPT_DIRECTORY/.." && pwd)`, `SUPERVISOR="$REPOSITORY_ROOT/nn-systems/handoff/handoff-supervisor.py"`); `nn-systems/handoff/handoff-supervisor.py:167`; `scripts/recover-crashed-seats.py:117-118` (docstring, "Checkout:").
State: open

## E3 — improvement: delete the changeover check for handoff-supervisors that predate the flock lock

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Gain: less code on the lock path. `refuse_old_code_supervisor` carries its own removal condition: "Delete this check once no supervisor started before this change is running." A `ps` for `handoff-supervisor.py` on both machines, compared with each process's start time, settles whether the condition holds. The legacy state-key migration is a similar candidate, once no `-supervisor-state.json` still holds `session_id`.
Rests on: `nn-systems/handoff/handoff-supervisor.py:1331-1356` (`refuse_old_code_supervisor`; the condition at `:1332`), `:352` and `:367-369` (`LEGACY_SESSION_ID_STATE_KEY` and its migration).
State: open

## E4 — improvement: one definition of the session-handoff's field names

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Gain: the writer and the reader cannot drift apart. The writer script loads the handoff-supervisor and takes several names from it, yet defines `NEXT_STEP_VERBATIM_FIELD`, `NEXT_STEP_BLOCK_OPENING_MARKER`, `NEXT_STEP_BLOCK_TERMINATOR` and `SPAWNED_SUBAGENT_FIELD_PREFIX` again with the same values. Goes wrong when: one copy is changed and the other is not, and the writer writes a block the handoff-supervisor misreads.
Rests on: `nn-systems/handoff/handoff-write-and-check-supervisor.py:70-74` (loads the supervisor), `:77-79` and `:100` (the second definitions), `:81-92` (names taken from the supervisor); `nn-systems/handoff/handoff-supervisor.py:194-196` and `:198`.
State: open

## E5 — possible problem: every session-handoff waits on the main-gatekeeper's branch-protection audit

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Goes wrong when: the audit or GitHub is slow; the writer script runs `main-gatekeeper.py audit` with a 45-second timeout before it reports whether a handoff-supervisor is watching, so a retiring agent-session near the end of its context waits up to that long on a check unrelated to the handoff, and prints the result to an agent about to stop. Nothing in the handoff-system acts on the result. If the audit is meant to reach someone, a scheduled job or the place where it is read may be a better home; if not, the call can go, making the writer script smaller and every session-handoff faster.
Rests on: `nn-systems/handoff/handoff-write-and-check-supervisor.py:358-374` (`run_branch_protection_audit`, `timeout=45` at `:369`), `:494`.
State: open

## E6 — improvement: bring up to date, or cut, the stale parts of the design of record

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Gain: a reader of `nn-systems/handoff/handoff.system.design.md`, which the overview links, is not misled. The design still says the block form of the next step is queued, not built, though the writer and the handoff-supervisor both build it; and it still describes a writer that starts an adopting handoff-supervisor when none is watching ("self-healing"), a path the code no longer has: the writer script starts nothing, and the launchers run the handoff-supervisor as the pane's command. Under the refresh-design of GHI [refresh-design: when a system's code lands, bring its design, build-slice plan and overview into line — removing, never revising](https://github.com/nedsnodes/nedsnodes/issues/670), the stale parts would be removed.
Rests on: `nn-systems/handoff/handoff.system.design.md:47` ("the block form below is QUEUED, not built"), `:243` ("the writer starts an adopting supervisor"), `:278` ("the hook-fired skill run starts an adopting supervisor"), `:282` (a self-started supervisor's output); `nn-systems/handoff/handoff-write-and-check-supervisor.py:344-347` and `nn-systems/handoff/handoff-supervisor.py:194-196` (the block form, built); the writer script's only subprocess call is the audit at `:367`.
State: open

## E7 — improvement: drop the queue that no longer exists from the queue status line

Found by: the two agents that wrote drafts of the overview, reading the code at commit 8e7ddb10a6e1efbbd9bbc08f8fae3d0159aa457a, re-checked against commit a6b1471e0263e72475cf11e362d0ce311af3cbe2; the line numbers below are at a6b1471e.
Gain: one dead entry gone. The handoff-supervisor's queue status line lists `legacy-feature-queue`, which does not exist at this commit; the function skips missing directories, so this is dead code, not a failure. GHI [Queue drain procedure — the review process that empties the wiki queue, the pair queue, nn-queue, docs/drafts and the draft-label issue queue](https://github.com/nedsnodes/nedsnodes/issues/24) plans to take `nn-queue` out of the same line; the two changes fit one commit.
Rests on: `nn-systems/handoff/handoff-supervisor.py:640`.
State: open

## E8 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred` are written by handoff-context-threshold-hook.py and read by it and by `scripts/agent-seat-due-task-raise-hook.py`. The first is deleted by the post-compaction hook; the second outlasts a compaction and is deleted by the threshold hook when it tells the agent to run /handoff.
Found by: the overview claim check of 2026-11-04 against commit 9ecda8345f6d2062befc44c042236d7e6c6ae6fa; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0e70ae713f204f4060a2c90726caef86c5b80c19-2026-11-04T23-15-57-960804Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The writer, deleters and the two named readers are borne out: handoff-context-threshold-hook.py:565, 585, 597; agent-seat-due-task-raise-hook.py:697-698; post-compaction-session-continues-hook.py:109-110. But the reader list leaves out a third reader of the deferred marker, scripts/agent-seat-idle-sweep-verdicts-print.py:79 `HANDOFF_DEFERRED_SUFFIX = "-handoff-deferred"`; an agent renaming the marker would miss it.
State: open

## E9 — possible problem: an assertion of the overview is contradicted

Claim: Diagram: agent-crash-watcher (ned-box, every minute) ──> recover-crashed-seats.py ──> launcher or tmux pane
Found by: the overview claim check of 2026-11-05 against commit ffda8acb53b803e99d2da40fd114686ee8fc0291; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/a9e58dc888a1fa644d2d69e0f307e6817a3a4746-2026-11-05T04-44-09-006473Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - On ned-box, recover-crashed-seats.py never runs a launcher. recover-crashed-seats.py:645-648 `if sys.platform == "darwin":` … `return durable_checkout / LAUNCH_CLAUDE_MAC_WITHIN_A_CHECKOUT` / `return None`
> - With no launcher, launch_seat takes the tmux branch at :855 `completed = run_tmux(`.
> - The watcher refuses to run anywhere but ned-box: handoff-agent-crash-watcher.py:76 `Off ned-box the program refuses: the agent-seats root it reads is ned-box's.`
> - So on this row the only target is the tmux pane. The rest of the overview says recover-crashed-seats.py starts a ned-box tmux server itself, so no agent would act wrongly on it.
State: open

## E10 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred`, keyed by session ID, are written by the threshold hook and read by it and by `scripts/agent-seat-due-task-raise-hook.py`. The first is deleted by the post-compaction hook; the second outlasts a compaction and is deleted by the threshold hook when it asks for the handoff.
Found by: the overview claim check of 2026-11-05 against commit ffda8acb53b803e99d2da40fd114686ee8fc0291; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/a9e58dc888a1fa644d2d69e0f307e6817a3a4746-2026-11-05T04-44-09-006473Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The writers, the deletions and the due-task hook read are right: handoff-context-threshold-hook.py:565, 585, 597; post-compaction-session-continues-hook.py:110; agent-seat-due-task-raise-hook.py:708-709.
> - But the reader list names one outside reader and leaves out another: scripts/agent-seat-idle-sweep-verdicts-print.py:82 `HANDOFF_DEFERRED_SUFFIX = "-handoff-deferred"` and :531 `marker = paths.handoff_directory / f"{session_id}{HANDOFF_DEFERRED_SUFFIX}"`
> - The idle sweep keeps its own copy of the suffix, so renaming the marker from this list alone would silently break it.
State: open

## E11 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-leftovers-prompt-listing-counts.json`, how many first prompts have listed each leftover branch, worktree and work-snapshot: written and read by `handoff-supervisor.py` at each launch, keeping only the entries listed that time.
Found by: the overview claim check of 2026-11-05 against commit 10e18749c1f0845cb6ca1552068728dbf8d5d56e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/d4fe8af9c49be5553a1747f5aceef6b79a14d35f-2026-11-05T05-53-15-888969Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> handoff-supervisor.py:1618-1620 `leftovers = "\n\n".join(part for part in leftover_parts if part)` / `if not leftovers: return prompt`. That return comes before `leftovers_with_prompt_listing_counts` (:1593-1605), so a launch with no leftovers neither reads nor rewrites the file. Its entries from an earlier launch stay, and :1602 `earlier.get(key, 0) + 1` counts on from them at the next launch that lists that entry. So the file is not touched at every launch, and it does not always hold only the last launch's entries.
State: open

## E12 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout, `~/Projects/nedsnodes` on each machine: fast-forwarded to main by `launch-claude-ubuntu` on ned-box, by `launch-claude-mac` on the Mac, and, at each session-handoff that launches a successor without consulting the user, by every handoff-supervisor that runs from it, and by the restart program.
Found by: the overview claim check of 2026-11-05 against commit 10e18749c1f0845cb6ca1552068728dbf8d5d56e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/d4fe8af9c49be5553a1747f5aceef6b79a14d35f-2026-11-05T05-53-15-888969Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> A writer is missing: the Stop hook checkout-freshness-catch-up.py also fast-forwards the reference-checkout at each turn end. See checkout-freshness-catch-up.py:1779-1781 `reference = reference_checkout_of(root)` / `fast_forward_reference_checkout(reference, ...`, and :1567-1573 `operator_facing=False is the Stop hook ... This function runs at every turn end`. It is registered at .claude/settings.json:72. So the checkout can move under a running handoff-supervisor between session-handoffs. The listed writers hold: launch-claude-ubuntu:327, launch-claude-mac:280, handoff-supervisor.py:2215, restart program:19.
State: open

## E13 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred` are read by the threshold hook and by `scripts/agent-seat-due-task-raise-hook.py`.
Found by: the overview claim check of 2026-11-08 against commit 10e18749c1f0845cb6ca1552068728dbf8d5d56e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/83cab4082b64cb25a57a0892626dc5f2d9d48ffa-2026-11-08T00-33-58-763065Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - A third program reads the deferral marker: scripts/agent-seat-idle-sweep-verdicts-print.py:82 `HANDOFF_DEFERRED_SUFFIX = "-handoff-deferred"` and :531-533 `marker = paths.handoff_directory / f"{session_id}{HANDOFF_DEFERRED_SUFFIX}" ... marker.stat().st_mtime`.
> - The list of readers is incomplete. No agent opens a wrong file because of it.
State: open

## E14 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-leftovers-prompt-listing-counts.json` is written and read by `handoff-supervisor.py` at each launch, keeping only the entries listed that time.
Found by: the overview claim check of 2026-11-08 against commit 10e18749c1f0845cb6ca1552068728dbf8d5d56e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/83cab4082b64cb25a57a0892626dc5f2d9d48ffa-2026-11-08T00-33-58-763065Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The counts file is not touched at a launch that lists no leftovers: handoff-supervisor.py:1618-1620 `leftovers = "\n\n".join(part for part in leftover_parts if part)` / `if not leftovers:` / `return prompt`.
> - So the entries from an earlier launch stay in the file. "At each launch" is loose; no agent acts wrongly on it.
State: open

## E15 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-handoff-NNNN.md` holds copies of consumed session-handoffs, kept by handoff-supervisor.py, which keeps the two newest generations of these and of the dialog files.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/13f5a0f276a83d4a68bf40cd0a301b0278599b54-2026-11-05T22-06-08-886798Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - handoff-supervisor.py copies a consumed session-handoff to `<seat>-handoff-NNNN.md` only when the dialog extraction succeeded.
> - nn-systems/handoff/handoff-supervisor.py:2156-2165 `extracted = extract_dialog(...) if not extracted: ... return None, None` comes before `shutil.copy2(settings.handoff_path, settings.handoff_directory / f"{settings.agent}-handoff-{generation:04d}.md",)`
> - When extraction fails, the handoff is consumed (:2611 `state["consumed_counter"] = counter_from(handoff_fields)`) with no numbered copy.
> - The two-generation part is supported: :287 `GENERATIONS_KEPT = 2`, :2166-2167 prune_old_generations for -dialog and -handoff.
State: open

## E16 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-leftovers-prompt-listing-counts.json` counts how many first prompts have listed each leftover. handoff-supervisor.py writes and reads it at each launch, keeping only the entries listed that time.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/13f5a0f276a83d4a68bf40cd0a301b0278599b54-2026-11-05T22-06-08-886798Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The counts file is read and rewritten only at a launch that lists at least one leftover.
> - nn-systems/handoff/handoff-supervisor.py:1625-1627 `leftovers = "\n\n".join(part for part in leftover_parts if part); if not leftovers: return prompt`: this return comes before leftovers_with_prompt_listing_counts (:1600-1612), which reads and rewrites the file.
> - So at a launch with nothing to list, the file is neither read nor written, and entries from an earlier launch survive.
State: open

## E17 — possible problem: an assertion of the overview is contradicted

Claim: `scripts/clean-worktrees.py`: before a removal it copies the worktree's review records to the log-store.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - What it ships is more than review records: clean-worktrees.py:45-50 `Before --remove removes one, it ships each walk in the worktree's docs/walk/, one for each <name>-minutes.md there, with d08dc058:scripts/walk-files-ship.py ... and each non-empty record directory under its cold-read-records/ and sanity-check-records/`.
> - It also keeps the worktree when a shipment fails (:51-52). "Review records" leaves out the approval-walk files. Loose wording; no agent would act wrongly.
State: open

## E18 — possible problem: an assertion of the overview is contradicted

Claim: Invariant: a supervisor restarted on main's code that cannot start, for want of the token or its lock, or one that fails with an error it does not handle, exits without a record, leaving any session-handoff waiting; so does one that cannot read the transcript of the agent-session it is about to resume.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The two reasons named are not the only startup exits without a record. The restarted process can also return early at handoff-supervisor.py:2752-2754 `if shutil.which(arguments.agent_command) is None: print(f"handoff-supervisor: no such command: ..."); return 3`, and at :2750-2751 `parser.error(f"--cd is not a directory: ...")`.
> - Both are handled errors that leave no exit record and the session-handoff waiting. The sentence reads as a full list of causes.
State: open

## E19 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred`: written by the threshold hook and read by it and by `scripts/agent-seat-due-task-raise-hook.py`. The first is deleted by the post-compaction hook; the second outlasts a compaction and is deleted by the threshold hook when it asks for the handoff.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The writers, the deletions and the due-task hook read hold: handoff-context-threshold-hook.py:565, 585, 597; agent-seat-due-task-raise-hook.py:708-709 `if (handoff.fired_marker_path(session_id).exists() or handoff.deferred_marker_path(session_id).exists()):`; post-compaction-session-continues-hook.py:110 `marker.unlink()`.
> - The reader list leaves one out: scripts/agent-seat-idle-sweep-verdicts-print.py:82 `HANDOFF_DEFERRED_SUFFIX = "-handoff-deferred"` and :531 `marker = paths.handoff_directory / f"{session_id}{HANDOFF_DEFERRED_SUFFIX}"`.
> - The idle sweep keeps its own copy of the suffix, so renaming the marker from this list alone would break it.
State: open

## E20 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout, `~/Projects/nedsnodes` on each machine: fast-forwarded to main by `launch-claude-ubuntu` on ned-box, by `launch-claude-mac` on the Mac, at each non-consulting handoff by every supervisor running from it, and by the restart program; put back on main by the leftovers program.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - A writer is missing: the Stop hook checkout-freshness-catch-up.py also fast-forwards the reference-checkout at each turn end.
> - checkout-freshness-catch-up.py:1779-1782 `reference = reference_checkout_of(root)` / `fast_forward_reference_checkout(reference, arguments.interval_seconds, operator_facing=False)`, and :1573 `This function runs at every turn end`. It is registered at .claude/settings.json:72.
> - So the checkout can move under a running supervisor between handoffs.
> - The listed writers hold: launch-claude-ubuntu:327, launch-claude-mac:280, handoff-supervisor.py:2273, the restart program :19, the leftovers program :20.
State: open

## E21 — possible problem: an assertion of the overview is contradicted

Claim: `NEDSNODES_SESSION_REINCARNATION_OWNED_BY_CALLER`: set by `scripts/ghi-guide-ask.py` for the `claude` it starts; silences `handoff-context-threshold-hook.py`; removed by the supervisor from every agent-session it starts.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The setter, the threshold-hook read and the removal hold: ghi-guide-ask.py:575; handoff-context-threshold-hook.py:513-514 `if os.environ.get(REINCARNATION_OWNED_BY_CALLER_VARIABLE): return 0`; handoff-supervisor.py:325.
> - It silences more hooks than the threshold hook: agent-seat-due-task-raise-hook.py:754 `if environment.get(REINCARNATION_OWNED_BY_CALLER_VARIABLE):`, absence-claim-locator-reminder-hook.py:460, cold-read-fast-read-due-for-linked-document-reminder-hook.py:509, ned-box-path-in-agent-reply-unclickable-on-mac-warning-hook.py:268, and nn-systems/general-tools/shell_command_tree_sitter_bash_reader__common.py:474.
> - An agent renaming or changing the variable from this entry alone would miss them.
State: open

## E22 — possible problem: an assertion of the overview is unsupported

Claim: Entry: the install scripts are run by a person. The `list` command of `uncommitted-work-snapshots.py` is run by a person, or an agent its initial-agent-instructions send there. The `write` and `show` commands of `worktree-owner-file-read-and-write.py` are run by a person or a program that makes a worktree.
Found by: the overview claim check of 2026-11-05 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f1e208f47643e513f48ee18957408dc1df2de05-2026-11-05T22-27-21-827479Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The install scripts and the `list` command are borne out: uncommitted-work-snapshots.py:639 and :631 hand the agent `list_command_text(agent_seat)`.
> - No program in the repository runs the owner-file module's `write` or `show` command.
> - Search `worktree-owner-file-read-and-write` in non-test files finds only the module itself, uncommitted-work-snapshot-hook.py (which calls the function worktree_owner_file_write at :132, not the command), clean-worktrees.py, the weekly owner check, the first-prompt list and the overview.
> - Search `owner-file-read-and-write\.py (write|show)|worktree_owner_file_write` in *.md finds nothing.
> - The launchers' `git worktree add` (launch-claude-mac:253, launch-claude-ubuntu:308) writes no owner file. The module's docstring :25-26 describes the intended writer, but none exists.
> - Files read: worktree-owner-file-read-and-write.py, uncommitted-work-snapshot-hook.py, clean-worktrees.py, both launchers.
State: open

## E23 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred` are written by handoff-context-threshold-hook.py and read by it and by scripts/agent-seat-due-task-raise-hook.py.
Found by: the overview claim check of 2026-11-08 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/e4e0413d9567614cd111da020834e83fb6c826f1-2026-11-08T09-00-03-176432Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The list of readers is incomplete. scripts/agent-seat-idle-sweep-verdicts-print.py:531-533 also reads the deferred marker: "marker = paths.handoff_directory / f\"{session_id}{HANDOFF_DEFERRED_SUFFIX}\" ... put_off_at = datetime.fromtimestamp(marker.stat().st_mtime, timezone.utc)" (with HANDOFF_DEFERRED_SUFFIX = "-handoff-deferred" at line 82).
> - The rest of the row is supported: the writers are at handoff-context-threshold-hook.py:565 and 585; the post-compaction hook deletes the first marker; the threshold hook deletes the second at lines 595-597.
State: open

## E24 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-leftovers-prompt-listing-counts.json` is written and read by the handoff-supervisor at each launch, keeping only the entries listed that time.
Found by: the overview claim check of 2026-11-08 against commit d08dc058fd63a331f346678ce36f067e533aa856; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/e4e0413d9567614cd111da020834e83fb6c826f1-2026-11-08T09-00-03-176432Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:1626-1627 "if not leftovers: return prompt". The counts file is read and written only inside leftovers_with_prompt_listing_counts (lines 1606-1612), which is called only when something is listed (lines 1628-1629).
> - So a launch that lists nothing neither reads nor writes the file, and earlier entries stay. "At each launch" and "keeping only the entries listed that time" are true only for launches that list leftovers.
State: open

## E25 — possible problem: an assertion of the overview is contradicted

Claim: Shared state: the reference-checkout `~/Projects/nedsnodes`. The overview lists its writers as the launchers, every handoff-supervisor that runs from it at a session-handoff, and the restart program.
Found by: the overview claim check of 2026-11-06 against commit e0f608a0a433a189da0c362861753d098c48a959; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/260741fa9320708ce9cb7822f6e8e78798963c5e-2026-11-06T15-22-52-331480Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The list leaves out the Stop hook checkout-freshness-catch-up.py, which fast-forwards it at every turn boundary.
> - scripts/checkout-freshness-catch-up.py:11 `Wired as a Stop hook, so it runs at every turn boundary. Each run:`
> - same file:61-63 `6. The machine's reference checkout — the main worktree of the same repository, parked on main — gets a fast-forward-only pull on the same rhythm, under its own stamp.`
> - The list is incomplete, but no agent would open the wrong file on it.
State: open

## E26 — possible problem: an assertion of the overview is contradicted

Claim: These leftovers go between the opening of the initial-agent-instructions and their next step, under one sentence that says to keep, delete or hand on each before the next step. Each entry opens with how many first prompts have listed it, and the branches the first-prompt list deleted go above that sentence.
Found by: the overview claim check of 2026-11-06 against commit e0f608a0a433a189da0c362861753d098c48a959; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/eb5b14ff122f03688551f6bfc827f605d3fd032d-2026-11-06T15-33-42-134028Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - `nn-systems/handoff/handoff-supervisor.py:1690-1691` "The prompt with the leftovers between its opening and its next step, or after it when it has no next step."
> - `nn-systems/handoff/handoff-supervisor.py:1712-1713` "if not next_step_heading: return f\"{prompt}\n\n{inserted}\""
> - A resume launch uses RESUME_PROMPT_WHEN_A_SESSION_ENDED_WITHOUT_A_HANDOFF (`nn-systems/handoff/handoff-supervisor.py:249-253`), which has no next-step heading. For a resume, which the same paragraph says every launch includes, the leftovers therefore come after the prompt.
> - The sentence, the counts and the deleted-branches placement are borne out at `nn-systems/handoff/handoff-supervisor.py:1638-1642`, `:1672` and `:1701-1705`.
> - Suggested fix: add "or after the prompt when it has no next step".
State: open

## E27 — possible problem: an assertion of the overview is contradicted

Claim: At its first launch: it carries out a waiting session-handoff unless started with `--resume-session-id`; otherwise it starts fresh when an exit is recorded, else resumes the last transcript worth resuming, and stops when it cannot read the transcript folder.
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/827a7befcb763718932936563f8664e9bd99ebad-2026-11-08T23-20-02-417909Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:2440-2443 `if (not settings.resume_session_id and not settings.first_prompt_wins_over_crashed_transcript and ignition_plan is None and agent_exit_record_from_supervisor_state(state) is None):`
> - :2690-2694 `"--first-prompt-file-wins-over-crashed-transcript"` … `"start fresh on --first-prompt-file even when this seat has a crashed transcript worth resuming"`
> - With that flag the handoff-supervisor starts fresh even when there is no exit record. `recover-crashed-seats.py` passes the flag for its conversation-tail start (recover-crashed-seats.py:86), so "else resumes" is incomplete. The rest is supported: :2385-2395 marks a waiting session-handoff consumed under `--resume-session-id`; :2446-2455 stops with exit 5 on an unreadable transcript folder.
State: open

## E28 — possible problem: an assertion of the overview is contradicted

Claim: `clean-worktrees.py`: "a worktree with no owner file, or locked, as Claude Code locks a subagent's worktree while the subagent runs, is kept".
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/827a7befcb763718932936563f8664e9bd99ebad-2026-11-08T23-20-02-417909Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/clean-worktrees.py:13-14 `it has no owner file, as agent-homes and worktrees made by hand have, and is not a merge-lane review checkout`
> - :61-68: a worktree with no owner file inside `~/.cache/merge-lane-review-worktrees` is removed once its pull request was merged or closed 24 hours ago.
> - The rest of the row is supported: :33-47 (owner running or stopped, branch for detached commits, work-snapshot of uncommitted files).
State: open

## E29 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-deferred` "is also read … by scripts/agent-seat-idle-sweep-verdicts-print.py, which spells the suffix itself".
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/827a7befcb763718932936563f8664e9bd99ebad-2026-11-08T23-20-02-417909Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/agent-seat-idle-sweep-verdicts-print.py:68-70 `deferred_marker_files = _load("handoff_deferred_marker_and_refused_commands_files__common", …)`; :533 `marker = deferred_marker_files.handoff_deferred_marker_path(`
> - It takes the path from the common module. A grep of that file for the literal `-handoff-deferred` finds only the module's file name.
> - The rest of the row is supported: threshold hook :696-730 and :742-745; due-task hook :711-712; guard hook :192; writer :463; deferred-marker module :35 `"-handoff-deferred-fired"`; post-compaction :109-110.
State: open

## E30 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout `~/Projects/nedsnodes` is "fast-forwarded to main by launch-claude-ubuntu on ned-box, by launch-claude-mac on the Mac, and, at each session-handoff …, by every handoff-supervisor that runs from it, and by the restart program".
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/827a7befcb763718932936563f8664e9bd99ebad-2026-11-08T23-20-02-417909Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/checkout-freshness-catch-up.py:11 `Wired as a Stop hook, so it runs at every turn boundary.`; :61-62 `6. The machine's reference checkout — the main worktree of the same repository, parked on main — gets a fast-forward-only pull on the same rhythm`; .claude/settings.json:73
> - Every agent-session's Stop hook also fast-forwards it at every turn, and that writer is left out.
> - The listed writers are right: launch-claude-mac:288, launch-claude-ubuntu:335, handoff-supervisor.py:2304, restart program :19, back-on-main :16-20.
State: open

## E31 — possible problem: an assertion of the overview is contradicted

Claim: clean-worktrees.py keeps "a worktree with no owner file, or locked ..."
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b734eef5ed84f6f5ef61190b13c31f2755202c73-2026-11-08T23-29-10-938461Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/clean-worktrees.py:13-14 "it has no owner file, as agent-homes and worktrees made by hand have, and is not a merge-lane review checkout"
> - scripts/clean-worktrees.py:61-68 "A worktree with no owner file directly inside ~/.cache/merge-lane-review-worktrees ... It is removed when that pull request was merged or closed at least 24 hours ago"
> - scripts/worktree-owner-file-read-and-write.py:38-41 "The cleaner never removes a worktree with no owner file, except a merge-lane review checkout"
> - scripts/clean-worktrees.py:49-52: a Claude Code lock whose process has ended is unlocked by --remove.
> - The overview leaves out both exceptions. The rest of the sentence is supported: :33-47 (rules while the owner runs and after it stops), :85 (records shipped before removal), :108-110 (branches), :192-208 (the log, using `run_on_ned_box_or_here`), :169 (work-snapshots deleted after ten days).
State: open

## E32 — possible problem: an assertion of the overview is contradicted

Claim: The asked and deferred markers. The overview says the second marker is read "by `scripts/agent-seat-idle-sweep-verdicts-print.py`, which spells the suffix itself".
Found by: the overview claim check of 2026-11-08 against commit 31905b3dea48908baf818723090b23b5388cfa49; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b734eef5ed84f6f5ef61190b13c31f2755202c73-2026-11-08T23-29-10-938461Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/agent-seat-idle-sweep-verdicts-print.py:68-70 `deferred_marker_files = _load("handoff_deferred_marker_and_refused_commands_files__common", ...)`
> - scripts/agent-seat-idle-sweep-verdicts-print.py:533 `marker = deferred_marker_files.handoff_deferred_marker_path(`
> - A grep for `handoff-deferred` or `DEFERRED` in that file finds no suffix spelled there. It takes the suffix from the shared module, like the other readers.
> - The rest of the bullet is supported: agent-seat-due-task-raise-hook.py:711-712 reads both markers; the guard hook :47; the writer :463; post-compaction :109-110; handoff_deferred_marker_and_refused_commands_files__common.py:35 `"-handoff-deferred-fired"`; threshold hook :744.
State: open

## E33 — possible problem: an assertion of the overview is contradicted

Claim: The successor's initial-agent-instructions give the next step and the sync's result, and either name the conversation-tail and roster or say where the transcript is. On the Mac they carry the memory review when due. For agent-instructions-editor alone they carry "an overview refresh reminder for each system whose code has moved past the commit its nn-architecture-overview names".
Found by: the overview claim check of 2026-11-09 against commit a17081fe3b0d0c6092273fa1e910bd22528cdd78; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b7ae570d5bf93bceaf69d8d7d04bf3f3ee37db26-2026-11-09T01-08-43-906731Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> Supported parts:
> - handoff-supervisor.py:1130, :1135, :1144 (roster) and :1165 (next step).
> - handoff-supervisor.py:1204-1210: when extraction failed, the note gives `that session's transcript is {self.unextracted_transcript_path}`.
> - handoff-supervisor.py:1576-1580: no memory review line on ned-box or before noon Pacific.
> - handoff-supervisor.py:2483-2484: `if settings.agent == AGENT_SEAT_GIVEN_OVERVIEW_REFRESH_LINES`.
> Contradicting lines: the reminder is not given for every system whose code moved. It is withheld when an open pull request already changes that overview, or when the user was shown that refresh earlier the same day.
> - handoff-supervisor.py:1530-1532 `print(f"handoff-supervisor: overview check for {system} withheld its line: " f"the open pull request \"{title}\" ({url}) already changes " f"{overview_path}")`
> - handoff-supervisor.py:1564-1565 `print(f"handoff-supervisor: overview check for {system} withheld its line: the " f"user was shown this overview's refresh today`
> The daily withholding is stated under handoff-architecture-overview-refresh-user-shown-mark.py. The open-pull-request withholding is stated nowhere in the overview. No agent would act wrongly on the omission.
State: open

## E34 — possible problem: an assertion of the overview is contradicted

Claim: `clean-worktrees.py` removes the worktrees of the clone, other than the reference-checkout, whose work is done. "a worktree with no owner file, or locked ..., is kept". While its owner runs a worktree goes only after its pull request merged or closed and nothing is uncommitted; once its owner has stopped it goes unless an open pull request keeps it, after branching and snapshotting.
Found by: the overview claim check of 2026-11-09 against commit a17081fe3b0d0c6092273fa1e910bd22528cdd78; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b7ae570d5bf93bceaf69d8d7d04bf3f3ee37db26-2026-11-09T01-08-43-906731Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> Supported parts:
> - clean-worktrees.py:5-6 `Every worktree of the clone except its main checkout, the reference-checkout`
> - clean-worktrees.py:33-47: the while-running and once-stopped rules.
> Contradicting lines: a merge-lane review checkout has no owner file and can still be removed.
> - clean-worktrees.py:13-14 `it has no owner file, as agent-homes and worktrees made by hand have, and is not a merge-lane review checkout;`
> - clean-worktrees.py:63-70 `A worktree with no owner file directly inside ~/.cache/merge-lane-review-worktrees ... is removed when that pull request was merged or closed at least 24 hours ago`
> The overview's rule is incomplete, but no agent works in those checkouts, so no agent would act wrongly.
State: open

## E35 — possible problem: an assertion of the overview is contradicted

Claim: handoff-supervisor: "These leftovers go between the opening of the initial-agent-instructions and their next step", under the background-subagent instructions, with listing counts, and the deleted branches above that sentence.
Found by: the overview claim check of 2026-11-09 against commit 731c1517b92f4ddaa928f0cfbc7afe98dbc275ad; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c39cbdf2d362ca565b27ae65b14c052b8a29eeac-2026-11-09T04-56-31-029366Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The instructions, counts and deleted-branch placement are supported by `nn-systems/handoff/handoff-supervisor.py:1633-1639` and :1703-1707.
> - Contradicted for prompts that have no next step, such as a resume prompt or the first prompt of an agent-seat without a session-handoff. There the leftovers go after the prompt: `nn-systems/handoff/handoff-supervisor.py:1689` "or after it when it has no next step"; :1714-1715 `if not next_step_heading: return f"{prompt}\n\n{inserted}"`.
> - Incomplete wording; no agent would act wrongly on it.
State: open

## E36 — possible problem: an assertion of the overview is contradicted

Claim: handoff-supervisor: at its first launch it carries out a waiting session-handoff, unless started with `--resume-session-id`; "otherwise it starts fresh when an exit is recorded, and else resumes the agent-seat's last transcript worth resuming", and stops when it cannot read the transcript folder.
Found by: the overview claim check of 2026-11-09 against commit 731c1517b92f4ddaa928f0cfbc7afe98dbc275ad; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c39cbdf2d362ca565b27ae65b14c052b8a29eeac-2026-11-09T04-56-31-029366Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The handoff, `--resume-session-id`, exit-record and stop parts are supported by `nn-systems/handoff/handoff-supervisor.py:2393-2403`, :2406-2444 and :2455-2463.
> - The sentence leaves out a third case that also starts fresh with no exit recorded: `nn-systems/handoff/handoff-supervisor.py:2449` `and not settings.first_prompt_wins_over_crashed_transcript`, set by `--first-prompt-file-wins-over-crashed-transcript` (:2697-2703).
> - Incomplete; no agent would act wrongly on it.
State: open

## E37 — possible problem: an assertion of the overview is contradicted

Claim: `clean-worktrees.py`: "a worktree with no owner file, or locked ... is kept".
Found by: the overview claim check of 2026-11-09 against commit 731c1517b92f4ddaa928f0cfbc7afe98dbc275ad; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c39cbdf2d362ca565b27ae65b14c052b8a29eeac-2026-11-09T04-56-31-029366Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Contradicted for merge-lane review checkouts, which have no owner file and are removed: `scripts/clean-worktrees.py:6-8` "Only a worktree holding an owner file, or a merge-lane review checkout ... can be removed", and :64-71 "It is removed when that pull request was merged or closed at least 24 hours ago".
> - Also `scripts/worktree-owner-file-read-and-write.py:38-41`.
> - The owner-running and owner-stopped rules are supported by `scripts/clean-worktrees.py:34-48`.
> - Incomplete; no agent-seat other than merge-lane-2 works in that directory, so no agent would act wrongly.
State: open

## E38 — possible problem: an assertion of the overview is contradicted

Claim: Invariant: "When the checkout cannot be brought to main's commit, or the replacement fails, it carries on with its old code, and the successor's initial-agent-instructions ... name the program to run: the reference-checkout leftovers-saving back-on-main program when the handoff-supervisor runs from the reference-checkout and the replacement itself did not fail ... and the restart program otherwise."
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/38d35b2b5174f76b24a910ba1bd21d16812534dd-2026-11-11T22-22-26-436876Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - handoff-supervisor.py:2382-2388 `if report and REPOSITORY_ROOT == REFERENCE_CHECKOUT:` ... `reference_checkout_back_on_main.put_reference_checkout_back_on_main(` (the supervisor runs the leftovers-saving step itself first)
> - :2320-2324 the back-on-main program is named only `if back_on_main_program_failure_output:`, that is, only when the supervisor's own run of it failed.
> - :2398-2400 `report = launch_time_git_sync_of_own_checkout_first_line_if_not_on_main()` / `if report: return handoff_supervisor_not_restarted_notice_and_console_line(report, settings.agent)`: when the program succeeded but the checkout is still not on main, the restart program is named (:2325-2328).
> - handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:8-11 "the handoff-supervisor runs this program's put_reference_checkout_back_on_main itself and, when it succeeds, restarts"
> - The overview never says the supervisor runs this step itself. An agent changing the back-on-main program would not know the supervisor loads it at startup (handoff-supervisor.py:225-233). An agent reading a not-restarted notice that names the back-on-main program would not know it has already been run once.
State: open

## E39 — possible problem: an assertion of the overview is contradicted

Claim: Shared state, the task list under `~/.claude/tasks/`: "written by Claude Code; completed tasks removed by the writer script, which compares each with its copy in the log-store, ... written by `transcript-mirror-to-log-store.py`."
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/38d35b2b5174f76b24a910ba1bd21d16812534dd-2026-11-11T22-22-26-436876Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - uncommitted-work-snapshots.py:34-35 restore "opens a task naming the branch on the task list ~/.claude/tasks/<CLAUDE_CODE_TASK_LIST_ID>"
> - clean-worktrees.py:227-230 "--remove ... marks the task completed, adding a line at the end of its description"
> - handoff-agent-crash-watcher.py:49-51 "A failure an agent can fix becomes a task on an agent-seat's task list, ~/.claude/tasks/nedsnodes-<seat>-tasks/"
> - handoff-write-and-check-supervisor.py:611-617 `copy_task_files_to_log_store`: the writer itself rsyncs the log-store copies before comparing.
> - The path agent-session-files-by-machine/<machine>/tasks/ is supported: transcript-mirror-to-log-store.py:33.
State: open

## E40 — possible problem: an assertion of the overview is contradicted

Claim: Shared state, the reference-checkout `~/Projects/nedsnodes`: "fast-forwarded to main by launch-claude-ubuntu ..., by launch-claude-mac ..., by every handoff-supervisor that runs from it, and by the restart program; put back on main by the reference-checkout leftovers-saving back-on-main program"
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/38d35b2b5174f76b24a910ba1bd21d16812534dd-2026-11-11T22-22-26-436876Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/checkout-freshness-catch-up.py:1896-1898 `reference = reference_checkout_of(root)` / `fast_forward_reference_checkout(reference, ...)` in the Stop hook path. :1661-1662 "operator_facing=False is the Stop hook", so every agent-session's turn end also fast-forwards it.
> - handoff-supervisor.py:2386-2388 `reference_checkout_back_on_main.put_reference_checkout_back_on_main(REFERENCE_CHECKOUT, ...)`: the supervisor itself puts it back on main.
> - The listed writers are borne out: launch-claude-ubuntu:335, launch-claude-mac:288, handoff-supervisor.py:2357, restart program :19.
State: open

## E41 — possible problem: an assertion of the overview is contradicted

Claim: Entry point: "The reference-checkout leftovers-saving back-on-main program: an agent-seat whose initial-agent-instructions name it, because its handoff-supervisor did not restart itself on main's code."
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/38d35b2b5174f76b24a910ba1bd21d16812534dd-2026-11-11T22-22-26-436876Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:8-9 "the handoff-supervisor runs this program's put_reference_checkout_back_on_main itself"
> - handoff-supervisor.py:2387 `reference_checkout_back_on_main.put_reference_checkout_back_on_main(`
> - The handoff-supervisor is also a caller, at each session-handoff where it would restart itself and the reference-checkout will not fast-forward.
State: open

## E42 — possible problem: an assertion of the overview is contradicted

Claim: The leftovers-saving back-on-main program saves the leftovers to a branch it pushes, "and only then puts the checkout back on main".
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2849acdfa8c72239374f9f407c895e6404784896-2026-11-11T23-05-48-837391Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `runs git switch --no-overwrite-ignore -C main origin/main ... whether or not every push succeeded, because every agent-seat's git hooks and the cron jobs run from this checkout`
> - The checkout goes back on main even when the push failed; unpushed leftovers stay only on a local branch (:17-18, :23).
> - The overview also never says that the handoff-supervisor runs this program's `put_reference_checkout_back_on_main` itself (handoff-supervisor.py:2382-2388; this program's docstring :7-11).
State: open

## E43 — possible problem: an assertion of the overview is contradicted

Claim: When the restart cannot happen, the successor's notice names the back-on-main program whenever the supervisor runs from the reference-checkout and the replacement itself did not fail, and the restart program otherwise.
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2849acdfa8c72239374f9f407c895e6404784896-2026-11-11T23-05-48-837391Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - handoff-supervisor.py:2382-2394: the back-on-main program is named only when the supervisor's own run of `put_reference_checkout_back_on_main` failed.
> - :2398-2400 `report = launch_time_git_sync_of_own_checkout_first_line_if_not_on_main()` / `if report: return handoff_supervisor_not_restarted_notice_and_console_line(report, settings.agent)`: when that run succeeded but the checkout is still not at main, the notice names the restart program (:2325-2328).
> - The overview also omits that the supervisor runs the back-on-main step itself before giving up.
State: open

## E44 — possible problem: an assertion of the overview is unsupported

Claim: The owner file's writers are the post-checkout hook, the snapshot hook, clean-worktrees, the backfill script and the module's `write` command.
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2849acdfa8c72239374f9f407c895e6404784896-2026-11-11T23-05-48-837391Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Files read: uncommitted-work-snapshots.py, worktree-owner-file-read-and-write.py.
> - The list is incomplete: the `restore` command of uncommitted-work-snapshots.py also writes owner files through the module's function (uncommitted-work-snapshots.py:910-914 `owners.worktree_owner_file_write(worktree, owners.OWNER_AGENT_SEAT, agent_seat)`).
State: open

## E45 — possible problem: an assertion of the overview is unsupported

Claim: The agent-seat's task list is written by Claude Code, and completed tasks are removed by the writer script.
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2849acdfa8c72239374f9f407c895e6404784896-2026-11-11T23-05-48-837391Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Files read: handoff-agent-crash-watcher.py, uncommitted-work-snapshots.py, clean-worktrees.py.
> - Programs in this system also write the task list, and the overview leaves them out:
>   - handoff-agent-crash-watcher.py:1101-1104 `task_list = task_lists_directory / f"nedsnodes-{agent_seat}-tasks"` writes new tasks.
>   - uncommitted-work-snapshots.py:949-952: `restore` opens a task.
>   - clean-worktrees.py:221 `Last, it closes the tasks that uncommitted-work-snapshots.py restore opens`.
State: open

## E46 — possible problem: an assertion of the overview is unsupported

Claim: Entry points: the install scripts (a person); the `list` command of uncommitted-work-snapshots.py (a person or an agent); the `write` and `show` commands of the owner-file module.
Found by: the overview claim check of 2026-11-11 against commit 84a92dd16d5d3d180f2214e2f3a7c2541fb62562; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2849acdfa8c72239374f9f407c895e6404784896-2026-11-11T23-05-48-837391Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Files read: uncommitted-work-snapshots.py.
> - The module also has `restore` and `discard` commands (uncommitted-work-snapshots.py:29-39, :1138-1148).
> - The first prompt sends agents to these commands: :605-612 `return f"{program} restore {snapshot['ref']} --keep {files}"`, :633 `parts.append(f"handle it with: `{entry_command_text(repo, snapshot)}`")`.
> - These entry points are missing from Entry points and from Components.
State: open

## E47 — possible problem: an assertion of the overview is contradicted

Claim: The back-on-main program saves the reference-checkout's leftovers to a branch it pushes, "and only then puts the checkout back on main".
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/fd86d56b9bc675e893af7a8f405bbde8898a40f5-2026-11-12T05-18-38-382372Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 "then runs `git switch --no-overwrite-ignore -C main origin/main`, which puts the local main at origin/main and checks it out, whether or not every push succeeded"
> - nn-systems/handoff/handoff-supervisor.py:2288-2290 "once the checkout is on main, which it can be even after a failed push, so a leftovers branch the program could not push stays only in that checkout"
> - The leftovers are saved on a local branch before the switch, and the switch does not wait for the push to succeed. "Only then" overstates the order.
State: open

## E48 — possible problem: an assertion of the overview is contradicted

Claim: The agent-seat's task list under `~/.claude/tasks/` is "written by Claude Code"; the writer script removes completed tasks; the log-store copy is "written by `transcript-mirror-to-log-store.py`".
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/fd86d56b9bc675e893af7a8f405bbde8898a40f5-2026-11-12T05-18-38-382372Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-agent-crash-watcher.py:1101-1104 `task_list = task_lists_directory / f"nedsnodes-{agent_seat}-tasks"` ... `agent_seat_task_list_new_pending_task_write(` (the crash watcher writes tasks to agent-seat task lists).
> - nn-systems/handoff/uncommitted-work-snapshots.py:34 "opens a task naming the branch on the task list ~/.claude/tasks/<CLAUDE_CODE_TASK_LIST_ID>"
> - scripts/clean-worktrees.py:221-230 (marks restore tasks completed in every task list)
> - nn-systems/handoff/handoff-write-and-check-supervisor.py:616-618 "Copy the named task files into the log-store's copy of the list ... The mirror runs on a timer" (the writer also writes the log-store copy)
> - The lists of writers are incomplete. No one would act wrongly on them.
State: open

## E49 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout is fast-forwarded by both launchers, by every supervisor running from it at a qualifying session-handoff, and by the restart program. It is "put back on main by the reference-checkout leftovers-saving back-on-main program, which pushes any leftovers in it to a `reference-checkout-leftovers-<date>` branch first".
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/fd86d56b9bc675e893af7a8f405bbde8898a40f5-2026-11-12T05-18-38-382372Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Fast-forwarders are supported: launch-claude-ubuntu:335, launch-claude-mac:288, handoff-supervisor.py:2357, restart program:19.
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 "...checks it out, whether or not every push succeeded". The leftovers are committed to a local branch first; the push is attempted, not guaranteed, before the switch.
State: open

## E50 — possible problem: an assertion of the overview is contradicted

Claim: Entry points: "The install scripts: a person. The `list` command of `uncommitted-work-snapshots.py`: a person, or an agent its initial-agent-instructions send there. The `write` and `show` commands of `worktree-owner-file-read-and-write.py`: a person or a program that makes a worktree."
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/fd86d56b9bc675e893af7a8f405bbde8898a40f5-2026-11-12T05-18-38-382372Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/uncommitted-work-snapshots.py:15-17 "lists an agent-seat's lost work in the first prompt of every agent-session it starts, each entry ending with the restore or discard command that handles it"
> - nn-systems/handoff/uncommitted-work-snapshots.py:29, 38 (`restore` and `discard`)
> - The `restore` and `discard` commands are entry points that an agent the initial-agent-instructions send there runs. The section omits them, so it is incomplete. What it does say is true.
State: open

## E51 — possible problem: an assertion of the overview is contradicted

Claim: Diagram row: agent-crash-watcher (ned-box, every minute) ──> recover-crashed-seats.py ──> launcher or tmux pane.
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c6db3c481b478830a1784c634a6acd8cd1b1e318-2026-11-12T06-25-19-226589Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The agent-crash-watcher runs only on ned-box. There recover-crashed-seats.py never runs a launcher: it always starts the tmux pane itself. So the "launcher or" in this row cannot happen.
> - recover-crashed-seats.py:645-651 `"""Return the durable checkout’s Mac launcher, or None off macOS."""` ... `if sys.platform == "darwin": ... return None`
> - recover-crashed-seats.py:796 `# This branch bypasses the launcher: preserve its task-store migration and binding,`
> - handoff-agent-crash-watcher.py:1215-1218 `if sys.platform != "linux": print(f"{PROGRAM}: refused: this program watches ned-box's agent-seats and runs only on ned-box`
State: open

## E52 — possible problem: an assertion of the overview is contradicted

Claim: `nn-systems/handoff/session_handoff_field_names__common.py` holds the session-handoff's field names, so renaming a field is one edit there.
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c6db3c481b478830a1784c634a6acd8cd1b1e318-2026-11-12T06-25-19-226589Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Two fields of the session-handoff are named elsewhere: handoff-supervisor.py:380-383 `BACKGROUND_TASK_STARTED_DURING_HANDOFF_DEFERRAL_FIELD_PREFIX = ("background-task-started-during-handoff-deferral-")` and `COLD_READ_FULL_RUN_COMMAND_REFUSED_DURING_HANDOFF_DEFERRAL_FIELD_PREFIX = (...)`.
> - The writer takes them from the supervisor, not from the common module: handoff-write-and-check-supervisor.py:156-159.
> - Renaming them is still one edit, but not in the file this row names.
State: open

## E53 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout leftovers-saving back-on-main program saves the leftovers to a branch it pushes, and only then puts the checkout back on main.
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c6db3c481b478830a1784c634a6acd8cd1b1e318-2026-11-12T06-25-19-226589Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - It puts the checkout back on main even when a push failed: handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `then runs git switch --no-overwrite-ignore -C main origin/main, ... whether or not every push succeeded`
> - :52-55 `a failed push of a leftovers branch ... still lets the checkout go back on main: the unpushed branch stays in the checkout`
State: open

## E54 — possible problem: an assertion of the overview is contradicted

Claim: The task list is written by Claude Code and on ned-box by the agent-crash-watcher. The writer removes completed tasks after comparing with the log-store copy, which transcript-mirror-to-log-store.py writes.
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c6db3c481b478830a1784c634a6acd8cd1b1e318-2026-11-12T06-25-19-226589Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Other programs also write task files:
>   - clean-worktrees.py:221-230 `it closes the tasks that uncommitted-work-snapshots.py restore opens, in every task list on the machine ... marks the task completed, adding a line at the end of its description`
>   - uncommitted-work-snapshots.py:34-37 `opens a task naming the branch on the task list ~/.claude/tasks/<CLAUDE_CODE_TASK_LIST_ID>`
> - The writer also writes the log-store copy and the high-water mark itself:
>   - handoff-write-and-check-supervisor.py:52-54 `The writer first copies each completed task it would remove into the log-store`, and :616-632
>   - handoff-write-and-check-supervisor.py:672-690 (writes `.highwatermark`)
State: open

## E55 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout is put back on main by the back-on-main program, which pushes any leftovers to a `reference-checkout-leftovers-<date>` branch first.
Found by: the overview claim check of 2026-11-12 against commit 1b6fb19aeab73778f234b7552b2f7dfec1ef2cef; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c6db3c481b478830a1784c634a6acd8cd1b1e318-2026-11-12T06-25-19-226589Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The switch to main runs even when a push failed: handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `whether or not every push succeeded`; :52-55
> - The branch may also be an existing leftovers branch rather than a new dated one: :19-20 `the leftovers branch HEAD is already on, else a new branch reference-checkout-leftovers-<YYYY-MM-DD>`
> - The rest of the row is supported: launch-claude-ubuntu:335, launch-claude-mac:288, handoff-supervisor.py:2381, restart program :19
State: open

## E56 — possible problem: an assertion of the overview is contradicted

Claim: Back-on-main program: it saves the leftovers to a branch it pushes, "and only then puts the checkout back on main."
Found by: the overview claim check of 2026-11-13 against commit 37a1c062c8844fead0714d47caeb08918a1ecb4e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/ee73c1ca39b9ff08542df8cb54c437b9534257a8-2026-11-13T00-44-55-143108Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 ``runs `git switch --no-overwrite-ignore -C main origin/main` ... whether or not every push succeeded``
> - handoff-supervisor.py:2288-2290 `which it can be even after a failed push, so a leftovers branch the program could not push stays only in that checkout`
> - "only then" suggests the switch waits for a successful push; it does not.
State: open

## E57 — possible problem: an assertion of the overview is contradicted

Claim: Shared state `worktree-owner.json`: the overview says agent-made worktrees get it from `agent-seat-worktree-create-with-owner-file.py`, other `git worktree add` worktrees from the post-checkout hook, and subagent worktrees "the hook left without one" from the snapshot hook or `clean-worktrees.py`.
Found by: the overview claim check of 2026-11-13 against commit 37a1c062c8844fead0714d47caeb08918a1ecb4e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/ee73c1ca39b9ff08542df8cb54c437b9534257a8-2026-11-13T00-44-55-143108Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - .claude/settings.json:17-22 registers `"WorktreeCreate"` → `nn-systems/general-tools/agent-seat-worktree-create-with-owner-file-claude-code-worktree-create-hook.py`.
> - That hook's file, lines 6-8: `Claude Code runs this hook in place of its own `git worktree add` whenever it makes a worktree: for a subagent started with isolation "worktree", for `claude --worktree`, and for the EnterWorktree tool.`
> - Same file, 13-15: `with --owned-by-agent-session, writes its owner file naming the agent-session`; 19 `A worktree it made carries no Claude Code lock`
> - scripts/agent-seat-worktree-create-with-owner-file.py:31-32: `git worktree add` runs with core.hooksPath emptied, so the post-checkout hook writes nothing there.
> - So subagent and `claude --worktree` worktrees get their owner file from this `WorktreeCreate` hook through the creator, not from the post-checkout hook or the snapshot hook. The hook appears nowhere in the overview. An agent tracing or changing who writes a subagent worktree's owner file would open the post-checkout or snapshot-hook path instead.
State: open

## E58 — possible problem: an assertion of the overview is contradicted

Claim: Shared state, the task list under `~/.claude/tasks/`: "written by Claude Code, and on ned-box by the agent-crash-watcher; completed tasks removed by the writer script, which compares each with its copy in the log-store, ... written by `transcript-mirror-to-log-store.py`."
Found by: the overview claim check of 2026-11-13 against commit 37a1c062c8844fead0714d47caeb08918a1ecb4e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/ee73c1ca39b9ff08542df8cb54c437b9534257a8-2026-11-13T00-44-55-143108Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - handoff-write-and-check-supervisor.py:52-54 `The writer first copies each completed task it would remove into the log-store`; 776 `copy_task_files_to_log_store(`. The writer writes the log-store copy itself.
> - uncommitted-work-snapshots.py:34-35 `opens a task naming the branch on the task list ~/.claude/tasks/<CLAUDE_CODE_TASK_LIST_ID>`
> - clean-worktrees.py:221-230 `it closes the tasks that uncommitted-work-snapshots.py restore opens, in every task list on the machine ... marks the task completed`
> - The list of writers is incomplete.
State: open

## E59 — possible problem: an assertion of the overview is contradicted

Claim: Shared state, the reference-checkout `~/Projects/nedsnodes`: "fast-forwarded to main by launch-claude-ubuntu ..., by launch-claude-mac ..., and, at each session-handoff ..., by every handoff-supervisor that runs from it, and by the restart program."
Found by: the overview claim check of 2026-11-13 against commit 37a1c062c8844fead0714d47caeb08918a1ecb4e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/ee73c1ca39b9ff08542df8cb54c437b9534257a8-2026-11-13T00-44-55-143108Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/checkout-freshness-catch-up.py:63-65 `The machine's reference checkout ... gets a fast-forward-only pull on the same rhythm`
> - Same file, 1896-1899 `reference = reference_checkout_of(root) ... fast_forward_reference_checkout(reference, ...)`, in the Stop-hook path (settings.json:83)
> - Every agent-session's Stop hook also fast-forwards the reference-checkout, and this row leaves it out.
State: open

## E60 — possible problem: an assertion of the overview is contradicted

Claim: `scripts/clean-worktrees.py` keeps a worktree with no owner file, or a locked one, as Claude Code locks a subagent's worktree while the subagent runs.
Found by: the overview claim check of 2026-11-10 against commit a17081fe3b0d0c6092273fa1e910bd22528cdd78; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0e7a172e5aebd6f427e7c0427be6fbb3f2208892-2026-11-10T22-36-22-994931Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Contradicted for worktrees with no owner file. scripts/clean-worktrees.py:63-65 `MERGE-LANE REVIEW CHECKOUTS. A worktree with no owner file directly inside ~/.cache/merge-lane-review-worktrees ... is a merge-lane review checkout` and :70 `It is removed when that pull request was merged or closed at least 24 hours ago`.
> - scripts/worktree-owner-file-read-and-write.py:38-41 `The cleaner never removes a worktree with no owner file, except a merge-lane review checkout`.
> - The locked case matches the overview's qualifier "while the subagent runs": clean-worktrees.py:49-53 unlocks an ended Claude Code lock.
> - The other clauses are supported: :33-36 (owner running), :38-47 (owner stopped: branch for detached commits, work-snapshot) and :5-6 (other than the reference-checkout).
> - Rank: the exception is missing, but an agent relying on the claim would at worst expect a review checkout to be kept; no agent opens the wrong file or loses work.
State: open

## E61 — possible problem: an assertion of the overview is contradicted

Claim: `worktree-owner.json` is written, for each worktree `git worktree add` makes, by the git post-checkout hook. Other writers are the snapshot hook, clean-worktrees.py, the backfill script and the `write` command; it is read by clean-worktrees.py (and through it the first-prompt list) and deleted with the worktree.
Found by: the overview claim check of 2026-11-10 against commit a17081fe3b0d0c6092273fa1e910bd22528cdd78; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0e7a172e5aebd6f427e7c0427be6fbb3f2208892-2026-11-10T22-36-22-994931Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Contradicted on "for each worktree git worktree add makes". scripts/git-client-side-hooks-post-checkout-new-worktree-owner-file-write.py:23-30 `It writes no owner file, and prints nothing: when GIT_AUTHOR_NAME names no agent-seat ...; for the agent-home of the agent-seat ...; for a merge-lane review checkout ...; for the clone's main checkout; when the worktree already has an owner file.`
> - The other writers, readers and the deletion are supported: post-checkout:19; uncommitted-work-snapshot-hook.py:133; clean-worktrees.py:52-53; worktree-owner-file-one-time-backfill...py:238; first-prompt list :102-104; worktree-owner-file-read-and-write.py:8-9.
> - Rank: loose; an agent would not open a wrong file, and the cleaner bullet already says worktrees without owner files exist.
State: open

## E62 — possible problem: an assertion of the overview is contradicted

Claim: `worktree-owner.json`, the owner file: written through the owner-file module (for agent-made worktrees by `agent-seat-worktree-create-with-owner-file.py`, for others by the post-checkout hook, for subagent worktrees by the snapshot hook or clean-worktrees, by restore, by the backfill and the `write` command); read by clean-worktrees and through it the first-prompt list; deleted with the worktree.
Found by: the overview claim check of 2026-11-14 against commit 3585a4a99eb79b679deaf345b491a9cdc0e5bc81; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/13e8611e65b3ef14bc42990d6259a113716ae345-2026-11-14T01-08-07-949987Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The list misses the path by which Claude Code now makes subagent worktrees, and misses readers. nn-systems/general-tools/agent-seat-worktree-create-with-owner-file-claude-code-worktree-create-hook.py:2-7 `"""Claude Code's WorktreeCreate hook: make the worktree with scripts/agent-seat-worktree-create-with-owner-file.py, so it has an owner file from its first second` … `Claude Code runs this hook in place of its own git worktree add whenever it makes a worktree: for a subagent started with isolation "worktree"`, :19 `A worktree it made carries no Claude Code lock`; registered at .claude/settings.json:17-22. So a subagent's worktree gets its owner file from that hook, not only from the snapshot hook or clean-worktrees. Missing readers: scripts/uncommitted-work-snapshot-hook.py:133 `if owner_file.worktree_owner_file_read(worktree) is not None:` and uncommitted-work-snapshots.py:876 `written = owners.worktree_owner_file_read(worktree)`.
State: open

## E63 — possible problem: an assertion of the overview is contradicted

Claim: The task list under `~/.claude/tasks/`: written by Claude Code and, on ned-box, the crash watcher; completed tasks removed by the writer after comparing with the log-store copy that `transcript-mirror-to-log-store.py` writes.
Found by: the overview claim check of 2026-11-14 against commit 3585a4a99eb79b679deaf345b491a9cdc0e5bc81; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/13e8611e65b3ef14bc42990d6259a113716ae345-2026-11-14T01-08-07-949987Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The writer list is incomplete. nn-systems/handoff/uncommitted-work-snapshots.py:907-912 `task_list = Path.home() / ".claude" / "tasks" / environment[TASK_LIST_ENVIRONMENT_VARIABLE]` … `task_id = agent_seat_task_list.agent_seat_task_list_new_pending_task_write(` (`restore` opens a task); scripts/clean-worktrees.py:231-240 `Last, it closes the tasks that uncommitted-work-snapshots.py restore opens, in every task list on the machine` … `marks the task completed, adding a line at the end of its description`. The rest is supported: handoff-agent-crash-watcher.py:49-51; writer :826-857; transcript-mirror-to-log-store.py:191.
State: open

## E64 — possible problem: an assertion of the overview is contradicted

Claim: Entry points: the install scripts by a person; the `list` command of `uncommitted-work-snapshots.py` by a person or an agent its initial-agent-instructions send there; the `write` and `show` commands of the owner-file module by a person or a program that makes a worktree.
Found by: the overview claim check of 2026-11-14 against commit 3585a4a99eb79b679deaf345b491a9cdc0e5bc81; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/13e8611e65b3ef14bc42990d6259a113716ae345-2026-11-14T01-08-07-949987Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The install scripts and the owner-file module's commands are supported (worktree-owner-file-read-and-write.py:29-31, :47-53). The row is incomplete for `uncommitted-work-snapshots.py`: the first prompt also sends the agent to its `restore` and `discard` commands. uncommitted-work-snapshots.py:648 `3. Run the entry's command. To keep one file or more, run restore, ... To keep nothing, run python3 {module} discard <ref>.`, and :1098-1108 `if arguments[:1] == ["restore"]:` … `if arguments[:1] == ["discard"]:`.
State: open

## E65 — possible problem: an assertion of the overview is contradicted

Claim: Otherwise it starts fresh when an exit is recorded, and else resumes the agent-seat's last transcript worth resuming.
Found by: the overview claim check of 2026-11-14 against commit d98d1e81554cdefccf4b16f1d39b50b1bbf65653; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/f57c91037638ae05276ed23fc9fc601e7b88cb4c-2026-11-14T04-26-52-843322Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:2557-2560 `if (not settings.resume_session_id and not settings.first_prompt_wins_over_crashed_transcript and ignition_plan is None and agent_exit_record_from_supervisor_state(state) is None):`
> - With `--first-prompt-file-wins-over-crashed-transcript` it also starts fresh, with no exit recorded. recover-crashed-seats.py:237 passes that flag for its fresh start from a conversation-tail.
> - The sentence leaves this exception out. Component 57's sentence ("starting fresh, from its newest conversation-tail") still lets a reader reconcile it.
State: open

## E66 — possible problem: an assertion of the overview is contradicted

Claim: The agent-seat's task list under `~/.claude/tasks/` is written by Claude Code and, on ned-box, by the agent-crash-watcher; completed tasks are removed by the writer script.
Found by: the overview claim check of 2026-11-14 against commit d98d1e81554cdefccf4b16f1d39b50b1bbf65653; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/f57c91037638ae05276ed23fc9fc601e7b88cb4c-2026-11-14T04-26-52-843322Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/clean-worktrees.py:2015-2025 rewrites task files as completed: `task = dict(task, status="completed", ...` … `os.replace(partial, task_file)`. Its docstring at :231-232 says "it closes the tasks that `uncommitted-work-snapshots.py restore` opens, in every task list on the machine".
> - nn-systems/handoff/uncommitted-work-snapshots.py:911 `task_id = agent_seat_task_list.agent_seat_task_list_new_pending_task_write(`
> - The bullet's list of writers leaves out these two programs.
State: open

## E67 — possible problem: an assertion of the overview is contradicted

Claim: At its first launch the handoff-supervisor carries out a waiting session-handoff, unless started with `--resume-session-id`. Otherwise it starts fresh when an exit is recorded, and else resumes the agent-seat's last transcript worth resuming. It stops when it cannot read the transcript folder.
Found by: the overview claim check of 2026-11-14 against commit 56961de1b02f8a441103351cb9fbe8babb42f747; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/bbb03c74963a8d4e24b5995e60af59e18694977b-2026-11-14T09-19-30-985666Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:2582-2585 "if (not settings.resume_session_id and not settings.first_prompt_wins_over_crashed_transcript and ignition_plan is None and agent_exit_record_from_supervisor_state(state) is None):"
> - The handoff-supervisor also starts fresh, with no exit recorded, when it is given `--first-prompt-file-wins-over-crashed-transcript` (help text at 2829-2834). `recover-crashed-seats.py` passes that flag (scripts/recover-crashed-seats.py:237). The "else resumes" rule leaves this case out.
State: open

## E68 — possible problem: an assertion of the overview is contradicted

Claim: The back-on-main program saves the reference-checkout's leftovers to a branch it pushes, and only then puts the checkout back on main.
Found by: the overview claim check of 2026-11-14 against commit 56961de1b02f8a441103351cb9fbe8babb42f747; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/bbb03c74963a8d4e24b5995e60af59e18694977b-2026-11-14T09-19-30-985666Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 "then runs `git switch --no-overwrite-ignore -C main origin/main` ... whether or not every push succeeded"
> - same file:52-54 "a failed push of a leftovers branch ... still lets the checkout go back on main: the unpushed branch stays in the checkout"
> - "Only then" wrongly implies the push has succeeded before the switch. A local branch holds the leftovers, but the push may have failed.
State: open

## E69 — possible problem: an assertion of the overview is contradicted

Claim: The task list's completed tasks are removed by the writer script, which compares each with its log-store copy, written by `transcript-mirror-to-log-store.py`.
Found by: the overview claim check of 2026-11-14 against commit 56961de1b02f8a441103351cb9fbe8babb42f747; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/bbb03c74963a8d4e24b5995e60af59e18694977b-2026-11-14T09-19-30-985666Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-write-and-check-supervisor.py:52-54 "The writer first copies each completed task it would remove into the log-store, and removes it only when the log-store's copy then has the same bytes"
> - same file:834 "copy_task_files_to_log_store(host, list_directory, store_list_directory, candidate_names)"
> - The writer script is also a writer of the log-store copy it compares against; the overview names only the mirror.
State: open

## E70 — possible problem: an assertion of the overview is contradicted

Claim: At its first launch the handoff-supervisor carries out a waiting session-handoff (or, with `--resume-session-id`, marks it consumed and resumes); otherwise it starts fresh when an exit is recorded, "and else resumes the agent-seat's last transcript worth resuming", stopping when it cannot read the transcript folder.
Found by: the overview claim check of 2026-11-14 against commit 679d9a2a881f3bbe08cdb0db0b96532e1f347ef3; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/7ffa7a73a4c9377f84501627c7a50ad9bae58f89-2026-11-14T11-05-28-042311Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The "else resumes" branch has two exceptions the sentence leaves out, so an agent cannot predict a fresh start from it:
> - nn-systems/handoff/handoff-supervisor.py:2583 `and not settings.first_prompt_wins_over_crashed_transcript` — `--first-prompt-file-wins-over-crashed-transcript` skips the resume.
> - handoff-supervisor.py:2610-2612 `else: print("handoff-supervisor: no waiting handoff and no recorded exit, and " f"nothing worth resuming ({by_hand_detail}); starting fresh")` — with no transcript worth resuming it starts fresh.
> The rest is borne out: :2527-2537 (marks a waiting handoff consumed under --resume-session-id), :2540-2578 (carries out a waiting handoff), :2589-2597 (stops when the folder cannot be read).
State: open

## E71 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout leftovers program saves the checkout's leftovers to a branch it pushes, "and only then puts the checkout back on main".
Found by: the overview claim check of 2026-11-14 against commit 679d9a2a881f3bbe08cdb0db0b96532e1f347ef3; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/7ffa7a73a4c9377f84501627c7a50ad9bae58f89-2026-11-14T11-05-28-042311Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The checkout goes back on main whether or not the push succeeded:
> - handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29: `then runs git switch --no-overwrite-ignore -C main origin/main ... whether or not every push succeeded, because every agent-seat's git hooks and the cron jobs run from this checkout`.
> - Same file, :52-54: `a failed push of a leftovers branch ... still lets the checkout go back on main: the unpushed branch stays in the checkout`.
> A reader of "only then" would take a checkout back on main as proof that the leftovers reached origin.
State: open

## E72 — possible problem: an assertion of the overview is contradicted

Claim: The agent-seat's task list under `~/.claude/tasks/` is "written by Claude Code, and on ned-box by the agent-crash-watcher"; completed tasks are removed by the writer script.
Found by: the overview claim check of 2026-11-14 against commit 679d9a2a881f3bbe08cdb0db0b96532e1f347ef3; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/7ffa7a73a4c9377f84501627c7a50ad9bae58f89-2026-11-14T11-05-28-042311Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> Two more programs write it:
> - nn-systems/handoff/uncommitted-work-snapshots.py:911-912: `task_id = agent_seat_task_list.agent_seat_task_list_new_pending_task_write(task_list, subject, description, metadata)` — restore opens a task.
> - scripts/clean-worktrees.py:236-245: `Last, it closes the tasks that uncommitted-work-snapshots.py restore opens, in every task list on the machine ... marks the task completed, adding a line at the end of its description`.
State: open

## E73 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout `~/Projects/nedsnodes` is fast-forwarded by the launchers, by every supervisor running from it at each non-consulting session-handoff, and by the restart program. It is put back on main by the leftovers program, "which pushes any leftovers in it to a reference-checkout-leftovers-<date> branch first".
Found by: the overview claim check of 2026-11-14 against commit 679d9a2a881f3bbe08cdb0db0b96532e1f347ef3; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/7ffa7a73a4c9377f84501627c7a50ad9bae58f89-2026-11-14T11-05-28-042311Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> Two problems:
> - The writer list leaves out the Stop hook, which fast-forwards the reference-checkout during every agent-session. scripts/checkout-freshness-catch-up.py:11 `Wired as a Stop hook, so it runs at every turn boundary.` and :63-65 `The machine's reference checkout — the main worktree of the same repository, parked on main — gets a fast-forward-only pull on the same rhythm`.
> - "Pushes ... first" is contradicted, as in assertion 57. handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `... whether or not every push succeeded` and :19-20 (the branch can be the leftovers branch HEAD is already on).
> The other writers are borne out: launch-claude-ubuntu:335, launch-claude-mac:288, handoff-supervisor.py:2431-2432, restart program:19.
State: open

## E74 — possible problem: an assertion of the overview is contradicted

Claim: Invariant: no program but the handoff-supervisor starts or resumes an agent-seat's agent-session, apart from `scripts/ghi-guide-ask.py`, which starts and resumes the ghi-guide's agent-sessions itself.
Found by: the overview claim check of 2026-11-14 against commit 8b7af67ce5344461608f1b010f4a1ef2a2845c10; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/79ff41aec0a056755c485ecb8d1cbd4d082ddd85-2026-11-14T11-55-04-444110Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - docs/nedsnodes-wiki/nedsnodes-glossary.md:60: "**guide-agent** — ... It is not an agent-seat: a script runs it one question at a time, with no seat-brief and no handoffs". ghi-guide is a guide-agent (glossary:56), so `ghi-guide-ask.py` is not an exception to a rule about agent-seats; the "apart from" clause wrongly implies that ghi-guide is an agent-seat.
> - The rule itself holds. A search for `--resume` in *.py found these callers outside the handoff-system: ghi-guide-ask.py:580, merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py:394 and run-codex-task-from-brief.py. None of them starts an agent-seat's agent-session.
> - No agent would act wrongly on it: the wording is loose, not wrong.
State: open

## E75 — possible problem: an assertion of the overview is contradicted

Claim: The agent-seat's task list is written by Claude Code, and on ned-box by the agent-crash-watcher; completed tasks are removed by the writer script.
Found by: the overview claim check of 2026-11-14 against commit 8b7af67ce5344461608f1b010f4a1ef2a2845c10; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/79ff41aec0a056755c485ecb8d1cbd4d082ddd85-2026-11-14T11-55-04-444110Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/uncommitted-work-snapshots.py:34-36: "opens a task naming the branch on the task list ~/.claude/tasks/<CLAUDE_CODE_TASK_LIST_ID>"
> - scripts/clean-worktrees.py:236-245: "it closes the tasks that `uncommitted-work-snapshots.py restore` opens, in every task list on the machine ... marks the task completed, adding a line at the end of its description"
> - Two components of this system also write task files, and the entry leaves them out. Readers are missing too: the first-prompt list (first-prompt list:27-31) and `clean-worktrees.py`'s `-D` check (clean-worktrees.py:158-163).
> - The entry is incomplete rather than misleading on any one action.
State: open

## E76 — possible problem: an assertion of the overview is contradicted

Claim: The name `<session>-handoff-deferred` is spelled only in `handoff_deferred_marker_and_refused_commands_files__common.py`, which each reader loads.
Found by: the overview claim check of 2026-11-15 against commit bc19cd32d263123a0dd057b1b97c5508db5650e6; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/e70fbebefd630555cf9348a1bf6fd2bda21c0ea6-2026-11-15T19-52-50-377663Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The code constant is only in the common module (`handoff_deferred_marker_and_refused_commands_files__common.py:34 HANDOFF_DEFERRED_MARKER_SUFFIX = "-handoff-deferred"`), but the threshold hook's docstring spells it too: scripts/handoff-context-threshold-hook.py:7 `<session>-handoff-deferred in ~/.claude/handoffs/, while Claude Code's background_tasks list`, and :13 `while <session>-handoff-deferred`.
> - "Defined only in" would be accurate. A rename would leave that docstring stale, but no program would break.
State: open

## E77 — possible problem: an assertion of the overview is contradicted

Claim: Back-on-main program "saves the checkout's leftovers ... to a branch it pushes, and only then puts the checkout back on main."
Found by: the overview claim check of 2026-11-17 against commit 1009d545503c4d5284aff3bf319bfb4f255ae3d7; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c88a937f0b92541c5208190d8e883142f26c4fe5-2026-11-17T06-14-27-360390Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The program puts the checkout back on main even when the push failed. A branch does hold the leftovers first, but the push is not a precondition.
> - nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `which puts the local main at origin/main and checks it out, whether or not every push succeeded`
> - :51-54 `except a failed push of a leftovers branch ... which still lets the checkout go back on main: the unpushed branch stays in the checkout`
> - handoff-supervisor.py:2333-2335 `which it can be even after a failed push`
> - Suggested wording: "saves them on a branch, pushes it, and then puts the checkout back on main, even when the push failed."
State: open

## E78 — possible problem: an assertion of the overview is contradicted

Claim: The `list` command of `uncommitted-work-snapshots.py` is run by a person, or by an agent its initial-agent-instructions send there.
Found by: the overview claim check of 2026-11-20 against commit 01244b69d330737fa2f0d29044889d0979ec8070; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/a344ba612326904a96aaab99bb1f5566f5d0ac9b-2026-11-20T01-59-50-593666Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The statement is true as far as it goes, but as this module's only entry-point line it leaves out the commands the initial-agent-instructions actually send agents to. nn-systems/handoff/uncommitted-work-snapshots.py:649 `3. Run the entry's command. To keep one file or more, run \`restore\` ... To keep nothing, run \`python3 {module} discard <ref>\`.` and :13-17 `each entry ending with the restore or discard command that handles it`. The `list` command appears there only for overflow or a listing failure (:702, :709). Entry points should also name `restore` and `discard` (usage at :29-40). No agent would act wrongly, because the restore steps in the prompt are complete.
State: open

## E79 — possible problem: an assertion of the overview is contradicted

Claim: `nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py` saves the checkout's leftovers, its uncommitted changes and the commits origin/main lacks, to a branch it pushes, and only then puts the checkout back on main.
Found by: the overview claim check of 2026-11-20 against commit b514ec8e38942e3ac569f16e463c20b8f3f58325; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/5fa922f2469933a9d9ddf29d20ac8c77d366d8d7-2026-11-20T05-09-06-423719Z.md.
Fixed by: a follow-up pull request, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The program puts the checkout back on main even when the push failed. "Only then" says the leftovers are on origin whenever the checkout is back on main, which is not always so.
> - `nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29`: "runs `git switch --no-overwrite-ignore -C main origin/main`, which puts the local main at origin/main and checks it out, whether or not every push succeeded".
> - Same file, lines 52-54: "a failed push of a leftovers branch ... still lets the checkout go back on main: the unpushed branch stays in the checkout".
> - `nn-systems/handoff/handoff-supervisor.py:2443-2445`: "which it can be even after a failed push, so a leftovers branch the program could not push stays only in that checkout".
> - Ranked fix-later: the program's own failure message names any unpushed branch, so no agent would open the wrong file or lose work by relying on the overview's wording.
State: open

## E80 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout leftovers-saving back-on-main program "saves the checkout's leftovers ... to a branch it pushes, and only then puts the checkout back on main".
Found by: the overview claim check of 2026-11-20 against commit b514ec8e38942e3ac569f16e463c20b8f3f58325; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/16d3a52c7f9862948c5d6e23537830afa292141a-2026-11-20T16-52-04-140839Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:27-29 `then runs git switch --no-overwrite-ignore -C main origin/main ... whether or not every push succeeded`. Also :52-54 `except a failed push of a leftovers branch ..., which still lets the checkout go back on main: the unpushed branch stays in the checkout`. The switch does not wait for a successful push, so "only then" is wrong. No agent acts wrongly on it, though: the successor notice (handoff-supervisor.py:2444-2445) already says an unpushed branch stays in the checkout. The rest of the sentence (the supervisor calls `put_reference_checkout_back_on_main` itself, and the successor runs the program when that call failed) is supported at handoff-supervisor.py:2541-2549.
State: open

## E81 — possible problem: an assertion of the overview is contradicted

Claim: `clean-worktrees.py` removal rules, including "a worktree locked by Claude Code for a subagent whose process has ended is unlocked by `--remove` and then judged like any other".
Found by: the overview claim check of 2026-11-20 against commit 47b7f0bb3e3416391f4f8a5b8145fe577bf12443; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2f0219bf69a7d6aa36f34ae8b162971021b35cfb-2026-11-20T16-40-42-343880Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The process in Claude Code's lock is the dispatching agent-session's `claude`, not a process of the subagent.
> - worktree-owner-file-read-and-write.py:32-34 "locks it while the subagent runs with the reason "claude agent agent-<id> (pid N start M)", N being the dispatching agent-session's `claude` process"
> - clean-worktrees.py:80-87 "once no process N that started at T runs ... --remove unlocks the worktree, first writing it an owner file ... naming that ended agent-session"
> - The other rules in the sentence hold: clean-worktrees.py:60-67 and :397 for idle worktrees, :94-101 and :395 for merge-lane review checkouts, and :44-58 for the owner rules.
State: open


## E82 — possible problem: an assertion of the overview is contradicted

Claim: Shared state `worktree-owner.json`, including "or by `clean-worktrees.py` once that subagent's `claude` process has ended".
Found by: the overview claim check of 2026-11-20 against commit 47b7f0bb3e3416391f4f8a5b8145fe577bf12443; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/2f0219bf69a7d6aa36f34ae8b162971021b35cfb-2026-11-20T16-40-42-343880Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The process is the dispatching agent-session's `claude`, not the subagent's.
> - worktree-owner-file-read-and-write.py:32-34 "N being the dispatching agent-session's `claude` process"
> - clean-worktrees.py:80-86 "once no process N that started at T runs ... writing it an owner file ... naming that ended agent-session"
> - The rest of the bullet holds:
>   - agent-seat-worktree-create-with-owner-file.py:197 `core.hooksPath={NO_HOOKS_DIRECTORY}`;
>   - the WorktreeCreate hook, line 39, runs that creator;
>   - the post-checkout program writes owner files (git-client-side-hooks-post-checkout-new-worktree-owner-file-write.py:125);
>   - the first-prompt list reads them through cleaner.owner_file (first-prompt list:220).
State: open

## E83 — possible problem: an assertion of the overview is contradicted

Claim: When the reference-checkout will not fast-forward, the handoff-supervisor first runs `put_reference_checkout_back_on_main` itself, which pushes the leftovers to a branch and puts the checkout on main, telling neither the successor nor the user of that branch.
Found by: the overview claim check of 2026-11-20 against commit 47b7f0bb3e3416391f4f8a5b8145fe577bf12443; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/647886af1c9d2fa3397ba77e449e9e8a4b7a0592-2026-11-20T21-10-19-612538Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Contradicting line: nn-systems/handoff/handoff-supervisor.py:2550-2552 `print("handoff-supervisor: " + reference_checkout_back_on_main.reference_checkout_back_on_main_success_line_build(REFERENCE_CHECKOUT, main_commit, leftovers_branches))`. The builder at nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:252 writes `saved = (f"its leftovers are saved on {', '.join(pushed)}, pushed to origin" if pushed`. So the branch is named on the handoff-supervisor's console, the agent-seat's tmux pane in the user's window.
> - The rest holds (handoff-supervisor.py:2537-2543). The supervisor's docstring at :34-35 says the same as the overview (`neither the successor nor the user is told of such a branch`), and the successor's prompt does leave the branch out. Suggested wording: "telling the successor nothing of that branch, and naming it only on its console".
State: open

## E84 — possible problem: an assertion of the overview is unsupported

Claim: The `write` and `show` commands of `worktree-owner-file-read-and-write.py` are run by a person or a program that makes a worktree.
Found by: the overview claim check of 2026-11-21 against commit c7649888100205e621797733c4b427f2d7780774; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0ae94a6ad31b71e3e070f208141221ca844ed9e5-2026-11-21T05-14-37-035894Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> Files read: scripts/worktree-owner-file-read-and-write.py (usage :47-54), scripts/agent-seat-worktree-create-with-owner-file.py, scripts/git-client-side-hooks-post-checkout-new-worktree-owner-file-write.py, scripts/worktree-owner-file-one-time-backfill-for-existing-worktrees-with-none.py, nn-systems/handoff/uncommitted-work-snapshots.py. Searches: Grep `"write", "--agent-(seat|session)"|'write', '--agent` in *.py finds only the module and its test. Grep for `worktree-owner-file-read-and-write.py (write|show)` finds only text telling a person or agent to run `write` (post-checkout program :67, backfill :58, :254). Programs that make a worktree call the module's functions in-process (uncommitted-work-snapshot-hook.py:135, uncommitted-work-snapshots.py:906) rather than run the commands. So the commands' starters are a person or an agent that a failure message sends there, not a program.
State: open

## E85 — possible problem: an assertion of the overview is contradicted

Claim: A first prompt given on the handoff-supervisor's command line reaches the agent-session ending with a line the handoff-supervisor adds, which `search-user-messages-in-transcripts.py` uses to tell that prompt from the user's words.
Found by: the overview claim check of 2026-11-22 against commit 207496674d80fc7463c7e967e341cb065405f1ec; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/02bdaad64ba6c71ffdd42af729a5923f5125e48a-2026-11-22T09-07-46-069758Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The line is added at the end of the given prompt: nn-systems/handoff/handoff-supervisor.py:313-315 `return f"{first_prompt}\n\n{FIRST_PROMPT_FROM_LAUNCH_COMMAND_NOT_TYPED_BY_THE_USER_LINE}"`.
> - But the prompt then has the leftovers appended after that line, because a first prompt has no next-step heading: :2829-2831, and :1957-1958 `if not next_step_heading:` / `return f"{prompt}\n\n{inserted}"`. So whenever the agent-seat has a leftover, the prompt that reaches the agent-session does not end with the line.
> - The reader checks containment, not the ending: scripts/search-user-messages-in-transcripts.py:54 `# Each phrase is inside every prompt of one kind, wherever it falls in that prompt.` and :70 `or any(phrase in text for phrase in LAUNCH_PROMPT_PHRASES))`.
> - "Ending with" is loose wording. It would mislead only a reader who wrote a new end-of-text check without looking at the existing reader.
State: open

## E86 — possible problem: an assertion of the overview is contradicted

Claim: clean-worktrees.py: "a worktree locked by Claude Code for a subagent whose process has ended is unlocked by `--remove` and then judged like any other" (and the rest of its worktree-removal rules).
Found by: the overview claim check of 2026-11-21 against commit 6c4e193fbe3683f3908c350df73ffd7bfb9c71bc; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/664e10840859a7dc9c96184fb499bb7b5854fc8d-2026-11-21T04-10-44-266989Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/clean-worktrees.py:88-90 "When no agent-seat's transcripts name the subagent, or more than one's do, the worktree is kept, locked, and named on a line of its own for the user to keep or delete."
> - The overview states the unlock with no condition. The rest of the sentence matches 6-79, 95-117 (idle at 2 days, review checkout at 24 hours, owner rules).
State: open

## E87 — possible problem: an assertion of the overview is contradicted

Claim: "A handoff-supervisor that outlives its agent-session records the exit before it exits ... A handoff-supervisor restarted on main's code that cannot start, for want of the token or its lock, or one that fails with an error it does not handle, exits without a record ... so does one that, about to resume an agent-session, cannot read that agent-session's transcript."
Found by: the overview claim check of 2026-11-21 against commit 6c4e193fbe3683f3908c350df73ffd7bfb9c71bc; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/664e10840859a7dc9c96184fb499bb7b5854fc8d-2026-11-21T04-10-44-266989Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:2914-2916 `if shutil.which(arguments.agent_command) is None: ... return 3`
> - handoff-supervisor.py:2912-2913 `parser.error(f"--cd is not a directory: ...")`
> - A restarted supervisor also exits without a record through these two handled paths, which the overview's list of exceptions leaves out. The rest matches 2747, 2776-2779, 2683-2686.
State: open

## E88 — possible problem: an assertion of the overview is contradicted

Claim: "The /handoff skill and the writer script: the agent, when the threshold hook asks or the user requests a session-handoff."
Found by: the overview claim check of 2026-11-21 against commit 6c4e193fbe3683f3908c350df73ffd7bfb9c71bc; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/664e10840859a7dc9c96184fb499bb7b5854fc8d-2026-11-21T04-10-44-266989Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py:422 "If you are the agent-seat {seat}: write your session-handoff now with the /handoff skill"
> - The restart program also triggers the skill. The successor-prompt notice at handoff-supervisor.py:2371-2375 sends the agent there too.
State: open

## E89 — possible problem: an assertion of the overview is contradicted

Claim: It deletes a local branch other than main that no worktree has checked out, and no other branch: with `git branch -d`, one whose commits are all on origin/main; otherwise with `git branch -D`, one that is the head branch of a merged or closed pull request and whose tip equals that pull request's `refs/pull/<number>/head`.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `scripts/clean-worktrees.py:203-207` `--force-delete-branch keeps` / `the branch when it is main,` / `does not exist, is checked out in a worktree, cannot be checked against the` / `pull requests, or is the head branch of an open pull request; otherwise it` / `deletes it with git branch -D`. `:201-202` also deletes a named worktree's branch with `-D` `even when origin/main lacks some of its commits`. The sentence holds for `--remove`, and the overview's Entry points name the one-branch commands, so no agent is misdirected.
State: open

## E90 — possible problem: an assertion of the overview is contradicted

Claim: when a session-handoff waits, it leaves that session-handoff to a new handoff-supervisor, unless the session-handoff asks for the user to be consulted, when it leaves the agent-seat down.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `scripts/recover-crashed-seats.py:1232-1237` `if verdict == "seat-asked-to-be-consulted":` / `counter, reason = detail` / `if restart_at_the_operators_word:` … `launch_exit_code = launch(name, seat_directory, handoff_directory, "")`. After an operator's yes at the leftover-shell question it does launch a new supervisor, which then asks its own restart question (`:1244-1247`).
State: open

## E91 — possible problem: an assertion of the overview is contradicted

Claim: Without one, at a session-handoff that does not consult the user, it exits, leaving the agent-session running and the session-handoff unconsumed for a handoff-supervisor that has one.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `nn-systems/handoff/handoff-supervisor.py:2289` `# Check the file before exit: a headless session can write its handoff and exit in the same turn.`; `:2298-2302` returns the fields even when the child has exited; `:2819-2827` then exits. In that case the agent-session is not left running. The session-handoff is still left unconsumed.
State: open

## E92 — possible problem: an assertion of the overview is contradicted

Claim: A handoff-supervisor that outlives its agent-session records the exit before it exits, so `recover-crashed-seats.py` and the agent-crash-watcher can tell an agent-seat its handoff-supervisor left down from one that crashed.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `nn-systems/handoff/handoff-supervisor.py:2289` `# Check the file before exit: a headless session can write its handoff and exit in the same turn.`; `:2819-2827` returns 0 with no `record_agent_exit_in_supervisor_state` call when it has no terminal. The overview's listed exceptions do not include this path. A waiting session-handoff still keeps recovery from reading it as a crash.
State: open

## E93 — possible problem: an assertion of the overview is contradicted

Claim: `<session>-handoff-asked` and `<session>-handoff-deferred`, keyed by Claude Code session ID: written by `handoff-context-threshold-hook.py`; read by it and by `scripts/agent-seat-due-task-raise-hook.py`.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:121-122` `threshold = module_from_path("handoff_context_threshold_hook", THRESHOLD_HOOK_PATH)` / `marker = threshold.handoff_asked_marker_path(session_id)`. This registered `UserPromptSubmit` hook (`.claude/settings.json:78`) also reads the first marker, and the overview omits it. It takes the path from the threshold hook, so a rename would not break it.
State: open

## E94 — possible problem: an assertion of the overview is contradicted

Claim: `NEDSNODES_HANDOFF_SUPERVISOR_AGENT_NAME`, `NEDSNODES_HANDOFF_SUPERVISOR_WORKING_DIRECTORY` and `NEDSNODES_HANDOFF_SUPERVISOR_SESSION_ID`: set by `handoff-supervisor.py` for its agent-session; read by `handoff-write-and-check-supervisor.py`.
Found by: the overview claim check of 2026-11-23 against commit 69fa4ecc22e3bbedb07e4c5ddd5cca4ad3ff4928; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/726a5d4794a1fe4426c5391ac0f96a9056706454-2026-11-23T15-00-43-576182Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> `nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:94` `return os.environ.get(supervisor.HANDOFF_SUPERVISOR_AGENT_NAME_ENVIRONMENT_VARIABLE, "").strip()`. This hook also reads the first variable. It takes the name from the supervisor's constant, so a rename would not break it.
State: open

## E95 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-supervisor-state.json`, holding the heartbeat, the exit record and the consumed `session-handoff-sequence-number`: written only by `handoff-supervisor.py`; read by the writer script, `resupervise-seat.py`, `recover-crashed-seats.py`, `restart-live-seats-at-login.py`, the agent-crash-watcher, the restart program and `scripts/agent-seat-idle-sweep-verdicts-print.py`.
Found by: the overview claim check of 2026-11-25 against commit da0fad270c5dae7d5cf5f7d8f571ad1cfe525e38; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/bb9a9e87cc03b3871cb4651a5a7190164b132c0e-2026-11-25T00-42-47-556044Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py:700 `path = verdicts_print.supervisor.supervisor_state_path(Path(handoff_directory).expanduser(), seat)`
> - scripts/merge-lane-open-prs-not-changes-requested-count-then-next-agent-seat-go-ahead-to-open-surviving-mutant-test-prs.py:275 `state_path = idle_sweep.verdicts_print.supervisor.supervisor_state_path(HANDOFF_DIRECTORY,`
> - scripts/save-uncommitted-scratch-worktrees-before-reboot.py:40 `whose ~/.claude/handoffs/<seat>-supervisor-state.json is still on this`
> - The reader list leaves out these three programs. The writer half ("written only by handoff-supervisor.py") is supported by handoff-supervisor.py:705-714. The list is incomplete, and no agent would open a wrong file on it.
State: open

## E96 — possible problem: an assertion of the overview is contradicted

Claim: "Transcripts under `~/.claude/projects/`: written by Claude Code; read by the extractor, the threshold hook, the post-compaction hook, the writer script, the handoff-supervisor, `agent_seat_transcript_worth_resuming__common.py`, `recover-crashed-seats.py`, the restart program, the agent-crash-watcher and the Remote Control reconnect watcher."
Found by: the overview claim check of 2026-11-24 against commit 1f42f397daf844a568843b2a79dbfbc9e22735dd; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/40b7e8debb1bd81ee40f7db58e6252af5fc4ab96-2026-11-24T10-55-19-144212Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The list leaves out nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py, which reads the agent-session's transcript for its title: :10-13 `The line names the new agent-session by this agent-session's current title, the customTitle of the last custom-title record in its transcript`.
> - The agent-crash-watcher reads no transcript itself. It only builds the folder path (nn-systems/handoff/handoff-agent-crash-watcher.py:1195) and reads transcripts only through recovery's `assess_seat` (:1187).
State: open

## E97 — possible problem: an assertion of the overview is contradicted

Claim: Stop-typing hook (line 37): "naming the new agent-session by the title the user gave the current agent-session in claude.ai, which the new one keeps, or else by the agent-seat's name"
Found by: the overview claim check of 2026-11-25 against commit d284cb2683fa3800b4600bf974fa22a8ab7fe053; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b164e854de15dc9f1b625ec979346500d49b13e6-2026-11-25T23-03-34-128213Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - When there is no title, the hook falls back to the agent-seat's stored Remote Control name, and only then to the agent-seat's name. nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:94-96 "# The handoff-supervisor launches the successor under the stored name ..." then `return remote_control_name_common.handoff_remote_control_name_read_stored_or_default_to_agent_seat_name(agent_seat)`
> - The rest of the sentence is supported: UserPromptSubmit at .claude/settings.json:87-88; "once per marker file" at :17; "The message itself always goes through unchanged" at :8.
State: open

## E98 — possible problem: an assertion of the overview is contradicted

Claim: Shared state `<seat>-remote-control-name` (line 91): "read through the same module by the handoff-supervisor at each launch and by the Remote Control reconnect watcher"
Found by: the overview claim check of 2026-11-25 against commit d284cb2683fa3800b4600bf974fa22a8ab7fe053; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/b164e854de15dc9f1b625ec979346500d49b13e6-2026-11-25T23-03-34-128213Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The stop-typing hook also reads the file through that module: nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:96 `return remote_control_name_common.handoff_remote_control_name_read_stored_or_default_to_agent_seat_name(agent_seat)`
> - The handoff-supervisor also reads it at the session-handoff, not only at launch: handoff-supervisor.py:2591. The list of readers is incomplete.
State: open

## E99 — possible problem: an assertion of the overview is contradicted

Claim: Hooks inside the agent-session ask for the session-handoff, keep work-snapshots, tell the user to stop typing once a session-handoff is asked for, and store the title the user gives the agent-session in claude.ai, which Claude Code records in the transcript, and reach the handoff-supervisor only through files on the machine.
Found by: the overview claim check of 2026-11-25 against commit d284cb2683fa3800b4600bf974fa22a8ab7fe053; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f24f2854d9d2ae9f5c84459183522eab1b103ee-2026-11-25T23-15-13-997309Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The list of what the system's hooks do is incomplete. A MessageDisplay hook of this system shows the user the last lines of the conversation-tail above the successor's first message. Neither this sentence nor the rest of the overview names it, and Shared state leaves out the file it reads.
> - `.claude/settings.json:38-43` `"MessageDisplay": [ ... nn-systems/handoff/handoff-successor-conversation-tail-last-lines-first-message-display-hook.py"`
> - `nn-systems/handoff/handoff-successor-conversation-tail-last-lines-first-message-display-hook.py:2` `"""Show the user the end of the last session's dialog above a session-handoff successor's first message.`
> - `nn-systems/handoff/handoff-supervisor.py:2932-2933` `conversation_tail_last_lines_display_file_write(settings.handoff_directory, session_id, conversation_tail_path_for_next_launch)`. This file is `<session id>-conversation-tail-last-lines-for-first-message-display.md` in `~/.claude/handoffs/` (hook docstring, line 7).
> - The post-compaction hook, which the Components section does list, is also missing from this sentence.
State: open

## E100 — possible problem: an assertion of the overview is contradicted

Claim: For agent-instructions-editor alone, they carry an overview refresh reminder for each system whose code has moved past the commit its nn-architecture-overview names, except one an open pull request changes.
Found by: the overview claim check of 2026-11-26 against commit a657b0fb67c1d98c7b6bda494dfd5e2713b141b2; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/d8edd79c57e872b74173b911f371eeb28b01990c-2026-11-26T00-21-29-490925Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> "Whose code has moved" is wider than what the check counts. handoff-supervisor.py:1758 `pathspecs = [f"nn-systems/{system}/", f":(exclude)nn-systems/{system}/*.md"]` counts only commits under `nn-systems/<system>/`. A system's code outside that directory triggers no reminder, and most of this system's code is outside it: `scripts/recover-crashed-seats.py`, `scripts/handoff-extract-conversation.py`, `scripts/clean-worktrees.py`, the launchers. The agent-seat restriction and the pull-request exception are supported: :534 `AGENT_SEAT_GIVEN_OVERVIEW_REFRESH_LINES = "agent-instructions-editor"`, :1813-1819.
State: open

## E101 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-dialog-NNNN.md` and `-complete.md` are written by the extractor and read by the successor, and by recovery when no transcript is worth resuming.
Found by: the overview claim check of 2026-11-26 against commit a657b0fb67c1d98c7b6bda494dfd5e2713b141b2; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/d8edd79c57e872b74173b911f371eeb28b01990c-2026-11-26T00-21-29-490925Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The handoff-supervisor also reads the conversation-tail: handoff-supervisor.py:1410-1411 `with conversation_tail_path.open(encoding="utf-8", newline="") as conversation_tail: text = conversation_tail.read()`. It writes its last lines to a display file in the handoff directory (:1405-1406) for the MessageDisplay hook (.claude/settings.json:43). That display file appears in no Shared state row.
State: open

## E102 — possible problem: an assertion of the overview is contradicted

Claim: The stop-typing hook (UserPromptSubmit), while the threshold hook's `<session>-handoff-asked` file exists, shows the user a stop-typing line once per such file. The line names the new agent-session by its claude.ai title, else by the stored Remote Control name, else by the agent-seat's name when none is stored or it cannot be read. The user's message goes through unchanged.
Found by: the overview claim check of 2026-11-26 against commit c0f6e66318288d4d4d87acd0b81fef48eccbc7c9; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/91f1fea1399ebe46f0aa213a2a538c7ba15f9d2f-2026-11-26T01-26-12-983912Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The fallback chain leaves out one case: a child agent-session with no title gets a line that names no session at all.
> - nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:93-95 `agent_seat = launched_agent_seat_name(session_id)` / `if not agent_seat:` / `return ""`
> - same file :14-16 `the handoff-supervisor launched the agent-session under, when this is that launched` / `agent-session and not a child started from its shell, and failing that, says` / `"this agent-seat's new session".`
> - The rest of the sentence is supported: :116 `marker = threshold.handoff_asked_marker_path(session_id)`; :123 (once per marker file); :8 `not the agent. The message itself always goes through unchanged.`
State: open

## E103 — possible problem: an assertion of the overview is contradicted

Claim: The three `NEDSNODES_HANDOFF_SUPERVISOR_*` variables have their names in the environment-variable-names common module, are set by the supervisor and read by the writer. The first is also read by the stop-typing hook. The rename hook and the walk-me-through hook read the first and third through the module's function, which returns the seat's name only for the launched session.
Found by: the overview claim check of 2026-11-26 against commit c0f6e66318288d4d4d87acd0b81fef48eccbc7c9; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/91f1fea1399ebe46f0aa213a2a538c7ba15f9d2f-2026-11-26T01-26-12-983912Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The stop-typing hook also reads the third: it calls the same function as the rename hook, not the first variable alone.
> - nn-systems/handoff/handoff-asked-stop-typing-user-notice-user-prompt-submit-hook.py:78-79 `return launched.handoff_supervisor_launched_agent_session_agent_seat_name_or_empty_for_another_session(` / `os.environ, session_id)`
> - nn-systems/handoff/handoff_supervisor_launched_agent_session_environment_variable_names__common.py:17 `if not session_id or session_id != environment.get(HANDOFF_SUPERVISOR_SESSION_ID_ENVIRONMENT_VARIABLE, ""):`
> - The rest is supported: handoff-supervisor.py:2242-2244; handoff-write-and-check-supervisor.py:133-141; walk-me-through hook :222
State: open

## E104 — possible problem: an assertion of the overview is contradicted

Claim: `scripts/architecture_overview_path_template_and_checked_against_commit_reader__common.py` gives an overview's path and reads its commit "for the handoff-supervisor's overview refresh reminder".
Found by: the overview claim check of 2026-11-26 against commit 9191f6d9b5c34965bc7810df4c2dd54fbb10064b; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/6cd7f1f645a2991fade7d991ae844a3cb12c5765-2026-11-26T01-47-22-161551Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The supervisor is one consumer among several. A search for the module's file name in *.py found it loaded by scripts/pull-request-review-plan.py, scripts/md-drift-lint.py and nn-systems/skills/overview-write/overview-write-architecture-overview-claim-check-by-fresh-agent.py as well as nn-systems/handoff/handoff-supervisor.py:222-227. An editor relying on the sentence would think only the supervisor depends on it.
State: open

## E105 — possible problem: an assertion of the overview is contradicted

Claim: These leftovers go between the opening of the initial-agent-instructions and their next step, under instructions to hand them to a background subagent; each entry opens with a count of first prompts; the branches the first-prompt list deleted go above those instructions.
Found by: the overview claim check of 2026-11-20 against commit def45b1a956380a8c5e036ae1920c81476f65e0b; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/9e1363ae17500ef1e89a5b5cfdef8335e67872af-2026-11-20T20-39-55-747649Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The instructions, the counts and the placement of deleted branches are borne out by handoff-supervisor.py:1823-1829 `LEFTOVERS_BEFORE_THE_NEXT_STEP_SENTENCE` and :1893-1897.
> - The placement claim fails for a launch whose prompt has no next step, such as every resume or a first-prompt launch. handoff-supervisor.py:1879-1880 `"""The prompt with the leftovers between its opening and its next step, or after it when it has no next step.` and :1904-1905 `if not next_step_heading: return f"{prompt}\n\n{inserted}"`. Such prompts are RESUME_PROMPT_WHEN_A_SESSION_ENDED_WITHOUT_A_HANDOFF (:280-284), which carries no NEXT_STEP_HEADING.
State: open

## E106 — possible problem: an assertion of the overview is contradicted

Claim: The task list is written by Claude Code, by the crash watcher, by the `restore` command, and by `clean-worktrees.py`, "which marks such a task completed once its branch's work is done"; the writer removes completed tasks after comparing log-store copies written by the mirror and by itself.
Found by: the overview claim check of 2026-11-20 against commit def45b1a956380a8c5e036ae1920c81476f65e0b; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/9e1363ae17500ef1e89a5b5cfdef8335e67872af-2026-11-20T20-39-55-747649Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Most of this is borne out: handoff-agent-crash-watcher.py:1118-1123; uncommitted-work-snapshots.py:35-37; handoff-write-and-check-supervisor.py:830-861; transcript-mirror-to-log-store.py:191.
> - But clean-worktrees.py:249-252 also completes the task when no ref holds the restore commit at all, with no merge: `marks the task completed ... when that commit is reachable from origin/main, or when git for-each-ref --contains names no ref holding it`. So a deleted, unmerged restored branch also closes it, which is not "work done".
State: open

## E107 — possible problem: an assertion of the overview is contradicted

Claim: `nn-systems/handoff/session_handoff_field_names__common.py`: the session-handoff's field names, which the writer script and the handoff-supervisor load, so that renaming a field is one edit; every other reader takes them through the handoff-supervisor.
Found by: the overview claim check of 2026-11-20 against commit def45b1a956380a8c5e036ae1920c81476f65e0b; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/e58308bc81b6568017a777f497c826a5fd6ed400-2026-11-20T20-50-48-342979Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Two session-handoff field names are defined in handoff-supervisor.py, not in this module: handoff-supervisor.py:410-411 `COLD_READ_FULL_RUN_COMMAND_REFUSED_DURING_HANDOFF_DEFERRAL_FIELD_PREFIX = ("cold-read-full-run-command-refused-during-handoff-deferral-")` and :412 `BACKGROUND_TASK_PAST_WAIT_LIMIT_FIELD_PREFIX = "background-task-past-wait-limit-"`.
> - The writer takes them from the supervisor, not from the module: handoff-write-and-check-supervisor.py:152-154.
> - Ranked fix-later: renaming one of these fields still takes one edit, in handoff-supervisor.py, and a search finds it.
State: open

## E108 — possible problem: an assertion of the overview is contradicted

Claim: When recover-crashed-seats.py starts a ned-box tmux server itself, it uses a scope of the user's systemd manager so the test suites yield CPU to the agent-seat. The exception: the merge program's after-merge test runs get as much CPU as the agent-seat. If the manager is unreachable, it starts outside and says so.
Found by: the overview claim check of 2026-11-26 against commit c51f61cdc01acd6dde4c74db3220850e677337d9; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/8c591923162caf474b96f516d093e93d5fb1796f-2026-11-26T04-56-24-926799Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Contradicts the exception: `scripts/run-all-test-suites.py:393-397` "Every scope is in one slice of the user's systemd, TEST_SUITE_CGROUP_SLICE, at CPU weight 10, a sibling of app.slice and of the tmux-spawn scopes tmux puts agent-seats in, whose weight is 100: while an agent-seat in such a scope wants the CPU, the suites together get a tenth of its share."
> - `:1197-1198` every suite scope gets "--slice={TEST_SUITE_CGROUP_SLICE}" with no exception
> - The after-merge run is a plain run-all-test-suites.py call: `scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py:979-984`
> - A Grep for slice, weight, nice or systemd in that merge program found nothing, and no Grep found an after-merge slice or weight.
> - The rest is supported: `recover-crashed-seats.py:138-147`, `:830-853`.
State: open

## E109 — possible problem: an assertion of the overview is contradicted

Claim: At a session-handoff it ends the agent-session, removes finished worktrees, restarts itself on main's code, runs the extractor (`scripts/handoff-extract-conversation.py`) and launches the successor, with the exceptions Invariants gives; before it runs the extractor it stores, as the agent-seat's Remote Control name, a new title the user gave the outgoing agent-session in claude.ai that the agent-session's transcript holds and the rename hook, below, did not store, and then adds to the successor's initial-agent-instructions the instruction to tell the other agent-seats the new name; the restart program, below, restarts onto main's code a handoff-supervisor that did not restart itself.
Found by: the overview claim check of 2026-11-28 against commit a44d35a54806ee73827fb5e802eab22c1054afde; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/fc81d06bac2f9e5fdec1437fe71baf37d1567a17-2026-11-28T06-56-22-875151Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The sentence ties the instruction to the title the handoff-supervisor stores itself. The code adds it whenever the name changed during the agent-session, a name the rename hook already stored included:
> - nn-systems/handoff/handoff-supervisor.py:2587-2588 "Store a rename the launched agent-session's last turn end did not, and, when the name changed during that agent-session, add the instruction to tell the other agent-seats."
> - nn-systems/handoff/handoff-supervisor.py:2621 "the Stop hook may have stored a name the agent-session handed off before announcing."; :2622-2625 `heard_names = ([launched_remote_control_name] ...) + recorded_names + ...`; `old_names = [name for ... if name != stored_name ...]`
> - The rest holds: :3009, :3027, :3032-3035, :3039-3043 (rename step before `carry_over_to_successor`), and nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py:2 "Restart an agent-seat's old handoff-supervisor onto main's code".
State: open

## E110 — possible problem: an assertion of the overview is contradicted

Claim: Before it runs the extractor, the handoff-supervisor stores as the agent-seat's Remote Control name a new title that the outgoing agent-session's transcript holds and the rename hook did not store, and then adds to the successor's initial-agent-instructions the instruction to tell the other agent-seats the new name.
Found by: the overview claim check of 2026-11-26 against commit a0c4ae7e7c94df549833c314475cb29bccdfb5c9; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f7bb24b453c98f9b097d062ae2510e15811b6fc-2026-11-26T19-53-23-420718Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - nn-systems/handoff/handoff-supervisor.py:2620-2621: `# Any name the others may know the agent-seat by, other than the current one, gets a line:` / `# the Stop hook may have stored a name the agent-session handed off before announcing.`
> - nn-systems/handoff/handoff-supervisor.py:2622-2625: the old names come from the launched name, the names announced since launch, and `rename.old_name`. The instruction is added whenever the stored name differs from any of them, even when the rename hook stored the name. The overview ties the instruction to a name the handoff-supervisor stored itself.
State: open

## E111 — possible problem: an assertion of the overview is contradicted

Claim: `CLAUDE_CODE_TASK_LIST_ID` and `GIT_AUTHOR_NAME` are set by the launchers and by recovery on ned-box. The first is required by the handoff-supervisor and names the task list the writer prunes; the second names the agent-seat in `uncommitted-work-snapshots.py`.
Found by: the overview claim check of 2026-11-26 against commit a0c4ae7e7c94df549833c314475cb29bccdfb5c9; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4f7bb24b453c98f9b097d062ae2510e15811b6fc-2026-11-26T19-53-23-420718Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The setters are borne out (row 81).
> - The readers are incomplete. Two components the overview lists elsewhere also read these variables:
>   - scripts/worktree-owner-file-read-and-write.py:47-48: `--agent-session names the nearest \`claude\` process among this program's` / `parent processes, and the agent-seat GIT_AUTHOR_NAME names`
>   - nn-systems/handoff/uncommitted-work-snapshots.py:950: `task_list = Path.home() / ".claude" / "tasks" / environment[TASK_LIST_ENVIRONMENT_VARIABLE]` (restore needs the first too, line 45)
State: open

## E112 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-supervisor.lock`: held with flock by `handoff-supervisor.py`, which writes its process ID there; read for liveness by the writer script, `resupervise-seat.py`, `recover-crashed-seats.py` and `worktree-owner-file-read-and-write.py`, and by the restart program for the process ID to freeze.
Found by: the overview claim check of 2026-12-01 against commit 6de0b145dfd33253b2ea359c08d8efd87e56ae2e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/df58e14aa931d51392c00c644ee244233ecc739d-2026-12-01T04-21-10-214343Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The holder is borne out. `nn-systems/handoff/handoff-supervisor.py:2355`: `fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)`. Line 2373: `lock_file.write(f"{os.getpid()}\n")`.
> - The listed readers are borne out:
>   - `nn-systems/handoff/handoff-write-and-check-supervisor.py:1122`
>   - `scripts/resupervise-seat.py:438`
>   - `scripts/recover-crashed-seats.py:983`
>   - `scripts/worktree-owner-file-read-and-write.py:245`
>   - `nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py:288-290`
> - The reader list is incomplete:
>   - `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py:1099` also reads the lock for liveness: `liveness, explanation = verdicts_print.supervisor.supervisor_liveness_or_cannot_tell(state_path)`. That function reads the lock through `_supervisor_lock_holder` (`nn-systems/handoff/handoff-supervisor.py:1010-1013`).
>   - The restart program also reads it for liveness, not only for the process ID. `nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py:625`: `alive, liveness = supervisor.supervisor_liveness(`.
State: open

## E113 — possible problem: an assertion of the overview is contradicted

Claim: `<seat>-dialog-NNNN.md`, the conversation-tail, and `<seat>-dialog-NNNN-complete.md`, the complete dialog: written by `handoff-extract-conversation.py`; read by the successor, and by `recover-crashed-seats.py` when no transcript is worth resuming.
Found by: the overview claim check of 2026-12-01 against commit 6de0b145dfd33253b2ea359c08d8efd87e56ae2e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/df58e14aa931d51392c00c644ee244233ecc739d-2026-12-01T04-21-10-214343Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The writer is borne out. `nn-systems/handoff/handoff-supervisor.py:2484` sets the output path `f"{settings.agent}-dialog-{generation:04d}.md"`, and `scripts/handoff-extract-conversation.py:1018` writes `f"{output_path.stem}-complete{output_path.suffix}"`. The successor reads the tail, which names the complete dialog (`scripts/handoff-extract-conversation.py:703`).
> - `recover-crashed-seats.py` uses only the conversation-tail, never the complete dialog. `scripts/recover-crashed-seats.py:638-641`: `"""Return the newest <name>-dialog-NNNN.md for the --fresh-session-from-conversation-tail fallback."""`. It also only puts that path into a prompt (`scripts/recover-crashed-seats.py:1377`: `prompt = fresh_session_from_conversation_tail_prompt(conversation_tail)`). The new agent-session reads it.
> - The condition is also loose. `scripts/recover-crashed-seats.py:1336` (`if verdict == "resume" and not fresh_session_from_conversation_tail:`) shows that it also uses the tail when `--fresh-session-from-conversation-tail` is given, even when a transcript is worth resuming.
State: open

## E114 — possible problem: an assertion of the overview is contradicted

Claim: The agent-seat's task list under `~/.claude/tasks/`: written by Claude Code, on ned-box by the agent-crash-watcher, which adds a task for a failure an agent can fix, by the `restore` command of `uncommitted-work-snapshots.py`, which opens a task naming the branch it restores, and by `clean-worktrees.py`, which marks such a task completed once its branch's work is done; completed tasks removed by the writer script, which compares each with its copy in the log-store, `agent-session-files-by-machine/<machine>/tasks/` on ned-box, written by `transcript-mirror-to-log-store.py` and by the writer script itself just before it removes the task.
Found by: the overview claim check of 2026-12-01 against commit 6de0b145dfd33253b2ea359c08d8efd87e56ae2e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/df58e14aa931d51392c00c644ee244233ecc739d-2026-12-01T04-21-10-214343Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Borne out:
>   - `nn-systems/handoff/handoff-agent-crash-watcher.py:661,1118-1120`
>   - `nn-systems/handoff/uncommitted-work-snapshots.py:950-955`
>   - `nn-systems/handoff/handoff-write-and-check-supervisor.py:702-703` (rsync of the completed tasks to the store), 771, 823
>   - `scripts/transcript-mirror-to-log-store.py:38,209`
> - A writer is missing from the list. `nn-systems/handoff/handoff-task-list-close-keep-or-move-answers-check-and-apply.py:282-290` marks tasks completed (`task["status"] = due_task_hook.COMPLETED_TASK_STATUS`), and its docstring (lines 29-40) says that MOVE replaces moved tasks with a new one. The writer script loads and calls it (`nn-systems/handoff/handoff-write-and-check-supervisor.py:66,129-130`).
> - "once its branch's work is done" is loose. `scripts/clean-worktrees.py:236-238` marks the task completed `when that commit is reachable from origin/main, or when git for-each-ref --contains names no ref holding it`, so a deleted, unmerged branch also closes it. `scripts/clean-worktrees.py:1991` says the same. The open entry E106 already reports this.
State: open

## E115 — possible problem: an assertion of the overview is contradicted

Claim: The reference-checkout, `~/Projects/nedsnodes` on each machine: fast-forwarded to main by `launch-claude-ubuntu` on ned-box, by `launch-claude-mac` on the Mac, and, at each session-handoff that launches a successor without consulting the user, by every handoff-supervisor that runs from it, by the restart program, and, during an agent-session run from another checkout of the clone, by the `Stop` hook `checkout-freshness-catch-up.py`; put back on main by the reference-checkout leftovers-saving back-on-main program, which pushes any leftovers in it to a `reference-checkout-leftovers-<date>` branch first.
Found by: the overview claim check of 2026-12-01 against commit 6de0b145dfd33253b2ea359c08d8efd87e56ae2e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/df58e14aa931d51392c00c644ee244233ecc739d-2026-12-01T04-21-10-214343Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Borne out:
>   - `scripts/launch-claude-ubuntu:348` and `scripts/launch-claude-mac:306` (`--reference-pull`)
>   - `nn-systems/handoff/handoff-supervisor.py:2686-2692`, 3042-3043 (not on an ask-user-before-restart handoff)
>   - `nn-systems/handoff/handoff-supervisor-restart-onto-main-code-by-relaunch-from-reference-checkout.py:19,277-280`
>   - `scripts/checkout-freshness-catch-up.py:1977-1982`
>   - `nn-systems/handoff/handoff-reference-checkout-back-on-main-after-pushing-leftovers-to-a-branch.py:19-29,82`
> - The Stop hook's condition is incomplete: it also fast-forwards when the agent-session runs in the reference-checkout itself. `scripts/checkout-freshness-catch-up.py:1971-1976`: `if current_branch(root) == "main": # A session seated in the reference copy itself: ff-only ... fast_forward_reference_checkout(root, ...)`.
> - Searches for `fast_forward_to_origin_main_and_check_or_raise|--reference-pull|fast_forward_reference_checkout` and for `merge --ff-only|pull --ff-only` found no other writer. `scripts/ghi-guide-ask.py:847` fast-forwards only the ghi-guide's agent-home.
State: open

## E116 — possible problem: an assertion of the overview is contradicted

Claim: `clean-worktrees.py`: the `clean-worktrees` job in the same file and the handoff-supervisor at each session-handoff that arrives during an agent-session and launches a successor; the launchers run it only to report; its commands that delete one named worktree or branch, an agent the first-prompt list sends there.
Found by: the overview claim check of 2026-12-01 against commit 6de0b145dfd33253b2ea359c08d8efd87e56ae2e; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/df58e14aa931d51392c00c644ee244233ecc739d-2026-12-01T04-21-10-214343Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - Borne out:
>   - `nn-systems/general-tools/scheduled-jobs-on-each-machine.json:75-87` (`"name": "clean-worktrees"`, `"arguments": ["--remove"]`)
>   - `nn-systems/handoff/handoff-supervisor.py:2016` (`--remove`), called at 3037-3038
>   - `scripts/launch-claude-mac:297` and `scripts/launch-claude-ubuntu:337` (`--only-done`)
>   - `nn-systems/handoff/agent-seat-worktrees-and-branches-with-no-pull-request-first-prompt-list.py:42-44,240`
> - An entry point is missing: a person or agent who runs `clean-worktrees.py --remove` because a program says to.
>   - `nn-systems/handoff/uncommitted-work-snapshots.py:1065`, in its `list` command: `"due for deletion — delete with: scripts/clean-worktrees.py --remove"`.
>   - `scripts/launch-claude-mac:294-296`: the launch report names "the command that removes them ... removal stays a deliberate, separate call".
> - Searches for `clean-worktrees\.py` over `scripts` and `nn-systems`, tests left out, found no other program that runs it. `scripts/resupervise-seat.py`, `nn-systems/cold-read/cold-read-record-ship.py` and `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py` only mention it.
State: open

## E117 — possible problem: an assertion of the overview is contradicted

Claim: `nn-systems/handoff/uncommitted-work-snapshots.py`: the work-snapshot module that hook, the handoff-supervisor and `scripts/clean-worktrees.py` share; design in `nn-systems/handoff/handoff-uncommitted-work-snapshots-across-crashes.tool.design.md`.
Found by: the overview claim check of 2026-12-01 against commit 329b3a3dc301917b488354a88d56bc57edc73764; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/c335e7dfb0670db321e2323186545a31fa023a87-2026-12-01T18-18-07-987239Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The three named programs do load the module: `scripts/uncommitted-work-snapshot-hook.py:31,44`; `nn-systems/handoff/handoff-supervisor.py:271-275`; `scripts/clean-worktrees.py:341-342`. The design file exists.
> - The list of programs that share it is incomplete. Other programs, two of them in this system, also load it:
>   - `scripts/worktree-owner-file-read-and-write.py:131-136` `load_uncommitted_work_snapshots_module_once` … `"uncommitted_work_snapshots", REPO_ROOT / "nn-systems" / "handoff" / "uncommitted-work-snapshots.py"`
>   - `nn-systems/handoff/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner.py:110` `snapshots = module_loaded_by_path("uncommitted_work_snapshots", ...)`
>   - `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook.py:334-335`
>   - `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py:847-848`
>   - `scripts/git-client-side-hooks-post-checkout-new-worktree-owner-file-write.py:98`
State: open

## E118 — possible problem: an assertion of the overview is contradicted

Claim: `worktree-owner.json`, the owner file, in a worktree's own git directory: written through `worktree-owner-file-read-and-write.py`: for a worktree an agent makes with `scripts/agent-seat-worktree-create-with-owner-file.py`, or Claude Code makes for a subagent, for `claude --worktree` or for the EnterWorktree tool through its `WorktreeCreate` hook `nn-systems/general-tools/agent-seat-worktree-create-with-owner-file-claude-code-worktree-create-hook.py`, which runs it, by `agent-seat-worktree-create-with-owner-file.py`, which runs `git worktree add` with the git hooks turned off; for each other worktree `git worktree add` makes, by the git post-checkout hook `scripts/git-client-side-hooks/post-checkout`, whose program is `scripts/git-client-side-hooks-post-checkout-new-worktree-owner-file-write.py`; for the worktree it makes, by the `restore` command of `uncommitted-work-snapshots.py`; and by `scripts/worktree-owner-file-one-time-backfill-for-existing-worktrees-with-none.py` and the module's `write` command; read through the same module by `clean-worktrees.py`, and through `clean-worktrees.py` by the first-prompt list; deleted by git with the worktree.
Found by: the overview claim check of 2026-12-01 against commit e0349a11a5c48a877d0decc43f9392316635252c; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/4ca39472cb35f79f98165cdcea465ce4b86ee85a-2026-12-01T19-26-28-680929Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> The list of readers leaves out a `Stop` hook that reads the owner file through the module:
> - `nn-systems/general-tools/agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook.py:108-109`: "worktree_owner_file = load_module( \"worktree_owner_file_read_and_write\", REPO_ROOT / \"scripts\" / \"worktree-owner-file-read-and-write.py\")"; :218 "owner = worktree_owner_file.worktree_owner_file_read(worktree)"
> The writers and the other readers are borne out: `scripts/agent-seat-worktree-create-with-owner-file.py:197` ("add = [\"-c\", f\"core.hooksPath={NO_HOOKS_DIRECTORY}\", \"worktree\", \"add\", \"--quiet\"]"), `nn-systems/general-tools/agent-seat-worktree-create-with-owner-file-claude-code-worktree-create-hook.py:39`, `scripts/git-client-side-hooks/post-checkout:19`, `nn-systems/handoff/uncommitted-work-snapshots.py:906` ("owners.worktree_owner_file_write(worktree, owners.OWNER_AGENT_SEAT, agent_seat)"), `scripts/worktree-owner-file-one-time-backfill-for-existing-worktrees-with-none.py` (exists) and `nn-systems/handoff/agent-seat-worktrees-and-branches-with-no-pull-request-first-prompt-list.py:216` ("owner_file = cleaner.owner_file"). Search: `worktree-owner-file-read-and-write|worktree_owner|owner_file` in Python files outside tests.
State: open

## E119 — possible problem: an assertion of the overview is unsupported

Claim: The handoff-supervisor holds the agent-seat's lock, heartbeats into its state file, and launches `claude` with the agent-seat name as its address, "the name in the pane that agents on either machine message the agent-seat by", and with the stored label, or the agent-seat name, as the name Remote Control lists it under.
Found by: the overview claim check of 2026-11-27 against commit d371aeb619e6004ddd64a0b58b41f708fb96c552; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0ee1adfdaf8bf63876f07246aab126db74116b55-2026-11-27T01-42-34-127877Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The lock, the heartbeat and the two names are supported: `nn-systems/handoff/handoff-supervisor.py:2347` `fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)`, `:742` `state["last_poll_at"] = datetime.now(timezone.utc).isoformat()`, `:2247-2248` `f"--remote-control={remote_control_name or handoff_supervisor_agent_name}",` / `f"--name={handoff_supervisor_agent_name}",`.
> - Nothing bears out "the name in the pane". The code says the address is what `--name` sets: `nn-systems/handoff/handoff-supervisor.py:2238` `--name sets the address peers message`. No tmux pane name is involved. I read `handoff-supervisor.py:2228-2268` and the common module's docstring (`:1-16`).
State: open

## E120 — possible problem: an assertion of the overview is contradicted

Claim: At most one handoff-supervisor per name runs on a machine because of the lock; a second machine may run the name too, "although both then register the same address and Remote Control label".
Found by: the overview claim check of 2026-11-27 against commit d371aeb619e6004ddd64a0b58b41f708fb96c552; its report is /home/nedlern/nedsnodes-logs/overview-write-architecture-overview-claim-check-reports/nedsnodes-handoff-architecture-overview/0ee1adfdaf8bf63876f07246aab126db74116b55-2026-11-27T01-42-34-127877Z.md.
Fixed by: regular maintenance, in the overview.
Goes wrong when: a reader takes the assertion as exact.
The claim check's evidence:
> - The lock part holds (`nn-systems/handoff/handoff-supervisor.py:2347`).
> - The label part does not. Each machine reads its own label file: `nn-systems/handoff/handoff_agent_seat_remote_control_name_stored_after_claude_ai_session_rename__common.py:57` `return Path.home() / ".claude" / "handoffs" / f"{agent_seat}{REMOTE_CONTROL_NAME_FILE_SUFFIX}"`. A claude.ai rename stores the new label only on the machine whose agent-session was renamed (`:142-144`). So the two machines can list the same name under different labels. Only the address (`--name`, `nn-systems/handoff/handoff-supervisor.py:2248`) is always the same.
State: open
