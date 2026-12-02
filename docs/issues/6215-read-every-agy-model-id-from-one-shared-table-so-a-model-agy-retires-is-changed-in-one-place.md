---
issue: "[Read every agy model id from one shared table, so a model agy retires is changed in one place](https://github.com/nedsnodes/nedsnodes/issues/6215)"
---

# Read every agy model id from one shared table, so a model agy retires is changed in one place

## What is wrong

agy, the Gemini command-line tool, takes a model id such as `gemini-4-neon-medium`. Each program or agent definition that runs agy names its own id. On main on 2026-12-01 these were:

- `nn-systems/cold-read/cold-read-agy-cell.py`: the cold-read-tier map, such as `"fast": ("gemini-4-neon-low",)`, and beside it the effort map `TIER_TO_REASONING_EFFORT`, which must match each id's effort suffix by hand.
- `scripts/run-gemini-task-from-brief.py`: the `-m` default, `gemini-4-neon-high`.
- `scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py`: the table of models that each guess a candidate name's meaning from the name alone.
- `.claude/agents/new-name-propose-and-check-fresh-agent.md`: the model in the command where Gemini guesses a name's meaning from the name alone.

Docstrings and `--help` examples in these programs name ids too.

When agy stops offering a model, each of these fails on its own, at the moment it runs. Someone must find every place by hand. This happened on 2026-12-01. agy no longer listed any gemini-3.8-flash model, and the new-name agent's name-only guess failed with this error:

`Error: invalid model selection (--model "gemini-3.8-flash-medium" --effort ""): model gemini-3.8-flash-medium is not recognized as a known model or custom model in settings`

[PR 6083, "Replace the retired gemini-3.8-flash model ids with gemini-4-neon at the same effort"](https://github.com/nedsnodes/nedsnodes/pull/6083) changes each place by hand, docstrings included. That ends the outage, but the next model agy retires will break the same places the same way.

## What to do

1. Add one Python module of agy model ids beside the shared agy runner, `nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py`. Each entry names a use, such as the cold-read-fast-read or the Gemini task runner, and gives a list of one or more model ids. Code works out each id's effort from its suffix, so no second map has to match it. Looking up a name the module does not have raises an error that names the known entries; a command-line caller reports it and exits nonzero.
2. Make each program listed above read its ids from the module. Its `--help` text shows ids built from the module, and its docstring names the module instead of an id, so neither goes stale.
3. Make the agent definition's name-only guess a program that takes only the name, as `scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py` already does for its readers, so the agent types no model and no prompt. This step is an open decision: it waits for the user's approval before it is built.
4. Add an nn-test-suite with two checks. The first searches every tracked file, agent definitions included, for strings shaped like an agy model id, `gemini-<version>-<name>-<effort>`, and fails on any hit outside the module, the tests and a fixed list of record paths. The second patches each module entry and checks that the agy command each caller builds carries the patched id.
5. Add an nn-scheduled-canary-test that runs `agy models` and fails on any module entry agy no longer lists, so a retirement shows before a caller fails. `scripts/run-gemini-task-from-brief.py` already runs `agy models` to check a name, and that code can be shared. This step is an open decision: it waits for the user's approval before it is built.
6. Name agy cold-read-cells after their cold-read-tier, as in `agy-hunt-fast`, not their model, so that changing a model id does not rename a cell. Today the cell is named after its model, as in `agy-hunt-gemini-4-neon-high`, which [GHI 4602](https://github.com/nedsnodes/nedsnodes/issues/4602) records. This step is an open decision: it waits for the user's approval before it is built.

Ids that only record past runs stay as they are: captured outputs, GHI-MDs, and the labels in `nn-systems/cold-read/cold-read-restater-judge-cell.py` and `nn-systems/cold-read/cold-read-restater-judge-runner.py` that name which model produced each restatement in the 2026-09-07 study those programs judge.

## How this is known to be done

Steps 1, 2 and 4, and each of steps 3, 5 and 6 the user approves, are on main, and the nn-test-suite of step 4 passes there.
