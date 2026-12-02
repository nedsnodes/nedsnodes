# Approval binding: each approval names its file and its versions, and each path's approved set serves every checkout

The approval-binding-design of GHI [Catch a guarded file changed without the user's approval, ask him, and keep every version](https://github.com/nedsnodes/nedsnodes/issues/1268), whose GHI-MD is `docs/issues/1268-catch-a-guarded-file-changed-without-the-user.md`. Nothing in it is built. Each section says which of its rules the user has approved and which are pending; § Open decisions lists what he has still to decide. It replaces the drafts `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/approval-binding-design-draft-2026-10-23.md` and `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/approval-binding-design-draft-2026-11-08.md`.

## Names and citations

- The instruction-file guard is `.claude/guard-hooks/instruction-file-guard.py`.
- The afterward hook is `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook.py`, with its tests in `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook-test.py`; the store is its backup directory, the log-store kind `guarded-file-versions-and-approvals/`.
- The approval module is `.claude/guard-hooks/guard_approval_marker__common.py`.
- The shell-write-guard is the planned hook of the design `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/shell-write-to-guarded-file-guard-design-draft-after-walk-rulings-2026-10-21.md`, which refuses a Bash command whose command text names a guarded-file as a write target, unless an approval is recorded. Its guard-handoff-record is the per-call record a guard writes for the afterward hook. The user approved both terms on 2026-11-07, item 4 of approval-walk `shell-write-to-guarded-file-guard-walk-approved-cases-git-dir-reviewer-rule-and-nightly-mutation-failure-task-approval-walk-2026-11-06`.
- The approval page is `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`.
- Ways 1 to 6 are the ways a version is approved, numbered in the GHI-MD's § The approved set.
- An approval-walk is cited by name. Its walk-minutes are `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/<name>-minutes.md`, and those of the walks run by agent-seat fleet-restart-at-login are also in `/home/nedlern/agents/fleet-restart-at-login/docs/walk/` on ned-box. The approval-binding walk is `approval-binding-design-ghi-1268-approval-walk-2026-11-09`; "item N" with no walk named is one of its items. The 2026-10-22 walk is `fleet-restart-at-login-every-open-question-combined-approval-walk-2026-10-22`.
- Code is cited by function name, as on origin/main at commit `16321c6e8`. `consume_approval_marker` is in the approval module; every other function and constant named here is in the afterward hook.

## The user-rulings this design carries out

- **2026-10-22, item 1.2 of the 2026-10-22 walk**, approved #approved_obvious (walk-minutes line 41): every approval names its file and the git blob id of the text it starts from; one approval line per file; a diff too long to show is linked whole; a move into another directory is asked about. Approval-binding walk item 2, listed below, changed one part of it: for an Edit, an approval holds the blob id of the result, not the replaced and replacement text.
- **2026-10-22, item 2 of the 2026-10-22 walk**, approved #approved_obvious (walk-minutes line 45): one list of approved versions, on ned-box, shared by every checkout on both machines; `CLAUDE.local.md` kept under its full path. Approval-binding walk item 3, listed below, widened which versions are approved without asking.
- **2026-10-23, item 3 of the 2026-10-22 walk**, "approved." (walk-minutes line 49): approvals are kept in the afterward hook's append-only record files on ned-box, with no SQLite; the design says how two agent-sessions are stopped from using one approval at once. Approval-binding walk item 7, listed below, answers that.
- **Items 2, 3, 5, 6, 7, 8, 9 and 10 of the approval-binding walk**, decided from 2026-11-10 to 2026-11-12. The GHI-MD's § Approval binding quotes each approved text with the user's answer and its walk-minutes line; the sections below state them as rules and cite the item.
- **2026-11-24, item 10 of approval-walk `cold-read-research-hint-pacing-and-reviewer-steps-to-code-2026-11-22`**, answered D (walk-minutes line 102, on the Mac): count how many guarded-file versions reached `main` with no approval, then add a merge-time check that refuses a pull request carrying a guarded-file version the store does not hold as approved. The GHI-MD's provisional addition by cold-read-research, 2026-11-24, gives his words and what is left to the build.
- **2026-10-20, a maintenance-job** for versions seen and never approved or put back ("anything that happens once happens again ... a maintenance check is almost always needed if we find one error"; the GHI-MD's provisional addition from archived task 246).

## What main does now

These defects are on main.

1. **An approval is bound to nothing.** The instruction-file guard lets the next Edit, Write or NotebookEdit of any guarded-file through when `.walk-approved` holds words in an accepted form, and deletes the marker file (`consume_approval_marker`). Nothing compares the approval with the file or the change, so a marker left unspent after a shell `git mv` approves the next unrelated guarded write. When the deletion fails, `consume_approval_marker` still reports the approval as given, so the same marker approves the next write too.
2. **Approved and seen versions are kept per absolute path, so per checkout** (`Store.path_directory`). A version seen unapproved in one checkout is forgotten once git carries it into another, and a version approved in one checkout is asked about again in another.
3. **The user approves a diff he cannot read whole.** The afterward hook cuts the diff at `DIFF_MAX_LINES` (40) or `DIFF_MAX_CHARACTERS` (4000) (`diff_text`).
4. **A rename into another directory is approved without asking** (`renames`).
5. **A version git wrote, seen during a git operation, is asked about.** On 2026-10-31 a trial `git merge --no-commit origin/main`, a `git reset --hard` and the real merge, commit `7db9dfea3`, made the afterward hook ask about two versions that were main merged with the branch, with no hand edit (`approval_takes`, `UNLESS_SEEN`).
6. **A shell-made change that needs no approval cannot be recorded as such once the hook has seen it.** `approve` refuses an obvious-fix or `#pre_approved_change` marker whose modification time is not earlier than the first `seen` line for the version (`first_seen_time`); this design calls that the timing rule. A shell command meets no check before it runs, so the agent learns that a marker was needed only after the hook has seen the version, and then only the user's words can approve it. § Shell-made changes gives the counts.

## The design

### 1. The approval line names its file, its starting version and its result

Approved: item 2, item 7 and item 8. Pending: what the last field holds for an obvious-error-fix or a pre-approved-change, open decision 3.

Each approval in `.walk-approved` is one line of tab-separated fields: a unique id, a random UUID; the target's path relative to its checkout's top directory, called its relative path below; the git blob id of the file before the change, as `git hash-object` gives it, or `new` for a file that does not exist yet; the blob id of the file after the change, or `any` for a shell command; the time the line was written; and the user's quoted words. Four guarded-files keep their absolute path instead: `CLAUDE.local.md` and `.claude/settings.local.json`, because each checkout has its own, and `~/.claude/CLAUDE.md` and `~/.claude/settings.json`, because each machine has its own, with `~` stored expanded to that machine's home directory. A blob id is the same on both machines for the same text. A deletion needs no line, since deleting a guarded-file needs no approval (way 6).

A program appends each line, and `.claude/settings.json`'s `permissions.allow` lets it run without a prompt. It replaces the marker-writing program the user approved on 2026-10-08.

Example: the user approves fixing a typo in `CLAUDE.md`; the line the program appends reads

```
3f6b1c2e-8d4a-4f7e-9b1a-2c5d7e9f0a13	CLAUDE.md	3f1c9a…	8b20e4…	2026-11-08T10:02Z	User, 2026-11-08: "yes, fix the typo"
```

When one approval covers two files, such as `CLAUDE.md` and a word-for-word copy of one of its bullets in `docs/agents/pr-reviewer-instructions.md`, the agent appends two lines, one per file, and each matches only its own file.

### 2. The instruction-file guard checks the line before the call

Approved: item 10. Pending: the rest of this section.

The agent makes the call. The instruction-file guard refuses it when no line matches, and its refusal prints the diff the call would make, linked whole when long as § 3 says, and the command that appends a line for exactly this call, with the last field left for the agent to fill in. The agent shows the user that diff, and on his yes runs the command with his words.

At PreToolUse the guard reads the unspent lines whose path is the call's target and uses the first whose starting and resulting blob ids both match the call. It refuses, spending nothing, when no line matches, giving the first reason that applies:

- no line names this file;
- the file's current blob id differs from the line's starting one: the file changed since the user approved, so the agent shows him the new diff;
- the file the call would leave differs from the line's resulting one, worked out in memory: for an Edit, by applying `old_string` and `new_string` to the current file; for a Write, from its `content`. A line whose resulting field is `any` matches only a shell command, so such lines are used once the shell-write-guard is built.

Every refusal also says that a change needing more than one Edit of one file is made as one Write of the whole file, so that one line and one yes cover it (item 10).

Otherwise the guard writes the guard-handoff-record for the call, holding the line's two blob ids, and then spends the line (§ 4). When the record cannot be written, it refuses with the error and spends nothing, as the user approved for the shell-write-guard on 2026-11-06 (item 1 of the walk of that date); when the line cannot then be spent, it deletes the record and refuses, so the approval is not lost.

### 3. The afterward hook approves only what the record names

Approved: item 6, and the direction of the whole-diff link and the rename rule (item 1.2 of the 2026-10-22 walk). Pending: the guard-handoff-record test of the first paragraph, and the form of the whole-diff file and the rename rule.

On the same call's PostToolUse, the afterward hook approves the new version only when the guard-handoff-record exists, its starting version was approved (way 2 stays), and the file holds the record's resulting blob id, unless that is `any`. Otherwise it asks, as for any unapproved change. It stops counting a successful Edit, Write or NotebookEdit as approved by itself.

`--approve` uses an approval line instead of the marker's words alone. The hook's message prints the command that appends one naming the path, the version this checkout held before the change and the asked-about version, so the line names exactly the change the hook asked about. `--approve` accepts only a line matching its path and asked-about blob id, and marks that line used, so it approves one change once. The rule that an obvious-fix or pre-approved-change approval counts only when written before the hook first saw the version compares the time written in the line, not the marker file's modification time; open decision 1 asks whether that rule stays. The user ruled on 2026-10-03 that his quoted words are checked against the transcripts; that is the GHI-MD's quotation check, which is not built and is its own piece of work under the GHI-MD's § Next action, outside this design's order of work.

When the diff is longer than `DIFF_MAX_LINES` or `DIFF_MAX_CHARACTERS`, the hook writes the whole diff to `differences/<newest approved blob id>-<asked-about blob id>.diff` in its machine's directory of the store, and its message links it as `file:///Volumes/nedhome/nedsnodes-logs/guarded-file-versions-and-approvals/<machine>/differences/<file name>`, the form the user opens on his Mac, for the agent to give the user. When that file cannot be written, the message says so.

The rename rule approves a moved file only when its old and new paths are in the same directory; a move into another directory, such as a `-instructions.md` file moved from `docs/agents/` into `.claude/skills/`, is asked about.

### 4. One line is spent once

Approved: item 7.

Two agents can share a checkout, as a subagent shares the checkout of the agent-session that dispatched it, so both could try to spend one line. The instruction-file guard spends a line by creating `<git directory>/walk-approval-spent/<id>`, where `<git directory>` is the checkout's own, as `git rev-parse --absolute-git-dir` prints it, with `os.open(..., O_CREAT | O_EXCL)`, after creating `walk-approval-spent/` if it is missing. Exactly one creator succeeds; every other guard process trying to spend the same line at that moment has its whole call refused, as when no line matches; any other error from `os.open` refuses the call and prints the error. A line whose spent file exists is ignored. The guard never deletes `.walk-approved` or a spent file; a spent file is deleted only together with its line, when used lines are trimmed from `.walk-approved`, so a line can never be spent twice.

The git directory is on the local disk of the checkout's machine, where `O_EXCL` is atomic. A Mac agent-session writing into a ned-box checkout through `/Volumes/nedhome` is not covered, as the GHI-MD's § Known gaps already says of such writes.

### 5. Each path's approved set serves every checkout

Approved: items 3, 5, 8 and 9. Pending: the directory layout, the read of both machines' directories, and the time measurement.

A version is approved without asking when the user approved it at that path in any checkout on either machine, or by way 2, 5 or 6. It is also approved at a checkout's first change of a first-run version (way 4) or by git's own work (way 1), unless a run in any checkout saw that version unapproved (item 3). A run that sees a version during a stopped merge, rebase, cherry-pick or revert logs no sighting when the version is the one git's own merge writes at that path, as `git merge-tree` computes it from the commits that operation combines; it logs the sighting when git's result cannot be computed or the path is in conflict, so a hand resolution is asked about (item 5). This cures defect 5.

The store keeps each path's `approved` and `log` files under its relative path, except for the four files of § 1, and stays in the log-store on ned-box, one directory per machine, `ned-box/` and `mac/`: each machine's hook appends only to its own directory and reads both. Each checkout's state file stays in its git directory. Records the store holds today under absolute paths are carried over to the relative path of their checkout, `approved` and `log` lines alike; lines from several checkouts with the same relative path are all kept, each in its own machine's directory; the old files stay as they are for reading and `--restore` (item 9).

On the Mac every store read is an SMB round trip, and reading both machines' directories doubles them. The build measures the hook's time with nothing changed and at a first change, against the Mac's 15-second limit and ned-box's 100 ms.

### 6. A version reaches main only with an approval

Approved: the order of work, by the user's answer D of 2026-11-24. Pending: everything the GHI-MD's provisional addition of that date leaves to the build.

First, a one-off count of the guarded-file versions on `main` that the store holds no approval for. Then a check at merge time, in `scripts/merge-gate.sh` or a program it runs, that refuses a pull request carrying a guarded-file version the store does not hold as approved, whatever route approved it, the obvious-fix and `#pre_approved_change` routes of `--approve` included.

### 7. A maintenance-job reports versions left unsettled

Approved: 2026-10-20. Pending: the form below.

Daily, it reads both machines' `log` files and lists each version logged as seen, never approved, and first seen more than 24 hours ago, with the checkout and agent-session that saw it. It joins the list of maintenance-jobs that GHI [Regular maintenance](https://github.com/nedsnodes/nedsnodes/issues/1058) keeps, which says how a maintenance-job reaches the user.

## Shell-made changes

The instruction-file guard runs only before an Edit, Write or NotebookEdit. A shell command that writes a guarded-file meets no check before it runs; the afterward hook sees the version after it, and since an obvious-fix or `#pre_approved_change` marker must come before that sighting (defect 6), every shell-made change that needs no approval ends either with the user's yes or with a refusal of `--approve`.

The count. A Python scan of `nedlern@ned-box:/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/` for tool results holding `--approve: refused, nothing was changed: the` and `was written after this hook first saw`, keeping those whose tool call ran `--approve`, found 24 refusals from 2026-10-29 to 2026-11-27: 17 file versions, 8 agent-seats, all on ned-box; 10 of an obvious-fix marker and 14 of a `#pre_approved_change` marker. What wrote each version, counted by refusal from the tool call before the hook first reported it:

| What wrote the version | Refusals | Would the shell-write-guard see it before it runs? |
| --- | --- | --- |
| `sed -i` naming the file | 4 | yes |
| inline Python naming the file | 7 | no |
| a script given the file's path as an argument | 2 | no |
| a script or program whose command does not name the file (2 scripts, and 2 runs of the overview claim check writing its own output file) | 4 | no |
| `git apply` | 4 | no |
| the Edit tool (two of them resolving a merge conflict in `.claude/settings.json`) | 3 | not a shell command |

None came from a redirect, `tee`, `mv` or `cp`. So the shell-write-guard as approved on 2026-10-21 would have stopped 4 of the 24 before they ran; a check of every Bash command whose text names a guarded-file's path would have stopped 13. From 2026-11-28 to 2026-12-01 the same scan found four more: a `sed -i` of two agent-seats' `CLAUDE.local.md` (merge-lane-2, 2026-11-30), inline Python (a ned-box-helper subagent, 2026-11-28), an Edit by the dispatching agent-session whose version a subagent's hook run saw first (2026-11-30), and a merge with a hand-resolved conflict, whose version the hook first saw after the merge commit (a reboot-test subagent, 2026-12-01; which command wrote the resolution was not traced).

The real case, 2026-11-27: a forked subagent of agent-seat fleet-restart-at-login, working from a brief typed by hand, changed `docs/nedsnodes-wiki/nedsnodes-handoff-architecture-overview.md` and a hook test with shell commands. Its dispatcher judged both pre-approved-changes, wrote the marker afterwards, and was refused twice; the user then approved both as item 14 of 15 of approval-walk `fleet-restart-at-login-handoff-design-and-ghi-940-waiting-items-approval-walk-2026-11-26`, after four cold-read-fast-reads of the item. The GHI-MD's provisional addition of 2026-11-28 gives the transcript records.

What this design does about it depends on open decisions 1 and 2. Under item 6 a line names the asked-about blob id, which the agent learns only from the hook's message, so it is written after the hook first saw the version; the timing rule then refuses it for an obvious-error-fix or a pre-approved-change. If the timing rule stays, a shell-made change of either kind can be approved before it is made only by a line whose resulting field is `any`, which the shell-write-guard alone spends, and only for the forms that guard sees.

## What this does not cure

- A shell write no guard can read, such as inline Python, is asked about only afterwards.
- No program checks that a change matches the user's words; the path and blob ids only narrow what an approval can match.
- A shell command's line has the resulting field `any`, so it binds the path and the starting version, not what the command writes; the shell-write-guard's design approves the command's result only when the version before it was approved (user-ruled 2026-10-21, item 12 of approval-walk `shell-write-to-guarded-file-guard-design-draft-2026-10-20-2`).
- A line names a relative path, so it matches a byte-identical file at that path in another checkout.
- `--approve` with a printed line proves that the agent ran the command the hook printed, not that the user saw the diff or typed the words; the GHI-MD's quotation check, not yet built, would cover his words.
- Guarded-files under `~/.claude/` other than `CLAUDE.md` and `settings.json` stay unwatched.
- A line spent on a call that a later PreToolUse hook refuses is lost, and the agent appends a new one.
- A rename within one directory that changes what a file does, such as `notes.md` renamed to `SKILL.md` in a skill's directory, is approved by the rename rule.
- A version no run in any checkout saw, such as one Codex wrote and committed, is approved when git brings it into a checkout, until the merge-time check of § 6 refuses it at the merge.

## Tests

Where a test needs a failure, it injects it:

- a line for `CLAUDE.md` is refused for an Edit of a skill's file;
- a marker written before a shell `git mv X Y` is refused for an Edit of `Y`, the case that passes on main today;
- a line is refused after another writer changes the file;
- an Edit or Write whose result differs from the line's resulting blob id is refused, and the refusal prints the command for a line that matches it;
- two processes spending one line at once: exactly one succeeds;
- the spent file cannot be created: the call is refused and the line stays unspent;
- the guard-handoff-record cannot be written: the call is refused and the line stays unspent;
- an Edit with no guard-handoff-record, as when the instruction-file guard did not run, is asked about;
- `--approve` with a line naming another diff is refused;
- an obvious-fix line timed after the hook first saw the version is refused by `--approve`, or accepted, as open decision 1 rules;
- a version approved in checkout A is not asked about in checkout B;
- a version seen unapproved in checkout A is asked about when B switches to its branch, and at B's first change after a first run that found it;
- the 2026-10-31 sequence, a trial `git merge --no-commit`, a reset and the real merge of a branch and main that both changed one guarded-file: nothing is asked; a hand resolution a run saw is still asked about;
- `.claude/settings.local.json` approved in checkout A is asked about in checkout B;
- a 60-line diff is linked whole in the hook's message, and a `differences/` file that cannot be written is reported;
- a move of a `-instructions.md` file into `.claude/skills/` is asked about;
- the merge-time check refuses a pull request carrying a guarded-file version with no approval record, and passes one approved by each route;
- the maintenance-job lists a version first seen more than 24 hours ago and never approved, and not one since approved;
- the diff and `--restore` pass over a `deleted` state at a relative path (the 2026-11-05 ruling of § Order of work);
- `--approve` keeps the put-back's rules of the GHI-MD's § What it does when a file changes, step 2, once both are built.

Tests on main that pin today's behaviour change with this design: those of the store's absolute-path layout, and those that count a successful Edit as approved without a guard-handoff-record.

## Order of work

Pending, open decisions 7 and 8. Each build-slice is its own pull request.

1. The count of guarded-file versions on `main` with no approval record (§ 6).
2. The store keyed by relative path and read across machines, the four absolute paths, the carried-over records, and the merge-tree rule.
3. Approval lines, the program that appends them, the spent files, the guard-handoff-record written by the instruction-file guard, and the afterward hook approving only what a record names; `consume_approval_marker` goes.
4. `--approve` with a line, the whole-diff file and the rename rule by directory.
5. The merge-time check (§ 6).
6. The maintenance-job (§ 7).
7. The shell-write-guard, on build-slice 3's lines and record.

The user's 2026-11-05 ruling that the diff and `--restore` pass over a `deleted` state (item 10 of approval-walk `ned-box-helper-push-program-design-points-2026-11-03`) is not yet built; build-slice 2 keeps it when it moves `newest_approved` onto relative paths. The put-back the user ruled on 2026-11-26 (item 14 of approval-walk `cold-read-research-hint-pacing-and-reviewer-steps-to-code-2026-11-22`), written into the GHI-MD's § What it does when a file changes, step 2, changes `--approve` too; whichever is built second carries the other's `--approve` rules.

## Open decisions

Each goes to the user in this design's approval-walk before the build-slice that needs it.

1. **Does the timing rule stay for a `#pre_approved_change` or obvious-fix approval?** Item 6, approved 2026-11-11, keeps it for both (walk-document line 107, walk-minutes line 51). Item 13.2 of approval-walk `efficiency-workstream-refreshed-approval-walk-2026-11-26`, answered "A" on 2026-11-28 at 05:13Z (walk-minutes line 110), has the hook tell an agent, after an edit made with no marker, to write the `#pre_approved_change` marker and run `--approve`, which the timing rule refuses; it does not name the rule. PR [5409](https://github.com/nedsnodes/nedsnodes/pull/5409), open, drops the rule for `#pre_approved_change` only. The two rulings may disagree, and the user has not been asked which stands.
2. **How a shell-made obvious-error-fix or pre-approved-change is approved**, the first of the GHI-MD's "Two questions the approved texts raise", with the counts of § Shell-made changes. Its answer follows from open decision 1 unless the timing rule stays.
3. **Item 25: what an approval line's last field holds**: the user's quoted words, `Obvious fix under CLAUDE.md's standing approval:` with what the change fixes, or `#pre_approved_change` with the approval page's exception or `on neither list`. The build of item 6's `--approve` waits on it. A simpler form, for the same decision: the appending program takes the kind as one of `user-words`, `obvious-fix` and `pre-approved-change`, writes the prefix itself, and for a pre-approved-change accepts only an exception named on the approval page, or `on neither list`.
4. **Whether `--approve` also checks the line's starting blob id**, the second of the GHI-MD's two questions: item 6's first sentence has the line name it, its second matches only the path and asked-about blob id.
5. **Item 23: an approval line records the agent-session id and message id of the user's answer**, and the quotation check reads that one message. A cold-read-fast-read of this design proposed going further: the appending program takes those two ids, copies the user's words from the transcript itself, and refuses when that message is not a user message written after the refusal, so that the agent never retypes his words.
6. **Item 26: the user's quoted words approve a version through `--approve` only if he typed them after the hook first saw it.**
7. **When the shell-write-guard is built, and what it catches.** The user approved its design on 2026-10-20 and 2026-10-21 (walk-minutes of approval-walk `shell-write-to-guarded-file-guard-design-draft-2026-10-20-2`), so whether to have it is decided. Open: whether it is built before the approval binding, on today's marker, rather than as build-slice 7; and whether it also refuses any Bash command whose text names a guarded-file's path, which would have stopped 13 of the 24 refusals of § Shell-made changes instead of 4. Item 2 of approval-walk `fleet-restart-at-login-narrow-announced-action-rule-open-points-approval-walk-2026-11-28`, "Have the instruction-file guard ask for the approval marker before a Bash command that writes a guarded file", moved here unanswered on 2026-11-28.
8. **The pending parts of this design**: every part that a section's opening line marks Pending, and the order of work.

## Deferred-decisions

- The line format in full: how the user's words are passed to the appending program and escaped, a malformed or old words-only line and its refusal, and the refusal when `.walk-approved` is absent; settled by build-slice 3.
- The appending program's name and where it lives, checked against `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md`; settled by build-slice 3.
- How the guard's in-memory Edit handles `replace_all`, an `old_string` that is absent or not unique, and any normalisation Claude Code's Edit tool applies, and the resulting blob id of a NotebookEdit; settled by build-slice 3, with tests against the real tool.
- What the guard does when it cannot read or hash the target; settled by build-slice 3.
- How used lines and their spent files are trimmed from `.walk-approved` without losing a line appended at the same moment, and by what and when; settled by build-slice 3.
- What sweeps a guard-handoff-record left without use; settled by build-slice 3, as in the shell-write-guard's design.
- Where the guard-handoff-record, the spent files and `--approve`'s record of a used line are kept when the target is in another checkout or in no checkout, such as `~/.claude/CLAUDE.md`; settled by build-slice 3.
- The key of `~/.claude/settings.json`, which the hook hashes by four of its keys (`settings_approval_key`), not by blob id, in a line; settled by build-slice 3.
- Which starting version the hook prints in `--approve`'s command when the file was new, or changed more than once since its newest approved version; settled by build-slice 4.
- Whether the four absolute paths of § 1 apply to a `CLAUDE.local.md` or `.claude/settings.local.json` below a checkout's top directory, and how item 9 finds the relative path of a record whose checkout is gone or lies inside another checkout; settled by build-slice 2.
- Which approved version is newest when both machines' `approved` files hold one for a path, and how an asking agent-session recorded on the other machine is judged alive; settled by build-slice 2.
- Which commits `git merge-tree` is given for a stopped rebase, cherry-pick or revert; settled by build-slice 2.
- What the hook does in a checkout with no `origin/main` ref, such as a test repository; settled by build-slice 2.
- When a `differences/` file is deleted; settled by build-slice 4.
- The format of a line's time field, and that its blob ids are written whole, unlike the shortened ones of § 1's example; settled by build-slice 3.
- How `--approve` marks a line used, and whether by § 4's spent file; how it checks a call naming several paths and versions, and whether one that matches no line refuses the whole call; settled by build-slice 4.
- Which machine's `seen` line counts as the first sighting for the timing rule once both machines' logs are read, and what clock skew between them does; settled by build-slice 4, if open decision 1 keeps the timing rule.
- What reads the old absolute-path files that item 9 keeps "for reading" besides `--restore`; settled by build-slice 2.
- How the merge-time check treats a guarded-file a pull request deletes, and a committed `CLAUDE.local.md` or `.claude/settings.local.json`; settled by build-slice 5.
- Whether the maintenance-job stops listing a version once its file holds an approved version again or is deleted; settled by build-slice 6.
