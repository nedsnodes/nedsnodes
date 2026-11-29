#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/claude-code-hook-rule-firing-relevance-rating-request-to-agent-once-per-rule-per-agent-session-hook.py.

Each case writes a transcript in a scratch directory and drives the hook's main() with a hook input
naming it.

Run: python3 nn-systems/general-tools/tests/claude-code-hook-rule-firing-relevance-rating-request-to-agent-once-per-rule-per-agent-session-hook-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

HOOK_SCRIPT = (Path(__file__).resolve().parents[1]
               / "claude-code-hook-rule-firing-relevance-rating-request-to-agent-once-per-rule-per-agent-session-hook.py")
_spec = importlib.util.spec_from_file_location(
    "claude_code_hook_rule_firing_relevance_rating_request_to_agent_once_per_rule_per_agent_session_hook", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)
weekly = hook.weekly_hook_rule_report_program_load()

OWN = hook.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID
TAG = "[" + "rule "

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def context_record(text):
    return {"type": "attachment", "attachment": {"type": "hook_additional_context", "content": [text]}}


def refusal_record(text):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "content": "PreToolUse:Bash hook error: " + text}]}}


def assistant_record(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def question(rule_id):
    return hook.HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.format(rule_tag=f"{TAG}{rule_id}]", rule_id=rule_id)


def write_transcript(path, records, extra_lines=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record, separators=(",", ":")) + "\n" for record in records)
                    + "".join(line + "\n" for line in extra_lines))
    return path


def run(stdin_text):
    out, real_stdin = io.StringIO(), sys.stdin
    sys.stdin = io.StringIO(stdin_text)
    try:
        with contextlib.redirect_stdout(out):
            code = hook.main()
    finally:
        sys.stdin = real_stdin
    return code, out.getvalue()


def context_of(output):
    return json.loads(output)["hookSpecificOutput"]["additionalContext"] if output.strip() else None


with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch)
    session = scratch / "session.jsonl"

    # Fired rules are asked about in one message, in first-firing order; the hook's own rule is skipped.
    write_transcript(session, [
        context_record(f"{TAG}alpha-rule] first message"),
        refusal_record(f"{TAG}beta-rule] refused"),
        context_record(f"{TAG}alpha-rule] again"),
        context_record(f"{TAG}{OWN}] the hook's own message"),
    ])
    code, output = run(json.dumps({"hook_event_name": "PostToolUse", "transcript_path": str(session)}))
    text = context_of(output)
    check("exit code is 0", code == 0, code)
    check("the message opens with the hook's own rule ID",
          text and text.startswith(f"{TAG}{OWN}] ") and text.startswith(hook.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_OPENING_LINE),
          text)
    check("each fired rule gets its question line, in first-firing order, and the own rule none",
          text and text.splitlines()[1:3] == [question("alpha-rule"), question("beta-rule")]
          and question(OWN) not in text, text)
    check("the question line is the approved wording",
          question("alpha-rule") == "Rate `" + TAG + "alpha-rule]` in your reply, on a line of its own, with "
          "`#hint_relevant# alpha-rule: <reason>` or `#hint_not_relevant# alpha-rule: <reason>`", question("alpha-rule"))
    check("a refusal that reached the agent as a hook error counts as a firing", text and question("beta-rule") in text, text)
    check("the reason instruction ends the message",
          text and text.splitlines()[-1] == hook.HOOK_RULE_FIRING_RELEVANCE_RATING_REASON_INSTRUCTION, text)

    # The hook's own message, recorded as hook text, marks its rules as asked.
    write_transcript(session, [
        context_record(f"{TAG}alpha-rule] first message"),
        context_record(text),
        context_record(f"{TAG}alpha-rule] fired again after the question"),
        context_record(f"{TAG}gamma-rule] new"),
    ])
    code, output = run(json.dumps({"hook_event_name": "UserPromptSubmit", "transcript_path": str(session)}))
    second = context_of(output)
    check("a rule already asked about is not asked again; a newly fired one is",
          second and question("gamma-rule") in second and "alpha-rule" not in second and "beta-rule" not in second, second)
    check("the output names the hook input's event", json.loads(output)["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit", output)
    check("the hook's own message is not counted as a firing of the rules it asks about",
          weekly.firing_rule_ids_in_hook_text(text) == [OWN], weekly.firing_rule_ids_in_hook_text(text))

    write_transcript(session, [context_record(f"{TAG}alpha-rule] x"), context_record(question("alpha-rule"))])
    check("nothing is printed when every fired rule was asked about",
          run(json.dumps({"transcript_path": str(session)}))[1] == "")

    # Only an ID opening a line of a hook's text counts.
    write_transcript(session, [
        context_record(f"a diff that quotes {TAG}quoted-rule] inside a line"),
        assistant_record(f"{TAG}agent-wrote-rule] in its own text"),
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": f"{TAG}tool-output-rule] read from a file"}]}},
    ], extra_lines=["not json " + TAG + "broken-rule] x"])
    check("an ID inside a line, in agent text, in tool output or on a line that is not JSON is not a firing",
          run(json.dumps({"transcript_path": str(session)}))[1] == "")

    empty = write_transcript(scratch / "empty.jsonl", [])
    check("an empty transcript asks nothing", run(json.dumps({"transcript_path": str(empty)}))[1] == "")

    # A subagent's own transcript is read, not the agent-session's.
    write_transcript(session, [context_record(f"{TAG}session-only-rule] x")])
    write_transcript(scratch / "session" / "subagents" / "agent-abc123.jsonl", [context_record(f"{TAG}subagent-rule] x")])
    sub = context_of(run(json.dumps({"transcript_path": str(session), "agent_id": "abc123"}))[1])
    check("a subagent is asked about its own transcript's rules",
          sub and question("subagent-rule") in sub and "session-only-rule" not in sub, sub)

    # Each failure gives the notice, which carries no rule ID, and exits 0.
    def notice_case(case_name, stdin_text, expected_words):
        code, output = run(stdin_text)
        notice = context_of(output)
        check(case_name, code == 0 and notice and notice.startswith(
            "claude-code-hook-rule-firing-relevance-rating-request-to-agent-once-per-rule-per-agent-session-hook: could not find")
              and expected_words in notice and TAG not in notice, output)

    notice_case("input that is not JSON gives the notice", "{not json", "Expecting")
    notice_case("input that is not a JSON object gives the notice", "[1]", "not a JSON object")
    notice_case("input with no transcript_path gives the notice", json.dumps({"hook_event_name": "PostToolUse"}), "no transcript_path")
    notice_case("a transcript that cannot be read gives the notice",
                json.dumps({"transcript_path": str(scratch / "missing.jsonl")}), "could not be read")
    notice_case("a subagent transcript that does not exist gives the notice",
                json.dumps({"transcript_path": str(session), "agent_id": "nosuch"}), "agent-nosuch.jsonl")
    real_path = hook.WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH
    broken = scratch / "broken-weekly.py"
    broken.write_text("raise RuntimeError('broken on purpose')\n")
    hook.WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH = broken
    try:
        notice_case("the weekly program failing to load gives the notice",
                    json.dumps({"transcript_path": str(session)}), "broken on purpose")
    finally:
        hook.WEEKLY_HOOK_RULE_REPORT_PROGRAM_PATH = real_path

# The weekly program's own parsing, once it has one, must find the question and the rating it asks for.
if hasattr(weekly, "HOOK_RULE_HINT_RATING_QUESTION_ASKED_RULE_ID_PATTERN"):
    check("the weekly program finds the hook's question",
          weekly.HOOK_RULE_HINT_RATING_QUESTION_ASKED_RULE_ID_PATTERN.findall(question("alpha-rule")) == ["alpha-rule"],
          question("alpha-rule"))
if hasattr(weekly, "hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record"):
    check("the weekly program reads the rating line the question asks for",
          weekly.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(
              assistant_record("Done.\n#hint_not_relevant# alpha-rule: already knew")) == [("alpha-rule", False, "already knew")])

print()
if failures:
    print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("all cases passed")
