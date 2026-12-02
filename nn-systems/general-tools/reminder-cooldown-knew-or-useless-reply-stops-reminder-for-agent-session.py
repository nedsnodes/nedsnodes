#!/usr/bin/env python3
"""Answer a reminder on the reminder-cooldown with `knew` (I already knew this) or `useless` (this reminder did not
help); either stops that reminder for the rest of the agent-session, or of the subagent, the key names.

    python3 <this file> {knew,useless} --rule-id <hook rule ID> --agent-session <agent-session key>

The reminder's last lines give the whole command, with its hook rule ID and agent-session key, as
nn-systems/general-tools/reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py builds them.
Run it on the machine whose hook showed the reminder, where the reminder-cooldown's state is.

Exit status: 0 when the answer was recorded, even if its event could not be logged, which it then says on stderr. 1
when the hook rule ID is not on the reminder-cooldown, the key was never shown that reminder, or the state cannot be
read or written: nothing is recorded, and the reminder may come again. 2 for arguments argparse refuses.
"""
import argparse
import importlib.util
import sys
from pathlib import Path

_specification = importlib.util.spec_from_file_location(
    "reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common",
    Path(__file__).resolve().with_name("reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py"))
reminder_cooldown = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(reminder_cooldown)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("answer", choices=reminder_cooldown.REPLY_ANSWERS)
    parser.add_argument("--rule-id", required=True)
    parser.add_argument("--agent-session", required=True)
    arguments = parser.parse_args(argv)
    try:
        failure = reminder_cooldown.reminder_cooldown_knew_or_useless_reply_save_for_agent_session_and_log(
            arguments.rule_id, arguments.agent_session, arguments.answer)
    except (ValueError, OSError) as error:
        reason = str(error) if isinstance(error, ValueError) else f"{type(error).__name__}: {error}"
        print(f"reminder-cooldown reply: REFUSED: nothing was recorded, because {reason}. The reminder may come "
              f"again; carry on with your work either way.", file=sys.stderr)
        return 1
    print(f"Recorded {arguments.answer!r}: the reminder {arguments.rule_id} is not shown again to the "
          f"agent-session or subagent {arguments.agent_session}. Carry on with your work.")
    if failure:
        print(f"reminder-cooldown reply: {failure}. The answer still stops the reminder; the weekly count will "
              f"miss it. Carry on with your work.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
