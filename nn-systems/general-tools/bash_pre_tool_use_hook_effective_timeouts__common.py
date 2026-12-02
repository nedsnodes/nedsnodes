"""The timeout each PreToolUse hook that runs on a Bash call really has, as .claude/settings.json and the Bash guard
hooks dispatcher's guard list set it.

Claude Code kills the dispatcher at the dispatcher's own registered timeout, so a guard it runs has the shorter of
that timeout and the guard's own. The dispatcher's reader returns each guard's own timeout; this module caps it.
"""

import importlib.util
from pathlib import Path

BASH_GUARD_HOOKS_DISPATCHER_FILE = (Path(__file__).resolve().parents[2] / ".claude" / "guard-hooks"
                                    / "bash-guard-hooks-dispatcher.py")


def _bash_guard_hooks_dispatcher():
    specification = importlib.util.spec_from_file_location(
        "bash_guard_hooks_dispatcher", BASH_GUARD_HOOKS_DISPATCHER_FILE)
    dispatcher = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(dispatcher)
    return dispatcher


def bash_pre_tool_use_hook_effective_timeouts_read_from_settings_returning_path_and_timeout_pairs(settings, repository_root):
    """Return [(repository path, timeout seconds or None)] for each PreToolUse hook the parsed settings run on a
    Bash call, in order, as this checkout's dispatcher reads them with repository_root's guard list, with each
    guard the dispatcher runs given the shorter of its own timeout and the dispatcher's; a guard under a
    dispatcher registered without a timeout gets None, which callers count as a missing timeout."""
    dispatcher = _bash_guard_hooks_dispatcher()
    read = dispatcher.bash_pre_tool_use_hook_path_and_timeout_pairs_read_from_settings_with_each_dispatcher_guard_listed_in_its_place
    pairs = []
    # The reader is asked about one registered hook at a time, so each guard is known to come from the
    # dispatcher registration that ran it, and is capped by that registration's timeout.
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        for hook in entry.get("hooks", []):
            one_hook = {"hooks": {"PreToolUse": [dict(entry, hooks=[hook])]}}
            for path, timeout in read(one_hook, repository_root):
                if path != dispatcher.BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH and \
                        dispatcher.BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH in hook.get("command", ""):
                    dispatcher_timeout = hook.get("timeout")
                    timeout = min(timeout, dispatcher_timeout) if dispatcher_timeout else None
                pairs.append((path, timeout))
    return pairs
