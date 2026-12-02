---
issue: "[The shared reviewer brief commit lookup drops git's reason when git exits 128, as for an out-of-range reflog entry](https://github.com/nedsnodes/nedsnodes/issues/6041)"
---

# The shared reviewer brief commit lookup drops git's reason when git exits 128, as for an out-of-range reflog entry

## What is wrong

`commit_full_sha_or_none()` in `scripts/merge-lane-pull-request-helpers-common-options-paths-and-token.py` runs `git rev-parse --verify --quiet <value>^{commit}`. Two callers use it:

- `check_reviewed_before_names_a_commit()` in `scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts.py`, for the `reviewed_before` field of an entry in the brief specifications file;
- `resolved_commit()` in `scripts/merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py`, for the `head` and `main` fields of an entry in that file and for `--head-commit-reviewed-before`.

The lookup reads exit 1 with an empty standard error as "names no object", and raises `GitCommandFailed` with git's standard error for every other failure. For some values git exits 128 and prints nothing, because `--quiet` silences the line that gives the reason. The failure then reads `failed (exit 128: no error text)`.

Both callers tell the agent to act on git's error. If the error says the value is not a commit, the agent corrects the value; if it says anything else, the agent tells the user. With no error text the agent cannot tell which applies, and nobody learns why the lookup failed.

## Reproduction

Reproduced on ned-box on 2026-11-30, with git 2.53.0 and main at 845311405fafb293b23bee7c3e6653dca97b494b, in a scratch repository whose branch has one commit:

1. `git rev-parse --verify --quiet 'HEAD@{100000}^{commit}'` exits 128 and prints nothing.
2. Without `--quiet`, the same command exits 128 and prints `fatal: log for 'HEAD' only has 1 entries`.
3. `commit_full_sha_or_none(<the scratch repository>, "HEAD@{100000}")` raises `GitCommandFailed`, whose message ends `failed (exit 128: no error text)`.

Codex reported this on [pull request 5868](https://github.com/nedsnodes/nedsnodes/pull/5868) as finding e96da1e8a71d, with the reproduction in steps 1 and 2. Its report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5868-16bd9e2f/codex-code-review-report.md`. The review of that pull request, [review 6117140307](https://github.com/nedsnodes/nedsnodes/pull/5868#pullrequestreview-6117140307), graded the finding as work to file for later rather than fix in that pull request, because main already had the defect before it.

This is the second of two failures in [GHI 5698](https://github.com/nedsnodes/nedsnodes/issues/5698), whose text is in the unmerged [pull request 5699](https://github.com/nedsnodes/nedsnodes/pull/5699). GHI 5698 was closed as not planned on 2026-11-29, because [pull request 5697](https://github.com/nedsnodes/nedsnodes/pull/5697) fixed its first failure: a commit whose object git cannot read. The agent that closed it noted that git's reason for the exit-128 case was still empty, but no issue was filed for it.

## What to do

Change `commit_full_sha_or_none()` so that every failure it raises carries git's reason. Keep reporting exit 1 with an empty standard error as "names no object" (`None`). Without `--quiet`, git exits 128 with `fatal: Needed a single revision` for a value that names no object, so dropping `--quiet` alone would lose that distinction. One way that keeps it: when git exits nonzero and prints nothing, other than exit 1, run the same lookup again without `--quiet` and raise with the first run's exit status and the second run's standard error; when the second run also prints nothing, raise as the code does now.

Add a test in `scripts/merge-lane-pull-request-helpers-common-options-paths-and-token-test.py` that passes an out-of-range reflog entry and checks that the raised error contains git's reason.

Git's reason alone still leaves the agent to sort it: `fatal: log for 'HEAD' only has 1 entries` does not say whether the value is not a commit. So the fix should also let the program, not the agent, decide which of the callers' two instructions applies. For example, the lookup could raise one exception for a value that names no commit, such as an out-of-range reflog entry or an object that is not a commit, and another for a repository git cannot read, and each caller would print only the instruction that fits, with git's reason as detail. The test then checks which exception is raised.
