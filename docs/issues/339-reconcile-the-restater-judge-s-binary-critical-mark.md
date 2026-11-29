---
issue: "[Reconcile the restater judge's binary critical mark with the defect list's severity weights, at the judge prompt's walk](https://github.com/nedsnodes/nedsnodes/issues/339)"
---

# Reconcile the restater judge's binary critical mark with the defect list's severity weights, at the judge prompt's walk

A restater is a model that reads a rough draft and says, in its own words, what each sentence means. The restater judge is a model that scores which of the draft's defects each restater's restatements caught. A walk ruling of 2026-09-08 (item 8 of the approval-walk `fast-cold-read-perfect-test-cases`, ruled in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/fast-cold-read-perfect-test-cases-minutes.md`) gives it a binary **critical-or-not** mark on each catch, to be validated once against the user's own ghi-write scrub, the review in which he settled the ghi-write defect list, before it affects any score. The mark affects scores only if the judge's critical set matches his; otherwise it is dropped.

Severity weights were adopted the same day, and they overlap it.

## The conflict, precisely

`cold-read-reviewer-test-cases/ghi-write-trio/ghi-write-defect-list-2026-09-07.md` now carries a per-row weight of 1 to 8, or 0 for row 22, which the user ruled not a defect, in its "Severity weights" section, and `nn-systems/cold-read/cold-read-reviewer-score.py` reads those weights out of the list rather than holding a copy.

- **Where a catch maps to a defect-list row,** the row's weight already states how serious it is. The judge's binary mark is redundant, and worse, it is a second severity signal that can disagree with the first.
- **Where a catch maps to no row,** the mark is the only severity signal there is. Dropping it loses information.

So the mark is neither simply redundant nor simply needed, which is why this wants a ruling rather than a default.

## Why nothing has been built

The judge prompt is drafted and **is not on main**: the draft is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/2026-09-05-perfect-test-cases/restater-judge-prompt-draft-for-user-walk-2026-09-08.md`. Its home is `.claude/skills/cold-read/prompts/restater-judge.md`, alongside the prompts that are there (`defect-hunt-prompt.md`, `fast-clarify-prompt.md`, `terminology-prompt.md`). Every file in that directory is a guarded-file, so the prompt lands only after its own cold read and the user's review.

The reconciliation therefore belongs to the user's walk of that prompt. **Do not edit the prompt ahead of it.**

What a builder needs to know:

- The judge runner, `nn-systems/cold-read/cold-read-restater-judge-runner.py`, is inert on purpose: `--prompt-file` is required and the prompt is not on main.
- No restater run may use the merged 80/20 composite, which the 2026-09-08 item 8 ruling superseded: a catch now scores one over the number of restaters who caught it, and a stupid item, a sentence the perfect version keeps unchanged that the restater misread, scores -5%, on the scale where a catch no other restater made is 100%. Counting who caught a defect needs every restater's results, while the runner judges one restater class per run. The runner still computes the 80/20 composite (`CAUGHT_WEIGHT`, `STUPID_WEIGHT`, `composite_score`), and it must be changed to the ruled score before any restater run.
- Proposed for the build, not ruled: the runner, not the judge prompt, keeps the critical mark out of every score until a cold-read-record of the validation run shows the sets match, and its output says whether the mark was counted. Under the first option below, the runner, not the judge, uses the row's weight wherever a row exists, reading the weights as `read_severity_weights` in `nn-systems/cold-read/cold-read-reviewer-score.py` does.

## What ruling would settle it

Either the weight governs wherever a row exists and the mark survives only for unmatched catches, or the mark is dropped entirely and unmatched catches carry no severity, or the two are reconciled into one scale. Each is defensible; the choice is the user's, at the prompt's walk. Under the first option the validation cannot check the surviving marks directly, because the scrub covers only defects that have a row; under the second there is no mark left to validate; under the third the validation is of the reconciled scale.

Carried as a task on the cold-read-research seat since 2026-09-08 and moved here 2026-09-11, because a task list does not outlive its worktree.

Search receipt: `gh issue list --state all --search "restater judge prompt critical"` returned nothing (2026-09-11).
