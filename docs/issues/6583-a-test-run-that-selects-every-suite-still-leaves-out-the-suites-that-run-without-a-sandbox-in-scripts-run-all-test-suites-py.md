---
issue: "[A test run that selects every suite still leaves out the suites that run without a sandbox, in `scripts/run-all-test-suites.py`](https://github.com/nedsnodes/nedsnodes/issues/6583)"
---

# A test run that selects every suite still leaves out the suites that run without a sandbox, in `scripts/run-all-test-suites.py`

## Reproduction

On main at c84bfb110, a selective test run on ned-box can select every suite because a changed file is in `EVERY_SUITE_RUNS_WHEN_THESE_CHANGE` (`scripts/run-all-test-suites.py:1070`), such as `.claude/settings.json`. `main()` then calls `selective_test_run_selection_without_no_sandbox_suites` (`scripts/run-all-test-suites.py:5769`) with `applies` true. That function keeps a no-sandbox suite only when the diff holds its own file or a file its recording read, so it drops every other no-sandbox suite, although the selection chose it because every suite runs.

Run from a checkout of main:

```
PYTHONDONTWRITEBYTECODE=1 python3 - <<'E'
import importlib.util
spec = importlib.util.spec_from_file_location("rats", "scripts/run-all-test-suites.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
suite = 'scripts/mac-request-from-ned-box-forced-command-test.py'
differ = {'.claude/settings.json'}
print("runs every suite:", m.first_differing_path_that_runs_every_suite_or_none(differ))
selection = [(suite, True, ".claude/settings.json differs, and every suite runs under it")]
kept, left = m.selective_test_run_selection_without_no_sandbox_suites(
    selection, applies=True, differs=[differ], recordings={}, files_only_strace_saw_by_suite={})
print("kept:", [s for s, chosen, _ in kept if chosen]); print("left_out:", [s for s, _ in left])
E
```

It printed:

```
runs every suite: .claude/settings.json
kept: []
left_out: ['scripts/mac-request-from-ned-box-forced-command-test.py']
```

Codex found the same in its review of PR 6452 (Codex finding fb64917b70cb, merge-lane-1's review 6154901514): for a settings-only change, both PR 6452's base and its head printed `selected=True scheduled=0 left_out_without_sandbox=1` for a fixture no-sandbox suite.

## Why it matters

The runner selects every suite when a changed file is in `EVERY_SUITE_RUNS_WHEN_THESE_CHANGE`; it does so because a change to the runner, the hooks or the settings can affect any suite. The nine suites in `SUITES_RUN_WITHOUT_ANY_SANDBOX` are the ones that run the real processes, sandbox or Claude Code, so they are the suites most likely to break when such a file changes. A run on ned-box that says it ran every suite does not run them. A merge that breaks one of them passes its head test run and its after-merge run, and nobody hears of the breakage until a later run happens to select that suite.

## What to do

Have `suites_selected_since_every_commit` return, beside the selection, the changed path that made it select every suite, or None, so that `main()` does not read that fact from the prose `why` text of each entry. It must judge that path as it judges the selection: against `--every-suite-runs-only-when-a-file-that-runs-every-suite-differs-since`'s commit when that option is given, and against the first compared commit otherwise. When the path is not None, `main()` calls `selective_test_run_selection_without_no_sandbox_suites` with `applies` false, so every no-sandbox suite runs, each still waiting for the lock all such suites share. `--leave-out-suites-that-run-the-real-claude-cli` still leaves out the no-sandbox suite that runs the real Claude Code, because that option is an explicit choice by whoever runs the program.

Add a test that drives `main()`'s selection for a change to `.claude/settings.json` and checks that no no-sandbox suite is left out, except one that `--leave-out-suites-that-run-the-real-claude-cli` removes when that option is given.

The filter's code was written by the agent-seat now named maintenance-master (`git blame` of `scripts/run-all-test-suites.py:5769-5773` on main), which owns this fix.
