---
issue: "[The registered hook paths list counts a Python file passed as an argument to a hook command as a hook file](https://github.com/nedsnodes/nedsnodes/issues/6564)"
---

# The registered hook paths list counts a Python file passed as an argument to a hook command as a hook file

## Reproduction

Run on ned-box on 2026-12-02, in a detached worktree of main at `34ea5abb6e0c18d298307d8b93b602cbd2dcb168`. A settings file registers one hook whose command passes a second `.py` file as an argument:

```json
{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/scripts/hook.py scripts/data.py"}]}]}}
```

Loading `nn-systems/general-tools/claude_code_registered_hook_rule_id_pattern_hook_files_list_and_source_scan__common.py` with `importlib.util.spec_from_file_location` and printing what `registered_hook_paths(<that settings file>)` returns gives:

```
['scripts/hook.py', 'scripts/data.py']
```

Only `scripts/hook.py` is a hook; `scripts/data.py` is an argument to it.

Codex found this as finding 6d0c6499fafa in merge-lane-1's round-2 review of [pull request 6459](https://github.com/nedsnodes/nedsnodes/pull/6459) (inline comment 4771409743), and reproduced it on that pull request's head and on its merge base with main. That pull request does not cause it.

## What is wrong

`registered_hook_paths` splits each hook's `command` on whitespace, strips the `$CLAUDE_PROJECT_DIR` prefix and quotes from each word, and keeps every word that ends in `.py`. It does not tell the hook file, the script the interpreter runs, apart from the arguments that follow it.

The function's callers on main treat every path it returns as a hook:

- `scripts/registered-hook-rule-messages-start-with-unique-rule-id-test.py`
- `scripts/registered-hook-messages-carry-no-citations-test.py`
- `scripts/registered-hook-except-around-payload-read-or-whole-hook-never-exits-0-silently-test.py`
- `nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py`

Pull request 6459, open at this writing, makes `scripts/md-drift-lint.py` compare each hook named in an architecture overview with these paths, so there a data file passed as an argument would be accepted as a hook.

No hook command in `.claude/settings.json` at main `34ea5abb6` passes a second `.py` file: a scan of every registered command for more than one whitespace-separated word ending in `.py` found none. The defect shows only once one does; then the tests above would hold the data file to the rules for hook messages, and the weekly report would list it.

`scripts/pull-request-review-plan.py` has its own reader, `registered_hook_paths_at_revision`, which does not use this module. Its pattern, `REGISTERED_HOOK_PATH_PATTERN`, takes only paths written after `$CLAUDE_PROJECT_DIR`, so it does not list `scripts/data.py` in the reproduction's command, but it would list an argument written as `"$CLAUDE_PROJECT_DIR"/scripts/data.py` (unverified: read from the pattern, not run).

## What to do next

The agent-seat state-machine-master owns this code. Under its name before 2026-12-01, MD-skills, it wrote the whitespace split and the `.py` test in commit `6a40fef8c` ([pull request 1007](https://github.com/nedsnodes/nedsnodes/pull/1007)), in `scripts/registered-hook-messages-carry-no-citations-test.py`. The agent-seat maintenance-master, named reboot-test before 2026-12-01, moved them into the shared module in commit `07c5e18f6` ([pull request 3792](https://github.com/nedsnodes/nedsnodes/pull/3792)).

Make `registered_hook_paths` return only the Python file each hook command runs, the script the interpreter is given, and never a word after it. Parse the command with `shlex.split` rather than a whitespace split and quote strip. Decide in the same change whether `registered_hook_paths_at_revision` should call the fixed function, so one parser serves both readers. The module has no test file of its own on main (`ls nn-systems/general-tools/tests/ | grep rule_id` finds none); add `nn-systems/general-tools/tests/claude_code_registered_hook_rule_id_pattern_hook_files_list_and_source_scan__common__test.py` with a test that registers the command in the reproduction above, fails on main and passes after the fix.
