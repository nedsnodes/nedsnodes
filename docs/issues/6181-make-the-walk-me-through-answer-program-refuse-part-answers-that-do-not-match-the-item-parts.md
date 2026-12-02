---
issue: "[Make the walk-me-through answer program refuse part answers that do not match the item's parts](https://github.com/nedsnodes/nedsnodes/issues/6181)"
---

# Make the walk-me-through answer program refuse part answers that do not match the item's parts

## What is wrong

`nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, the walk-me-through answer program, takes one `--part-answer N=ANSWER` for each part of an item, as in `--part-answer 1=A --part-answer 2=D`. On main at commit 7b0911ddf, `check` refuses a part number given twice, but it does not compare the part numbers given with the item's parts.

So for a three-part item, `check` accepts the part answers 1=D, 2=D, 3=D and 4=A. `close` then records a part 4 as approved, and the item counts as approved, though the user disapproved every part it has. `close` exits 0.

Codex found this as finding 0c80d1de91ef in merge-lane-1's review of [PR 6156, Walk check --already-decided records a ruling that decides some of an item's parts](https://github.com/nedsnodes/nedsnodes/pull/6156), in its comment [r4754208112](https://github.com/nedsnodes/nedsnodes/pull/6156#discussion_r4754208112). mac-claude reproduced it with real `check` and `close` calls. PR 6156 adds a reader of an item's part numbers and checks the part numbers a ruling names, but not ordinary part answers.

## Whether it has happened

No record shows an agent naming a part an item lacks (unverified: no walk-minutes were searched for a part number above the item's part count). The defect needs an agent to type a wrong part number; the program then records a decision the user did not make.

## What to do

Next action: wait for PR 6156 to merge, then build on its part reader. In `check`, compare the set of part numbers the `--part-answer` values give with the set of the waiting item's parts, and refuse any difference, writing nothing: a part the item lacks, a part left out, or a part answer for an item with no parts. Use the same comparison for `--already-decided`, so the two checks cannot drift apart. Add a test to `nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py` for each of the three cases, each failing before the fix.
