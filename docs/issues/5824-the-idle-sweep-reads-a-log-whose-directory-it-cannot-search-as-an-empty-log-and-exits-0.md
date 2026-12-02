---
issue: "[The idle sweep reads a log whose directory it cannot search as an empty log, and exits 0](https://github.com/nedsnodes/nedsnodes/issues/5824)"
---

# The idle sweep reads a log whose directory it cannot search as an empty log, and exits 0

## Reproduction

Run on ned-box on 2026-11-29, Python 3.14.4, as user 1000 (not root, so directory permissions hold), on main at bcbeb4fd2. The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/idle-sweep-log-in-unsearchable-directory-read-as-empty-repro/repro.sh`; run it as `repro.sh <checkout>`. In a new temporary directory it writes a log of one event, sets the log's directory to mode 600, which lets the directory be listed but not searched, and runs `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py` with `--log-file` naming that log and every other path option naming an empty directory, so there is no agent-seat to check and no logged-in Claude account, the account the sweep reads from `~/.claude.json` and logs as an `account_seen` event, to record. It prints:

```
Python 3.14.4, uid 1000
path.exists(): False
path.read_bytes(): PermissionError Permission denied
sweep exit status: 0
tasks written: 0
```

The output is saved beside the script as `output.txt`. The fault is injected. The same commands typed inline, before the script was written, on main at 28ea34834, printed `exists: False`, the `PermissionError` from the read, and `exit=0`.

## Why it happens

`SweepLog.__init__` reads the log only `if path.exists():`. In Python 3.14, `Path.exists()` answers False, and does not raise, when the file's status cannot be read, as when its directory cannot be searched. The sweep then starts from an empty history. When the invocation has no event to append, nothing else touches the log, and the invocation exits 0 having decided from a history it never read.

When the invocation does append, `SweepLog.append` opens the log, which raises `PermissionError`; `main` passes that to `run_failure_report`, which opens a task for reboot-test, and the traceback goes to the cron output log. So the failure is silent only in an invocation that appends nothing. `Sweep.send` writes nothing to the log before its headless agent-session sends the message; whether every path that reaches it records a step first, so that the failed append comes before any send made from the empty history, was not checked. The fix below makes `SweepLog` raise before `sweep()` does anything else, so the question does not arise.

The same file has the same pattern in `run_failure_report`: `alerted_file.read_text(...) if alerted_file.exists() else []`, where an unreadable state file reads as no failure alerted yet, so a user-alert would be written at every invocation (judged from the code only). It is left out of this GHI: raising there instead would leave the user with no alert at all when the task cannot be written either, and which of the two the user should get is not settled. `grep -n 'exists()'` on the file finds one more, `transcripts_owned_since_send`, which drops a successor transcript whose status cannot be read from the delivery check; that is left out here, because a message the check does not find opens a task for reboot-test rather than passing silently.

## Why it matters

GHI [Tasks raise themselves when their prerequisites are met, and agent-seats left idle with something to do are woken](https://github.com/nedsnodes/nedsnodes/issues/940), which holds the idle sweep's design, says that code decides from the sweep's log which step comes next, and, in § Settled when the code was built, that a failure of the job goes to the agent-seat that owns the program, reboot-test, as a task. A log the sweep cannot read is such a failure, and exiting 0 after it reports a success the program did not achieve, against the wiki page `docs/nedsnodes-wiki/nedsnodes-how-a-program-reports-success-failure-and-findings-with-its-exit-code.md`. The program `scripts/agent-seat-idle-sweep-received-wake-message-mark-irrelevant-by-message-id.py` already reads the same log by reading it directly and treating only `FileNotFoundError` as an absent log, so the two programs now disagree about the same unreadable log.

Codex found this as finding 77075c4b44fd in the review of pull request [Idle sweep: the mark-irrelevant program reads the whole log before it confirms a mark, and its messages name each case](https://github.com/nedsnodes/nedsnodes/pull/5759), merge-lane-1's [review 6104914712](https://github.com/nedsnodes/nedsnodes/pull/5759#pullrequestreview-6104914712), and reproduced it by making `os.stat` and `Path.read_bytes` raise `EACCES`. Codex's report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5759-61caea8c/codex-code-review-report.md`. That pull request does not cause it: main had it before.

## Real cases searched

No real case was found. On ned-box on 2026-11-29 I searched the cron output log `/home/nedlern/.claude/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.log` for `PermissionError`, `Permission denied` and `EACCES`: none, among its 68 tracebacks. Its lines run from 2026-11-11 to 2026-11-29. The program was first committed on 2026-11-04, and its log's first event is from 2026-11-09, so the 30-day window is nearly the program's whole life, and this file covers the last 18 days of it. An invocation with agent-seats whose log directory could not be searched would have left a traceback there, from the failed append. An invocation that appends nothing leaves no trace anywhere, in this file or in the sweep's own log, so a silent case could have happened unseen.

## What to do

Change `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py` in one pull request. In `SweepLog.__init__`, read the log with `path.read_bytes()` inside `try`, treat `FileNotFoundError` as an absent log, as today's `exists()` check does for a missing file, and let any other `OSError` raise, so that `main` reports it through `run_failure_report` and exits nonzero. Keep the `truncate_to` and `add_newline` bookkeeping as it is for a log that was read.

Add test cases to `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write-test.py`: with no agent-seat and no account, a log whose status and read both raise `PermissionError` makes the invocation exit nonzero and opens the `Idle sweep: an invocation failed` task, as the existing case for `IdleSweepLogLineNotUtf8Json` does; and a log that does not exist is still read as an empty log, and the invocation exits 0.

Cause the `PermissionError` by patching `os.stat` and the read for the log's path in the test's own process, as Codex's reproduction did, not with `chmod`, because a test run as root can search a directory of any mode. Patch the status call too, not only the read: on today's code a file whose status reads normally passes the `exists()` check, and a read that then raises makes the invocation exit nonzero already, so a test that patches only the read passes without the fix.
