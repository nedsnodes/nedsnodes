#!/usr/bin/env python3
"""The reminder-cooldown: whether a reminder or hint that would fire now is shown to the agent-session, or held back,
and the reply that stops it for the rest of the agent-session.

A program whose reminder would fire calls

    decision = reminder_cooldown_show_or_hold_back(rule_id, agent_session_key, transcript_path)

and shows the reminder only when decision.outcome is SHOWN, ending it with the lines
reminder_cooldown_knew_or_useless_reply_command_lines_build(rule_id, agent_session_key, for_subagent) returns. They
tell the agent to run
nn-systems/general-tools/reminder-cooldown-knew-or-useless-reply-stops-reminder-for-agent-session.py with `knew`
(I already knew this) or `useless` (this reminder did not help), which calls
reminder_cooldown_knew_or_useless_reply_save_for_agent_session_and_log.

THE HOOK RULE ID names the reminder: the `<id>` of the `[rule <id>]` its message opens with. Every reminder on the
reminder-cooldown has an entry in REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID, the one place its reminder-cooldown is
set; an ID the table lacks raises ValueError.

THE AGENT-SESSION KEY names whose reminder-cooldown it is: the hook payload's session_id for an agent-session, and
`<session_id>-<agent_id>` for a subagent, so each subagent has its own. The transcript is that agent-session's own:
transcript_path for an agent-session, agent_transcript_path for a subagent.

THE DECISION. The tokens an agent-session has used are its newest assistant message's context plus the tokens its
compactions dropped, counted as scripts/handoff-context-threshold-hook.py counts them; a transcript with no assistant
message yet counts 0. Never shown: SHOWN. Shown, and the agent replied since: HELD_BACK_BY_REPLY. Shown, and the
tokens used since the showing are fewer than the reminder-cooldown: HELD_BACK_BY_REMINDER_COOLDOWN. Otherwise SHOWN.
Each SHOWN records the tokens used, from which the next reminder-cooldown counts.

THE STATE is two JSON files per reminder and agent-session key, under
~/.local/state/claude/reminder-cooldown/<hook rule ID>/, or the directory NEDSNODES_REMINDER_COOLDOWN_STATE_DIRECTORY
names: <key>.json, {"shown_at_tokens": <int>}, which only the decision writes, and <key>+reply.json,
{"reply": "knew" or "useless"}, which only the reply writes. Each file has one writer, so a reply saved while a
decision runs is never written over. Each is replaced by a rename, so no reader sees half a file.

THE EVENTS. Each showing, each trigger held back and each reply is one JSON line, whose `event` is "shown",
"held_back" or "reply", in this machine's reminder-cooldown-showings-held-back-triggers-and-replies.jsonl. On
ned-box it is in the log-store's
/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/ned-box/reminder-cooldown-events/. Elsewhere it is in
~/.local/state/claude/reminder-cooldown-events/, because a hook must not wait on ssh, and
scripts/transcript-mirror-to-log-store.py copies it to the log-store's
agent-session-files-by-machine/mac/reminder-cooldown-events/. NEDSNODES_REMINDER_COOLDOWN_EVENTS_FILE overrides the
file. nn-systems/general-tools/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py counts them.

FAILURES. An events line that cannot be written does not stop the decision or the reply: the function returns why, as
events_log_failure, for the caller to report. A state file that cannot be read or written, or a transcript whose
tokens cannot be counted, raises, and the caller reports it.
"""
import importlib.util
import json
import os
import re
import shlex
import socket
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple, Optional

DEFAULT_REMINDER_COOLDOWN_TOKENS = 100_000
REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID = {
    "absence-claim-run-locator-before-saying-missing": DEFAULT_REMINDER_COOLDOWN_TOKENS,
}

SHOWN = "shown"
HELD_BACK_BY_REMINDER_COOLDOWN = "held_back_by_reminder_cooldown"
HELD_BACK_BY_REPLY = "held_back_by_reply"
REPLY_ANSWERS = ("knew", "useless")

LOG_STORE_HOSTNAME = "ned-box"
REMINDER_COOLDOWN_EVENTS_DIRECTORY_NAME = "reminder-cooldown-events"
REMINDER_COOLDOWN_SHOWINGS_HELD_BACK_TRIGGERS_AND_REPLIES_FILE_NAME = (
    "reminder-cooldown-showings-held-back-triggers-and-replies.jsonl")
REMINDER_COOLDOWN_EVENTS_DIRECTORY_UNDER_HOME_ON_A_MACHINE_WITHOUT_THE_LOG_STORE = (
    Path(".local") / "state" / "claude" / REMINDER_COOLDOWN_EVENTS_DIRECTORY_NAME)
LOG_STORE_AGENT_SESSION_FILES_BY_MACHINE_DIRECTORY = Path(
    "/home/nedlern/nedsnodes-logs/agent-session-files-by-machine")
REMINDER_COOLDOWN_EVENTS_FILES_IN_LOG_STORE = tuple(
    LOG_STORE_AGENT_SESSION_FILES_BY_MACHINE_DIRECTORY / machine / REMINDER_COOLDOWN_EVENTS_DIRECTORY_NAME
    / REMINDER_COOLDOWN_SHOWINGS_HELD_BACK_TRIGGERS_AND_REPLIES_FILE_NAME for machine in ("ned-box", "mac"))
EVENTS_FILE_ENVIRONMENT_VARIABLE = "NEDSNODES_REMINDER_COOLDOWN_EVENTS_FILE"
STATE_DIRECTORY_UNDER_HOME = Path(".local") / "state" / "claude" / "reminder-cooldown"
STATE_DIRECTORY_ENVIRONMENT_VARIABLE = "NEDSNODES_REMINDER_COOLDOWN_STATE_DIRECTORY"
REPLY_PROGRAM = Path(__file__).resolve().with_name(
    "reminder-cooldown-knew-or-useless-reply-stops-reminder-for-agent-session.py")


class ReminderCooldownDecision(NamedTuple):
    outcome: str
    events_log_failure: Optional[str]


def reminder_cooldown_tokens(rule_id):
    if rule_id not in REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID:
        raise ValueError(
            f"{rule_id!r} is not a reminder on the reminder-cooldown; the hook rule IDs are "
            f"{', '.join(sorted(REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID))}")
    return REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID[rule_id]


_handoff_context_threshold_hook = None


def context_used_plus_compaction_dropped_tokens_from_transcript(transcript_path):
    """Return the tokens the agent-session whose transcript this is has used, counting those its compactions dropped."""
    global _handoff_context_threshold_hook
    # Loaded on first use: programs that read only this module's constants, such as the transcript mirror, skip it.
    if _handoff_context_threshold_hook is None:
        specification = importlib.util.spec_from_file_location(
            "handoff_context_threshold_hook",
            Path(__file__).resolve().parents[2] / "scripts" / "handoff-context-threshold-hook.py")
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        _handoff_context_threshold_hook = module
    hook = _handoff_context_threshold_hook
    reading = hook.context_used_tokens_window_and_model_from_transcript(str(transcript_path))
    used = reading[0] if reading else 0
    return used + hook.compaction_dropped_tokens_from_transcript(str(transcript_path))


def this_machine_is_the_log_store_host():
    return socket.gethostname().split(".")[0] == LOG_STORE_HOSTNAME


def reminder_cooldown_events_file(environment=None, home=None):
    environment = os.environ if environment is None else environment
    override = environment.get(EVENTS_FILE_ENVIRONMENT_VARIABLE)
    if override:
        return Path(override)
    if this_machine_is_the_log_store_host():
        return REMINDER_COOLDOWN_EVENTS_FILES_IN_LOG_STORE[0]
    return ((home or Path.home()) / REMINDER_COOLDOWN_EVENTS_DIRECTORY_UNDER_HOME_ON_A_MACHINE_WITHOUT_THE_LOG_STORE
            / REMINDER_COOLDOWN_SHOWINGS_HELD_BACK_TRIGGERS_AND_REPLIES_FILE_NAME)


def _state_file(rule_id, agent_session_key, environment, home, suffix=".json"):
    override = environment.get(STATE_DIRECTORY_ENVIRONMENT_VARIABLE)
    directory = Path(override) if override else (home or Path.home()) / STATE_DIRECTORY_UNDER_HOME
    safe_key = re.sub(r"[^A-Za-z0-9_.-]", "_", agent_session_key)[:200] or "unknown-session"
    return directory / rule_id / f"{safe_key}{suffix}"


def _reply_file(rule_id, agent_session_key, environment, home):
    # "+" is never in a cleaned key, so no key's state file can be another key's reply file.
    return _state_file(rule_id, agent_session_key, environment, home, suffix="+reply.json")


def _state_read(path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    state = json.loads(text)
    if not isinstance(state, dict):
        raise ValueError(f"the reminder-cooldown state file {path} holds JSON that is not an object")
    return state


def _state_write(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".being-written")
    temporary.write_text(json.dumps(state) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _event_append(environment, home, entry):
    """Append entry to this machine's events file; return None, or why it could not be written."""
    path = reminder_cooldown_events_file(environment, home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as events:
            events.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as error:
        return f"the reminder-cooldown event was not written to {path}: {type(error).__name__}: {error}"
    return None


def reminder_cooldown_show_or_hold_back(rule_id, agent_session_key, transcript_path, now=None,
                                        environment=None, home=None):
    """Decide whether the reminder is shown now; record a showing, and log the decision as an event."""
    environment = os.environ if environment is None else environment
    cooldown = reminder_cooldown_tokens(rule_id)
    now = now or datetime.now(timezone.utc)
    tokens_used = context_used_plus_compaction_dropped_tokens_from_transcript(transcript_path)
    state_file = _state_file(rule_id, agent_session_key, environment, home)
    state = _state_read(state_file)
    replied = state is not None and _state_read(_reply_file(rule_id, agent_session_key, environment, home))
    entry = {"time": now.isoformat(), "rule_id": rule_id, "agent_session_key": agent_session_key,
             "tokens_used": tokens_used, "reminder_cooldown_tokens": cooldown}
    if state is None or (not replied and tokens_used - state["shown_at_tokens"] >= cooldown):
        _state_write(state_file, {"shown_at_tokens": tokens_used})
        outcome = SHOWN
        entry["event"] = "shown"
    else:
        outcome = HELD_BACK_BY_REPLY if replied else HELD_BACK_BY_REMINDER_COOLDOWN
        entry.update({"event": "held_back", "held_back_by": "reply" if replied else "reminder_cooldown",
                      "tokens_since_shown": tokens_used - state["shown_at_tokens"]})
    return ReminderCooldownDecision(outcome, _event_append(environment, home, entry))


def reminder_cooldown_knew_or_useless_reply_command_lines_build(rule_id, agent_session_key, for_subagent):
    """The lines a shown reminder ends with: the reply command, and what it and the reminder-cooldown do."""
    holder = "subagent" if for_subagent else "agent-session"
    def command(answer):
        return (f"python3 {shlex.quote(str(REPLY_PROGRAM))} {answer} --rule-id {rule_id} "
                f"--agent-session {shlex.quote(agent_session_key)}")
    lines = (f"\nIf you already knew this, run: {command('knew')}\n"
             f"If this reminder did not help, run: {command('useless')}\n"
             f"Either answer stops this reminder for the rest of this {holder}. Without one, it can come again once "
             f"this {holder} has used {reminder_cooldown_tokens(rule_id):,} more tokens.")
    if for_subagent:
        lines += "\nRun the command, if you do, before you end with your whole report again."
    return lines


def reminder_cooldown_knew_or_useless_reply_save_for_agent_session_and_log(rule_id, agent_session_key, answer, now=None,
                                                                          environment=None, home=None):
    """Record the agent's answer, which stops the reminder for the rest of the agent-session; return
    events_log_failure. Raises ValueError for an unknown reminder or answer, or a key never shown this reminder."""
    environment = os.environ if environment is None else environment
    reminder_cooldown_tokens(rule_id)
    if answer not in REPLY_ANSWERS:
        raise ValueError(f"the answer {answer!r} is neither of {' nor '.join(REPLY_ANSWERS)}")
    if _state_read(_state_file(rule_id, agent_session_key, environment, home)) is None:
        raise ValueError(
            f"the reminder {rule_id} was never shown to the agent-session key {agent_session_key!r}, so there is "
            f"nothing to answer; copy the command from the reminder's last lines exactly")
    _state_write(_reply_file(rule_id, agent_session_key, environment, home), {"reply": answer})
    now = now or datetime.now(timezone.utc)
    return _event_append(environment, home, {
        "time": now.isoformat(), "rule_id": rule_id, "agent_session_key": agent_session_key,
        "event": "reply", "answer": answer})
