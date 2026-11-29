---
issue: "[pull-request skill: how a change reaches main — durable-file disposition, the description, and topic-branch creation](https://github.com/nedsnodes/nedsnodes/issues/236)"
kind: design
---

# pull-request skill: how a change reaches main — durable-file disposition, the description, and topic-branch creation

## Problem

Two landed documents assign work to a "pull-request skill" that does not exist,
each saying "once it exists":

- `docs/cross-project/nedschorus-founding-plan.md` gives it disposition of
  durable files: `ghi-write` disposes an issue, and the pull-request skill
  disposes a durable file, "because a durable file reaches main through a pull
  request and that is where its fate is decided."
- `docs/issues/142-draft-md-skill.tool.design.md` has it invoke `draft-md` to write
  the pull request description, and repeats the disposition assignment.

Searched when this was filed and NOT FOUND: `gh issue list --state all --limit 100` searched for
"pull request skill", "philosophy OR code-prompt OR CPC", and "branch base
commit worktree" — no issue covered this skill, including among the candidate
skill issues GHI [Candidate skill: define-work — bounded work-definition spec before ambiguous or substantial work](https://github.com/nedsnodes/nedsnodes/issues/15) to GHI [Candidate skill: eval-agent-change — baseline-vs-candidate A/B with trigger cases and raw-count reporting](https://github.com/nedsnodes/nedsnodes/issues/23). The skills built when this was filed were
/cold-read, /ghi-write, /handoff and /walk-me-through (`ls .claude/skills/`). So the two
documents were written against a skill nothing tracked.

A second gap when this was filed was that nothing said how an agent creates an
nn-topic-branch. That procedure belongs in this skill.

## What the skill owns

Getting a change to main. Five duties:

1. **Disposition of a durable file**, a Markdown file of lasting value such as
   a skill, a wiki page or a design — revise an existing document on the
   subject (the default) or write a new one. Assigned by the founding plan.
2. **The pull request description** — invoking `draft-md`. Assigned by GHI [Build draft-md: the drafting-stage skill run before md-review (user-ruled 2026-08-22)](https://github.com/nedsnodes/nedsnodes/issues/142).
3. **Creating the nn-topic-branch**:

   > Create every nn-topic-branch together with its topic-worktree, at the base
   > commit `origin/main`. The exception is work that depends on an unmerged
   > nn-topic-branch and that `CLAUDE.md` does not put in that branch's own
   > pull request: create it at that branch's head commit and say so in its pull request.

   The user ruled the worktree and its base commit on 2026-10-09, in item 1 of approval-walk
   git-checkouts-worktrees-and-branch-rules-design-draft-2026-10-09-2, "y - and we'll have to sweep the repo for cascading changes"
   (walk-minutes line 5, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/git-checkouts-worktrees-and-branch-rules-design-draft-2026-10-09-2-minutes.md`):
   every topic gets its own worktree, made with `git worktree add -b <topic> <path> origin/main`.
   The exception comes from his third correction of 2026-09-02 (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/topic-branch-parent-problem-and-the-lane-rule-fix-minutes.md`, lines 74-79).

   The program `scripts/agent-seat-worktree-create-with-owner-file.py <branch>`
   creates the branch at `origin/main` and makes its worktree when no branch of that
   name exists, and otherwise checks out the existing branch as it stands; Claude Code's own worktree
   creation runs it, without `--base`, through the WorktreeCreate hook
   `nn-systems/general-tools/agent-seat-worktree-create-with-owner-file-claude-code-worktree-create-hook.py`.
   For the exception, once the parent branch has been
   pushed, the same program takes `--base origin/<parent-branch>`. Its pull
   request is opened with `gh pr create --base <parent-branch>`, which declares
   the dependency, and its description says which pull request must merge first.

   Why: `git checkout -b <name>` creates the branch at whatever commit the
   working copy stands on and moves the copy onto it. So the command that
   creates topic one leaves the copy standing on topic one, and, once topic one has a
   commit, the same command typed for topic two bases topic two on topic one — putting one
   topic's commits inside another's pull request with nothing reporting it.
   A branch the program creates starts at `origin/main`, or at the parent branch
   `--base` names, whatever commit the checkout it runs in stands on. It does not
   stop an agent that types `git checkout -b <name>` itself; the `gh pr create`
   check in "Next action" is for that. Near-miss on 2026-09-01: four topic
   branches were created in a row and each named `origin/main` explicitly;
   `git checkout -b <name>` with no start point would have produced the failure.
4. **Recording the outcome on the issue the pull request finishes**, which
   nothing in the path to main triggers today:

   > A pull request that finishes an issue also edits that issue's GHI-MD, in
   > the same pull request. The edit adds an `## Outcome` section saying what
   > was done and by which pull request, and sets `## Next action` to none.
   > So when "Closes" closes the issue at merge, its text already says what
   > happened.

   `.claude/skills/ghi-write/SKILL.md` already requires this completion edit — "Completion is an edit too: record the outcome in the GHI-MD,
   then close the issue with its reason". This duty gives the edit the moment
   that triggers it, and another route: that skill's own route is a pull request
   of its own that edit-GHI opens.
   Ruled by the user on 2026-09-29, in approval-walk
   open-items-this-seat-holds-2026-09-24, item 14
   (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/open-items-this-seat-holds-2026-09-24.md`;
   its row in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/open-items-this-seat-holds-2026-09-24-minutes.md`
   is "13 (now 14 of 26)"), with his word "y". The item
   said: "Nothing in the path to main says 'the issue this pull request
   finishes now gets its outcome'", and recommended adding that duty to this
   skill.

   Why: finished work often gets recorded somewhere, a commit message or a design's
   front matter, but late or not at all on the issue, so a reader who trusts the issue acts on a
   picture weeks stale.

   - The open-issue sweep walked on 2026-09-21
     (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/open-issue-sweep-into-piles.md`,
     items 1 and 3) found ten GHIs whose finished work their own text never
     recorded: eight finished and still open, and two still open whose landed
     half was invisible on the GHI.
   - Two more found after it. GHI [The handoff-supervisor resumes a session that died without a handoff, instead of stopping the seat](https://github.com/nedsnodes/nedsnodes/issues/613)
     was built by PR [The handoff-supervisor resumes a session that died without a handoff](https://github.com/nedsnodes/nedsnodes/pull/651),
     merged 2026-09-22, and closed only on 2026-09-29. GHI [recover-crashed-seats.py: the six changes ruled 2026-09-02 — exit record, process-identity liveness, parking marker, verified restart, by-hand resume, window](https://github.com/nedsnodes/nedsnodes/issues/242)
     says in its opening paragraph that change 6 is built — PR [recover-crashed-seats: --open-iterm-window-per-seat launches a recovered seat attached, in its own window](https://github.com/nedsnodes/nedsnodes/pull/319),
     merged 2026-09-11 — yet its numbered list gives change 6 without
     "Done".
   - On 2026-09-29, PR [A recovered seat's supervisor runs from the reference clone, not from the checkout the recovery ran from](https://github.com/nedsnodes/nedsnodes/pull/778)
     closed GHI [recover-crashed-seats: a recovered seat's supervisor runs from whichever checkout the recovery was run from, and stops at its next handoff once that checkout is removed](https://github.com/nedsnodes/nedsnodes/issues/659)
     automatically through its "Closes" line. It changed only
     `scripts/recover-crashed-seats.py` and its test, so the closed issue's GHI-MD still said under `## Next action`
     that the user decides. Its Outcome was added by hand afterwards, in PR
     [GHI-MD edit for issue 659: recover-crashed-seats: a recovered seat's supervisor runs from whichever checkout the recovery was run from, and stops at its next handoff once that checkout is removed](https://github.com/nedsnodes/nedsnodes/pull/780),
     merged the same day.
5. **The commit attribution block**, as the section "Scope, and the attribution
   block" says.

## Architecture: code-prompt-code

The skill is a state machine built as code-prompt-code, as the project glossary
defines it. The steps that need judgment are choosing between revising a document and
writing a new one, writing the description, and writing what the outcome edit says was
done. Creating the branch is a program. The skill's output is enforced at the
main-gatekeeper (below, the gate), which is code; where a branch starts is enforced by
the script and the `gh pr create` check in "Next action".

**The gate checks for the skill's OUTPUT, never for its execution.** A skill
leaves no artifact proving it ran, and any marker an agent writes to say it ran
is one the agent can write without running it. Checking execution was
considered and declined — it repeats the mistake of slice 6's review-evidence
check, designed and then not built
(`docs/issues/3-slice-6-review-evidence-not-built.md`). Checking output is
cheap and honest. The check first proposed, refusing a declared durable file whose
issue is `none` or whose description is empty, does not work as it stands: a wiki page
or a skill has no issue, and the gate's check-in holds a commit message but no pull
request description. Which outputs it checks is in "Deferred-decisions". An agent
that produces correct output without the skill passes, which is correct — the
gate's job is that main receives complete work, not that a procedure was
obeyed.

The refusal already has the right shape. Per
`nn-systems/main-gatekeeper/main-gatekeeper.system.design.md`, every refusal carries the named
error, the specific facts, and "the exact next action, written for an agent" —
and `gatekeeper-source-refused` is the built precedent, naming the
pull-request lane as its next action. A refusal for missing output would have
its own named error, name the document, and say to run this skill and resubmit.

## Interaction with the main-gatekeeper

No conflict between disposition and the gate. The activation shape ruled 2026-08-29 is that **the gate opens a
pull request rather than pushing to main**, because main's protection requires
an approving review with no account exempt. So in ordinary use every change reaches main
through a reviewed pull request before and after activation; what changes is
who opens most of them. The founding plan's premise for this skill's disposition job
survives activation intact.

Two consequences:

- The branch procedure becomes a minority path. After activation an agent
  opens a pull request from its own branch only for `nn-systems/main-gatekeeper/main-gatekeeper.py`, which the gate refuses
  to check in (`gatekeeper-source-refused`), and for work that depends on an
  unmerged nn-topic-branch. For everything else the gate opens the pull request from a
  branch of its own. It still reads the files `--files` names, and takes the merge base of `HEAD`,
  in the caller's checkout, so a checkout that mixes two topics can still submit both.
- **GHI [Build draft-md: the drafting-stage skill run before md-review (user-ruled 2026-08-22)](https://github.com/nedsnodes/nedsnodes/issues/142)'s assumption expires for the pull requests the gate opens.** It assigns this skill the description of an
  agent-opened pull request. After activation the gate opens it, so either the
  skill runs before check-in and hands the gate a description, or the gate
  invokes `draft-md` itself. To be settled when the gate's build-slice 7, which has it open pull requests, is
  built; GHI [Build draft-md: the drafting-stage skill run before md-review (user-ruled 2026-08-22)](https://github.com/nedsnodes/nedsnodes/issues/142) needs a corresponding edit then.

## Next action

Do not build the skill yet. The boot-set rule (founding plan, resolved
2026-07-24) is that a skill is pulled when a real task exposes the decision it
encodes. Build the enforcement first — filed separately as GHI [Topic-branch base enforcement: a branch-creation script and a gh pr create check that refuses an undeclared carry of another PR's commits](https://github.com/nedsnodes/nedsnodes/issues/238), whose piece 1 is a branch-creation script overlapping the program duty 3 names, which is that GHI's to settle, and whose piece 2, the `gh pr create` check, is not designed yet — which has value while the gate is dormant
and afterward for the two cases in which an agent still opens a pull request from its own branch.


## Name (added 2026-09-05)

The user asked for an entry point called **/push**: "a missing skill used to initiate the design to main workflow" (his words of 2026-09-05, quoted in GHI 256's GHI-MD, `docs/issues/256-four-small-skills-the-user-named-on-the.md`). Later words of his, recorded in item 8 of approval-walk project-vocabulary-page-drain, closed on 2026-09-06, say that "land" may stand for it: "I'm ok with a push landing on main. Push will a skill. I'm OK if I say, or they say land this and it evokes the push skill. So that is a Y." (walk-minutes line 35, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/project-vocabulary-page-drain-minutes.md`, which call /push what puts a change on main). Whether /push starts this skill or design-to-main is question 4 of that GHI-MD, which says the user has not decided it and does not cite the words about "land this". GHI [Four small skills the user named on the vocabulary page: /save, /push, /save-MD, /save-MD-as-draft (name open)](https://github.com/nedsnodes/nedsnodes/issues/256) records that name with three other small skills he asked for; this issue stays the design home.


## Scope, and the attribution block (user-ruled 2026-09-13)

Keep it small: "a one-off ... tied directly to the PR-gate, so it's not like the
others."

It also owns the commit attribution block, quoted verbatim into any writing
agent's brief — the block as a whole reaches an agent-session only through a message its agent-binary adds and
appears nowhere in this repository, although `scripts/git-client-side-hooks/prepare-commit-msg`
stamps its `Claude-Session` line on commits. Seen failing two ways: a thin brief
(commit `4b536d6`, which has no `Claude-Session` line), and the agent-binary sending a reduced block mid-session.

**Checked 2026-09-19, at the user's direction, whether the gatekeeper has taken
this over: not yet, and this duty stands.** The gatekeeper writes five commit
trailers at check-in — `Gatekeeper-origin` (the session id from
`CLAUDE_CODE_SESSION_ID`), agent, digest, import, issue — in
`nn-systems/main-gatekeeper/main-gatekeeper.py`. It never writes the
`Co-Authored-By` model line, it stamps only at check-in rather than on every
commit and pull request description, and `CLAUDE.md` then routed merges
through the merge-lane seat "until the gatekeeper activates". The single
overlapping fact is session identity, recorded for a different purpose at a
different moment. **This duty does become transitional later:** GHI [Deferred: main-gatekeeper activation shape 2 — a reviewer attached to the gate and an approving identity of its own](https://github.com/nedsnodes/nedsnodes/issues/357) describes, as
the ruled shape 1, in which merge-lane reviews what the gate opens, the gate opening the pull request "with attribution
computed", and GHI [Topic-branch base enforcement: a branch-creation script and a gh pr create check that refuses an undeclared carry of another PR's commits](https://github.com/nedsnodes/nedsnodes/issues/238)
records the user's 2026-09-18 ruling that the gate stamps a `Claude-Session`
trailer on both the commit and the pull request it composes. So this section is
re-examined when GHI [main-gatekeeper — the single check-in gate (design: nn-systems/main-gatekeeper/main-gatekeeper.system.design.md)](https://github.com/nedsnodes/nedsnodes/issues/3)'s
build-slice 7 has the gate opening pull requests, not before.

## Deferred-decisions

- What the outcome edit records when a pull request finishes only part of an issue, and what the duty asks of an issue that has no GHI-MD, a GHI-MD that has no `## Next action` or already has an `## Outcome`, a pull request that finishes several issues or has no "Closes" line, or one whose base is another branch, where "Closes" closes nothing at its merge, to be settled when the skill is built.
- How the outcome duty fits /ghi-write's edit-GHI and close-GHI, and GHI 357's rule for activation shape 2 that the gate refuses a pull request that touches a file paired with an issue, such as a GHI-MD, from anyone but the ghi-write-tool, to be settled when the skill is built.
- What work based on an unmerged nn-topic-branch does when that branch is not pushed or has no pull request yet, gains commits, is closed unmerged or merges first, or when the work depends on two such branches, to be settled when the skill is built.
- What the skill does when a change deletes, renames, splits or merges durable files, what makes an existing document cover the subject, and whether /ghi-write or this skill makes the choice for a design that is a GHI-MD, to be settled when the skill is built.
- What the skill does about the description while `draft-md` is not built, or when it fails or returns questions, to be settled when the skill is built.
- What event ends the hold in "Next action", since the evidence in this document already shows real tasks exposing the skill's duties.
- Whether the outcome duty is checked in code, at `gh pr create` or at merge, by reading each `Closes #N` and refusing unless the diff adds an `## Outcome` to GHI N's GHI-MD and sets `## Next action` to none; whether code makes that edit apart from the sentences saying what was done; and how the edit names a pull request whose number does not exist until it is opened, to be settled when the skill is built.
- Whether code records the parent branch when the worktree is made, resolves its pushed head, passes it to `gh pr create` and writes which pull request must merge first; and whether the program refuses an existing branch name when a new branch is meant, to be settled when the skill is built.
- Which steps around the skill's judgment are code, such as choosing which duties apply, listing the documents a change might revise, checking a fixed answer such as REVISE or NEW against the diff, and preparing the description file, to be settled when the skill is built.
- Which lines make up the attribution block, and whose model and agent-session it names when that agent runs another model, to be settled when the skill is built.
- Which outputs of the skill's duties the gate checks, whether it detects a checkout that mixes two topics, and what makes a durable file declared, to be settled when the gate's build-slice 7 is built.
- Whether files related to a change of `nn-systems/main-gatekeeper/main-gatekeeper.py` go through its branch or in a check-in of their own, to be settled at the gate's activation.
- How the attribution block reaches a commit and a pull request description in full when the agent-binary sends a reduced block, the commit's part possibly stamped by `scripts/git-client-side-hooks/prepare-commit-msg`, to be settled when the skill is built.
