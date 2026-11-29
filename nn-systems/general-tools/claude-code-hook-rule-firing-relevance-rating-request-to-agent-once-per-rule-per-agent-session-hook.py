#!/usr/bin/env python3
"""Ask the agent, once per rule per agent-session, to rate each hook rule's message it was given.

A UserPromptSubmit hook, and a PostToolUse hook on every tool. Each run reads the transcript of the
agent-session, or of the subagent the hook input's agent_id names, which Claude Code writes beside
the agent-session's as subagents/agent-<agent_id>.jsonl, since a subagent's hook messages are
recorded there and the hook input's transcript_path names the agent-session's. A rule fired when
its rule ID opens a line of text a hook handed the agent; a rule was asked about when a hook's text
holds the question line HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE for it.
Both are read as
nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py
reads them, with its own functions, since that program counts the firings, the questions and the
agent's ratings, and a question it did not find would leave the rating uncounted. For the rules that
fired and were not asked about, other than this hook's own rule, one message asks for all of them,
each rule's ID written out so the agent need not type it from memory.

Any failure, the input not a JSON object, no transcript_path, the transcript unreadable, or the
weekly program not loading, gives one notice that no rating was asked for this time; the act goes
on. A transcript line that is not JSON is skipped, as the weekly program skips it.
"""

import importlib.util
import json
import mmap
import os
import re
import sys
from pathlib import Path

HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID = "hook-rule-firing-relevance-rating-request-to-agent"
WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH = Path(__file__).resolve().with_name(
    "claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py")

HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_OPENING_LINE = (
    "[rule hook-rule-firing-relevance-rating-request-to-agent] In this agent-session, hooks gave you a message "
    "for each rule below, and no hook has yet asked you to rate it. A weekly report counts your ratings, "
    "so that a rule whose message seldom helps is found and reviewed. Rate each rule once, for all its "
    "messages so far.")
# {rule_tag} is the rule's ID as its message opens with it, in square brackets; written out whole here,
# it would read as a malformed rule ID to scripts/registered-hook-rule-messages-start-with-unique-rule-id-test.py.
HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE = (
    "Rate `{rule_tag}` in your reply, on a line of its own, with `#hint_relevant# {rule_id}: <reason>` or "
    "`#hint_not_relevant# {rule_id}: <reason>`")
HOOK_RULE_FIRING_RELEVANCE_RATING_REASON_INSTRUCTION = (
    "A message was relevant when it was of use to what you were doing. When it was of no use, say in its "
    "reason whether it was wrong or told you what you already knew.")
HOOK_RULE_FIRING_RELEVANCE_RATING_NOT_ASKED_NOTICE_TEMPLATE = (
    "claude-code-hook-rule-firing-relevance-rating-request-to-agent-once-per-rule-per-agent-session-hook: "
    "could not find which hook rules' messages to ask you to rate ({error}), so none was asked about this "
    "time. Carry on with your work; the hook tries again after your next tool call and at the user's next "
    "message.\n"
    "If this notice comes again each time, quote it to the user, or, in a subagent, to the agent that started "
    "you, since the hook then asks for no ratings.")

_QUESTION_TEXT_BEFORE_TAG, _QUESTION_TEXT_AFTER_TAG = \
    HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.split("{rule_tag}")


class RatingRequestCouldNotBeBuilt(Exception):
    pass


def weekly_hook_rule_report_program_load():
    specification = importlib.util.spec_from_file_location(
        "claude_code_registered_hook_rule_ids_in_both_machines_transcripts_weekly_count_and_never_seen_rules_report",
        WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def question_asked_rule_id_pattern(weekly):
    return re.compile(re.escape(_QUESTION_TEXT_BEFORE_TAG) + weekly.rule_ids.RULE_ID_PATTERN.pattern
                      + re.escape(_QUESTION_TEXT_AFTER_TAG.split("{rule_id}")[0]))


def agent_own_transcript_path(payload):
    transcript_path = payload.get("transcript_path")
    if not isinstance(transcript_path, str) or not transcript_path:
        raise RatingRequestCouldNotBeBuilt("the hook input names no transcript_path")
    agent_id = payload.get("agent_id")
    if not agent_id:
        return Path(transcript_path).expanduser()
    return Path(transcript_path).expanduser().with_suffix("") / "subagents" / f"agent-{agent_id}.jsonl"


def fired_and_asked_rule_ids_in_transcript(path, weekly):
    """(rule IDs that fired, in first-firing order; rule IDs asked about), as a hook's text in the
    transcript shows them; raise OSError when it cannot be read."""
    asked_pattern = question_asked_rule_id_pattern(weekly)
    fired, asked = {}, set()
    with open(path, "rb") as handle:
        if os.fstat(handle.fileno()).st_size == 0:
            return [], asked
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            if mapped.find(weekly.RULE_ID_BYTES) < 0:
                return [], asked
            lines = mapped[:].splitlines()
    for line in lines:
        if weekly.RULE_ID_BYTES not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        for hook_text in weekly.counted_texts(record):
            asked.update(asked_pattern.findall(hook_text))
            for rule_id in weekly.firing_rule_ids_in_hook_text(hook_text):
                fired.setdefault(rule_id, None)
    return list(fired), asked


def rating_request_text(rule_ids_to_ask):
    lines = [HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_OPENING_LINE]
    lines += [HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.format(
        rule_tag=f"[{'rule'} {rule_id}]", rule_id=rule_id) for rule_id in rule_ids_to_ask]
    lines.append(HOOK_RULE_FIRING_RELEVANCE_RATING_REASON_INSTRUCTION)
    return "\n".join(lines)


def text_to_agent(payload):
    """The message for the agent, or None when no rule awaits a question."""
    if not isinstance(payload, dict):
        raise RatingRequestCouldNotBeBuilt("the hook input is not a JSON object")
    path = agent_own_transcript_path(payload)
    try:
        weekly = weekly_hook_rule_report_program_load()
    except Exception as error:  # Any load failure must give the notice, not a crash at every tool call.
        raise RatingRequestCouldNotBeBuilt(
            f"{WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH} did not load: {type(error).__name__}: {error}") from error
    try:
        fired, asked = fired_and_asked_rule_ids_in_transcript(path, weekly)
    except OSError as error:
        raise RatingRequestCouldNotBeBuilt(f"the transcript {path} could not be read: {error}") from error
    to_ask = [rule_id for rule_id in fired
              if rule_id not in asked and rule_id != HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID]
    return rating_request_text(to_ask) if to_ask else None


def main():
    event_name = "PostToolUse"
    try:
        payload = json.loads(sys.stdin.read() or "null")
        if isinstance(payload, dict) and isinstance(payload.get("hook_event_name"), str):
            event_name = payload["hook_event_name"]
        text = text_to_agent(payload)
    except (ValueError, RatingRequestCouldNotBeBuilt) as error:
        text = HOOK_RULE_FIRING_RELEVANCE_RATING_NOT_ASKED_NOTICE_TEMPLATE.format(error=error)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
