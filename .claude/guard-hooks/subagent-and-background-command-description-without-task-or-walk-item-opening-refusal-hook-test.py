#!/usr/bin/env python3
"""Tests for .claude/guard-hooks/subagent-and-background-command-description-without-task-or-walk-item-opening-refusal-hook.py.

Each case drives main() with the JSON payload the harness sends; two cases pipe a payload into the hook
as a real process, one of them malformed.

Run: python3 .claude/guard-hooks/subagent-and-background-command-description-without-task-or-walk-item-opening-refusal-hook-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

HOOK_SCRIPT = Path(__file__).with_name(
    "subagent-and-background-command-description-without-task-or-walk-item-opening-refusal-hook.py")
_spec = importlib.util.spec_from_file_location("description_opening_refusal", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

RULE_OPENING = "[rule subagent-and-background-command-description-names-task-or-walk-item] REFUSED on purpose"

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def refusal(tool_name, tool_input):
    """Return the deny reason the hook gives, None when it lets the call through."""
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = hook.main(stdin=io.StringIO(json.dumps({"tool_name": tool_name, "tool_input": tool_input})))
    text = stdout.getvalue().strip()
    if code != 0:
        return f"<exit {code}>"
    if not text:
        return None
    output = json.loads(text)["hookSpecificOutput"]
    if output.get("hookEventName") != "PreToolUse" or output.get("permissionDecision") != "deny":
        return f"<unexpected output {text}>"
    return output.get("permissionDecisionReason")


def agent(description):
    return refusal("Agent", {"description": description, "prompt": "p"})


def background_bash(description):
    return refusal("Bash", {"command": "codex exec x", "description": description, "run_in_background": True})


for description in ("task #482: build the task-list program",
                    "walk item 27: build the hook",
                    "walk item 21.2: print the rule",
                    "task #482, task #570: both",
                    "task #482, walk item 27: both kinds",
                    "none: look something up"):
    check(f"Agent accepts {description!r}", agent(description) is None)
    check(f"background Bash accepts {description!r}", background_bash(description) is None)

for description in ("Build the task-list program",
                    "task 482: no hash",
                    "task #482 - wrong separator",
                    "task #482:no space",
                    "task #482; walk item 27: wrong joiner",
                    "Task #482: capital",
                    "none:",
                    ""):
    reason = agent(description)
    check(f"Agent refuses {description!r}", reason is not None and reason.startswith(RULE_OPENING), reason)
    check(f"background Bash refuses {description!r}", background_bash(description) is not None)

reason = refusal("Agent", {"prompt": "p"})
check("Agent with no description is refused, saying none was given",
      reason is not None and "(none given)" in reason and "Agent call" in reason, reason)
reason = refusal("Bash", {"command": "sleep 60", "run_in_background": True})
check("background Bash with no description is refused as a background Bash call",
      reason is not None and "background Bash call" in reason, reason)
check("the refusal names the description it read", '"Build it"' in (agent("Build it") or ""))
for line in ("`task #<number>`", "`walk item <number>`", "If the work is for several tasks or walk items",
             "If no task or walk item covers the work: open with `none: `, then what the work does.",
             "writing `task #` or `walk item` before each number", "From now on"):
    check(f"the refusal carries {line!r}", line in (agent("Build it") or ""))

check("the Agent tool's earlier name Task is checked too",
      refusal("Task", {"description": "Build it", "prompt": "p"}) is not None)
check("a foreground Bash call is let through",
      refusal("Bash", {"command": "ls", "description": "List files"}) is None)
check("a Bash call with run_in_background false is let through",
      refusal("Bash", {"command": "ls", "description": "List files", "run_in_background": False}) is None)
check("another tool is let through", refusal("Read", {"file_path": "/x", "description": "Read"}) is None)
check("a payload whose tool_input is not an object is let through", refusal("Agent", "text") is None)

process = subprocess.run([sys.executable, str(HOOK_SCRIPT)], capture_output=True, text=True,
                         input=json.dumps({"tool_name": "Agent", "tool_input": {"description": "Do it"}}))
check("run as a process, the hook refuses with deny JSON",
      process.returncode == 0 and json.loads(process.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny",
      f"{process.returncode} {process.stdout!r} {process.stderr!r}")

process = subprocess.run([sys.executable, str(HOOK_SCRIPT)], capture_output=True, text=True, input="not json")
check("malformed input is reported by the crash notice and lets the call go ahead",
      process.returncode == 0 and "subagent-and-background-command-description" in (process.stdout + process.stderr),
      f"{process.returncode} {process.stdout!r} {process.stderr!r}")

if failures:
    print(f"\n{len(failures)} case(s) failed")
    sys.exit(1)
print("\nall cases passed")
