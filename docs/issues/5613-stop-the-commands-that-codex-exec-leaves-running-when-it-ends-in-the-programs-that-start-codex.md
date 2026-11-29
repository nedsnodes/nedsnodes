---
issue: "[Stop the commands that `codex exec` leaves running when it ends, in the programs that start Codex](https://github.com/nedsnodes/nedsnodes/issues/5613)"
---

# Stop the commands that `codex exec` leaves running when it ends, in the programs that start Codex

## What is wrong

A command that a Codex model starts, and that is still running when the model gives its final message, keeps running after `codex exec` exits 0. Codex starts each command in a session and process group of its own, so when Codex ends, the command is reparented to pid 1. None of this project's programs that start Codex looks for it, and nothing reports it.

`scripts/code-review-codex-cell.py` (lines 788 to 794) runs Codex with `subprocess.run` and reads the exit code. `scripts/run-codex-task-from-brief.py` and `nn-systems/cold-read/cold-read-codex-cell.py` stop Codex's process group when a time limit passes, with `os.killpg`, which does not reach a command in its own process group; the task runner's docstring (line 21) says it stops "every process Codex started". On success neither stops anything. `scripts/sanity-check-adversarial-prompts.py` (line 799) and `scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py` (line 154) also start `codex exec`; whether they leave commands running was not run (unverified).

## What happened

On ned-box, the Codex review of PR [Codex batch one: 25 reproduced fixes for GHIs 1043, 2476, 3433 and 5069](https://github.com/nedsnodes/nedsnodes/pull/5393) ran `printf … | markdown-it` at 22:34:54Z on 2026-11-28. `markdown-it` with no file argument is interactive, and at the end of its input it prints `>>>` forever. Codex got the output so far after 10.2 seconds, went on, and completed its review at 22:38:03Z with exit 0. At 04:31Z on 2026-11-29, `markdown-it` was still running, with about 90% of one CPU core over the 5.9 hours; its worktree had been deleted, and its `codex-linux-sandbox` had pid 1 as parent. merge-lane-1 found it by chance while looking for why head test runs waited for CPU, and killed it. In that time ned-box's test runs were waiting to start because its CPU use was not under 90%.

The Codex session's record is `nedlern@ned-box:/home/nedlern/.codex/sessions/2026/11/28/rollout-2026-11-28T14-32-59-01a2244a-4f8a-7e71-ab6a-630a3679d18e.jsonl`: the call to `markdown-it` has an output record and no `CommandExecution` completion record.

A second case, also on ned-box, is the Codex review of PR [Reviewer brief composer: a non-string `reviewed_before` is refused, and a git failure that is not an unresolved commit keeps its own error](https://github.com/nedsnodes/nedsnodes/pull/5587). At 09:51:27Z on 2026-11-29 it started a shell command that ran `git rev-parse --verify --quiet` on a list of names, and the one for `0000^{commit}` did not return. At 09:52:37Z the model sent the command Ctrl-C, and Codex recorded it as ended, with exit 130 after 70.1 seconds; but the shell and git ran on. Codex completed its review at 09:52:55Z with exit 0. At 17:00Z git (pid 3548399) was still running, with 6 h 40 min of CPU time in 7 h 9 min, 93% of one core; its worktree had been deleted, and its `codex-linux-sandbox` (pid 3548318) had pid 1 as parent. merge-lane-1 found it by chance, while test runs were again waiting to start because ned-box's CPU use was not under 90%, and at about 17:01Z merge-lane-3 ended git, its shell (pid 3548336) and the `codex-linux-sandbox` with SIGTERM. Why git ran on was not found: the same git command in another checkout on ned-box had not returned when it was stopped after 64 seconds, 57 of them CPU time.

That session's record is `nedlern@ned-box:/home/nedlern/.codex/sessions/2026/11/29/rollout-2026-11-29T01-51-13-01a226b7-41f3-7d51-89f2-0b45228a6458.jsonl`: the Ctrl-C call is at line 79 and the command's `CommandExecution` completion record, status `failed`, at line 83.

**How often.** On 2026-11-29 the Codex session records on ned-box from 2026-10-30 on were scanned for sessions in which a tool call took 9.9 seconds or more and fewer commands had completed than the calls named. Of 2,119 records, 1,185 ran commands, 33 of those had such a call, and 4 had a command with no completion record, the `markdown-it` case included. The other three are the reviews in the worktrees `pr4599-head`, `pr5024-head` and `pr5004-head`, between 2026-11-24 and 2026-11-26. Whether their commands were still running when the review ended is not known; a command whose call returned sooner than 9.9 seconds, while the command ran on, is not counted, and neither is a command that Codex recorded as ended and that ran on, as in the second case: the same scan of the 165 records of 2026-11-29, run at 17:05Z, finds none. A separate scan for Ctrl-C, also run at 17:05Z, when the records from 2026-10-30 on numbered 2,316, finds one record in which a model sent Ctrl-C to a command: the second case's. No other leftover Codex command was running on 2026-11-29 at 04:32Z. The scan is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/codex-command-outlives-codex-exec-repro/rollout-scan-for-commands-without-completion.py`, with its output beside it. The two scans of 17:05Z, with their outputs, are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/ghi-5613-second-case/`.

## Reproduction

Run on ned-box at 04:35Z on 2026-11-29, with Codex 0.172.0 and main at `701fe875e`. The brief, `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/codex-command-outlives-codex-exec-repro/brief.md`, tells the model to start `sleep 240.443` and finish without waiting for it:

```
python3 scripts/run-codex-task-from-brief.py -C <checkout> --brief /home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/codex-command-outlives-codex-exec-repro/brief.md -o /tmp/report.md --effort low --deadline-minutes 4
pgrep -f 'sleep 240.443'
```

The program exited 0 with the report `finished`, and the sleep was still running. `leftover-after-codex-exit-0.txt` in the same directory shows its `codex-linux-sandbox`: parent 1, and its own process group and session, 4123575. The reproduction used the task runner; the review cell's `codex exec review` was not run again, its cases being the two above.

## What to do

1. Run the reproduction's case through `scripts/sanity-check-adversarial-prompts.py` and `scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py`, or a fake `codex` in their place. The programs to change are those of the five that leave the command running.
2. Check whether a Codex option ends the model's commands when Codex ends, or makes a tool call wait until its command finishes. An option is enough only when it also covers a command that Codex recorded as ended and that ran on, as in the second case. If one is enough, each program to change passes it, from one shared place, such as `nn-systems/cold-read/cold-read-cell-common.py`.
3. If none is enough, run Codex in one shared function that every program to change calls. On Linux it makes a process that stays alive after Codex ends a child subreaper, so that a command whose parent ended is found below it, and, when Codex ends, by itself or at the time limit, it kills what is left below that process. `scripts/run-all-test-suites-one-suite-child-subreaper-launcher.py` ends as soon as its command ends, so it cannot be used as it stands; the killing in `kill_test_suite_process_group_and_descendants()` in `scripts/run-all-test-suites.py` (line 3789) can be shared. A run that Codex finished keeps its result. The function prints each killed command's process id and command line to stderr, and a process still running after the kill is printed as such, with a nonzero exit. On macOS there is no subreaper: the programs keep what they do today there, and the shared function's docstring says so.
4. Test the shared function with a fake `codex` that starts a command in a session of its own and then exits 0, and with one that passes the time limit. Each must leave no process. Test also that each program to change calls the shared function. If an option of Codex is chosen instead, the fake cannot show that it works, so the reproduction and a run in which the model sends its command Ctrl-C, as in the second case, both on the new code, are the evidence. The tests print SKIP on macOS.
5. Correct the task runner's docstring, line 21, if the fix does not make it true.

This is done when the reproduction, whose `sleep` is seen running before Codex ends, leaves no `sleep` running just after Codex ends, and the tests pass. The agent-seat merge-lane-2 assigns it. Codex leaving its commands running is outside this project's control, so what this project can change is how its programs start Codex.
