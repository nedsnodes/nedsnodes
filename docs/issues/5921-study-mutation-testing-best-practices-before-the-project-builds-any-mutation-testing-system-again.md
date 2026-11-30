---
issue: "[Study mutation testing best practices before the project builds any mutation testing system again](https://github.com/nedsnodes/nedsnodes/issues/5921)"
---

# Study mutation testing best practices before the project builds any mutation testing system again

## What this GHI asks for

Some time in the future, study how other projects and the research literature do mutation testing, and write down what the study finds. Mutation testing puts a small fault, a mutant, into code on purpose and runs the tests, to see whether a test fails; a mutant no test catches is a surviving mutant.

The study has no deadline: the user asked for it "at some point in the future".

## Why

On 2026-11-30 at 04:17Z the user ruled: "as for mutation testing, we should remove it for now. All we need is a GHI to look at best practices in mutation testing at some point in the future." The ruling is recorded at line 21 of `nedlern@ned-box:/home/nedlern/agents/pr-review-maintenance-findings-batch-fix-agent/docs/walk/open-tasks-census-cleanup-approval-walk-2026-11-30-minutes.md`, a file outside the repository.

Pull request https://github.com/nedsnodes/nedsnodes/pull/5915 removes the project's two mutation testing programs, which ran cosmic-ray, a Python mutation testing tool, on changed lines and opened a task for each line with surviving mutants. The project built them without first comparing them with how others do this work.

## Evidence the project already has

- GHI [Mutation testing before push mutates only failure-handling code without repository-wide checks, and a daily full mutation pass mutates every changed line](https://github.com/nedsnodes/nedsnodes/issues/2135), closed, holds the design of the removed quick and full passes, the user's approvals of it and their measured run times.
- GHI [Write one design for background and in-review mutation testing](https://github.com/nedsnodes/nedsnodes/issues/4359), open, holds measurements of CPU competition on ned-box on 2026-11-23. Its text still describes the nightly job as running.
- GHI [Candidate skill: write-test-plan — consequence-ranked test plan with observable oracles and traceability (likely FIRST build)](https://github.com/nedsnodes/nedsnodes/issues/18), open, records a research pass that examined mutation testing among eight techniques.
- The removed programs can be read in git history: `git show 2f8fbb89e:scripts/mutation-testing-changed-lines-quick-or-full-pass-survivors.py` and `git show 2f8fbb89e:scripts/scheduled-full-mutation-pass-of-merged-pull-requests-and-survivor-tasks-open.py`.

## What stays in the project

`scripts/run-suite-in-signal-sandbox.py --mutant` still runs one suite against one hand-written mutant, and reviewers still use it. The glossary term nn-mutation-testing still names that practice.

## Provisional additions (not yet vetted by the user)

- Build no mutation testing program, scheduled job or hook until this study is written and the user has read it.
- The study answers these questions:
  - Which tools are in use for Python and for shell code, and what each one costs to run.
  - Which lines or modules are worth mutating, and when: before a push, during a review, or as a background job.
  - How projects keep mutation runs from competing for CPU with test runs that block merges.
  - What projects do with a surviving mutant: who receives it, and how an equivalent mutant, one that no test could ever catch, is set aside.
  - When mutation testing gives a false picture, such as praising a test whose expected result is wrong.
- Next action: when an agent-seat takes this up, write the study in `docs/issues/<this issue's number>-mutation-testing-best-practices-study.md`, beside this GHI-MD, and bring it to the user in an approval-walk. When he has ruled on it, record his ruling in this GHI-MD and close the issue with close-GHI.
