#!/usr/bin/env python3
"""Stop hook: while an approval-walk is open and an item not yet shown has an `#approval_walk_item_blocks_work` line,
saying what work its unanswered question stops, bump the oldest such item to be shown next and refuse once to end
the turn, telling the agent to show it now.

CHECK_PROGRAM_FILE's approval_walk_oldest_unshown_blocking_item_bumped_next_or_none does the bump, as `check --bump`
does, with a walk-minutes line saying the item blocks work, and decides when to bump nothing: while the user's letter
for the waiting item is not yet recorded, while a waiting item is itself a blocking item, and while check wrote an
answer close has not recorded. A deferred item is shown already, so it is never bumped. The refusal comes once,
because the bumped item is then waiting and has the line itself.

The hook is silent while the agent answers a Stop hook, as the Stop-hook silence rule's module requires, in an
agent-session no user attends, during an emergency stop, while the walk is paused, and when no single approval-walk
is open.

ON A FAULT, such as input that is not JSON or a walk-document whose items cannot be placed, the hook prints one line
naming it on stderr and exits 1: Claude Code records a Stop hook's exit 1 as a non-blocking error and still ends the
turn.

Tool-messages-to-agent follow
docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKOUT = HERE.parents[2]
WALK_MINUTES_CHECKOUT_LOOKUP_FILE = (HERE / "walk-me-through-top-directory-of-git-checkout-holding-walk-minutes-file-lookup-common.py")
CHECK_PROGRAM_FILE = HERE / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py"
STOP_HOOKS_STAY_SILENT_RULE_FILE = (CHECKOUT / "nn-systems" / "general-tools"
                                    / "claude-code-stop-hooks-stay-silent-while-agent-answers-a-stop-hook-rule-common.py")
ATTENDANCE_CHECK_FILE = CHECKOUT / "nn-systems" / "general-tools" / "agent-session-unattended-by-user-check-common.py"
EMERGENCY_STOP_READER_FILE = HERE.parent / "emergency-stop" / "emergency-stop-file-in-force-read-common.py"

APPROVAL_WALK_BLOCKING_ITEM_SHOWN_NEXT_REFUSAL_MESSAGE = (
    "[rule walk-me-through-approval-walk-blocking-item-shown-next] This hook refused to end the turn on purpose: an "
    "item of the approval-walk whose minutes are {minutes} was not yet shown, and its "
    "`#approval_walk_item_blocks_work` line says its question stops work until the user answers it: {stopped}. The "
    "hook bumped it to be shown next, so that the stopped work does not wait while the user discusses the item that "
    "was waiting.\n"
    "{bumped}\n"
    "Show the user the bumped item now, in this turn, as the walk-me-through skill shows an item, ending your message "
    "with the bumped item's closing line.")


def load_module(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def run(stdin_text, environment):
    """Return the text to print, or None."""
    payload = json.loads(stdin_text)
    rule = load_module("claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule_common",
                       STOP_HOOKS_STAY_SILENT_RULE_FILE)
    if rule.stop_hook_stays_silent_while_agent_answers_a_stop_hook(payload):
        return None
    if load_module("agent_session_unattended_by_user_check_common",
                   ATTENDANCE_CHECK_FILE).agent_session_unattended_by_user(environment):
        return None
    emergency_stop = load_module("emergency_stop_file_in_force_read_common", EMERGENCY_STOP_READER_FILE)
    stop_state = emergency_stop.emergency_stop_file_state_read(emergency_stop.emergency_stop_folder(environment))
    if isinstance(stop_state, (emergency_stop.InForce, emergency_stop.Unreadable)):
        return None
    if not payload.get("cwd"):
        return None
    # Before the check program, which the Mac's Python 3.9 cannot compile, so a checkout with no walk-minutes never
    # loads it.
    top = load_module("walk_me_through_top_directory_of_git_checkout_holding_walk_minutes_file_lookup_common",
                      WALK_MINUTES_CHECKOUT_LOOKUP_FILE).top_directory_of_git_checkout_holding_walk_minutes_file_or_none(
                          Path(payload["cwd"]))
    if top is None:
        return None
    check = load_module("walk_me_through_answer_added_texts_cold_read_fast_read_check_and_close", CHECK_PROGRAM_FILE)
    walk_finder = check.load_walk_finder()
    parser = walk_finder.markdown_parser()
    try:
        walk = walk_finder.open_walk(top / walk_finder.WALK_DIRECTORY, parser)
    except walk_finder.MoreThanOneUnclosedApprovalWalk:
        return None
    if walk is None:
        return None
    minutes, value = walk[0], walk[1]
    bumped = check.approval_walk_oldest_unshown_blocking_item_bumped_next_or_none(walk_finder, top, minutes, value,
                                                                                 parser)
    if bumped is None:
        return None
    stopped, lines = bumped
    return json.dumps({"decision": "block", "reason": APPROVAL_WALK_BLOCKING_ITEM_SHOWN_NEXT_REFUSAL_MESSAGE.format(
        minutes=minutes, stopped=stopped, bumped=lines)}, ensure_ascii=False)


def main():
    try:
        output = run(sys.stdin.read(), os.environ)
    except Exception as error:
        print(f"walk-me-through-approval-walk-blocking-item-shown-next-turn-end-refusal-stop-hook: the hook failed, so "
              f"it did not look for an unshown approval-walk item that blocks work, and the turn ends as usual: "
              f"{error!r}. Nothing needs redoing: the hook looks again at your next turn's end.", file=sys.stderr)
        return 1
    if output is not None:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
