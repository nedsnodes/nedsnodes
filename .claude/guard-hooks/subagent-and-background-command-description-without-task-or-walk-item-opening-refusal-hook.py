#!/usr/bin/env python3
"""Refuse an Agent call, or a Bash call run in the background, whose description does not open by naming
the task or walk item the work is for.

The idle sweep reads each running subagent's and background command's description from the transcript,
and cannot otherwise tell which task or walk item that work holds. An accepted description opens with
`task #<number>`, `walk item <number>` (such as `walk item 21.2`), several of these joined by `, `, or
`none`, and then `: `, as in `task #482, walk item 27: build the hook`.

A foreground Bash call, and every other tool, is let through without output. A payload that is not JSON
lets the call go ahead with the crash notice of guard-hook-crash-fail-open-with-notice-common.py, as the
other guard hooks do.
"""

# Deferred annotations let the hook load on the Mac's system Python 3.9.
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_crash_notice_spec = importlib.util.spec_from_file_location(
    "guard_hook_crash_fail_open_with_notice_common",
    Path(__file__).resolve().parent / "guard-hook-crash-fail-open-with-notice-common.py")
_crash_notice = importlib.util.module_from_spec(_crash_notice_spec)
_crash_notice_spec.loader.exec_module(_crash_notice)

# The idle sweep reads the opening with this same parser, so the hook and the sweep hold one grammar.
_opening_parser_spec = importlib.util.spec_from_file_location(
    "claude_code_agent_or_background_bash_call_description_required_prefix_parse_common",
    Path(__file__).resolve().parents[2] / "nn-systems" / "general-tools"
    / "claude-code-agent-or-background-bash-call-description-required-prefix-of-task-ids-and-approval-walk-item-numbers-parse-common.py")
_opening_parser = importlib.util.module_from_spec(_opening_parser_spec)
_opening_parser_spec.loader.exec_module(_opening_parser)
parse_description_opening = _opening_parser.description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse

# "Task" is the Agent tool's earlier name, which older Claude Code versions still send.
AGENT_TOOL_NAMES = ("Agent", "Task")

DESCRIPTION_WITHOUT_TASK_OR_WALK_ITEM_REFUSAL_REASON = (
    "[rule subagent-and-background-command-description-names-task-or-walk-item] "
    "REFUSED on purpose by a PreToolUse hook: this {call_kind} was not started, because its description, "
    "{description}, does not open by naming the task or walk item the work is for. The idle sweep, the "
    "program that messages an idle agent-seat about open tasks and approval-walk items nothing is working "
    "on, reads that opening to tell which of them running work is for, so that it does not remind you "
    "about them while the work runs.\n"
    "Send the call again with a description that opens with `task #<number>` for a task on your task "
    "list, or `walk item <number>` for an approval-walk item, numbered as its heading numbers it, such as "
    "`walk item 21.2`, then `: ` and what the work does, as in `task #<number>: build the task-list "
    "program`.\n"
    "If the work is for several tasks or walk items: join them with `, `, writing `task #` or `walk item` "
    "before each number, as in `task #<number>, task #<number>, walk item 27: ...`.\n"
    "If no task or walk item covers the work: open with `none: `, then what the work does.\n"
    "From now on, open the description of every Agent call, and of every Bash call with "
    "`run_in_background: true`, this way."
)


def refusal_for_payload(payload):
    """Return the refusal for a payload whose call needs a named opening and lacks one, else None."""
    if not isinstance(payload, dict):
        return None
    tool_name = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_name in AGENT_TOOL_NAMES:
        call_kind = "Agent call"
    elif tool_name == "Bash" and tool_input.get("run_in_background") is True:
        call_kind = "background Bash call"
    else:
        return None
    description = tool_input.get("description")
    if parse_description_opening(description) is not None:
        return None
    shown = json.dumps(description) if isinstance(description, str) else "(none given)"
    return DESCRIPTION_WITHOUT_TASK_OR_WALK_ITEM_REFUSAL_REASON.format(call_kind=call_kind, description=shown)


def main(stdin=sys.stdin) -> int:
    refusal = refusal_for_payload(json.load(stdin))
    if refusal:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": refusal,
        }}))
    return 0


if __name__ == "__main__":
    with _crash_notice.guard_hook_crash_fail_open_with_notice_context_manager(__file__, True):
        sys.exit(main())
