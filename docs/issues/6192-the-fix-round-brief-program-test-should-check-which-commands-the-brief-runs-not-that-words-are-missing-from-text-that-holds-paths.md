---
issue: "[The fix-round brief program's test should check which commands the brief runs, not that words are missing from text that holds paths](https://github.com/nedsnodes/nedsnodes/issues/6192)"
---

# The fix-round brief program's test should check which commands the brief runs, not that words are missing from text that holds paths

## What is wrong

`scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check-test.py` checks two things the brief must not tell an agent to do before fix-round 3: run the nn-test-suites itself, and ask the advisor, the reviewer model an agent consults with its `advisor` tool. It checks them by searching the whole printed brief for words that must be absent, such as `run-all-test-suites` and `advisor`. Main's version does this at about line 435:

    and "run-all-test-suites" not in out and "Run the affected nn-test-suites" not in out

The brief also prints paths: the program's own path, the `cd` arguments into the pull request's topic-worktree, and the answers file's path. When any of those paths holds a searched word, the test fails although the brief is correct. Since [PR 5508, "Test runner callers keep their temporary directories off tmpfs"](https://github.com/nedsnodes/nedsnodes/pull/5508), moved the scheduled full test run's checkout to `~/.cache/run-all-test-suites-temporary-log-directories/...`, ned-box's scheduled full test runs of main have failed this suite on 2026-11-30 and 2026-12-01 (triage: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/test-systems-master/full-run-failures-2026-12-01.md`).

[PR 5978](https://github.com/nedsnodes/nedsnodes/pull/5978) ends that outage with a point fix: its helper `brief_without_checkout_path` removes the program's printed path from the brief before the two checks. The cause stays, as merge-lane-1's review 6132465198 found (Codex finding 2da4be539c3d): the program's path is printed through `shlex.join`, so a path holding an apostrophe is printed escaped and the removal misses it; and the scratch worktree's path, in the `cd` arguments and the answers file's path, is not removed at all. A test run under a TMPDIR whose path holds `run-all-test-suites.py` or `the advisor` still fails.

## What to do

Check what the program builds, not words in its printed text:

- Advisor: the program prints its advisor request only as the constant `ADVISOR_FIX_ROUND_INSTRUCTION`, and only on fix-round `ADVISOR_FIX_ROUND_NUMBER` (both in `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py`, at about lines 354-355 on main). Assert that the constant is absent from the brief before that round and present on it. No path needs removing.
- Test suites: the program builds each command as an argv list and prints it with `shlex.join`, as `program_command` does at about line 309. Assert that no command the brief prints runs `scripts/run-all-test-suites.py`, by reading the commands as argv lists: have the program return them as data, or parse each printed command with `shlex.split`. Keep the check that the prose "Run the affected nn-test-suites" is absent; that sentence holds no path.
- Delete `brief_without_checkout_path` in the same pull request, because nothing needs it any more.
- Add one case that runs a copy of the checkout from a directory whose path holds an apostrophe, `run-all-test-suites.py` and `the advisor`, with TMPDIR set to a directory whose path holds the same three. The case must pass with the new checks. Keep today's absence check as a helper in the test, and assert in the same case that the helper fails on that brief, so the reproduction stays in code.

## Why

The absence checks pass or fail on where the test happens to run, not on what the brief says. A test that fails on a correct brief turns every scheduled full test run of main red, and a real break that only a full test run finds is then hidden among those failures.

## Next action

Once PR 5978 has merged, build the change above on an nn-topic-branch cut from `origin/main`, and put `Closes` with this issue's link in its pull request description, so that the merge closes this issue.
