---
issue: "[Open research thread: usage-vs-expectation observation — obsolescence is a design problem, not an age problem](https://github.com/nedsnodes/nedsnodes/issues/35)"
---

# Open research thread: usage-vs-expectation observation — obsolescence is a design problem, not an age problem

Open research thread from the user's 2026-07-29 walk of the SDLC skills note (`nn-queue/archived/2026-07-28-sdlc-skill-set-coverage-and-app-skill-pile.md` § 2 processed marks). The agent-seat new-vp walked it with him, and its transcript is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/recovered/from-time-machine-2026-09-05/from-time-machine/-Users-el-Projects-nedlern-new-vp/b6241858-678e-4a53-9969-602fc2e83257.jsonl`. At the same time he discussed it with an agent in the Claude Mac app, and both reached the same direction (no copy of that conversation was found). Status: **direction ruled, not yet a plan.** This issue is the durable home; the queue note was moved to `nn-queue/archived/` once walked, as `nn-queue/README.md` says of every such note.

## The thesis (the user, near-verbatim)

Code doesn't rot. Time doesn't age code the way it ages animals; **bad designs, or design changes, rot out-of-date or insufficiently modular code.** Obsolete code is usually a product of bad design, not age — and patching is the mechanism by which bad design surfaces as "obsolete" code: the patch pile is the symptom, the misfit design is the disease.

Corollary reframe: removal is a cheap ruling once usage evidence exists; the scarce capability is determining **what is used frequently versus never**. Adding is easy; subtracting demands proving something is not needed now or in the future — non-existence, unfalsifiable — so every workable practice converts it into decidable questions: declare expectations, observe usage, reverse cheaply (git is the undo; the only irreversible loss is the knowledge of why a thing existed, which the record preserves).

## The four-way zero-usage taxonomy (governs investigation of any never-used mechanism)

(a) **lucky** — the guarded case hasn't occurred yet → keep, exercise synthetically; (b) **superseded** — other changes made it irrelevant → remove; (c) **flawed premise, now visible** → redesign, not remove; (d) **flawed premise, still invisible** — the dangerous one. Remedy (remove, refactor, or redesign where one design change has made others out of date) is judgment applied to data; usage data only finds candidates.

**Armed-backstop decision rule:** frequency is not value. Never-fires AND fails synthetic exercise = dead. Never-fires but passes synthetic exercise = armed backstop — keep. (SQLite's practice: prove the guard still catches the deliberately injected defect.)

## The actionable candidate: usage-expectation tags + usage sensing (one set)

Declare an expected firing class at birth (HOT / NORMAL / RARE / EMERGENCY-ONLY; decorator or comment convention); grade declarations against reality with existing instruments. The tags change what sensing can prove: sampling verifies the HOT end fast (even during testing); synthetic exercise plus event coverage verifies the RARE end; nothing needs full coverage to be informative. Both mismatch directions are findings — **expected-rare-but-firing-often is an incident detector, not hygiene** (the system is living in its fallback: category (d) surfacing early).

Instruments, graded: coverage.py (branch coverage + per-test dynamic contexts; `sys.monitoring` core on Python ≥3.12) for existence questions at test time; event counters in production; py-spy sampling for hotspot questions only — **sampling is biased toward hot code and cannot distinguish cold from dead**; diff-cover ("changed lines must be exercised") as the cheap gatekeeper-side entry. Vetted precedent for the tags: FoundationDB `CODE_PROBE`. nn-mutation-testing (mutmut is one tool for it) is the adjacent test-the-tests instrument, used selectively.

**Trigger:** the project's first real Python surface, the main-gatekeeper, which the founding plan (`git show 7e172e8c3^:docs/cross-project/nedschorus-founding-plan.md`, since deleted) made its step 7. That trigger has been reached: `nn-systems/main-gatekeeper/main-gatekeeper.py` exists, so this thread is due to become a plan. A graded survey of these tools, which a Codex agent could run, may run on request before the plan is written.

## Observability by rule-kind (a "rule" spans prompts, scripts, skills, repeated processes, external mechanisms)

- **Hooks/checks/scripts:** stable per-clause IDs logged in the refusal or error message — each firing then leaves a line in the session JSONL, which a program can count against the list of every clause ID. The main-gatekeeper's structured refusal, a JSON object that carries a named error from a fixed catalog (`nn-systems/main-gatekeeper/main-gatekeeper.system.design.md`), is the natural first carrier, once each refusal carries a check ID of its own: its named errors are too coarse, since 18 refusals in `nn-systems/main-gatekeeper/main-gatekeeper.py` share `malformed-field`.
- **Skills:** countable from transcripts but NOT worth tracking — lazy-loaded, no accumulation, no meaningful cost (negative ruling, recorded so it is not re-proposed).
- **Prose rules (CLAUDE.md lines, doctrine):** effects surface indirectly; an LLM asked for root cause can point back at the otherwise-invisible instruction — cheap first probe; ablation only as confirmation.
- **External signals (GitHub Actions, human reviewers, user complaints):** monitored, not ignored — possibly the most important channel, the system's contact with reality; needs only a collector.
- **Production app code:** in the taxonomy, with the user's aside that a coherent, actively maintained system's code should not rot the way guards and patches do. Standing design hope: with better modularity and more careful design, almost everything should be testable — hard-to-test is itself a design smell.

## Open questions for the plan

`docs/issues/35-declaration-vs-reality-posit-ladder.md`, the supporting document beside this one, already settles some of what these questions touch.

- What the armed-backstop rule decides for a mechanism that never fires and cannot be exercised synthetically.
- Where the HOT, NORMAL, RARE and EMERGENCY-ONLY classes divide when a design states no frequency, and how RARE and EMERGENCY-ONLY are graded in test runs versus production.
- What collects the firings across agent-sessions and machines (the shared-log is one candidate), and where the list of every clause ID lives; with it, a test that clause IDs are unique and never reused, a parser that counts them, and a shared-log event per firing, which may replace counting the session JSONL.
- What the collector of external signals captures, where it stores them, and how each signal is tied back to the rule or mechanism it concerns.
- Whether the grading of declared firing classes against observed counts is, as proposed here, a program that prints every mismatch in either direction, not a reading by eye, and whether it takes only event or coverage data, never sampling, for the RARE end.
- Whether the grading runs on a schedule as a maintenance-job and raises a user-alert when a RARE or EMERGENCY-ONLY mechanism fires over its threshold, and what a HOT or NORMAL one that never fires raises; proposed because an incident detector nobody runs detects nothing.
- Whether the tag is a decorator with an enum argument or a fixed comment form, and the main-gatekeeper check that refuses a new hook, check or script without a valid tag, with how it treats existing ones that have no tag; which names the classes take, since the supporting document spells the fourth `NEVER-except-emergency`.
- Whether the armed-backstop rule's two inputs, firing count and the result of an injected-defect test, are computed by a program that prints `dead` or `armed-backstop`, with the test that exercises a mechanism named in its tag; judgment would be left only for the remedy and for which of (a) to (d) applies, answered as one of a fixed list that includes `cannot-tell`.
- When the root-cause probe of a prose rule runs, how its answer is checked against the rule it names, and what ablation result is enough to remove or rewrite the rule.
- Which mechanisms get nn-mutation-testing, chosen by a rule in code, such as every mechanism tagged RARE or EMERGENCY-ONLY or every guard with zero firings.

## Related landings from the same walk

- Design-change obsolescence sweep ("what does this change orphan?"): proposed as an addition to GHI [Candidate skill: design-change — read-only evidence-grounded design with one recommendation and honest exits](https://github.com/nedsnodes/nedsnodes/issues/17), but neither that issue's body nor `docs/issues/17-candidate-skill-design-change-read-only-evidence-grounded.md` nor `docs/issues/17-code-design-questions-the-user-asked-of-past-designs.md` carries it as of 2026-11-28.
- Patch-cycle tripwire at three with goal-level escalation and a visible cycle count: proposed as an addition to GHI [Candidate skill: diagnose-failure — bounded causal debugging with a three-fix escalation stop](https://github.com/nedsnodes/nedsnodes/issues/21), which was closed not planned on 2026-09-24; `docs/issues/35-declaration-vs-reality-posit-ladder.md` records it as generalized to a circuit breaker on closed agent loops, in the draft engineering rules queue (`git show 7a99785c:docs/nedschorus-wiki/queue/agent-loop-rules-draft.md`). Its across-time instrument is git churn — fix-commit frequency per file, a well-studied defect predictor (hotspot analysis, Tornhill / code-maat); hard-to-test and repeatedly-patched tend to be the same code.

## Reference (retained; its derived proposals were withdrawn in the walk)

Industry removal practice is observation plus cheap reversal, never proof: Kubernetes deprecation warnings with usage counters and a policy window; Rust's crater compiling the actual ecosystem; Linux staging removal on staleness facts; the scream-test/tombstone pattern with windows sized to trigger frequency; the admission-side inversion (decision 28 of the legacy project's cops research record, `cops-nedschorus-reproducible-engineering-skills-research-2026-07-22.md`, of which no copy was found, quoted in the new-vp transcript cited at the top; it says every retained rule needs a removal witness, one run that goes wrong without the rule; generalized here: a mechanism records at birth the failure it exists to prevent, making later retirement mechanical). Rejected in the walk: `retire-mechanism` as a candidate skill (both proposal generations withdrawn; `nn-queue/archived/2026-07-28-sdlc-skill-set-coverage-and-app-skill-pile.md` § 2 has the history).
