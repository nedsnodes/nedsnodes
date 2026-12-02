---
issue: "[The test runner `scripts/run-all-test-suites.py` should add to its own selective run each suite whose list of the files only strace saw came only from partial runs, instead of printing a command for an agent to paste](https://github.com/nedsnodes/nedsnodes/issues/6172)"
---

# The test runner `scripts/run-all-test-suites.py` should add to its own selective run each suite whose list of the files only strace saw came only from partial runs, instead of printing a command for an agent to paste

## What happens now

A selective test run, one given `--only-suites-whose-recorded-inputs-changed-since`, prints a notice when some suites have no complete list of the files only strace saw them read from the last 36 hours. One way a list falls short is that it was made only from partial runs: strace runs in which the suite failed or skipped a case without the mark `[this machine cannot run it]`, so the list misses what that case reads. A list older than 36 hours is reported as old instead, whether partial or not. For each suite with a fresh list made only from partial runs that the run did not choose, the notice tells the agent to run it and ends with a command to paste:

```
python3 scripts/run-all-test-suites.py --only-suites-named <suite> ...
```

The code is `suites_with_missing_or_stale_files_only_strace_saw_list_notice_or_none` in `scripts/run-all-test-suites.py`, lines 4578 to 4588 at origin/main c7f1454a0 (the `unchosen` list and the sentence that ends with the command).

The command came from merge-lane-2's review of pull request 3801, in a finding it marked as not blocking the merge: https://github.com/nedsnodes/nedsnodes/pull/3801#discussion_r4583307761. That finding asked for a step the agent reading the notice could take, "such as the `--only-suites-named` command for the named suites", because a notice that names the same suites on every run with no action is passed over.

## Why it should change

CLAUDE.md's code-prompt-code rule says a step that needs no judgment goes in code, never in a prompt. Choosing to run these suites needs no judgment: the runner already knows which suites they are, and the notice tells the agent to run every one of them. Left to the agent, the step can be skipped or run on the wrong checkout, and when it is skipped a change that edits a file only the partial runs missed goes untested by that suite.

## What to do

Make a selective run add to the suites it runs each suite with a fresh list made only from partial runs, with a SELECTED line giving that reason and the suite's last recorded seconds, such as "SELECTED <suite>: its list of the files only strace saw comes only from partial runs, so a file only a skipped or failed case reads may have changed; its last run took 218 s". A suite another rule already selects keeps that rule's reason. Then drop from the notice only the sentence that names the suites not chosen and the command that ends it; the notice keeps its count of partial lists and its explanation, and its reports of missing and old lists, which only the scheduled full test run can fix.

The cost against it: every selective run then runs those suites. On ned-box on 2026-12-01, one suite had a list made only from partial runs, `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check-test.py`, whose last two recorded runs took 204 and 218 seconds. So every selective run that would not otherwise select it would run about 200 more seconds of that suite, for as long as its strace runs stay partial.

The agent-seat test-systems-master, which owns the test runner, decides whether that cost is worth it, and may ask the user. Two changes would lower the cost by removing its cause, a suite whose strace runs stay partial: giving the suite's skipped case the mark, where the mark fits, or having the scheduled full test run, `scripts/scheduled-full-test-run-of-main.py`, report each suite whose strace run was partial to that suite's owner, naming the failed or unmarked skipped case, as the review finding above also suggested.
