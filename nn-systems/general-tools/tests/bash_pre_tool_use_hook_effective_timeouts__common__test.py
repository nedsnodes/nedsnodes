#!/usr/bin/env python3
"""Tests for bash_pre_tool_use_hook_effective_timeouts__common.py.

Run: python3 nn-systems/general-tools/tests/bash_pre_tool_use_hook_effective_timeouts__common__test.py
Prints one line per case and exits non-zero if any case fails. Each case builds settings in memory and a guard list
in a temporary repository root.
"""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_specification = importlib.util.spec_from_file_location(
    "bash_pre_tool_use_hook_effective_timeouts__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools" / "bash_pre_tool_use_hook_effective_timeouts__common.py")
effective = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(effective)
read = effective.bash_pre_tool_use_hook_effective_timeouts_read_from_settings_returning_path_and_timeout_pairs

failures = 0


def check(name, condition, detail=""):
    global failures
    print(("PASS  " if condition else "FAIL  ") + name + ("" if condition else f": {detail}"))
    failures += 0 if condition else 1


DISPATCHER_COMMAND = 'python3 "$CLAUDE_PROJECT_DIR"/.claude/guard-hooks/bash-guard-hooks-dispatcher.py'


def settings_with(*hooks, matcher="Bash"):
    return {"hooks": {"PreToolUse": [{"matcher": matcher, "hooks": list(hooks)}]}}


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    guard_directory = root / ".claude" / "guard-hooks"
    guard_directory.mkdir(parents=True)
    (guard_directory / "bash-guard-hooks-dispatcher-guard-list.json").write_text(json.dumps({"guards": [
        {"path": "scripts/slow-guard.py", "timeout_seconds": 30},
        {"path": "scripts/quick-guard.py", "timeout_seconds": 5}]}))

    pairs = read(settings_with({"command": DISPATCHER_COMMAND, "timeout": 15}), root)
    check("a guard's own timeout above the dispatcher's is capped at the dispatcher's",
          ("scripts/slow-guard.py", 15) in pairs, pairs)
    check("a guard's own timeout below the dispatcher's is kept", ("scripts/quick-guard.py", 5) in pairs, pairs)

    pairs = read(settings_with({"command": DISPATCHER_COMMAND}), root)
    check("a guard under a dispatcher registered without a timeout gets None",
          pairs == [("scripts/slow-guard.py", None), ("scripts/quick-guard.py", None)], pairs)

    pairs = read(settings_with({"command": 'python3 "$CLAUDE_PROJECT_DIR"/scripts/direct-hook.py', "timeout": 40},
                               {"command": DISPATCHER_COMMAND, "timeout": 15}), root)
    check("a hook registered directly keeps its own timeout, beside the dispatcher's capped guards",
          pairs == [("scripts/direct-hook.py", 40), ("scripts/slow-guard.py", 15), ("scripts/quick-guard.py", 5)],
          pairs)

    pairs = read(settings_with({"command": DISPATCHER_COMMAND, "timeout": 15}, matcher="Edit"), root)
    check("a hook whose matcher does not take a Bash call is left out", pairs == [], pairs)

print("all cases passed" if not failures else f"{failures} case(s) failed")
sys.exit(1 if failures else 0)
