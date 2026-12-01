---
issue: "[The review-posting program sends the findings record a Codex finding's first entry, so a row can record that main does not have a defect when another entry says it does](https://github.com/nedsnodes/nedsnodes/issues/5456)"
---

# The review-posting program sends the findings record a Codex finding's first entry, so a row can record that main does not have a defect when another entry says it does

## Outcome

Fixed by PR [Review posting: earlier Codex grades are read and kept whole, and the entry saying main has it is sent](https://github.com/nedsnodes/nedsnodes/pull/5507), merged on 2026-11-29 UTC as merge commit 3e5fceacb, with both parts of the Next action. Its `codex_finding_entry_saying_main_has_it` returns a finding's first entry that answers `#defect_already_on_main` yes, and `findings_record_match` and `findings_record_add` both send that entry. The case "when one report's entry answers #defect_already_on_main no and a later one yes, match and add are both sent the entry that answers yes" in `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py` passed on main `62d6cf4f4c94` on 2026-11-29. The sections below describe the program as it was before that pull request, and nothing in them remains to be done.

## What is wrong

The review-posting program, `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`, gathers the Codex findings on the commit it reviews in `codex_findings_on_commit`. When two Codex reports on that commit share a finding id, it keeps both reports' texts of that finding as entries in one list, ordered by the sorted paths of the Codex run record files.

`findings_record_match` sends a finding to the findings record program, `scripts/findings-record-codex-finding-match-and-row-add-or-decide.py`, when any one of its entries answers `#defect_already_on_main yes`, as `codex_finding_says_main_has_it` reports. But both the match request and the add request that follows it send the first entry as the finding's text: `texts[0]` in `findings_record_match`, and `findings[finding][3][0]` in `findings_record_add`. The findings record program's `add_one` fills the new row's fields that come from a finding's hashtag lines, such as `#defect_already_on_main yes`, with `main_has_it` among them, from that text, with `fact_line_answers(finding["text"])`.

So when the entry that answers `#defect_already_on_main no` comes before the one that answers yes, the finding is selected for the record because of the yes, and the row it adds records `main_has_it: no`.

## Reproduction

This was run on ned-box, on main at commit `bf3f0794f`. The posting program was loaded as a module from a worktree of that commit. `findings_record_match` and then `findings_record_add` were called with one finding whose two entries answer `#defect_already_on_main` no and then yes, and with a stand-in findings record program that saves each request it receives and answers NEW to the match. The finding was matched, and the text sent to the add held the line `#defect_already_on_main no`. That the real findings record program then writes `main_has_it: no` to the row was read from its `add_one`, not run.

A Codex review of pull request [Review posting: a Codex finding an earlier review on the same head graded needs no new grade](https://github.com/nedsnodes/nedsnodes/pull/5369) found the same defect on the second path to the add that the pull request creates, and reproduced it there: a Python snippet run with `python3 -B -`, which passed that pull request's add path one finding with two entries ordered no, then yes, printed `main_has_it: no`. The snippet's text is not kept outside that review. It is Codex finding `25685e4d73ab`, in merge-lane-1's round 2 review of that pull request, review 6098973135, at the pull request's commit `e737699be596`; the review is kept at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/review-5369-r2.json`.

## Why it matters

The findings record exists so that a finding already decided is not raised and graded again; its design is GHI [Findings record in the shared database, so a decided reviewer finding is not raised and graded again](https://github.com/nedsnodes/nedsnodes/issues/4821). A row whose `main_has_it` is wrong misstates whether main already has the defect. No operation of the findings record program changes that field afterwards: on a rerun, `add_one` finds the row already held and returns it unchanged, and the `decide` subcommand sets only the row's state, decision, `filed_where` and owning agent-seat. The row stays wrong until it is corrected directly in the database. The case needs two Codex runs on one commit that disagree about `#defect_already_on_main`. Whether any row in the findings record already holds this wrong field was not checked (unverified).

## Next action

1. Add a test to `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py` that gives one finding two entries ordered no, then yes, and checks that the text sent to both the match request and the add request answers `#defect_already_on_main yes`. Run it on main first: if it already passes, because a follow-up of pull request 5369 changed the code, only the test remains to commit.
2. In the posting program, write one function that returns a finding's first entry answering `#defect_already_on_main yes`, or None when no entry does. It reads each entry singly with `codex_finding_fact_line_answers`, as `findings_record_rows_needing_no_grade` reads entries, since called on the whole list that function cannot say which entry answered yes. Make `codex_finding_says_main_has_it` test that function's result, and make every request that sends a finding's text to the findings record program, the match and each add path, send that result in place of the first entry, so the entry that selects a finding and the text sent cannot differ.
3. Rows already in the findings record are outside this work: the case needs two disagreeing Codex runs on one commit, and the issue asks only that new rows be right.

Pull request 5369 adds a second path to the add, for a finding whose grade an earlier review on the same commit gave. merge-lane-1's review of pull request 5369 graded Codex finding `25685e4d73ab` `fix-next`, a grade that does not block the merge, and the author of pull request 5369 fixes that second path in its own follow-ups. This issue covers the path main already has, for a finding graded in the review file, the JSON file of the reviewer's verdict and grades that the posting program reads.

The code came from commit `107b6e3cbe`, merged in pull request [Findings record in the nn-shared-database, matched with FTS5 and one SAME or NEW judgment (GHI 4821)](https://github.com/nedsnodes/nedsnodes/pull/4917).
