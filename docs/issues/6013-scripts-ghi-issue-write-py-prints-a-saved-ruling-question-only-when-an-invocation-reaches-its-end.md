---
issue: "[`scripts/ghi-issue-write.py` prints a saved ruling question only when an invocation reaches its end](https://github.com/nedsnodes/nedsnodes/issues/6013)"
---

# `scripts/ghi-issue-write.py` prints a saved ruling question only when an invocation reaches its end

A ruling question, in `scripts/ghi-issue-write.py`, is the question ghi-guide-agent raises when it finds that a GHI-MD may go against a user-ruling; the program saves it to a file in the log-store.

## Reproduction

On main at commit `09d7b85f7`, `create()` in `scripts/ghi-issue-write.py` runs these steps in this order:

1. When ghi-guide-agent finds that the GHI-MD may go against a user-ruling, `record_ruling_question()` saves the ruling question to a file in the log-store and prints the line "wrote ghi-guide-agent's ruling question to <the file in the log-store>".
2. `file_issue()` files the GHI.
3. `land_file()` pushes the branch that carries the GHI-MD and opens its pull request.
4. `report_open_ruling_questions()` prints one block for each open ruling question about this GHI-MD. That block tells the caller where the question is saved and to dispatch a subagent that settles it.

When step 3 is refused, for example when `push_branch()` raises `Refused` because `git push` ran past its time limit, the exception leaves `create()` before step 4. `main_with_stop_signals_raising_system_exit()` then prints the refusal to stderr and exits nonzero, and the block is never printed. `edit()` has the same order: `record_ruling_question()` runs, then `land_edit()`, and `report_open_ruling_questions()` comes last.

A scratch script loaded the real module and called the real `create()` and the real `push_branch()`. It replaced the network steps with stubs: ghi-guide-agent's check returns a possible conflict, the stub for `record_ruling_question()` prints a line of its own, and the runner that `push_branch()` uses raises `subprocess.TimeoutExpired`. It printed:

```
[ruling question saved to the log-store for some-title]
create() raised Refused, exit 1; first line: git push of branch some-branch was stopped after 186 seconds, longer than the pre-push hook's own limit, so the push did not finish.
```

The stub for `report_open_ruling_questions()`, which prints a line when called, printed nothing. Codex found the same order in finding 7f32b821b5fb on [PR 5966](https://github.com/nedsnodes/nedsnodes/pull/5966), in its inline comment at `nn-systems/handoff/handoff-task-list-close-keep-or-move-answers-check-and-apply.py:403`. Codex reproduced it with the real `create()` control flow and a refused push, and the ruling question its caller extracted was empty.

## Why it matters

The saved question stays in the log-store, and the next invocation's `report_open_ruling_questions()` prints it. The failed invocation tells its caller only the line from step 1, and no block. Some refusals tell the agent not to rerun and to tell the user instead. When the agent follows one, no next invocation happens, and nobody is told that the GHI-MD may go against a user-ruling.

One caller shows the harm: `nn-systems/handoff/handoff-task-list-close-keep-or-move-answers-check-and-apply.py`. On main, when `ghi-issue-write.py` exits nonzero, it keeps only the first 1,500 characters of the output in its failure message, and reads the block with `ruling_question_lines()` only after an exit 0. The open PR [Handoff task-list MOVE: provisional section ends at any heading, descriptions indented, ruling question kept on failure](https://github.com/nedsnodes/nedsnodes/pull/5966) makes it read the block on a failure too, and on a failure that block is never there; the 1,500-character cut can also drop the line from step 1.

## What to do

Done: PR 6138 did all four items below; see Outcome.

This was for ned-box-helper, the agent-seat that owns this code: its [PR 1708](https://github.com/nedsnodes/nedsnodes/pull/1708) added `report_open_ruling_questions()` at the end of each invocation.

1. In `scripts/ghi-issue-write.py`, make `create()` and `edit()` print the open ruling questions on every exit once a question may be saved, refused exits included, whether this invocation or an earlier one saved it. One way is a `try`/`finally` around the steps after ghi-guide-agent's check; another is one place in `main_with_stop_signals_raising_system_exit()` that reports for every operation. Reuse `report_open_ruling_questions()`, which GHI [1132](https://github.com/nedsnodes/nedsnodes/issues/1132)'s design governs, so the question is not shown in a second way. It already reports its own failures to read the log-store instead of raising them, so it does not hide the refusal.
2. Settle two cases the reuse meets. When `file_issue()` is refused in `create()`, there is no GHI number yet for the block's first line. And the block opens "Filed GHI <number>" or "Edited GHI <number>" even when the push or pull request then failed, so on a refused exit it should say that the filing or the edit did not finish.
3. Add a test case for each of the two operations that saves a question, has the push or pull-request step refused, and checks that the block is printed before the refusal.
4. Make sure the handoff caller above sees the question on a failure, whether by reading the block from a failed invocation's whole output or by `ghi-issue-write.py` printing the saved question's log-store path in a line made for programs to read.

## Outcome

Done. PR [ghi-issue-write.py prints a saved ruling question when a create or edit stops on an error, the line-form refusal included](https://github.com/nedsnodes/nedsnodes/pull/6138), by ned-box-helper, merged to main at 2026-12-01T11:27:27Z as merge commit `2887dd1db`, and the issue is closed as completed. For each item under What to do:

1. In `create()`, the steps after ghi-guide's check (filing the issue, landing the GHI-MD and linking the body) run inside a `try` whose `except Exception` reports the open ruling questions through `report_open_ruling_questions()` and then re-raises; the resumed filing's body link gets the same `try`. In `edit()`, the `try` covers everything from the landing-state branch onwards, `refuse_to_land_edit()` included, so a question an earlier run saved is shown when this run is refused there too. It catches `Exception`, not `BaseException`, so a stop signal raised as `SystemExit` is not held up by a log-store read.
2. On a failed run the block opens "GHI <n> was not fully filed" or "GHI <n> was not fully edited", followed by "this run stopped early; the error it ends with says why". It opens "No GHI was filed: …" when GitHub never gave the issue a number, and the question is then looked up under the name it was saved under before the issue had a number. A successful run prints what it printed before.
3. `scripts/ghi-issue-write-test.py` has four new checks: a create whose push fails, a create whose `gh issue create` fails, a resumed create whose body link fails while an earlier run's question is open, and an edit whose push fails. Each one checks the block's opening, its log-store citation and a nonzero `Refused.code`. Each fails on the main before the fix and passes after it.
4. `nn-systems/handoff/handoff-task-list-close-keep-or-move-answers-check-and-apply.py`'s `RULING_QUESTION_BLOCK_FIRST_LINE` also matches the two failure openings, so `ruling_question_lines()` reads the whole block from a failed run. Its test builds each failure opening with ghi-issue-write.py's own `ghi_issue_write_ruling_question_report_opening_words_build_from_whether_the_write_finished` and checks that the whole block is returned.
