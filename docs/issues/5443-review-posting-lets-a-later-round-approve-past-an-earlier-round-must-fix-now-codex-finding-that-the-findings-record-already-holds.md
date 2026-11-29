---
issue: "[Review posting lets a later round approve past an earlier round's must-fix-now Codex finding that the findings record already holds](https://github.com/nedsnodes/nedsnodes/issues/5443)"
---

# Review posting lets a later round approve past an earlier round's must-fix-now Codex finding that the findings record already holds

## Outcome

Fixed. PR [Review posting: a Codex finding an earlier review on the same head graded needs no new grade](https://github.com/nedsnodes/nedsnodes/pull/5369), merged on 2026-11-28, added the read of earlier reviews' grades, and PR [Review posting: earlier Codex grades are read and kept whole, and the entry saying main has it is sent](https://github.com/nedsnodes/nedsnodes/pull/5507), merged on 2026-11-29 UTC as merge commit 3e5fceacb, reads an earlier review's must-fix-now grade before the findings-record exemption, as What to do asks. Two cases in `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py` cover it and passed on main `62d6cf4f4c94` on 2026-11-29: a round 2 approval with no answer for such a finding is refused, and one that answers settled posts as APPROVE. The reproduction script still prints REPRODUCED on that commit, but only because its stand-in `gh` does not serve round 1's posted review, which the program now reads; the test cases serve it. The sections below describe the program as it was before those pull requests, and nothing in them remains to be done.

Owner: fleet-restart-at-login, which wrote the findings-record exemption in `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`, in commits `ceb8d152d` ("Findings record in the nn-shared-database, matched with FTS5 and one SAME or NEW judgment") and `8be406743` ("Findings record fix-round: grade a held finding this PR makes happen, …").

## What is wrong

The review-posting program, `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py`, posts a merge-lane's approving review on an nn-head-commit even though an earlier review on that same nn-head-commit graded one of its Codex findings must-fix-now and nothing has answered that finding since. This happens when all three of these hold:

1. Round 1's review on nn-head-commit H graded a Codex finding must-fix-now and requested changes.
2. The finding answers `#defect_already_on_main` yes and `#pull_request_triggers_the_defect` no. A Codex report can list one finding more than once, one entry per listing with the same finding id, and every entry must answer no.
3. The findings record, the store of rows for defects on main that `scripts/findings-record-codex-finding-match-and-row-add-or-decide.py` keeps, already held a row for that defect before round 1, added from another pull request or at another commit. That program's match then answers SAME in both rounds. For a finding the findings record already holds, it answers NEW only when the row was added from this same finding at this same nn-head-commit (`added_from_this_finding`, lines 237-246 on main).

Round 2's review file on H then needs neither a grade nor any other answer for the finding. When its verdict is APPROVE and it holds no must-fix-now comment, the program posts it as APPROVE. The posted body quotes the findings-record row's grade, which was given for main, not round 1's must-fix-now grade, which was given for this pull request. So a blocker graded on this pull request can be approved past with no fresh decision, and the approval does not show that the finding was a blocker.

This is shown by a fixture only. It has not been seen on a real pull request (unverified: no search of posted reviews was made for it).

## Where the exemption is

All lines are of the program at main commit `3dc455fccfa90e168b9f0962787a9bd1be03818f`:
- Lines 730-738, `findings_record_rows_needing_no_grade`: a finding the match answers SAME, and whose every entry answers `#pull_request_triggers_the_defect` no, needs no grade.
  https://github.com/nedsnodes/nedsnodes/blob/3dc455fccfa90e168b9f0962787a9bd1be03818f/scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py#L730-L738
- Line 660, in `body_with_codex_answers`: `missing = [finding for finding in findings if finding not in grades and finding not in recorded]`, so such a finding is never refused for having no grade.
  https://github.com/nedsnodes/nedsnodes/blob/3dc455fccfa90e168b9f0962787a9bd1be03818f/scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py#L660
- Lines 1006-1010, in `main`: the call that passes the exemption into `body_with_codex_answers`.
  https://github.com/nedsnodes/nedsnodes/blob/3dc455fccfa90e168b9f0962787a9bd1be03818f/scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py#L1006-L1010

On main the program never reads an earlier review's grades. Its only references to `pulls/{number}/reviews` are the two recovery commands printed in messages, at lines 285 and 342 (search: `grep -n "/reviews" scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py` on main). So on main, round 1 has no effect on round 2: round 2's approval posts the same with or without round 1.

## Reproduction

The reproduction script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/review-posting-same-row-exemption-repro-2026-11-28/same-row-exemption-approves-past-earlier-must-fix-now-repro.py`. It loads the program's own test module, `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py`, and uses its stand-in `gh`, Codex run record and findings-record program, so nothing reaches GitHub. Run it as `python3 -B <script> <checkout of main>`. Its output on main `3dc455fcc` is `run-on-main-3dc455fcc.txt` in the same directory:

- Round 1, with a SAME match, grades the finding must-fix-now: exit 0, posted as REQUEST_CHANGES.
- Round 2, on the same nn-head-commit with a SAME match, with verdict APPROVE and no grade or answer for the finding: exit 0, posted as APPROVE. The body lists the finding only under "Codex findings the findings record already holds", with the row's grade, fix-in-maintenance.
- Control: the same round-2 file with a NEW match is refused with "have no grade".

Where it was found: Codex finding `2d7db73a83ad` of merge-lane-1's review 6097328615 of [PR 5369](https://github.com/nedsnodes/nedsnodes/pull/5369), at nn-head-commit `fa43f7566c944777bc59d09bc139713dc3f52cb7`. The Codex report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5369-29cb1c7c/codex-code-review-report.md`, and the posted review file is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/review-5369-r1.json`. The posting recorded the finding as row 39 of the findings record (unverified). PR 5369 does not cause the defect: Codex reproduced it on PR 5369's merge base as well as its head.

## Root cause

The exemption decides that a finding needs no answer from this review by asking only whether the findings record holds it. The findings record's row describes the defect as it stands on main, with main's grade and decision. It does not say whether a review of this pull request on this nn-head-commit has already graded the finding must-fix-now. That grade is a decision about this pull request, and the exemption ignores it.

## Relation to GHI 5367

GHI [Review posting cannot approve a later round on an unchanged nn-head-commit when the author settled an earlier round's graded Codex finding without a commit](https://github.com/nedsnodes/nedsnodes/issues/5367) is the opposite failure of the same grade check: there the program refuses an approval it should post. Its fix, which PR 5369 builds, has the program read an earlier review's grades on the same nn-head-commit; for a finding graded must-fix-now, the later review file must then answer settled or still open. Main has no such earlier-grade lookup, so this defect's fix needs that lookup.

At PR 5369's nn-head-commit `fa43f7566`, the findings-record exemption still runs before the earlier grades are read, so once PR 5369 merges as reviewed, this gap remains. PR 5369 also refuses a `settled` answer for such a finding: since the exemption has already removed the finding from those needing an answer, the program treats the answer as one it did not ask for. merge-lane-1's review graded that part fix-next for PR 5369.

## What to do

- Check the earlier reviews' grades before the findings-record exemption. A finding that a review already posted on this nn-head-commit graded must-fix-now needs this round's settled or still-open answer, as GHI 5367 asks, whether or not the findings record holds it. The exemption keeps applying to findings that no earlier review on this nn-head-commit graded must-fix-now. A finding an earlier review graded must-fix-now is listed in the posted body as GHI 5367 lists its findings, with its earlier grade and this round's answer, and not only under "Codex findings the findings record already holds".
- Build this on GHI 5367's earlier-grade lookup: in PR 5369, opened from the `ubuntu-claude` account, if its fix-round takes it, or else in a pull request after PR 5369 merges. Do not build a second lookup on main before then.
- The test reproduces the case above: round 1 posts a must-fix-now grade on nn-head-commit H with a SAME match; round 2 on H, with verdict APPROVE and no answer for the finding, is refused; with a settled answer, it posts as APPROVE.
