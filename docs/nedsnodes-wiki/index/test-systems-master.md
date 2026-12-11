# test-systems-master

<!-- Written by scripts/wiki-home-and-owner-index-pages-write.hack.py from docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json; edit the table, not this page. -->

The test runner and nn-test-suites, test speed, nn-test-sandboxes, nn-mutation-testing and canary tests.

[Back to the wiki home page](../nedsnodes-home.md)

## Wiki and guide pages (2)

- [How the test runner selects which nn-test-suites a test run runs](../nedsnodes-how-the-test-runner-selects-which-nn-test-suites-a-test-run-runs.md)
- [How a test suite reports its result](../queue/nedsnodes-how-a-test-suite-reports-its-result.md)

## GitHub issues (GHI-MDs) (31)

- GHI 18: [write-test-plan: the riders, and the rules on what counts as test evidence](../../issues/18-write-test-plan-riders-and-test-evidence-rules.md)
- GHI 639: [Test suites write into the ambient repository when GIT_DIR is set: git init's result is unchecked and the suite runner passes no environment](../../issues/639-test-suites-write-into-the-ambient-repository-when.md)
- GHI 1112: [Two test cases that fail on a busy machine and pass on rerun: a stop while the last cell saves its report, and a stop while a relaunch is prepared](../../issues/1112-two-test-cases-that-fail-on-a-busy.md)
- GHI 1206: [The daily full test runs tell the user about failures and about test cases that run nowhere or lack a tool, and every test suite prints a skipped test case in one format](../../issues/1206-the-daily-full-test-runs-tell-the-user.md)
- GHI 1233: [The signal sandbox test's fake bwrap fails when its status descriptor number is 10 or more, so the test fails at random](../../issues/1233-the-signal-sandbox-test-s-fake-bwrap-fails.md)
- GHI 1235: [A test result relayed from one agent-seat to another without its exit code can hide a crash as a pass](../../issues/1235-a-test-result-relayed-from-one-agent-seat.md)
- GHI 1323: [The Codex task runner's deadline test case fails on a busy machine, because a scan of the whole home directory runs before the deadline starts](../../issues/1323-the-codex-task-runner-s-deadline-test-case.md)
- GHI 1374: [Each test suite on ned-box runs in its own throwaway test environment, and suites start by free CPU and memory instead of waiting for a machine-wide lock](../../issues/1374-each-test-suite-on-ned-box-runs-in.md)
- GHI 1777: [Test suites that pass on ned-box fail on the Mac when they compare a path that macOS reaches through a link](../../issues/1777-test-suites-that-pass-on-ned-box-fail.md)
- GHI 1830: [Tests that time work against a wall-clock limit sized to an idle machine fail when ned-box is busy](../../issues/1830-tests-that-time-work-against-a-wall-clock.md)
- GHI 1939: [Mutation testing of a module with many dependent test suites fails before any mutant runs](../../issues/1939-mutation-testing-of-a-module-with-many-dependent.md)
- GHI 2004: [Baseline timeout in mutation testing of a module with many dependent test suites is reported as failing suites](../../issues/2004-baseline-timeout-in-mutation-testing-of-a-module.md)
- GHI 2135: [Mutation testing before push mutates only failure-handling code without repository-wide checks, and a daily full mutation pass mutates every changed line](../../issues/2135-mutation-testing-before-push-mutates-only-failure-handling.md)
- GHI 2259: [The test runner `scripts/run-all-test-suites.py` records which code each test case covers, using coverage.py's per-test contexts](../../issues/2259-the-test-runner-scripts-run-all-test-suites.md)
- GHI 2263: [The test runner's history of failing test cases says whether each failure was a caught defect or a flaky failure, keeps a retried attempt's output, and names the pull request](../../issues/2263-the-test-runner-s-history-of-failing-test.md)
- GHI 2381: [Test suites that run without a sandbox leave per-change test runs unless the change edits a file they read, and run on main in a quiet gap](../../issues/2381-test-suites-that-run-without-a-sandbox-leave.md)
- GHI 2384: [Each round of a pull request runs its test suites once, and a push reuses a passing test run of the same tree](../../issues/2384-each-round-of-a-pull-request-runs-its.md)
- GHI 2569: [The test runner `scripts/run-all-test-suites.py` reruns suites whose recorded inputs did not change, because it keeps one recording per suite for every branch and selects every suite that runs a content-reading git command on the checkout](../../issues/2569-the-test-runner-scripts-run-all-test-suites.md)
- GHI 2636: [Agent-seats run on a last known good commit of main, while main's newest commit is tested as the release candidate up to four times a day](../../issues/2636-agent-seats-run-on-a-last-known-good.md)
- GHI 2780: [The recorded mutant killed check in scripts/mutation-testing-changed-lines-quick-or-full-pass-survivors.py can apply a recorded mutant to a second copy of its hunk](../../issues/2780-the-recorded-mutant-killed-check-in-scripts-mutation-testing-changed-lines-quick-or-full-pass-survivors-py-can-apply-a-recorded-mutant-to-a-second-copy-of-its-hunk.md)
- GHI 2846: [The scheduled full mutation pass rechecks a surviving mutant on main before it stops tracking it, instead of reporting a survivor task it cannot find as lost](../../issues/2846-the-scheduled-full-mutation-pass-rechecks-a-surviving-mutant-on-main-before-it-stops-tracking-it-instead-of-reporting-a-survivor-task-it-cannot-find-as-lost.md)
- GHI 3144: [`scripts/run-all-test-suites.py` does not kill a killed suite's descendant whose parent exited before the kill, and removes the suite's TMPDIR while that descendant runs](../../issues/3144-scripts-run-all-test-suites-py-does-not-kill-a-killed-suite-descendant-whose-parent-exited-before-the-kill-and-removes-the-suite-tmpdir-while-that-descendant-runs.md)
- GHI 3433: [Tests that find a file through the program's own file name constant: pin each name other programs or agents read](../../issues/3433-tests-that-find-a-file-through-the-program-own-file-name-constant-pin-each-name-other-programs-or-agents-read.md)
- GHI 3799: [The test runner `scripts/run-all-test-suites.py` says on every selective test run that the scheduled full test run has not recorded every suite at all, because three suites skip a case without the mark and so never get a list of the files only strace saw](../../issues/3799-the-test-runner-scripts-run-all-test-suites-py-says-on-every-selective-test-run-that-the-scheduled-full-test-run-has-not-recorded-every-suite-at-all-because-three-suites-skip-a.md)
- GHI 4099: [The surviving-mutant-test release program records an agent-seat as released without checking that the message sent was the go-ahead](../../issues/4099-the-surviving-mutant-test-release-program-records-an-agent-seat-as-released-without-checking-that-the-message-sent-was-the-go-ahead.md)
- GHI 4359: [Write one design for background and in-review mutation testing](../../issues/4359-write-one-design-for-background-and-in-review-mutation-testing.md)
- GHI 4460: [Make `scripts/run-all-test-suites.py` refuse a checkout that binds a suite sandbox list other than by one literal assignment](../../issues/4460-make-scripts-run-all-test-suites-py-refuse-a-checkout-that-binds-a-suite-sandbox-list-other-than-by-one-literal-assignment.md)
- GHI 4466: [Scheduled full mutation pass opens a duplicate failed-step task when the failure's first line holds a random temporary path](../../issues/4466-scheduled-full-mutation-pass-opens-a-duplicate-failed-step-task-when-the-failure-first-line-holds-a-random-temporary-path.md)
- GHI 4508: [The recorded mutant killed check in scripts/mutation-testing-changed-lines-quick-or-full-pass-survivors.py reports a mutant gone while the line it mutates is still on origin/main](../../issues/4508-the-recorded-mutant-killed-check-in-scripts-mutation-testing-changed-lines-quick-or-full-pass-survivors-py-reports-a-mutant-gone-while-the-line-it-mutates-is-still-on-origin-main.md)
- GHI 4642: [The test runner names a failing test case whose name holds a colon differently from the same case passing, so the after-merge failed suites record drops it and records it again as new](../../issues/4642-the-test-runner-names-a-failing-test-case-whose-name-holds-a-colon-differently-from-the-same-case-passing-so-the-after-merge-failed-suites-record-drops-it-and-records-it-again-as.md)
- GHI 5921: [Study mutation testing best practices before the project builds any mutation testing system again](../../issues/5921-study-mutation-testing-best-practices-before-the-project-builds-any-mutation-testing-system-again.md)
