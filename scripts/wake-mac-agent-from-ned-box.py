#!/usr/bin/env python3
"""Wake an NN agent that runs on the user's Mac, so it reads the scratchpad.

Usage, on ned-box: scripts/wake-mac-agent-from-ned-box.py <agent>

where <agent> is agy or nn-leader. The Mac rewrites that agent's wake file,
~/.local/state/nn-agents/wake/<agent>, with the time; the agent's session waits
on the file and reads the scratchpad when it changes. NN's resume daemon runs
this when a scratchpad entry names a Mac agent.

The request goes over ssh as open-mac-window-from-ned-box.py's do, with the
same key, to the Mac's forced command
scripts/mac-request-from-ned-box-forced-command.py. This program checks the
request with that same function first, so a request the Mac would refuse is
refused here, with the same reason, before any connection is made.

Exit status: 0 woken; 2 refused or bad usage; 1 not woken (the Mac could not
be reached, timed out, or could not write the file).
"""

import importlib.util
import sys
from pathlib import Path

PROGRAM = "wake-mac-agent-from-ned-box"
SENDER_PATH = Path(__file__).with_name("open-mac-window-from-ned-box.py")


def load_sender_module():
    specification = importlib.util.spec_from_file_location("open_mac_window_from_ned_box", SENDER_PATH)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def main(arguments):
    if arguments in (["--help"], ["-h"]):
        print(__doc__)
        return 0
    sender = load_sender_module()
    forced_command = sender.load_forced_command_module()
    if len(arguments) != 1:
        print(f"usage: {PROGRAM} <agent>, naming one of {', '.join(forced_command.WAKE_AGENT_NAMES)}", file=sys.stderr)
        return sender.EXIT_USAGE_OR_REFUSED
    request = f"{forced_command.WAKE_VERB} {arguments[0]}"
    try:
        forced_command.wake_agent_name(request)
    except forced_command.RequestRefused as refusal:
        print(f"{PROGRAM}: no request was sent, because {refusal}.", file=sys.stderr)
        return sender.EXIT_USAGE_OR_REFUSED
    return sender.send_request_to_mac(
        request, forced_command, program=PROGRAM, not_done=f"{arguments[0]} was not woken",
        fallback=f"that {arguments[0]} must be told by hand to read the scratchpad",
        may_not_have_happened=f"{arguments[0]} may not have been woken",
        timeout_fallback=f"that {arguments[0]} may need to be told by hand to read the scratchpad")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
