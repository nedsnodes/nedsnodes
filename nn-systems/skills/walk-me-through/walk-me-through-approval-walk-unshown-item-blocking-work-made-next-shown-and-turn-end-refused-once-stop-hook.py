#!/usr/bin/env python3
"""Stop hook: at the end of each turn, make the oldest item of the open
approval-walk that is not yet shown and holds an `#approval_walk_item_blocks_work`
line the next item shown, and refuse once to end the turn, telling the agent to
show it now.

Wired as a Stop hook in .claude/settings.json. An agent-seat whose work is
stopped until the user answers a question adds the question to its
approval-walk under a line `#approval_walk_item_blocks_work [<agent-seat>: ]<what
is stopped>`, as the walk-me-through skill says. The bump itself is CHECK_PROGRAM's
`check --bump-oldest-unshown-item-blocking-work`, which picks the item, bumps it
and prints one output state first: BUMPED, NOTHING_TO_BUMP or HELD, as its
docstring says. This hook runs it and branches on that state; a BUMPED item is
numbered, so it is shown, and no later turn bumps it again.

EVERY TURN IS CHECKED, whatever started it: a blocking question usually arrives
in a turn another agent-seat's message started.

NOTHING IS BUMPED, and the hook is silent:
- while the agent answers a Stop hook (stop_hook_active set), as the Stop-hook
  silence rule's module requires;
- in an agent-session the user does not attend, as
  agent_session_unattended_by_user_check__common.py decides;
- during an emergency stop, while the emergency-stop file is in force or cannot
  be read, since no approval-walk item is shown then;
- when the cwd is not in a git checkout, no approval-walk is open, the open one
  is paused, more than one is open or paused, or its walk-document holds no
  `#approval_walk_item_blocks_work` at all, which spares the check program's run;
- while the user's letter for the item on screen is not yet recorded: a prompt
  he typed in this turn, at its start or while it ran, is a short answer that
  records something, as the short-answer hook's parsed_answer reads it (R, E, O,
  M and bump record nothing), and has no answer line of its own.
  Each prompt of the turn is matched to the `#user_message_copied` line the
  short-answer hook wrote when he typed it, and a letter counts as recorded
  only when a `the user answered` line in his words follows its own copied
  line, as letter_not_yet_recorded says;
  otherwise the bump waits for a later turn, since a letter taken for the
  blocking item would answer a question he has not seen. When the hook cannot
  tell, because the payload names no transcript that exists, a prompt's record
  has no time, or a prompt of a turn with a letter has no copied line of its
  own, it bumps nothing either;
- when the check program prints NOTHING_TO_BUMP or HELD.

When the check program prints HELD_BEHIND_ITEM_USER_PUT_NEXT_TELL_USER, the
blocking item waits behind an item the user put next: the hook refuses once,
telling the agent to give the user the line the check program printed. The
check program writes a walk-minutes line that first time, so later turns get
plain HELD.

OUTPUT: {"decision": "block", "reason": <message>} when the check program
prints BUMPED, the message naming the bumped item and what the check program
printed after its state line, so it stands alone whatever the other Stop hooks
read; or, the same block carrying its refusal, when the check program refuses,
exiting 1 with a message on stderr, so the agent can mend the walk-document,
as when an unshown item has no category line. ON A FAULT,
such as input that is not JSON, a transcript it cannot read, or a check program
that prints no output state, the hook prints one line naming it on stderr and
exits 1: Claude Code records a Stop hook's exit 1 as a non-blocking error and
still ends the turn."""
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WALK_FINDER_FILE = HERE / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py"
_walk_finder_spec = importlib.util.spec_from_file_location(
    "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common", WALK_FINDER_FILE)
walk_finder = importlib.util.module_from_spec(_walk_finder_spec)
_walk_finder_spec.loader.exec_module(walk_finder)
CHECK_PROGRAM = HERE / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py"
ANSWER_HOOK_FILE = HERE / "walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py"
REPLY_HOOK_FILE = HERE / "walk-me-through-agent-reply-to-user-not-ending-with-waiting-item-closing-line-refusal-stop-hook.py"
EMERGENCY_STOP_READER_FILE = HERE.parent / "emergency-stop" / "emergency_stop_file_in_force_read__common.py"
STOP_HOOKS_STAY_SILENT_RULE_FILE = (
    walk_finder.REPOSITORY_TOP / "nn-systems" / "general-tools"
    / "claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule__common.py")
ATTENDANCE_CHECK_FILE = (walk_finder.REPOSITORY_TOP / "nn-systems" / "general-tools"
                         / "agent_session_unattended_by_user_check__common.py")
BLOCKS_WORK_TAG = "#approval_walk_item_blocks_work"
# Codes the short-answer hook reads that record nothing in the walk-minutes.
CODES_RECORDING_NOTHING = ("R", "E", "O", "M")
CHECK_TIMEOUT_SECONDS = 50  # under the 60 seconds .claude/settings.json gives this hook
# The short-answer hook's copy of a prompt, in either form its writer gives.
COPIED_LINE = re.compile(r"^#user_message_copied#? (?:needs_no_outcome|\d+) "
                         r"(?P<time>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) .*?, in his words: (?P<words>.+)$")
# The copy is written as he submits, a second or less after the transcript's record of the prompt.
COPY_WRITTEN_AFTER_PROMPT_SLACK = datetime.timedelta(seconds=5)
STATE_BUMPED, STATE_NOTHING, STATE_HELD = "BUMPED", "NOTHING_TO_BUMP", "HELD"
STATE_HELD_TELL_USER = "HELD_BEHIND_ITEM_USER_PUT_NEXT_TELL_USER"

ITEM_BLOCKING_WORK_BUMPED_REASON = (
    "[rule walk-me-through-agent-turn-end-refused-once-to-show-approval-walk-item-blocking-work-next] approval-walk "
    "item blocking work: {bumped} of the open approval-walk {walk} holds an `" + BLOCKS_WORK_TAG + "` line, so an "
    "agent-seat's work is stopped until the user answers it, and the walk check program has made it the next item "
    "shown. It printed:\n{printed}\n"
    "Run the command it names now and do what that prints, then show {bumped} to the user in this reply and end "
    "the reply with {bumped}'s closing line, since it is now the waiting item.\n"
    "If your reply already showed another item, tell the user in one line that {bumped} comes first because it "
    "stops work, and that the other item comes right after it.")
ITEM_BLOCKING_WORK_HELD_BEHIND_PUT_NEXT_REASON = (
    "[rule walk-me-through-agent-turn-end-refused-once-to-tell-user-blocking-item-waits-behind-item-he-put-next] "
    "approval-walk item blocking work held back: an unshown item of the open approval-walk {walk} holds an `"
    + BLOCKS_WORK_TAG + "` line, but the waiting item is one the user put next, so the walk check program keeps "
    "it ahead and shows the blocking item right after it. The user is told once which work waits.\n"
    "Give the user this line, word for word, in this reply, then end the reply with the waiting item's closing "
    "line as usual:\n{line}")
CHECK_REFUSED_REASON = (
    "[rule walk-me-through-agent-turn-end-refused-once-to-show-approval-walk-item-blocking-work-next] approval-walk "
    "item blocking work: the walk check program could not look for an item that blocks work, so none was shown "
    "next. It said:\n{said}\n"
    "Do what it says, so that an item blocking work can be shown next; the check runs again when your next turn "
    "ends.")
HOOK_FAILED_LINE = (
    "walk-me-through-approval-walk-unshown-item-blocking-work-made-next-shown-and-turn-end-refused-once-stop-hook: "
    "the hook failed, so no approval-walk item that blocks work was looked for or shown next; the agent need not "
    "act: {error!r}")


def load_module(name, path):
    return walk_finder.load_module(name, path)


def typed_prompts(records):
    """(prompt text, record time as a UTC datetime or None) of each prompt the user typed in the transcript's last
    turn: the prompt that opened it, when he typed it, and each he typed while it ran."""
    reply_hook = load_module("walk_me_through_reply_hook_turn_helpers", REPLY_HOOK_FILE)
    start = reply_hook.turn_start(records)
    prompts = []
    if start is not None:
        record = records[start]
        origin = (record.get("origin") or {}).get("kind")
        if origin in (None, reply_hook.USER_TURN_ORIGIN) and record.get("turnOrigin") in (None, reply_hook.USER_TURN_ORIGIN):
            content = record.get("message", {}).get("content")
            text = content if isinstance(content, str) else "\n".join(
                block.get("text", "") for block in content or [] if isinstance(block, dict) and block.get("type") == "text")
            prompts.append((text, record.get("timestamp")))
    for record in records[(start or 0) + 1:]:
        if reply_hook.typed_while_working(record):
            prompts.append((record["attachment"].get("prompt") or "", record.get("timestamp")))
    return [(text, datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None)
            for text, stamp in prompts]


def records_something(answer):
    if answer is None:
        return False
    if answer["form"] == "numbered":
        return any(code not in CODES_RECORDING_NOTHING for _, code in answer["pairs"])
    return answer["code"] not in CODES_RECORDING_NOTHING


def letter_not_yet_recorded(records, minutes, parser):
    """Whether a short answer the user typed in this turn, one that records something, has no answer line of its own
    in the walk-minutes; True too when the hook cannot tell.

    Each prompt of the turn is paired with its own `#user_message_copied` line, which the short-answer hook wrote when
    he typed it: newest prompt with newest copied line, each pair in the same words, no copied line older than the
    turn's first prompt by more than COPY_WRITTEN_AFTER_PROMPT_SLACK. A letter is recorded once a `the user answered`
    line in its words follows its copied line; each answer line records one letter, the oldest still waiting, so a
    letter of an earlier turn, an unasked settlement or a line shown to the user never stands for this turn's."""
    answer_hook = load_module("walk_me_through_short_answer_hook_for_blocking_bump", ANSWER_HOOK_FILE)
    prompts = [(text, time) for text, time in typed_prompts(records) if text.strip()]
    letters = [records_something(answer_hook.parsed_answer(text)) for text, _ in prompts]
    if not any(letters):
        return False
    if any(time is None for _, time in prompts):
        return True
    check = load_module("walk_me_through_check_program_for_blocking_bump", CHECK_PROGRAM)
    lines = walk_finder.prose_lines(minutes.read_text(encoding="utf-8"), parser)
    copies = [(index, match) for index, line in enumerate(lines) for match in [COPIED_LINE.match(line)] if match]
    if len(copies) < len(prompts):
        return True
    earliest = min(time for _, time in prompts) - COPY_WRITTEN_AFTER_PROMPT_SLACK
    waiting = []
    for (text, _), is_letter, (index, copy) in zip(prompts, letters, copies[-len(prompts):]):
        words = walk_finder.text_wrapped_as_markdown_code_span(text)
        copied_at = datetime.datetime.strptime(copy["time"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        if copy["words"] != words or copied_at < earliest:
            return True
        if is_letter:
            waiting.append((index, f"in his words \"{words}\""))
    for index, line in enumerate(lines):
        answer = check.ANSWER_LINE.match(line)
        if not answer or answer["settled"].lower() != "the user answered":
            continue
        for position, (copied_index, words) in enumerate(waiting):
            if copied_index < index and words in line:
                del waiting[position]
                break
    return bool(waiting)


def block(reason):
    return json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False)


def run(stdin_text, environment, check_program=CHECK_PROGRAM):
    """Return the text to print, or None."""
    payload = json.loads(stdin_text)
    rule = load_module("claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule__common",
                       STOP_HOOKS_STAY_SILENT_RULE_FILE)
    if rule.stop_hook_stays_silent_while_agent_answers_a_stop_hook(payload):
        return None
    if load_module("agent_session_unattended_by_user_check__common",
                   ATTENDANCE_CHECK_FILE).agent_session_unattended_by_user(environment):
        return None
    emergency_stop = load_module("emergency_stop_file_in_force_read__common", EMERGENCY_STOP_READER_FILE)
    stop_state = emergency_stop.emergency_stop_file_state_read(emergency_stop.emergency_stop_folder(environment))
    if isinstance(stop_state, (emergency_stop.InForce, emergency_stop.Unreadable)):
        return None
    if not payload.get("cwd"):
        return None
    top = walk_finder.checkout_top(Path(payload["cwd"]))
    if top is None or not (top / walk_finder.WALK_DIRECTORY).is_dir():
        return None
    parser = walk_finder.markdown_parser()
    try:
        walk = walk_finder.open_walk(top / walk_finder.WALK_DIRECTORY, parser)
    except walk_finder.MoreThanOneUnclosedApprovalWalk:
        return None  # the check program refuses, naming each approval-walk, when the agent next runs it
    if walk is None:
        return None
    minutes = walk[0]
    name = minutes.name[:-len(walk_finder.MINUTES_SUFFIX)]
    document = minutes.with_name(name + ".md")
    if not document.is_file() or BLOCKS_WORK_TAG not in document.read_text(encoding="utf-8"):
        return None
    transcript_path = payload.get("transcript_path")
    if not transcript_path or not Path(transcript_path).expanduser().is_file():
        return None
    reply_hook = load_module("walk_me_through_reply_hook_turn_helpers", REPLY_HOOK_FILE)
    if letter_not_yet_recorded(reply_hook.transcript_records(Path(transcript_path).expanduser()), minutes, parser):
        return None
    finished = subprocess.run(
        [sys.executable, str(check_program), "check", "--bump-oldest-unshown-item-blocking-work", "--cwd", str(top)],
        capture_output=True, text=True, timeout=CHECK_TIMEOUT_SECONDS, cwd=top)
    first, _, printed = finished.stdout.partition("\n")
    state = first.split(" ", 1)[0]
    # Exit 2 is a log-store copy that could not be saved after the step ran, so the state line decides.
    if state == STATE_BUMPED:
        return block(ITEM_BLOCKING_WORK_BUMPED_REASON.format(bumped=first.split(" ", 1)[1], walk=name,
                                                             printed=printed.strip()))
    if state == STATE_HELD_TELL_USER:
        return block(ITEM_BLOCKING_WORK_HELD_BEHIND_PUT_NEXT_REASON.format(walk=name, line=printed.strip()))
    if state in (STATE_NOTHING, STATE_HELD):
        return None
    if finished.returncode == 1 and finished.stderr.strip():
        return block(CHECK_REFUSED_REASON.format(said=finished.stderr.strip()))
    raise RuntimeError(f"the check program exited {finished.returncode} with no output state: "
                       f"{(finished.stdout + finished.stderr).strip()[:500]}")


def main():
    try:
        output = run(sys.stdin.read(), os.environ)
    except Exception as error:
        print(HOOK_FAILED_LINE.format(error=error), file=sys.stderr)
        return 1
    if output is not None:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
