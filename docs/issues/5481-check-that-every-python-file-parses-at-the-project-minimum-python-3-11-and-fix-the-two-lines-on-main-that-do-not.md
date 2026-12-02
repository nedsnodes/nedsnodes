---
issue: "[Check that every Python file parses at the project's minimum Python, 3.11, and fix the two lines on main that do not](https://github.com/nedsnodes/nedsnodes/issues/5481)"
---

# Check that every Python file parses at the project's minimum Python, 3.11, and fix the two lines on main that do not

## What happens

GHI 1123's GHI-MD, `docs/issues/1123-agents-reuse-what-the-project-has-already-solved.md`, item 8, makes Python 3.11 the minimum on both machines, and `nn-systems/general-tools/python_libraries_pinned_requirements_install_if_missing_then_import__common.py` sets `MINIMUM_PYTHON_VERSION = (3, 11)`. No check makes the repository's Python files parse at that minimum, so syntax that needs Python 3.12 reaches main and stays there.

On main at commit cc45f2526, `ruff check --no-cache --isolated --target-version py311 --select E9 .` (Ruff 0.17.0, the version `nn-systems/general-tools/python-libraries-pinned-requirements.txt` pins) reports six errors in one file, and nothing else in the repository:

```
nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py:5852:63: invalid-syntax: Cannot use an escape sequence (backslash) in f-strings on Python 3.11 (syntax was added in Python 3.12)
...:5852:64: invalid-syntax: Cannot reuse outer quote character in f-strings on Python 3.11 (syntax was added in Python 3.12)
...:5852:100: invalid-syntax: Cannot use an escape sequence (backslash) in f-strings on Python 3.11 (syntax was added in Python 3.12)
...:5860:64: invalid-syntax: Cannot use an escape sequence (backslash) in f-strings on Python 3.11 (syntax was added in Python 3.12)
...:5860:65: invalid-syntax: Cannot reuse outer quote character in f-strings on Python 3.11 (syntax was added in Python 3.12)
...:5860:82: invalid-syntax: Cannot use an escape sequence (backslash) in f-strings on Python 3.11 (syntax was added in Python 3.12)
```

Both lines put `'#new_if_d \"…\"'` inside a double-quoted f-string's braces, which only Python 3.12 and later can parse (PEP 701, https://peps.python.org/pep-0701/). Under Python 3.11 or older the whole test file fails to compile, so none of its cases run. The same command with `--target-version py39` or `py310` reports the same six errors and no others, and with `py312` reports none. `git log -L5852,5852` on that file shows the line arriving in commit a459dd439 of 2026-11-10.

## Why it matters

The Mac still runs Python 3.9 in some shells. On 2026-11-27 helper2 ran `.claude/guard-hooks/bash-guard-hooks-dispatcher-test.py` on the Mac under "the Mac's Python 3.9", at its commit fb587c5f9 (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/session-dialogs/mac/-Users-el-agents-helper2/3537aef4-4ada-4125-a6c7-0682806e49d2-dialog-complete.md`, line 816), and closed GHI [main-gatekeeper.py cannot run under Apple's Python 3.9](https://github.com/nedsnodes/nedsnodes/issues/451) records `scripts/main-gatekeeper.py` failing under Apple's `/usr/bin/python3`, 3.9.6. The Mac's recorded runs of `scripts/run-all-test-suites.py` report Homebrew's Python 3.14.7, and ned-box's `python3` is 3.14.4, so the test runner on both machines parses these lines today. An agent that runs a file directly under an older `python3`, as helper2 did, gets a SyntaxError before anything runs. A Python below 3.11 is below the project's minimum, and GHI 1123's GHI-MD names its fix on the Mac, Homebrew's Python ahead of Apple's on the PATH, so this issue checks at 3.11, not 3.9; today the two give the same result.

The same gap let a pull request through its own test run: pull request 5324 (https://github.com/nedsnodes/nedsnodes/pull/5324), at head fbaefc4e7235, put double quotes inside double-quoted f-strings at `scripts/ghi-issue-write.py` lines 810, 2022, 2206 and 2224. Had it merged, every create-GHI, edit-GHI and close-GHI under a Python older than 3.12 would have stopped with `SyntaxError: f-string: unmatched '('`. Its head test run passed `scripts/python-files-pass-selected-ruff-rules-test.py` (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/review-run-5324.txt`, line 314); merge-lane-1's review 6099305857 caught the four lines by hand and blocked the merge on them.

A search of the log-store's session dialogs and user messages since 2026-10-29 for a SyntaxError naming either file found no case, so no run is recorded as having been stopped by these lines yet.

## What is wrong

`scripts/python-files-pass-selected-ruff-rules-test.py` already runs Ruff over every `.py` file git tracks or would add, but its `ruff_report` passes no `--target-version`. Run that way, Ruff does not report syntax that needs a newer Python: on the test file above, `ruff check --isolated --no-cache --select S110 --output-format concise -- <file>` exits 0 with "All checks passed!", and the same command with `--target-version py311` added exits 1 with the six errors.

## What to do

1. In `scripts/python-files-pass-selected-ruff-rules-test.py`, pass Ruff `--target-version` for the project's minimum, taken from `MINIMUM_PYTHON_VERSION` in the pinned-libraries install program rather than typed again, so a syntax error at that version fails the suite with the file and line. Give `invalid-syntax` hits a fix instruction, as `FIX_INSTRUCTIONS` gives each rule, saying to rewrite the line so the minimum Python parses it, and add the version check to the module docstring. Add a fixture case whose file uses an f-string that only Python 3.12 parses and check that the suite reports it.
2. In the same pull request, rewrite lines 5852 and 5860 of `nn-systems/skills/walk-me-through/tests/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close-test.py` so they parse on Python 3.11, for example by binding the quoted text to a variable before the f-string. The suite fails on main until they are fixed, so the two changes land together.
