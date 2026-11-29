---
issue: "[The GHI write tool, `scripts/ghi-issue-write.py`, resuming a filing on a local numbered copy tells the agent to wait for a filing pull request that has already merged](https://github.com/nedsnodes/nedsnodes/issues/5479)"
---

# The GHI write tool, `scripts/ghi-issue-write.py`, resuming a filing on a local numbered copy tells the agent to wait for a filing pull request that has already merged

## What happens

When create-GHI is given a file whose name begins with an issue number, such as `docs/issues/4100-widget.md`, and that issue's body still carries the pairing key (the marker create-GHI writes into a new issue's placeholder body, so a later run can find the filing it left unfinished), `create` takes the resume branch: it calls `issue_whose_filing_stopped_before_step_5` and then goes straight to `link_body`, step 5, without passing through `land_file`, step 4. On main at commit cc45f2526 that branch is lines 2253 to 2263 of `scripts/ghi-issue-write.py`.

`link_body` (line 2176) reads which files main holds for the issue. When main holds none, it prints, at lines 2198 to 2201:

```
step 5 not done: no file for issue 4100 is on main yet, so its body keeps the placeholder.
Once the pull request from step 4 merges, pull main and rerun: scripts/ghi-issue-write.py create <path> --repo <repo>
```

It prints this whether or not the filing pull request from step 4 has merged. When that pull request has already merged and main still holds no file for the issue, the instruction is wrong twice: the merge it says to wait for is over, and the rerun it gives returns the same message again, so an agent that follows it loops. The agent is not told that the filing merged without its GHI-MD, which is the fact it needs in order to repair the filing by hand.

## Reproduction

Make a worktree of main at commit cc45f2526, such as with `git worktree add --detach /tmp/ghi-write-cc45f2526 cc45f2526`. Save the script below as `ghi-numbered-copy-resume-after-merge-repro.py` in a directory of its own, and run `python3 -I ghi-numbered-copy-resume-after-merge-repro.py /tmp/ghi-write-cc45f2526`. The script stands in for git and GitHub: the issue's body still carries its pairing key, and main holds no file for the issue.

```python
"""A create-GHI resumed on a local numbered copy, whose filing pull request
has already merged though main holds no file for the issue, is still told
to wait for that merge and rerun."""
import importlib.util, sys, tempfile, types
from pathlib import Path
root = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("g", root / "scripts/ghi-issue-write.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
number = 4100
copy = Path(tempfile.mkdtemp()) / f"{number}-widget.md"
copy.write_text("# Widget\n\nbody\n")
g.issue_body_carries_pairing_key = lambda *a, **k: True   # body is still the placeholder
g.origin_main_commit_hash = lambda *a, **k: "abc123"
g.ghi_md_paths_for_issue = lambda *a, **k: []             # main holds no file for the issue
g.report_open_ruling_questions = lambda *a, **k: None
runner = lambda cmd, cwd=None, **k: types.SimpleNamespace(stdout="", returncode=0)
print(g.create(copy, "o/r", root, runner, print))
```

It printed, on 2026-11-28:

```
resuming issue 4100 on its landed file: the issue's body still carries a pairing key, so an earlier run stopped before step 5
step 5 not done: no file for issue 4100 is on main yet, so its body keeps the placeholder.
Once the pull request from step 4 merges, pull main and rerun: scripts/ghi-issue-write.py create /tmp/tmpnci2p4vl/4100-widget.md --repo o/r
(4100, False)
```

Nothing in the resume branch asks GitHub whether the filing pull request merged, so the output is the same whether it has merged or is still open. Codex reproduced the same output at both the merge base and the head of pull request 5324, as its finding 2898f3e96982 (https://github.com/nedsnodes/nedsnodes/pull/5324#discussion_r4728093580).

## What is wrong

The cause is that step 5 treats "the filing pull request merged" and "main holds a file for this issue" as one fact: an empty list of main's files is read as "not merged yet". Pull request 5324 (https://github.com/nedsnodes/nedsnodes/pull/5324), at head fbaefc4e7235, separates the two facts for the run that passes through `land_file`, and prints "step 5 not done: main holds no file for issue N, though its filing pull request merged, so its body keeps the placeholder and no rerun can link it." in that case; that is finding 6 in its description, Codex finding 49d31ec9314d. The resume branch on a numbered copy does not pass through `land_file`, so it keeps the old message. This is the same defect as that finding, reached through the other way into step 5.

## What to do

1. Make step 5 itself, in `link_body` or in a helper every caller of `link_body` uses, tell the cases apart when main holds no file for the issue: the filing pull request is still open, so the agent waits and reruns; it has merged, so the agent is told that the filing merged without its GHI-MD and that no rerun can link it; or it was closed without merging or never opened, so the agent is told that. Main already asks the merge question in `filing_pull_request_merged_into_main` (line 1859), which `land_file` uses; reuse it. On each of these paths step 5 is not done, so `link_body` returns False and `main()` exits 0, as on the other step-5-not-done paths.
2. Add a test that resumes on a local numbered copy with a merged filing pull request and no file on main, and checks that the run gives no rerun command and says the filing merged.

If pull request 5324 fixes this in its fix-round by moving the check into the shared step-5 path, close this issue as completed, citing that pull request, once the reproduction above, run against main after that merge with `filing_pull_request_merged_into_main` also stood in to answer that the filing merged, no longer prints "Once the pull request from step 4 merges".
