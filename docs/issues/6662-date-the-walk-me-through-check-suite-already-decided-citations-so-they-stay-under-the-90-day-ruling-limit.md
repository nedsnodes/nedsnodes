---
issue: "[Date the walk-me-through check suite's already-decided citations so they stay under the 90-day ruling limit](https://github.com/nedsnodes/nedsnodes/issues/6662)"
---

# Date the walk-me-through check suite's already-decided citations so they stay under the 90-day ruling limit

## Reproduction

The program `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py` refuses an `--already-decided` citation whose ruling is found only in walk-minutes or a handoff dialog and is more than 90 days old (`RULING_DAYS_APPLIED`). Its function `refuse_a_ruling_found_only_in_walk_minutes_or_a_handoff_dialog_and_too_old` takes today from the wall clock, `datetime.date.today()`.

Its test file, `nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py`, cites the fixed date 2026-10-20 in six `check --already-decided "walk x's minutes, item 3 (2026-10-20)"` calls, and expects each call to settle the item. On main at e72c61bc they are in five test functions:

- `test_an_item_an_earlier_ruling_decides_against_its_recommendation_is_recorded_disapproved` (line 7030)
- `test_check_refuses_a_second_settling_of_an_item_whose_settling_has_no_close_and_takes_his_own_answer` (lines 7082 and 7090)
- `test_a_settling_left_unclosed_is_not_settled_again_after_a_replan_changes_the_count` (line 7113)
- `test_an_unclosed_answer_to_another_item_refuses_every_settling_and_names_close` (line 7151)
- `test_the_read_step_offers_no_settling_for_an_item_whose_settling_has_no_close` (line 7180)

From 2027-01-19 the ruling is 91 days old, the program refuses each of these calls, and the five test functions fail. A run of the suite at pull request 6581's head with the program's today set to 2027-01-19, by exporting the override described under What to do, failed the cases of these five functions, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6581-ghi-suite-at-2027-01-19.log`. It also failed cases whose dates the suite takes from the wall clock, such as the 90-day and 120-day cases, because only the program's today moved; on the real calendar those cases move with the wall clock and do not age. The file's other mentions of 2026-10-20, such as at lines 5780 and 8041, are recorded text that no age check reads.

The script `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6581-ghi-repro-on-main.py` loads the program, sets today to 2027-01-18 and then to 2027-01-19, and runs the age check on that citation. Run it on ned-box with the program's path in a checkout of main:

```
python3 -I /home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6581-ghi-repro-on-main.py <checkout>/nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py
```

On main at e72c61bc it printed, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6581-ghi-repro-on-main.out`:

```
today 2027-01-18: accepted
today 2027-01-19: REFUSED: nothing written: --already-decided was refused for 3, because its citation `walk x's minutes, item 3 (2026-10-20)` names no standing document with a line or section in it, such as `GHI-MD 2118 line 63`, and the earliest date in it, 2026-10-20, is 91 days before today; the walk-me-through skill applies a ruling found only in walk-minutes or a handoff dialog for 90 days.
```

Codex found this as finding e61766fd42d9 in its review of [pull request 6581](https://github.com/nedsnodes/nedsnodes/pull/6581), in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr6581-398eb413/codex-code-review-report.md`. Pull request 6581 has the same six calls and does not change them.

## Why it matters

From 2027-01-19 the suite fails on main and on every pull request whose tests run it before review, though no code is wrong. Merge-lane reviews run the tests of each pull request on its newest commit, and a failure there blocks the merge, so each such pull request waits until someone finds that the failure is the calendar's. No work or data is lost.

## What to do

Make the six citations stay inside the 90-day limit whatever day the suite runs, and leave the program's age check as it is. One grep finds the calls that matter: the lines that hold both `--already-decided` and a literal date.

1. Pin the suite's today, the way this issue asks for. Pull request 6581, open at the time of writing (`gh pr view 6581 --json state`), adds the environment variable `WALK_ME_THROUGH_RULING_AGE_TODAY_OVERRIDE`, from which the program takes today, and sets it to the suite's `TODAY` in the processes the suite starts. Once it merges, set `TODAY` to a fixed date from 2026-10-20 to 2027-01-18, so the six citations are 0 to 90 days old. Derive `RECENT_RULING_DATE` and the suite's other dates from that `TODAY` rather than from the wall clock, so they cannot drift apart.
2. If pull request 6581 closes without that variable, date the six citations from today instead, as `RECENT_RULING_DATE` already does for the citations that must pass. Build the citation once, for example `f"walk x's minutes, item 3 ({RECENT_RULING_DATE})"`, and use it both in the calls and in the expected output that quotes it, such as at lines 7035, 7042 and 7123, so none is missed.

To check the first way, show that no date the suite uses comes from the wall clock: after it, `grep -nE 'date\.today|datetime\.now' nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py` finds none. To check the second way, grep the file for `--already-decided` lines holding a literal date, and expect none. Do not check either way by exporting the override to a later date: that moves only the program's today, so the suite's dates taken from the wall clock fall out of step and other cases fail. ned-box has no `faketime`.

The six calls were written in [pull request 4961](https://github.com/nedsnodes/nedsnodes/pull/4961) (commits 58007cfc9d and 9763b0210d on main) by the agent-seat then named MD-skills-2, now design-to-main-master. design-to-main-master owns this fix.
