---
issue: "[cold-read: one merged report per read — findings grouped by passage, with each cell's wording and the count of cells that raised it](https://github.com/nedsnodes/nedsnodes/issues/166)"
---

# cold-read: one merged report per read — findings grouped by passage, with each cell's wording and the count of cells that raised it

**Correction.** The cold-read-grid, `nn-systems/cold-read/cold-read-grid.py`, no longer runs the cells this page describes: it runs the cold-read-cells its docstring lists, which include cells for the terminology pass and for Question 4, What should be code, and no restate cell, because restate cells were cut on 2026-08-30. So where this page says eight cells or eight reports, read the cells and reports that docstring lists. Point 5 under What is wanted, the restate section, applies only if restate cells return.

## Problem

A cold read (the review instrument formerly named md-review, renamed 2026-08-25) runs eight reviewer cells over one document — four defect-hunt cells and four restate cells, two model families at two tiers each — and leaves eight report files in the record directory. The agent that commissioned the read then reads all eight itself, works out which findings are the same defect in different words, sorts them into fixes and questions, and walks them with the user.

That merge is the largest step of the instrument that is still done by hand, and it is expensive. On 2026-08-25 the MD-skills seat had seven comparisons made between pairs of eight-report sets; each comparer spent 10–20 minutes and 130,000–230,000 tokens, most of it on exactly this step: extracting every numbered finding with its quoted passage, grouping findings that quote the same passage, and deciding whether two findings about one passage describe one defect or two. Only the last decision needs judgment. The rest is mechanical, and today no program does it.

The user's words (2026-08-25): "we can present to the agent that commissioned the cold read that they can get back a single MD file with all the notes from the 8 reads, then I'm not sure what prompt we give them at that point, but it seems to be ok, and they seem to present the material to me well." And: "if a bunch of agents complain that is not 100% truth, but it is data."

## What is wanted

One merged report file per cold read, produced by the grid after its eight cells finish, alongside the eight originals (which stay — the merge is a view, not a replacement).

1. **Extraction is mechanical.** Every defect-hunt report is a numbered list; each finding quotes a passage of the target. A script pulls every finding with its quote and its cell of origin.
2. **Grouping by passage is mechanical.** Findings whose quotes overlap in the target are one group. Groups are ordered by position in the document, the order the eight reports already use.
3. **Sameness is judgment, and stays with an agent.** Within a group, whether two findings are the same defect or two defects about one passage is decided by the commissioning agent, not the script. The merged file presents the group with each cell's wording, so that decision is made from the evidence in one place rather than from eight files.
4. **Agreement is carried as a count, never as a verdict.** Each group, and each defect the commissioning agent finds within a group, says how many cells raised it and which. The user ruled that this is data, not truth: a finding raised by one cell is presented the same way as one raised by four, with its count. No entry is dropped, ranked, or pre-sorted by tally.
5. **Restate disagreements are a separate section.** The four restate reports find ambiguity by disagreeing with each other about a sentence's meaning, not by listing findings; a measurement on 2026-08-25 found that only 35% of those disagreements are ever explicitly flagged by a restater, so they cannot be extracted as findings. What the merged file can do mechanically is align the four restatements sentence by sentence so the agent sees them side by side.
6. **Nothing is decided for the user.** The sort into fixes and walk items, and the walk itself, stay with the commissioning agent and the user, exactly as today. The user's ruling of 2026-08-25 (walk item 5c): every change is discussed with him; the easy fixes are batched as one step of the walk, not applied silently.

What the commissioning agent is told to do with the merged file — the prompt or skill text at that point — is left open by this issue. The user's words: the current behaviour "seems to be ok, and they seem to present the material to me well." That is the baseline the design must not make worse.

## What it builds on

- The grid script, `nn-systems/cold-read/cold-read-grid.py`, already knows when all eight cells are done and where the reports are; the merge is a final step there.
- The report contract fixes the shape the merge can rely on: numbered findings, quoted passages and a closing "clean sections:" line, which `.claude/skills/cold-read/prompts/defect-hunt-prompt.md` asks each cold-read-cell for, and one provenance stamp per report, which `nn-systems/cold-read/cold_read_cell__common.py` adds.
- Three record sets from 2026-08-24 with their hand-made comparisons, and twelve older sets with the user's dispositions, are test material: a merge script can be checked against what a comparer produced by hand. The reports of the 2026-08-24 sets are among `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/2026-08-24-*`. Where the hand-made comparisons are kept is not recorded: on 2026-11-28 a search of ned-box's checkouts, log-store, handoffs and git history did not show them, and the Mac was not searched.

## Next action

Design first, then build: the merged file's format, the passage-overlap rule, and what the agent is told. The design goes through a cold read before the build. Filed as a follow-on to GHI [md-review-grid reports eight reviews saved when eight cells produced nothing](https://github.com/nedsnodes/nedsnodes/issues/164), which hardened the grid's per-cell reporting; this is the step after that reporting.

Design inputs from the cold read of 2026-11-27, whose record is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/166-cold-read-one-merged-report-per-read-findings-2026-11-27`, and that of 2026-11-29, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/166-cold-read-one-merged-report-per-read-findings-2026-11-29`:

- Which reports the merge reads: the defect-hunt reports, the terminology reports (numbered items, each giving the numbers of the tests in `.claude/skills/cold-read/prompts/terminology-prompt.md` that the term fails), and the Question 4 answer, and how each is shown in the merged file; and a list of every report the script could not parse.
- What the merged file does when a cold-read-cell's report is absent (the grid's INCOMPLETE SET case), was skipped because Gemini's quota was used up (which the grid does not count as absent), or does not have the form that its kind of report should have: it names each such cell and report in the merged file and merges the rest. The merge takes its list of cold-read-cells from the grid, its `GRID_CELLS` and its Question 4 cell, and the grid's record of which landed, not from a fixed count.
- The commissioning agent's sameness decision comes back in a fixed form, a split of each group's finding numbers into defects, which code checks (every finding once, none repeated) and from which code computes each defect's count and cells. Each report numbers its findings from 1, so code gives each finding an id of its own. The design says what happens when the check fails, and which program runs it, because it runs after the commissioning agent's work, not in the grid.
- For the passage-overlap rule: a quote the script cannot find in the frozen-copy, after normalising whitespace and Markdown, goes in a section of unlocated findings, never into a group the agent picks by hand. The rule also covers a quote that matches several places, a finding with several quotes or none, and overlaps that chain, where A overlaps B and B overlaps C but A does not overlap C.
- Whether the merged file sets the `clean sections:` lines of the defect-hunt reports side by side under each section heading. Only the defect-hunt prompt asks for that line, so the design says what this means for the other reports.
- The check against the comparers' hand-made work is an nn-test-suite, once the comparisons are found (see What it builds on). Until then, a check needs no comparison: run the merge over the cold-read-records in the log-store, and assert that every numbered finding of every report appears exactly once with its own wording and cell, and that each group's count equals the number of its distinct cells.
- Whether code checks that the commissioning agent gives every defect exactly one disposition, and whether it checks each report's form finding by finding (Q4.1 and Q4.2 of the 2026-11-29 cold read).

## Relations

- GHI [md-review-grid reports eight reviews saved when eight cells produced nothing](https://github.com/nedsnodes/nedsnodes/issues/164) — the grid's per-cell success and failure reporting; this issue starts where that one ends.
- GHI [Adversarial whole-package review — two runtimes, blind first passes, threaded Q&A (doc: docs/issues/8-adversarial-package-review.md)](https://github.com/nedsnodes/nedsnodes/issues/8) — the one-off two-reviewer synthesis of the founding review, the nearest precedent on record.
- GHI [use-codex skill: one place that says how this project invokes Codex headlessly](https://github.com/nedsnodes/nedsnodes/issues/165) — the use-codex skill; the Codex cells this merge reads are launched the way that skill will describe.
