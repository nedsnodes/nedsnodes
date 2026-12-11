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
- while a letter the user typed, in this turn or an earlier one, may not yet
  be recorded for an item that still waits: a message the short-answer hook
  copied into the walk-minutes, or recorded outside them when it could not
  copy it, that its parsed_answer reads as a short answer recording something
  (R, E, O, M and bump record nothing), for an item that has no `the user
  answered` or `settled without asking the user,` line of its own after the
  copy, as letter_not_yet_recorded says. A numbered answer's numbers are read
  as the short-answer hook reads them, part numbers or item numbers, by its
  own function. The bump waits for a later turn, since a letter taken for the
  blocking item would answer a question he has not seen. A copied line, a
  record file or a `#next_to_present` value the hook cannot read holds the
  bump too;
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
such as input that is not JSON, walk-minutes it cannot read, or a check program
that prints no output state, the hook prints one line naming it on stderr and
exits 1: Claude Code records a Stop hook's exit 1 as a non-blocking error and
still ends the turn."""
import functools
import importlib.util
import json
import os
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
STATE_BUMPED, STATE_NOTHING, STATE_HELD = "BUMPED", "NOTHING_TO_BUMP", "HELD"
STATE_HELD_TELL_USER = "HELD_BEHIND_ITEM_USER_PUT_NEXT_TELL_USER"
NO_OPEN_WALK_PROBLEM = "names no open approval-walk"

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
    "item blocking work: the walk check program refused or failed while it looked for, or bumped, an item that "
    "blocks work. It said:\n{said}\n"
    "Do what it says, so that an item blocking work can be shown next; the check runs again when your next turn "
    "ends.")
HOOK_FAILED_LINE = (
    "walk-me-through-approval-walk-unshown-item-blocking-work-made-next-shown-and-turn-end-refused-once-stop-hook: "
    "the hook failed, so no approval-walk item that blocks work was looked for or shown next; the agent need not "
    "act: {error!r}")


def load_module(name, path):
    return walk_finder.load_module(name, path)


@functools.cache
def answer_hook_module():
    return load_module("walk_me_through_short_answer_hook_for_blocking_bump", ANSWER_HOOK_FILE)


@functools.cache
def check_program_module():
    return load_module("walk_me_through_check_program_for_blocking_bump", CHECK_PROGRAM)


def records_something(code):
    return code not in CODES_RECORDING_NOTHING


def letter_items(value, words, parts_by_item):
    """The item numbers, of those value names, that the letter words gives a code recording something, read as the
    short-answer hook reads them; [] for a message that decides nothing. parts_by_item() gives the short-answer
    hook's WalkState.parts, which a numbered answer needs when one item waits. Raise walk_finder.UnusableRange when
    value or the parts cannot be read."""
    answer = answer_hook_module().parsed_answer(words)
    if answer is None:
        return []
    numbers = walk_finder.parse_items(value)[0]
    parts = parts_by_item() if answer["form"] == "numbered" and len(numbers) == 1 else {}
    return answer_hook_module().approval_walk_waiting_item_numbers_answer_gives_one_of_codes(
        answer, numbers, parts, records_something)


def copied_letter_items(line, parser, parts_by_item):
    """letter_items for a `#user_message_copied` line, in either form walk_finder builds, its value being the items
    the copy names. Raise walk_finder.UnusableRange when the line cannot be read."""
    match = walk_finder.USER_MESSAGE_COPIED_LINE.match(line)
    if match:
        value, words = match["item"], match["words"]
    elif line.startswith(walk_finder.USER_MESSAGE_COPIED_NEEDS_NO_OUTCOME_LINE_OPENING + " "):
        rest, _, words = line.partition(", in his words: ")
        value = rest[len(walk_finder.USER_MESSAGE_COPIED_NEEDS_NO_OUTCOME_LINE_OPENING) + 1:].partition(" ")[2]
    else:
        raise walk_finder.UnusableRange(walk_finder.NOT_A_FORM_PROBLEM)
    text = walk_finder.text_unwrapped_from_markdown_code_span(words, parser)
    if text is None:
        raise walk_finder.UnusableRange(walk_finder.NOT_A_FORM_PROBLEM)
    return letter_items(value, text, parts_by_item)


def walk_parts_reader(top):
    """A function giving the short-answer hook's WalkState.parts for the open walk in top, read once on first call;
    it raises walk_finder.UnusableRange when the walk's items cannot be read."""
    @functools.cache
    def parts_by_item():
        walk = answer_hook_module().read_walk(top)
        if walk is None or walk.problem:
            raise walk_finder.UnusableRange(walk.problem if walk else NO_OPEN_WALK_PROBLEM)
        return walk.parts
    return parts_by_item


def record_still_waits(record, value, waiting, parts_by_item):
    """Whether an item the not-copied record's letter decides still waits; while its letter cannot be read, whether
    the walk still waits on the value it was typed at, so that a record never read is still dropped once the walk
    moves on."""
    try:
        return bool(waiting & set(letter_items(record["value"], record["prompt"], parts_by_item)))
    except walk_finder.UnusableRange:
        return record["value"] == value


def letter_not_yet_recorded(minutes, value, parser, environment, parts_by_item):
    """Whether a letter the user typed, in any turn, may still wait to be recorded for an item that still waits:
    True unless the walk-minutes prove every such letter recorded, so a doubt holds the bump.

    Reading the walk-minutes in order, each `#user_message_copied` line adds a pending (copy, item) pair for each
    item its letter decides, as copied_letter_items says; each `the user answered` or `settled without asking the
    user,` line takes, for each item it names, the oldest pending pair of that item before it. A pair still pending
    at the end is resolved only when its item is not among the waiting items value names, since the walk has then
    moved past it, as when the item was closed, settled or withdrawn. Each record of a short answer the short-answer
    hook could not copy, as walk_finder's docstring's A SHORT ANSWER NOT COPIED says, adds pending pairs after every
    line, as letter_items reads its value and prompt, unless the walk-minutes hold its line; a record whose line they
    hold, or that record_still_waits finds no longer waits, is dropped. A copied line, a value or a record file that
    cannot be read holds the bump."""
    check = check_program_module()
    try:
        waiting = set(walk_finder.parse_items(value)[0])
        text = minutes.read_text(encoding="utf-8")
        pending = []
        for line in walk_finder.prose_lines(text, parser):
            if line.startswith("#user_message_copied"):
                pending += copied_letter_items(line, parser, parts_by_item)
                continue
            answer = check.ANSWER_LINE.match(line)
            if not answer or answer["settled"].lower() == "shown to the user,":
                continue
            for number in walk_finder.parse_items(answer["item"])[0]:
                if number in pending:
                    pending.remove(number)
        records = walk_finder.approval_walk_short_answer_not_copied_records_read(minutes, environment)
        kept = [record for record in records if not (record["line"] and record["line"] in text)
                and record_still_waits(record, value, waiting, parts_by_item)]
    except (walk_finder.UnusableRange, ValueError, KeyError, TypeError):
        return True
    if kept != records:
        walk_finder.approval_walk_short_answer_not_copied_records_keep_only(minutes, kept, environment)
    return bool(kept) or any(number in waiting for number in pending)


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
    if letter_not_yet_recorded(minutes, walk[1], parser, environment, walk_parts_reader(top)):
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
