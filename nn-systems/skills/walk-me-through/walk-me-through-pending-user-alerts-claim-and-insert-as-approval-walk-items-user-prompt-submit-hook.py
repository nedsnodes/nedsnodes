#!/usr/bin/env python3
"""UserPromptSubmit hook, on ned-box only: on a prompt the user typed, claim the alerts programs wrote for him,
and add them to his approval-walk as items after the whole of the waiting item.

Wired as a UserPromptSubmit hook in .claude/settings.json. Off Linux, that is on the Mac, it exits 0 at once:
Mac agent-sessions take no alerts until a renaming test over /Volumes/nedhome says they can.

ONLY A PROMPT THE USER TYPED claims, so only an agent-session he can see claims. A headless `claude -p`
agent-session claims nothing: Claude Code sets CLAUDE_CODE_SESSION_ATTENDED to "0" for its hooks, even when it
inherited "1" from the agent-seat that started it, and a caller's headless child may also carry
NEDSNODES_SESSION_REINCARNATION_OWNED_BY_CALLER; either silences the hook, as
nn-systems/general-tools/agent_session_unattended_by_user_check__common.py decides. A missing CLAUDE_CODE_SESSION_ATTENDED does not. The transcript cannot
tell: on a session's first prompt Claude Code may not have written the prompt's record when this hook runs.
In an attended agent-session Claude Code also starts this hook for a background-task notice and for another
agent-session's message. The transcript's newest record carrying `turnOrigin` decides, `human` for his own, when
that record's text is the payload's prompt; Claude Code may not have written the prompt's record yet when this
hook runs, and the newest record is then the previous turn's, or there is none. Otherwise the prompt itself
decides: one that opens as NOT_TYPED_PROMPT_OPENINGS lists is not his. Before either, a prompt the handoff-supervisor
or crash recovery starts or resumes an agent-session with is not his, though Claude Code marks it `human`: the
speaker test in SPEAKER_TEST_FILE recognizes it by those programs' own constants.

ON A TYPED PROMPT the hook calls, from ALERTS_MODULE_FILE, user_alerts_claimed_delete_if_recorded_in_approval_walk_minutes_else_release_to_pending_after_30_minutes,
then user_alerts_claim_every_pending_for_agent_seat_by_rename_into_claimed, whose docstrings say what each moves.
The agent-seat it claims for is the one the handoff-supervisor names in the environment of the agent-session it
launched, which LAUNCHED_AGENT_SESSION_ENVIRONMENT_FILE reads only when the payload's session_id is that agent-session's;
a child agent-session started from its shell inherits the environment, and claims nothing, as does an agent-session
no handoff-supervisor launched. When it claimed nothing it prints nothing.
Otherwise it finds the open approval-walk of the checkout the payload's cwd names with WALK_FINDER_FILE, the
module the other walk-me-through hooks use, and its additionalContext tells the agent what it did or what to do:
- with an approval-walk open: the hook runs INSERT_PROGRAM with the claimed ids itself, so each alert becomes
  an item after the whole of the waiting item, and passes on what it printed; when it fails, its exit code and stderr,
  and the command to run again once its cause is fixed;
- with none open: to answer the prompt first, then open an approval-walk with the alerts as its only items and
  write each alert's `#user_alert <id>` line into its walk-minutes;
- when the walk files cannot be read, or more than one approval-walk is open or paused, which the walk finder
  raises as MoreThanOneUnclosedApprovalWalk naming each walk-minutes file: to run INSERT_PROGRAM if an
  approval-walk is open, and the no-walk steps otherwise, each under its condition, with the finder's error.

FAILURES. A payload that is not JSON: one line on stderr, exit 1. A failure claiming alerts: a systemMessage, which
Claude Code shows the user, says that alerts may be waiting unseen, since an alert is how a program reaches
him, and that an agent on ned-box should fix the cause; additionalContext tells the agent what failed and
that the user has been told. A transcript the hook cannot look up or read, or a record in it record_text cannot
read: the prompt's opening decides, as above, and additionalContext says so and what to do, its first line a
one-line summary when the claim's lines come before the full message, on every prompt whose transcript it reads, typed or not and alerts claimed or not, since no other hook reports
the error on every one. prompt_typed_by_user_and_transcript_read_error gives the short-answer hook the same decision and error.

Tool-messages-to-agent follow
docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
"""
import importlib.util
import json
import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKOUT = HERE.parents[2]
WALK_FINDER_FILE = HERE / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py"
INSERT_PROGRAM = HERE / "walk-me-through-user-alert-insert-as-unnumbered-item-after-waiting-item-and-record-in-walk-minutes.py"
ALERTS_MODULE_FILE = (CHECKOUT / "nn-systems" / "general-tools"
                      / "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py")
LAUNCHED_AGENT_SESSION_ENVIRONMENT_FILE = (CHECKOUT / "nn-systems" / "handoff"
                                           / "handoff_supervisor_launched_agent_session_environment_variable_names__common.py")
TRANSCRIPT_READER_FILE = CHECKOUT / "scripts" / "claude_code_session_transcript_records_read_backward__common.py"
SPEAKER_TEST_FILE = CHECKOUT / "scripts" / "search-user-messages-in-transcripts.py"
# At most half this hook's timeout in .claude/settings.json, so a stalled insert is reported, not killed with
# the hook after the alerts are claimed; a test checks.
INSERT_TIMEOUT_SECONDS = 5
USER_TURN_ORIGIN = "human"
ATTENDANCE_CHECK_FILE = CHECKOUT / "nn-systems" / "general-tools" / "agent_session_unattended_by_user_check__common.py"
# How Claude Code opens a background-task notice, another agent-session's message and a subagent's hand-back.
NOT_TYPED_PROMPT_OPENINGS = ("<task-notification>", "<cross-session-message", "<agent-message",
                             "Another Claude session sent a message", "A peer session sent a message")

CLAIMED_OPENING_LINE = ("[rule walk-me-through-pending-user-alerts-added-as-walk-items] The user-alerts hook claimed {count} alert(s) that programs on ned-box wrote for the user, "
                   "each a problem he has not yet seen:")
ALERT_LINE = "- {title} (alert {id}, file {path})"
INSERTED_LINES = (
    "The hook added these alerts to approval-walk {walk} as items placed after the whole of its waiting item: past "
    "that item's sub-steps and `#### Withdrawn version` sections, and before the next item below those sub-steps and sections, or at the end of the file when no item follows, by running "
    "{command}, which printed:",
    "{output}",
    "Do what those lines say, then act on the user's prompt.",
)
INSERT_FAILED_LINES = (
    "The hook tried to add these alerts to approval-walk {walk} as items placed after the whole of its waiting item: "
    "past that item's sub-steps and `#### Withdrawn version` sections, and before the next item below those sub-steps and sections, or at the end of the file when no item follows, but "
    "the program it ran failed, so no item was added. The program exited {code}, and printed: {error}",
    "Before you act on the user's prompt, fix the cause that message names, if you can, then run: {command}",
    "Then do what that command prints, and act on the user's prompt.",
    "If you cannot fix the cause now, act on the user's prompt: an alert no walk-minutes name is offered again "
    "on the user's first prompt, 30 minutes or more after this one, in the agent-session of the agent-seat the "
    "alert names, or of {seat_when_alert_names_none} when it names none.",
)
WALK_OPEN_LINES = (
    "Before you act on the user's prompt, add the alerts to approval-walk {walk} as items placed after the whole of "
    "its waiting item: past that item's sub-steps and `#### Withdrawn version` sections, and before the next item "
    "below those sub-steps and sections, or at the end of the file when no item follows, by running:",
    "  python3 {program} --cwd {cwd} {ids}",
    "That program adds each alert as an unnumbered `## <title>` item, as the walk-me-through skill's Re-planning "
    "section says, and writes each alert's `#user_alert <id>` line into the walk-minutes, which keeps the alert "
    "from being offered again. Then do what it prints, and act on the user's prompt.",
)
NO_WALK_LINES = (
    "No approval-walk is open in this checkout. First answer the user's prompt. Then open an approval-walk, as "
    "the walk-me-through skill says, whose items are these alerts alone, one each, its point the alert's title "
    "and its text from the alert's file.",
    "As soon as you create its walk-minutes, write these lines into them, one per alert; an alert that no "
    "walk-minutes name 30 minutes after this prompt is offered again on the user's next prompt in the "
    "agent-session of the agent-seat the alert names, or of {seat_when_alert_names_none} when it names none:",
)
USER_ALERT_LINE = "  #user_alert {id}"
WALK_UNKNOWN_LINE = ("The hook could not tell whether an approval-walk is open in this checkout, because reading "
                     "the walk files failed: {error}. Look yourself: the last `#next_to_present` line in each "
                     "docs/walk/*-minutes.md names its waiting item, and a value that opens with neither `none` "
                     "nor `closed` marks the approval-walk open.")
IF_WALK_OPEN = "If an approval-walk is open:"
IF_NO_WALK = "If no approval-walk is open:"
USER_ALERTS_CLAIM_FAILED_TOOL_MESSAGE_TO_AGENT_LINES = (
    "The user-alerts hook failed while claiming alerts, so an alert a program on ned-box wrote for the user may "
    "be waiting in {directory} where nobody sees it: {error}.",
    "The hook has shown the user this sentence, so do not repeat it: \"{user_sentence}\"",
)
USER_ALERTS_HOOK_TRANSCRIPT_READ_FAILED_TOOL_MESSAGE_TO_AGENT_LINES = (
    "The user-alerts hook {hook} could not read this agent-session's transcript {path}: {error}. So it judged by how the "
    "prompt opens whether the user typed it, counted it as {whose}, and {claim}. No other hook reports this "
    "error, so the hook repeats this message on every prompt until the cause is fixed.",
    "After you act on the user's prompt, {remedy}",
)
# Leads a context whose claim lines would push the full message past Claude Code's 2,000-character preview.
USER_ALERTS_HOOK_TRANSCRIPT_READ_FAILED_TOOL_MESSAGE_TO_AGENT_SUMMARY_LINE = (
    "The user-alerts hook {hook} could not read this agent-session's transcript {path} ({error}), so it judged from "
    "how the prompt opens that the user typed it, and {claim}. What the read error means and what to do come last, "
    "after those lines.")
SUMMARY_CLAIM_DONE = "claimed his pending user-alerts anyway; the lines below name them"
SUMMARY_CLAIM_FAILED = "tried to claim his pending user-alerts, but that failed, as the lines below say"
TRANSCRIPT_READ_FAILED_REMEDIES = (  # first match wins, so OSError, the widest, comes last
    (PermissionError, "run `ls -ld {quoted_directory} {quoted_path}`: if you may not enter the directory and it is "
                      "yours, run `chmod u+x {quoted_directory}`; if you may not read the file and it is yours, run "
                      "`chmod u+r {quoted_path}`; if the one that lacks the permission is not yours, tell the user: "
                      "\"{user_sentence}\""),
    (ValueError, "tell the user, because a record that is not valid UTF-8 or JSON means the transcript is damaged: "
                 "\"{user_sentence}\""),
    (AttributeError, "read the newest record in that transcript that carries `turnOrigin`. If other records in the "
                     "transcript have the same shape, Claude Code writes it, so change record_text in {hook} to "
                     "read it, on an nn-topic-branch with a test; otherwise the record is damaged, so tell the "
                     "user: \"{user_sentence}\""),
    (OSError, "run `ls -l {quoted_path}`; if the error's errno, such as EIO, names a disk fault, or the file is not "
              "yours, tell the user: \"{user_sentence}\""),
)
TRANSCRIPT_READ_FAILED_USER_SENTENCE = ("On ned-box, the hook that brings program alerts into your approval-walk could "
                                        "not read this agent-session's transcript ({error}), so it judged from how "
                                        "your prompt opens whether you typed it. No alert is lost: one it claimed "
                                        "that no approval-walk records is offered again after 30 minutes.")
CLAIM_FAILED_USER_SENTENCE = ("The hook that brings program alerts into your approval-walk failed on ned-box "
                              "({error}), so a program's alert may be waiting unseen in {directory}. An agent on ned-box "
                              "should fix the cause.")


def load_module(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def record_text(record):
    if "message" not in record:
        return None  # a metadata record, such as a system turn_duration record, which holds no text
    message = record["message"]
    if not isinstance(message, dict):
        raise AttributeError(f"a transcript record's message is a {type(message).__name__}, not an object")
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
        unreadable = next((text for text in texts if not isinstance(text, str)), "")
        if unreadable != "":
            raise AttributeError(f"a transcript record's text block holds {type(unreadable).__name__}, not a string")
        return "".join(texts)
    return None


def prompt_typed_by_user_and_transcript_read_error(payload):
    """(whether the user typed the prompt, the error reading the transcript or None)."""
    prompt = payload.get("prompt") or ""
    speaker_test = load_module("search_user_messages_in_transcripts", SPEAKER_TEST_FILE)
    if speaker_test.user_turn_text_is_compaction_summary_or_launch_prompt(prompt):
        return False, None
    by_opening = not prompt.lstrip().startswith(NOT_TYPED_PROMPT_OPENINGS)
    transcript = payload.get("transcript_path")
    if not transcript:
        return by_opening, None
    reader = load_module("claude_code_session_transcript_records_read_backward__common", TRANSCRIPT_READER_FILE)
    try:
        # os.stat, not Path.is_file(): on Python 3.14 is_file() returns False for a file in a directory it may not
        # enter, which would take a transcript the hook cannot look up as an absent one.
        try:
            mode = os.stat(Path(transcript).expanduser()).st_mode
        except FileNotFoundError:
            return by_opening, None
        if not stat.S_ISREG(mode):
            return by_opening, None
        for record in reader.records_newest_first(Path(transcript).expanduser()):
            if "turnOrigin" in record:
                if record_text(record) == prompt:
                    return record["turnOrigin"] == USER_TURN_ORIGIN, None
                break
    # AttributeError: a record record_text cannot read, such as a message that is not an object.
    except (OSError, ValueError, AttributeError) as error:
        return by_opening, error
    return by_opening, None


def open_walk_name(cwd):
    """The open approval-walk's name, or None when none is open in cwd's checkout."""
    walk_finder = load_module("walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common",
                              WALK_FINDER_FILE)
    top = walk_finder.checkout_top(Path(cwd))
    if top is None or not (top / walk_finder.WALK_DIRECTORY).is_dir():
        return None
    walk = walk_finder.open_walk(top / walk_finder.WALK_DIRECTORY, walk_finder.markdown_parser())
    return None if walk is None else walk[0].name[:-len(walk_finder.MINUTES_SUFFIX)]


def context_for(alerts, claimed_directory, cwd, seat_when_alert_names_none):
    lines = [CLAIMED_OPENING_LINE.format(count=len(alerts))]
    lines += [ALERT_LINE.format(title=alert.get("title"), id=alert.get("id"),
                                path=claimed_directory / f"{alert.get('id')}.json") for alert in alerts]
    ids = " ".join(str(alert.get("id")) for alert in alerts)
    no_walk_lines = [line.format(seat_when_alert_names_none=seat_when_alert_names_none) for line in NO_WALK_LINES]
    no_walk_lines += [USER_ALERT_LINE.format(id=alert.get("id")) for alert in alerts]

    def walk_lines(walk):
        return [line.format(program=INSERT_PROGRAM, cwd=cwd, ids=ids, walk=walk) for line in WALK_OPEN_LINES]
    try:
        walk = open_walk_name(cwd)
    except Exception as error:  # noqa: BLE001 - any failure reading the walk is reported with both branches
        return "\n".join(lines + [WALK_UNKNOWN_LINE.format(error=repr(error)), IF_WALK_OPEN]
                         + walk_lines("<its name>") + [IF_NO_WALK] + no_walk_lines)
    if walk is None:
        return "\n".join(lines + no_walk_lines)
    return "\n".join(lines + insert_lines(walk, cwd, [str(alert.get("id")) for alert in alerts],
                                          seat_when_alert_names_none))


def insert_lines(walk, cwd, alert_ids, seat_when_alert_names_none):
    """Run INSERT_PROGRAM on alert_ids, and say what it did or how it failed."""
    arguments = [sys.executable, str(INSERT_PROGRAM), "--cwd", str(cwd), *alert_ids]
    command = " ".join(shlex.quote(argument) for argument in ["python3", *arguments[1:]])
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, timeout=INSERT_TIMEOUT_SECONDS,
                                check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        code, error_text = "no code", repr(error)
    else:
        if result.returncode == 0:
            return [line.format(walk=walk, command=command, output=result.stdout.rstrip("\n"))
                    for line in INSERTED_LINES]
        code, error_text = result.returncode, (result.stderr or result.stdout).strip() or "nothing"
    return [line.format(walk=walk, code=code, error=error_text, command=command,
                        seat_when_alert_names_none=seat_when_alert_names_none) for line in INSERT_FAILED_LINES]


def headless(environment):
    return load_module("agent_session_unattended_by_user_check__common",
                       ATTENDANCE_CHECK_FILE).agent_session_unattended_by_user(environment)


def agent_seat_of_agent_session(environment, session_id):
    launched = load_module("handoff_supervisor_launched_agent_session_environment_variable_names__common",
                           LAUNCHED_AGENT_SESSION_ENVIRONMENT_FILE)
    return launched.handoff_supervisor_launched_agent_session_agent_seat_name_or_empty_for_another_session(environment, session_id) or None


def output_for(payload, environment, user_alerts=None):
    """Return the hook's output for the payload as a dict, or None."""
    if sys.platform != "linux" or headless(environment):
        return None
    typed, transcript_error = prompt_typed_by_user_and_transcript_read_error(payload)
    output = user_alerts_claim_then_hook_output_or_none(payload, environment, user_alerts) if typed else None
    if transcript_error is None:
        return output
    path = payload.get("transcript_path")
    claim = ("failed while claiming alerts, as the lines above say" if output and "systemMessage" in output
             else "claimed the alerts the lines above name" if output
             else "claimed no alert, since none was pending for this agent-seat" if typed else "claimed no alert")
    user_sentence = TRANSCRIPT_READ_FAILED_USER_SENTENCE.format(error=repr(transcript_error))
    remedy = next(text for kind, text in TRANSCRIPT_READ_FAILED_REMEDIES if isinstance(transcript_error, kind))
    remedy = remedy.format(quoted_path=shlex.quote(str(path)), quoted_directory=shlex.quote(str(Path(path).parent)),
                           user_sentence=user_sentence, hook=Path(__file__).resolve())
    hook = Path(__file__).resolve().relative_to(CHECKOUT)
    lines = [line.format(hook=hook, path=path, error=repr(transcript_error), whose="his" if typed else "not his", claim=claim,
                         remedy=remedy) for line in USER_ALERTS_HOOK_TRANSCRIPT_READ_FAILED_TOOL_MESSAGE_TO_AGENT_LINES]
    if output is None:
        return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(lines)}}
    specific = output["hookSpecificOutput"]
    summary = USER_ALERTS_HOOK_TRANSCRIPT_READ_FAILED_TOOL_MESSAGE_TO_AGENT_SUMMARY_LINE.format(
        hook=hook, path=path, error=repr(transcript_error),
        claim=SUMMARY_CLAIM_FAILED if "systemMessage" in output else SUMMARY_CLAIM_DONE)
    specific["additionalContext"] = "\n".join([summary, specific["additionalContext"]] + lines)
    return output


def user_alerts_claim_then_hook_output_or_none(payload, environment, user_alerts):
    """The output for a prompt the user typed: the claimed alerts' context, a failed claim's, or None."""
    user_alerts = user_alerts or load_module(
        "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common", ALERTS_MODULE_FILE)
    directory = user_alerts.user_alerts_directory()
    try:
        user_alerts.user_alerts_claimed_delete_if_recorded_in_approval_walk_minutes_else_release_to_pending_after_30_minutes()
        alerts = user_alerts.user_alerts_claim_every_pending_for_agent_seat_by_rename_into_claimed(
            agent_seat_of_agent_session(environment, payload.get("session_id")))
    except Exception as error:  # noqa: BLE001 - a failed claim must reach the user
        user_sentence = CLAIM_FAILED_USER_SENTENCE.format(directory=directory, error=repr(error))
        context = "\n".join(line.format(directory=directory, error=repr(error), user_sentence=user_sentence)
                            for line in USER_ALERTS_CLAIM_FAILED_TOOL_MESSAGE_TO_AGENT_LINES)
        return {"systemMessage": user_sentence,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}
    else:
        if not alerts:
            return None
        context = context_for(alerts, directory / "claimed", payload.get("cwd") or os.getcwd(),
                              user_alerts.USER_ALERT_AGENT_SEAT_WHEN_ALERT_NAMES_NONE)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}


def main():
    try:
        output = output_for(json.loads(sys.stdin.read()), os.environ)
    except Exception as error:  # noqa: BLE001
        print(f"walk-me-through-pending-user-alerts-claim-and-insert-as-approval-walk-items-user-prompt-submit-hook: the "
              f"hook failed, so no alert was claimed or offered on this prompt: {error!r}", file=sys.stderr)
        return 1
    if output is not None:
        print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
