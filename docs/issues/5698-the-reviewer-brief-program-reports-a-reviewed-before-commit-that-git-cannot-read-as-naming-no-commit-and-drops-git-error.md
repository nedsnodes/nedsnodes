---
issue: "[The reviewer brief program reports a `reviewed_before` commit that git cannot read as naming no commit, and drops git's error](https://github.com/nedsnodes/nedsnodes/issues/5698)"
---

# The reviewer brief program reports a `reviewed_before` commit that git cannot read as naming no commit, and drops git's error

## Reproduction

Reproduced on ned-box on 2026-11-29, with git 2.53.0 and main at ffb4d83231c741cf9db664e36dd27df16625141f, by calling `check_reviewed_before_names_a_commit` of `scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts.py` on a scratch repository whose branch `m` has one commit:

1. Remove every permission from the commit's object file (`chmod 000 .git/objects/<first two characters of the hash>/<rest of it>`) and pass the commit's full hash. `git rev-parse --verify --quiet <hash>^{commit}` exits 1 and prints `error: unable to open loose object <hash>: Permission denied` on stderr. The program reports that `reviewed_before` "names no commit in <repository>; set it to the nn-head-commit reviewed in the earlier round". Git's error is not shown, and the value was right.
2. Pass `m@{100000}`, an entry the branch's reflog does not have. The same git command exits 128 and prints nothing, because of `--quiet`. The program's failure ends in "exited 128: " and gives no reason.

Codex reported the first case on [pull request 5587](https://github.com/nedsnodes/nedsnodes/pull/5587) as finding b4a481c09129, and the Claude reviewer reproduced it in [review 6102359960](https://github.com/nedsnodes/nedsnodes/pull/5587#pullrequestreview-6102359960). That pull request merged without fixing it, because main already had it.

## What is wrong

The function reads exit status 1 as "the value names no commit". Git also exits 1 when the object is there but cannot be read. So whoever runs the program is told to replace a correct value, and is not told that the repository has an unreadable object. `--quiet` also silences the errors that give the reason in case 2.

## What to do

ned-box-helper, the agent-seat that wrote pull request 5587, fixes it. Run the command without `--quiet`, and raise one failure for every nonzero exit, which names the field and its value, quotes git's command, exit status and stderr, and does not itself say that the value is wrong. Without `--quiet`, git 2.53.0 exits 128 for every one of the cases tried, and its stderr gives the reason: "fatal: Needed a single revision" for an unknown name or a missing hash, that line after the "unable to open loose object" line in case 1, and "fatal: log for 'm' only has 1 entries" in case 2. So the program need not tell the cases apart. Add a test for each of the two cases. The same misreading of exit status 1, for `HEAD` in four other programs, is [GHI 1854](https://github.com/nedsnodes/nedsnodes/issues/1854).
