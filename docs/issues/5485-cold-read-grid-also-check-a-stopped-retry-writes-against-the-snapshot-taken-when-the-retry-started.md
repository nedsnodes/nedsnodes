---
issue: "[Cold-read grid: also check a stopped retry's writes against the snapshot taken when the retry started](https://github.com/nedsnodes/nedsnodes/issues/5485)"
---

# Cold-read grid: also check a stopped retry's writes against the snapshot taken when the retry started

## What is wrong

The grid, `nn-systems/cold-read/cold-read-grid.py`, launches the cold-read-cells of a cold-read-full-run. When an attempt has run for 2 hours, the grid stops it. A stopped cold-read-cell may or may not have run its own check for files it wrote outside its report, so the grid prints none of the stray-write lines from its log. Instead, after the `FAILED` lines of that poll, the grid runs one check of its own covering every cold-read-cell it stopped. It compares `git status` with the snapshot it took before the cold-read-cells launched. Section 11 of the design [`nn-systems/cold-read/cold-read-grid-cell-failure-handling.tool.design.md`](https://github.com/nedsnodes/nedsnodes/blob/main/nn-systems/cold-read/cold-read-grid-cell-failure-handling.tool.design.md) says so, and the user approved it on 2026-10-28.

A retry's cold-read-cell program takes its own snapshot when it starts, after the first attempt has ended. Take a path that someone other than the cold-read-cell changes after the grid launched and before the retry started. Suppose the retry is stopped after it has put that path back as it was at launch. The retry's own check would see that write, because the path differs from the retry's snapshot. The grid's check does not see it, because the path matches the launch snapshot again. So no line names the path. The other person's change is lost, and nothing reports it.

Pull request [cold-read-grid: name the stopped-retry write the grid cannot see, and the test clock launcher globs only inside its directory](https://github.com/nedsnodes/nedsnodes/pull/5339), not yet merged when this was written, names this case and does not fix it. It adds to `lift_cell_status_lines`' docstring in `nn-systems/cold-read/cold-read-grid.py` a sentence that starts "Not handled: a stopped retry's own check can see a write the grid's check cannot". The case was finding 1 of the review of pull request [cold-read-grid: a stopped cell's write check is reported once, by the grid](https://github.com/nedsnodes/nedsnodes/pull/5255).

## Why it is not fixed yet

A fix changes section 11's approved sentence, "It compares `git status` with the snapshot it took the same way before the cold-read-cells launched", so the user decides whether to make it. Section 11 also says no recorded cold-read-cell has needed more than 72 minutes awake, so no stopped retry has happened (unverified against the log-store since 2026-10-28). The case also needs a second writer in the same checkout during the run (unverified that any run has had one).

## What to do next

1. Bring the user an approval-walk item with these choices:
   - Fix: the grid also takes its own `git status` snapshot when it launches a retry, the same way it takes the launch snapshot. It checks a stopped retry against that snapshot, as well as against the launch snapshot. A stopped first attempt is still checked against the launch snapshot alone. In one poll, each stopped cold-read-cell is checked against its own snapshots, and a path is printed once in the run, as section 11 already says. The undo rule's "already had uncommitted changes in the snapshot" is judged against the snapshot that found the path. When the retry's snapshot fails, the grid prints a `WRITE CHECK DID NOT RUN:` line for that cold-read-cell, as it does when the launch snapshot fails. The case against: one more snapshot per retry, and more code.
   - Report only: when the grid stops a retry, it prints one line saying its check cannot see a path the retry put back as it was at launch. The case against: the line names no path, so the user must look for himself.
   - Neither: close this issue as not planned and keep the docstring sentence.
2. On "Fix": change section 11's sentence to say the above, then the code, and add a test where a path changes between launch and the retry and the stopped retry puts it back. Remove the docstring's "Not handled" sentence.
3. On "Report only": add the line to section 11 and the code, with a test that stops a retry and expects it.
