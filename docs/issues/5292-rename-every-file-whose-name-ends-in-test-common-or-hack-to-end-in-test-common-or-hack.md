---
issue: "[Rename every file that is not Python and whose name ends in -test, -common or -hack to end in __test, __common or __hack](https://github.com/nedsnodes/nedsnodes/issues/5292)"
---

# Rename every file that is not Python and whose name ends in -test, -common or -hack to end in __test, __common or __hack

## What is decided

On 2026-12-01 at 20:05Z the user answered "a" to item 38 of 48 of approval-walk nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2. The item says: "End every test, shared module and hack file name with a double underscore and its kind, such as `cold_read_cell__common.py`, in Python and every other language". His answer is line 283 of its walk-minutes, `nedlern@ned-box:/home/nedlern/agents/MD-skills/docs/walk/nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2-minutes.md`. His reason, in his words: "I think it would be nice if grep and glob work everywhere. So maybe we use double underscore instead of single underscore or dot. And that way, if you want to find a type or subtype, you just look for double underscore thing."

This user-ruling replaces the dot form he chose on 2026-11-27, when he answered "A" to item 11 of 89 of approval-walk agent-instructions-editor-backlog-decisions-approval-walk-2026-11-26. This GHI was first filed to carry out that dot form, and the dot form is now dropped. No file on main took the dot form: `git ls-files | grep -E '\.(test|common|hack)\.(py|sh)$'` lists none at commit 99b841b72. The rule:

- A test, shared module or hack file name ends in `__test`, `__common` or `__hack` before its extension, never `-test`, `.test` or `_test`.
- The double underscore comes only before the kind. Between words, a Python file has single underscores, and any other file keeps its hyphens.

## What this GHI covers

Python files are renamed by the pull requests of the agent-seat state-machine-master, not by this GHI. [PR 6220](https://github.com/nedsnodes/nedsnodes/pull/6220) renames the shared modules to names such as `cold_read_cell__common.py`, and their tests to names such as `cold_read_cell__common__test.py`. A second pull request of state-machine-master's renames every other Python file. That pull request also changes the glossary's entries nn-test-suite, -common and -hack, the naming page, and the test runner's patterns.

This GHI covers the files that are not Python. On main at commit 99b841b72, `git ls-files | grep -E '[-_.](test|common|hack)\.[A-Za-z]+$' | grep -v '\.py$'` lists one such program:

- `scripts/launch-claude-update-step-test.sh`, an nn-test-suite, becomes `scripts/launch-claude-update-step__test.sh`.

The same search also lists four GHI-MDs under `docs/issues/`, whose names hold "test", "common" or "hack" as words of their subject, not as a kind. They are left alone.

## What else must change with the rename

- `scripts/run-all-test-suites.py` finds shell nn-test-suites with `SHELL_TEST_SUITE_PATHSPEC = "*-test.sh"`. After the rename it must match `*__test.sh`, or the runner never runs the renamed suite and no run shows it. If state-machine-master's second pull request changes the runner's patterns, the rename of this shell file goes in that second pull request. Otherwise the rename goes in a pull request of its own, which also changes the runner's pattern.
- `scripts/launch-claude-pre-trust-step-test.py` names the old path in its docstring. Change it to the new path, or to the new path of that program if state-machine-master's pull request renames it first.
- Rerun the search above on main when the work starts, because a new file may have been added.

## What to do next

Ask state-machine-master whether its second pull request changes `SHELL_TEST_SUITE_PATHSPEC`. If it does, send it this rename to carry. If it does not, open one pull request from main that renames the file, changes the pattern and the docstring, and passes `scripts/run-all-test-suites.py` on its nn-head-commit. Then record the outcome here and close this GHI with close-GHI.
