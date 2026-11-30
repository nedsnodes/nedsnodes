---
issue: "[Settle the deferred cold-read findings on `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`](https://github.com/nedsnodes/nedsnodes/issues/5901)"
---

# Settle the deferred cold-read findings on `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`

## What this is

The cold-read-full-run of 2026-11-29 read `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md` as pull request [5215](https://github.com/nedsnodes/nedsnodes/pull/5215) left it; 5215 merged at commit `aa7f5a2f5`. Its record is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/nedsnodes-which-changes-need-the-users-approval-2026-11-29/`, and its triage is `cold-read-triage.md` there. The run was pointed at two sentences 5215 added: line 12's "A new design waits for the user, unless it marks each decision the user has not approved as open." and line 47's clause on carrying a user-ruling. Its findings on those two sentences, and on line 13, which 5215 also changed, are with the user in an approval-walk held by agent-seat cold-read-improvement; they are drafts 1 to 6 of the triage's section "Goes to the user, in document order", and this GHI does not cover them.

This GHI holds every other finding of that run: findings on words the page had on main before 5215, and the answer to the run's Question 4, what should be code. The triage deferred them without checking each one. Each still needs to be checked against the page on main and then fixed, put to the user, or dropped. The page has no open questions and no `Deferred-decisions` section to hold them.

## Gaps in how the page treats designs

These three findings bear on line 12's narrowing for designs and on line 13's rule for code that does other than its design. The triage checked each against main and found that each holds on main as well as at 5215's head.

1. **Deleting a design to escape line 13.** Line 26 lets an agent delete a guarded-file without approval, and the hook `.claude/guard-hooks/guarded-file-unapproved-change-afterward-backup-and-ask-hook.py` does not ask about a deletion either, and a `.design.md` file is a guarded-file, as the project glossary's entry "guarded-file" says. So one pull request can delete a program's `.design.md` file and change the program's code; line 13 then finds no design for the program, and the change needs no approval. On main before 5215, two pull requests did the same: the first deleting the design, the second changing the code. Finding CHD-11 in `claude-hunt-deep.md`; the triage's L2. GHI [1268](https://github.com/nedsnodes/nedsnodes/issues/1268) records why that hook does not ask about a deletion, with user-rulings on the hook's approved set; any change that makes deleting a design need approval goes against those rulings and must go to the user.
2. **Is a design agent-instructions?** If it is, line 9 holds every change to what a design tells an agent to do, and line 12's narrowing for designs narrows nothing. The project glossary's entry "agent-instructions" says "prompts or Markdown files that instruct agents, wherever an agent reads them", which a design that an agent builds from can be read to fit. Finding CHD-8(i) in `claude-hunt-deep.md`; the triage's L3. No GHI decides it: GHI [783](https://github.com/nedsnodes/nedsnodes/issues/783) lists the files it treats as agent-instructions for one operation only, and GHI [2249](https://github.com/nedsnodes/nedsnodes/issues/2249) notes that the instruction-file guard protects designs and more than standing instructions.
3. **Which design counts.** When several design documents govern one program, line 13 does not say which is its design (CHD-10 in `claude-hunt-deep.md`, CHS-12 in `claude-hunt-second-strongest-model.md`, AGY-8 in `agy-hunt-gemini-4-neon-high.md`). Nor does it say whether code may do something its design says nothing about (XHD-15 in `codex-hunt-deep.md`). The triage's L5.

All three change what the page decides, so each needs the user's approval. Closed GHI [2078](https://github.com/nedsnodes/nedsnodes/issues/2078), "Nothing checks that a design document still describes the code a pull request changes", is in the same area but did not decide these.

## Other findings on words 5215 did not change

- B5: the definition of user-approved-change on line 45 opens "A specific change the user approved", but the user never saw the place to which a user-ruling is carried (CHD-29).
- B6: line 5 says every rule on the page applies to the change, "never to the way it was made", yet several rules govern how a change is made, such as the citation in the commit message that line 47 requires, line 24's quoted instruction in the commit message, and the opening paragraph's rule on which pull request each edit goes in (CHD-4).
- Line 18, "A change to what a sentence that states a user-ruling says": a sentence that states a user-ruling in standing instructions carries no mark, so an agent cannot tell that it states one (CHS-15, CHD-16, AGY-12). This depends on draft 4 of the triage, on where a citation of a carried user-ruling goes, so it waits for the user's answer on draft 4.
- Every other numbered finding of the seven reports in the record directory, and findings Q2.3, Q2.4 and Q3.3 of cold-read-fast-read record `-2026-11-26-3` and Q2.3, Q2.4, Q3.3 and Q3.4 of record `-2026-11-26-4` (the record directories `nedsnodes-which-changes-need-the-users-approval-2026-11-26-3/` and `-2026-11-26-4/` beside this run's), except those the triage lists under its findings on line 12 (A1 to A5), line 47 (B1 to B4) and line 13 (L1, L4). L4 and A5 were declined as not solid.

## Question 4: what should be code

The answer is `question-4-what-should-be-code-answer.md` in the record directory. Each of its ten items proposes that code do a step the page now leaves to an agent. ghi-guide-agent was asked on 2026-11-29 which GHIs already cover each.

- Item 1, the instruction-file guard checking that a `#pre_approved_change` marker's second line names one of the page's exceptions or "on neither list": proposal 9 of GHI [5472](https://github.com/nedsnodes/nedsnodes/issues/5472) is this same check, and it is settled there, not here.
- Item 3, checking a quotation of the user in a marker against the transcripts: GHI 1268's § Checking a quotation of the user rules this check (user-ruled 2026-10-03), not yet built. It is settled there, not here.
- Item 10, a commit-msg hook requiring the user's quoted instruction for line 24's exception, for a wiki page whose plan the user approved, and a `(user-ruled YYYY-MM-DD)` citation for a carried user-ruling: GHI 1268 records that quotations of the user in commit messages are not checked (user-ruled 2026-10-13). That ruling settles the first half, which checks a quotation in a commit message: it is dropped. A citation of a ruling's date is not a quotation, so if the search below keeps the second half, whether that ruling extends to it is for the user. The triage deferred the item because no failure was cited.
- Item 8, a check that a draft pull request waiting on the user is marked ready only after the user approves: a program that marks a pull request ready already exists, `scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py`, and GHI 2249's merge-time approval check is the comparison it would share. Extend that program rather than wrapping `gh pr ready` again.
- Item 9: line 77 has an agent add a task for each change it proposes to the page's lists, and put them all to the user when the work that prompted the first is done. Item 9 gives those tasks a fixed tag, so that code lists the open ones when that work is done, in the agent-seat's task list and in the session-handoff (the handoff-system, `nn-systems/handoff/handoff.system.design.md`), and the trigger no longer rests on an agent's memory. No GHI covers it.
- Items 2, 4, 5, 6 and 7, guard checks of the diff, of message placeholders, of excluded paths, of the Markdown parts a program reads, and of leftover references after a move or rename: no GHI covers them. Item 2's diff checks bear on the instruction-file guard's marker, whose replacement GHI 1268 designs.

Items 2, 4 to 8 and 10 are checks that catch a mistake, so `CLAUDE.md`'s rule on proposing a guard, validation, retry or workaround applies to each, both of its conditions and its search included. Item 9 moves a trigger from a prompt into code, as `CLAUDE.md`'s rule on code-prompt-code asks, and needs no search.

## Next action

An agent-seat that takes this GHI first asks agent-seat cold-read-improvement, which holds the approval-walk with drafts 1 to 6 of the triage, whether the user has answered them and whether the pull requests carrying his rulings have merged. It waits until both are done, because those drafts may change lines 12, 13 and 47. Then:

1. It checks each finding under "Other findings on words 5215 did not change" against the page on main, and drops each that no longer holds.
2. A finding that still holds and that an obvious-error-fix or another exception on the page settles is fixed without asking, in a pull request of its own. For the three gaps in how the page treats designs and every other finding that still holds, it writes the change it proposes and brings all of them to the user in one approval-walk.
3. For Question 4's items 2, 4 to 8 and the second half of item 10, it applies `CLAUDE.md`'s rule on proposing a guard as that rule says, and records each search, its scope and its count of cases in this GHI-MD with edit-GHI. Items the rule keeps, with the question on item 10 if it remains, and item 9 go to the user in the same approval-walk.
4. It lands each approved change in its own pull request, records in this GHI-MD what it fixed, dropped and landed, and then closes this GHI with close-GHI.
