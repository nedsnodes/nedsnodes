---
issue: "[The daily sweep of throwaway folders deletes a place it sweeps that lies inside another, then fails with No such file or directory on that place's folders and exits 1](https://github.com/nedsnodes/nedsnodes/issues/5931)"
---

# The daily sweep of throwaway folders deletes a place it sweeps that lies inside another, then fails with No such file or directory on that place's folders and exits 1

## Reproduction

The program is `nn-systems/general-tools/tmp-and-reviewer-scratch-folders-unchanged-a-day-and-unused-delete.py`, the daily sweep of throwaway folders. It looks at each entry directly inside three parent directories, which its docstring calls places: the tmp place, default `/tmp`; the reviewer scratch place, default `~/.cache/merge-lane-pull-request-reviewer-scratch-directories`; and the head test run place, default `~/.cache/run-all-test-suites-temporary-log-directories/nedschorus-pull-request-head-test-run`, where `scripts/pull-request-head-test-run.py`, which tests a pull request's head commit, keeps one directory per run. It deletes each such entry unless one of the conditions its docstring lists under WHAT IS KEPT keeps it, such as something in the entry having changed in the last 24 hours or a process using it.

The script below, saved as `repro.py`, builds a throwaway tmp place with the head test run place inside it, as `/tmp/nedschorus-pull-request-head-test-run` lies inside `/tmp`. It puts one run directory in the head test run place and dates both directories two days back. It then runs the sweep from a checkout of main at 393c0ae96 against an empty reviewer scratch place and an empty process table:

```python
import os, sys, tempfile, time
from pathlib import Path
program = Path(sys.argv[1]) / "nn-systems/general-tools/tmp-and-reviewer-scratch-folders-unchanged-a-day-and-unused-delete.py"
root = Path(tempfile.mkdtemp())
tmp_place = root / "tmp"
head_test_run_place = tmp_place / "nedschorus-pull-request-head-test-run"
run = head_test_run_place / "feeb6f6e-run"
run.mkdir(parents=True)
(root / "reviewer-scratch").mkdir()
(root / "proc" / "net").mkdir(parents=True)
(root / "proc" / "net" / "unix").write_text("Num RefCount Protocol Flags Type St Inode Path\n")
two_days_ago = time.time() - 2 * 86400
for path in (run, head_test_run_place):
    os.utime(path, (two_days_ago, two_days_ago))
os.execv(sys.executable, [sys.executable, "-I", str(program),
         "--tmp-directory-whose-folders-are-swept", str(tmp_place),
         "--merge-lane-pull-request-reviewer-scratch-directories-parent-directory", str(root / "reviewer-scratch"),
         "--pull-request-head-test-run-directories-parent-directory", str(head_test_run_place),
         "--deleted-folders-log-file", str(root / "deleted.log"),
         "--proc-filesystem-directory", str(root / "proc")])
```

Run as `python3 -I repro.py <checkout of main>`, it prints, with the random directory shortened to `<root>`:

```
deleting <root>/tmp/nedschorus-pull-request-head-test-run
deleting <root>/tmp/nedschorus-pull-request-head-test-run/feeb6f6e-run
<root>/tmp/nedschorus-pull-request-head-test-run/feeb6f6e-run could not be deleted in full: <root>/tmp/nedschorus-pull-request-head-test-run/feeb6f6e-run: No such file or directory
Each failure above, from the daily sweep of throwaway folders, kept the folders it names, or left the place it names unchecked; nothing was deleted that a failure names, and the next day's run tries again.
[...]
throwaway folders deleted: 1; kept because their pull request is open: 0; kept because a process uses them: 0; failures: 1
```

It then exits 1.

The Codex review cell, a pull request reviewer, first found this in merge-lane-1's [review 6109109662](https://github.com/nedsnodes/nedsnodes/pull/5831#pullrequestreview-6109109662) of [PR 5831](https://github.com/nedsnodes/nedsnodes/pull/5831), as Codex finding ce7098d0c434 ([its comment](https://github.com/nedsnodes/nedsnodes/pull/5831#discussion_r4736733001)). Codex reproduced it with mocked directory scans on both PR 5831's merge base and its head feeb6f6e, so main already has the defect and PR 5831 does not cause it. The comment's lines 208-213 are lines of head feeb6f6e; the line numbers below are main's at 393c0ae96.

## What is wrong

The condition, in the comment's terms: `scripts/pull-request-head-test-run.py` is given `--temporary-directory /tmp`, so it keeps its run directories in `/tmp/nedschorus-pull-request-head-test-run`, and the sweep is pointed explicitly at that directory with `--pull-request-head-test-run-directories-parent-directory /tmp/nedschorus-pull-request-head-test-run`, so one place the sweep looks in lies inside another. Under that condition:

- The scan loop, lines 196-213 of `tmp_and_reviewer_scratch_folders_unchanged_a_day_and_unused_delete`, adds to its list of folders, at line 209, both the head test run place itself, found as an entry of the tmp place `/tmp`, and each run directory inside it, found as an entry of the head test run place.
- Once nothing in the head test run place has changed for 24 hours and no process uses it, both are deleted. The deletion, lines 268-273, deletes the head test run place first with `shutil.rmtree`, which removes its run directories with it. The `shutil.rmtree` of a run directory then raises `FileNotFoundError`, which the `except OSError` at line 271 records as a failure, and the sweep exits 1.

Two things go wrong. The sweep reports a failure and exits 1 although every folder it meant to delete is gone. The instruction it prints after its failures, `FAILURES_INSTRUCTION` at line 90, says "nothing was deleted that a failure names", which is false here: the folder the failure names was deleted, with its parent. A reader who follows the instruction goes looking for a folder that is not there.

The daily 07:30 job on ned-box does not meet this condition. Its first step, `nn-systems/general-tools/claude-code-temp-folders-of-exited-agent-sessions-delete.py`, starts the sweep with only `--proc-filesystem-directory` (and `--dry-run` when it was given one), at lines 298-301. The default places, `/tmp`, `~/.cache/merge-lane-pull-request-reviewer-scratch-directories` and `~/.cache/run-all-test-suites-temporary-log-directories/nedschorus-pull-request-head-test-run`, do not lie inside one another. Only a run by hand that names a place inside another meets the condition. The job's log on ned-box, `nedlern@ned-box:/home/nedlern/.claude/claude-code-temp-folders-of-exited-agent-sessions-delete.log`, holds no such failure: `grep -c "could not be deleted in full.*No such file"` on it counts 0, and its 6 lines with `could not be deleted in full` are all `Permission denied`.

GHI [#1834](https://github.com/nedsnodes/nedsnodes/issues/1834) covers where head test runs keep their directories and that the sweep deletes them; it does not cover one place lying inside another.

## What to do

In the scan loop, leave out any entry of a place whose resolved path is another place the sweep looks in, or a directory that holds another place at any depth; let that place's own scan look at what is inside it. That is the fix the comment asks for. Then a place inside another is never deleted whole by the outer place's scan. Its run directories are deleted one by one, each only when no WHAT IS KEPT condition keeps it, and nothing is deleted twice. The place itself is never deleted, even when it is left empty, since the sweep deletes only entries inside places. A place that does not exist, as the head test run place may not, causes no entry to be left out. An entry left out because a place lies deeper inside it, such as `/tmp/outer` when a place is `/tmp/outer/inner`, leaves its other contents unswept; that is accepted, because only a run by hand meets the condition at all.

Add the test to `nn-systems/general-tools/tmp-and-reviewer-scratch-folders-unchanged-a-day-and-unused-delete-test.py`. It builds the reproduction above and checks that the sweep exits 0, deletes the run directory, keeps the head test run place, and writes each deletion to the deleted-folders log once. The test fails on main at 393c0ae96.

PR 5831, open when this was written, rewrites the scan loop to sweep each directory once even when two options name the same directory. If it has merged, make this change on its version of the loop. If it has not, the change must also take a directory two options name only once, or both scans list its entries and the same failure follows.
