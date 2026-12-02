#!/usr/bin/env python3
"""Cases for the Stop hook that makes the oldest unshown approval-walk item
holding an `#approval_walk_item_blocks_work` line the next item shown, and
refuses once to end the turn.

The cases call the hook's run() in this process, each with a check program of
its own choosing: the real one, run through a wrapper that keeps its
walk-document copies in this suite's scratch directory, or a stand-in that
prints a fixed output. One case runs the hook as a subprocess, for its fault
path.
"""

import datetime
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().parents[4] / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

HERE = Path(__file__).resolve().parent
HOOK_SCRIPT = (HERE.parent / "walk-me-through-approval-walk-unshown-item-blocking-work-made-next-shown-and-turn-end-"
               "refused-once-stop-hook.py")
REAL_CHECK_PROGRAM = HERE.parent / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py"
_hook_spec = importlib.util.spec_from_file_location("blocking_item_stop_hook", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_hook_spec)
_hook_spec.loader.exec_module(hook)
_attendance_spec = importlib.util.spec_from_file_location(
    "agent_session_unattended_by_user_check__common",
    HERE.parents[2] / "general-tools" / "agent_session_unattended_by_user_check__common.py")
attendance = importlib.util.module_from_spec(_attendance_spec)
_attendance_spec.loader.exec_module(attendance)

SUITE_ROOT = Path(tempfile.mkdtemp(prefix="approval-walk-blocking-item-stop-hook-test-")).resolve()
WALK_NAME = "poem-page-2026-10-12"
RULE = "[rule walk-me-through-agent-turn-end-refused-once-to-show-approval-walk-item-blocking-work-next]"
failures = []

ITEM = "#case_against none.\n\nRecommendation: approve.\n\n"
BLOCKING_ITEM = ("## blocks\n\n#approval_walk_item_in_category_fix_next\n\n"
                 "#approval_walk_item_blocks_work merge-lane-2: about 90 merges on main\n\n" + ITEM)
WALK_DOCUMENT = ("# A walk\n\n## Item 1 of 9: one\n\n" + ITEM + "## Item 2 of 9: two\n\n" + ITEM
                 + BLOCKING_ITEM + "## Summary\n\nThe walk in short.\n")


def answer_line(minute, words="A"):
    return (f"item 1 of 9: the user answered approved ({minute}Z) in his words \"`{words}`\", which makes its change. "
            "Fast reads:\nitem 1 of 9: approved; every text the change adds has had a fast read. <accepted>")


def minute_of(moment):
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")


def copied(words, moment, item="item 1 of 9"):
    """The short-answer hook's copy of a bare answer typed at moment, written within the second."""
    return (f"#user_message_copied needs_no_outcome {moment.strftime('%Y-%m-%dT%H:%M:%SZ')} {item}, "
            f"in his words: `{words}`")


def settled_line(minute):
    return (f"item 4 of 9: settled without asking the user, approved #case_against_none ({minute}Z), which makes its "
            "change. Fast reads:")


NOW = datetime.datetime.now(datetime.timezone.utc).replace(second=30, microsecond=0)
ANSWERED_BEFORE = answer_line(minute_of(NOW - datetime.timedelta(minutes=5)))


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


class Case:
    counter = 0

    def __init__(self, document=WALK_DOCUMENT, minutes_lines=ANSWERED_BEFORE, value="item 2 of 9"):
        Case.counter += 1
        self.root = SUITE_ROOT / f"case-{Case.counter}"
        self.checkout = self.root / "checkout"
        walk = self.checkout / "docs" / "walk"
        walk.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        self.document = walk / f"{WALK_NAME}.md"
        self.document.write_text(document)
        self.minutes = walk / f"{WALK_NAME}-minutes.md"
        self.minutes.write_text(f"# Minutes\n\n{minutes_lines}\n#next_to_present {value}\n")
        self.transcript = self.root / "transcript.jsonl"
        self.transcript.write_text("")
        self.wrapper = self.root / "check-program-wrapper.py"
        self.wrapper.write_text(
            "import os, sys\n"
            f"os.execv(sys.executable, [sys.executable, {str(REAL_CHECK_PROGRAM)!r}, *sys.argv[1:], "
            f"'--walk-document-copies-directory', {str(self.root / 'copies')!r}])\n")

    def stand_in(self, stdout="", stderr="", exit_code=0):
        program = self.root / f"stand-in-{abs(hash((stdout, stderr, exit_code)))}.py"
        program.write_text(f"import sys\nsys.stdout.write({stdout!r})\nsys.stderr.write({stderr!r})\n"
                           f"sys.exit({exit_code})\n")
        return program

    def prompts(self, *records):
        self.transcript.write_text("".join(json.dumps(record) + "\n" for record in records))

    def environment(self, **extra):
        environment = attendance.environment_without_agent_session_attendance_variables(os.environ)
        environment["NEDSNODES_EMERGENCY_STOP_FOLDER"] = str(self.root / "no-emergency-stop")
        environment.update(extra)
        return environment

    def payload(self, **fields):
        return json.dumps({"hook_event_name": "Stop", "session_id": "s", "transcript_path": str(self.transcript),
                           "cwd": str(self.checkout), "stop_hook_active": False, **fields})

    def run(self, check_program=None, environment=None, **fields):
        return hook.run(self.payload(**fields), environment or self.environment(),
                        check_program=check_program or self.wrapper)


def opening(text, moment=NOW, kind="human"):
    return {"type": "user", "turnOrigin": kind, "origin": {"kind": kind}, "timestamp": moment.isoformat(),
            "message": {"role": "user", "content": [{"type": "text", "text": text}]}}


def queued(text, moment=NOW, kind="human"):
    return {"type": "attachment", "timestamp": moment.isoformat(), "attachment": {
        "type": "queued_command", "prompt": text, "origin": {"kind": kind}}}


def reason(output):
    return json.loads(output)["reason"] if output else None


def test_an_unshown_item_blocking_work_is_bumped_and_the_turn_end_refused_once():
    case = Case()
    case.prompts(opening("what is next?"))
    output = case.run()
    text = reason(output)
    check("the hook bumps the blocking item and refuses the turn's end with its rule ID, naming the item and the "
          "read step the check program printed",
          text is not None and text.startswith(RULE) and "item 3 of 4 of the open approval-walk" in text
          and "item 3 of 4 is now the waiting item, and item 2 of 9 comes right after it." in text
          and "waiting-item-cold-read-fast-read" in text and "end the reply with item 3 of 4's closing line" in text
          and "#next_to_present item 3 of 4" in case.minutes.read_text()
          and "Bumped because it blocks work: item 3 of 4" in case.minutes.read_text(),
          f"{output}\n{case.minutes.read_text()}")
    check("the next turn's end bumps nothing more, since the blocking item is on screen", case.run() is None)


def test_a_turn_another_agent_seat_started_is_checked_too():
    case = Case()
    case.prompts(opening("Another Claude session sent a message: please add my question", kind="peer"))
    check("a turn a peer's message started bumps the blocking item", reason(case.run()) is not None)


def test_nothing_is_bumped_while_the_users_letter_is_not_yet_recorded():
    later = NOW + datetime.timedelta(seconds=20)
    earlier = NOW - datetime.timedelta(seconds=25)
    this_minute = minute_of(NOW)
    for case_name, records, minutes_lines, bumps in (
            ("a letter typed this turn, with no answer line since its copy, holds the bump", [opening("A")],
             ANSWERED_BEFORE + "\n" + copied("A", NOW), False),
            ("a letter typed while the turn ran holds the bump", [opening("what next?"), queued("d", moment=later)],
             ANSWERED_BEFORE + "\n" + copied("what next?", NOW) + "\n" + copied("d", later), False),
            ("a letter with no answer line in the minutes at all holds the bump", [opening("A")], copied("A", NOW),
             False),
            ("a letter with no copied line of its own holds the bump, since the hook cannot tell", [opening("A")],
             ANSWERED_BEFORE + "\n" + answer_line(this_minute), False),
            ("an answer line after the letter's copy, in his words, records it", [opening("a")],
             copied("a", NOW) + "\n" + answer_line(this_minute, words="a"), True),
            ("an answer line after the letter's copy holding other words does not", [opening("a")],
             copied("a", NOW) + "\n" + answer_line(this_minute, words="d"), False),
            ("an answer line in his words before the letter's copy does not record it", [opening("A")],
             answer_line(this_minute) + "\n" + copied("A", NOW), False),
            ("two letters of one minute in the same words, only the first recorded, hold the bump",
             [opening("A"), queued("A", moment=later)],
             ANSWERED_BEFORE + "\n" + copied("A", NOW) + "\n" + copied("A", later) + "\n" + answer_line(this_minute),
             False),
            ("two letters of one minute in the same words, each with its own answer line, record both",
             [opening("A"), queued("A", moment=later)],
             copied("A", NOW) + "\n" + copied("A", later) + "\n" + answer_line(this_minute) + "\n"
             + answer_line(this_minute), True),
            ("an earlier turn's letter of the same minute does not stand for this turn's second letter",
             [opening("A"), queued("A", moment=later)],
             copied("A", earlier) + "\n" + answer_line(this_minute) + "\n" + copied("A", NOW) + "\n"
             + copied("A", later) + "\n" + answer_line(this_minute), False),
            ("an unasked settlement between two recorded letters leaves both recorded",
             [opening("A"), queued("A", moment=later)],
             copied("A", NOW) + "\n" + copied("A", later) + "\n" + answer_line(this_minute) + "\n"
             + settled_line(this_minute) + "\n" + answer_line(this_minute), True),
            ("three letters, each recorded after its copy, are all recorded",
             [opening("A"), queued("D", moment=later), queued("A", moment=later + datetime.timedelta(seconds=5))],
             copied("A", NOW) + "\n" + copied("D", later) + "\n" + copied("A", later + datetime.timedelta(seconds=5))
             + "\n" + answer_line(this_minute) + "\n" + answer_line(this_minute, words="D") + "\n"
             + answer_line(this_minute), True),
            ("a copied line older than the turn's first prompt is not the letter's own",
             [opening("A")], copied("A", earlier) + "\n" + answer_line(this_minute), False),
            ("R records nothing, so it holds no bump", [opening("R")], ANSWERED_BEFORE, True),
            ("a numbered answer giving only R holds no bump", [opening("2 r")], ANSWERED_BEFORE, True),
            ("a reply in his own words is no letter", [opening("tell me more about two")], ANSWERED_BEFORE, True),
            ("another agent-seat's message reading A is no letter of his", [opening("A", kind="peer")],
             ANSWERED_BEFORE, True)):
        case = Case(minutes_lines=minutes_lines)
        case.prompts(*records)
        output = case.run()
        check(case_name, (output is not None) == bumps and ("Bumped because" in case.minutes.read_text()) == bumps,
              f"{output}\n{case.minutes.read_text()}")


def test_the_hook_is_silent_where_it_must_not_bump():
    case = Case()
    case.prompts(opening("next?"))
    check("silent while the agent answers a Stop hook", case.run(stop_hook_active=True) is None)
    check("silent in an agent-session the user does not attend", case.run(environment=case.environment(
        **{attendance.REINCARNATION_OWNED_BY_CALLER_VARIABLE: "1"})) is None)
    folder = case.root / "emergency"
    folder.mkdir()
    (folder / "2026-11-29T10-00-00Z.md").write_text("stop\n")
    unreadable = case.root / "emergency-unreadable"
    unreadable.mkdir()
    (unreadable / "2026-11-29T10-00-00Z.md").write_bytes(b"\xff\xfe")
    for name, path in (("in force", folder), ("unreadable", unreadable)):
        check(f"silent while the emergency stop is {name}",
              case.run(environment=case.environment(NEDSNODES_EMERGENCY_STOP_FOLDER=str(path))) is None)
    check("silent with no cwd", hook.run(json.dumps({"stop_hook_active": False}), case.environment(),
                                         check_program=case.stand_in(exit_code=3)) is None)
    outside = SUITE_ROOT / "not-a-checkout"
    outside.mkdir(exist_ok=True)
    check("silent outside a git checkout", case.run(cwd=str(outside)) is None)
    check("the minutes are untouched by every silent run", "Bumped" not in case.minutes.read_text())
    paused = Case(minutes_lines=ANSWERED_BEFORE + "\n#next_to_present item 2 of 9\n#approval_walk_paused for lunch")
    paused.minutes.write_text(paused.minutes.read_text().rsplit("#next_to_present", 1)[0])
    check("silent while the walk is paused", paused.run() is None and "Bumped" not in paused.minutes.read_text(),
          paused.minutes.read_text())
    closed = Case(value="none, closed")
    check("silent with no walk open", closed.run() is None)
    several = Case()
    (several.checkout / "docs" / "walk" / "other-2026-10-13-minutes.md").write_text("#next_to_present item 1 of 2\n")
    check("silent while more than one walk is open", several.run() is None)
    untimed = Case()
    record = opening("A")
    del record["timestamp"]
    untimed.prompts(record)
    check("silent when a letter's record has no time, since the hook cannot tell it was recorded",
          untimed.run() is None and "Bumped" not in untimed.minutes.read_text())
    no_transcript = Case()
    no_transcript.transcript.unlink()
    check("silent when the transcript does not exist, since the hook cannot tell whether a letter waits",
          no_transcript.run() is None and no_transcript.run(transcript_path=None) is None
          and "Bumped" not in no_transcript.minutes.read_text())
    untagged = Case(document=WALK_DOCUMENT.replace("#approval_walk_item_blocks_work", "#approval_walk_item_note"))
    check("silent, without running the check program, when the walk-document holds no blocks-work line",
          untagged.run(check_program=untagged.stand_in(exit_code=3)) is None)


def test_the_hook_branches_on_the_check_programs_output_state():
    case = Case()
    case.prompts(opening("next?"))
    check("NOTHING_TO_BUMP is silent", case.run(check_program=case.stand_in("NOTHING_TO_BUMP\n")) is None)
    check("HELD is silent", case.run(check_program=case.stand_in("HELD item 2 of 9, the waiting item\n")) is None)
    told = reason(case.run(check_program=case.stand_in(
        "HELD_BEHIND_ITEM_USER_PUT_NEXT_TELL_USER\nblocks, which stops a merge, waits until you have answered item 3 "
        "of 9, which you put next; it is shown right after that.\n")))
    check("HELD_BEHIND_ITEM_USER_PUT_NEXT_TELL_USER refuses the turn's end once, carrying the line for the user",
          told is not None and told.startswith("[rule walk-me-through-agent-turn-end-refused-once-to-tell-user-"
                                               "blocking-item-waits-behind-item-he-put-next]")
          and "blocks, which stops a merge, waits until you have answered item 3 of 9, which you put next" in told,
          told)
    bumped = reason(case.run(check_program=case.stand_in("BUMPED item 7 of 9\nread it\n", exit_code=2)))
    check("BUMPED refuses the turn's end even when the check program exits 2 for an unsaved copy",
          bumped is not None and "item 7 of 9 of the open approval-walk" in bumped and "read it" in bumped, bumped)
    refused = reason(case.run(check_program=case.stand_in(stderr="no category line\n", exit_code=1)))
    check("a refusal refuses the turn's end carrying what the check program said",
          refused is not None and refused.startswith(RULE) and "no category line" in refused, refused)
    try:
        case.run(check_program=case.stand_in("garbled\n", exit_code=0))
        raised = None
    except RuntimeError as error:
        raised = str(error)
    check("output with no output state is a fault the hook raises", raised is not None and "garbled" in raised,
          raised)


def test_a_fault_is_reported_on_stderr_with_exit_1():
    result = subprocess.run([sys.executable, str(HOOK_SCRIPT)], input="not json", capture_output=True, text=True)
    check("input that is not JSON exits 1 naming the hook on stderr",
          result.returncode == 1 and result.stdout == ""
          and "the hook failed, so no approval-walk item that blocks work was looked for" in result.stderr,
          f"{result.returncode} {result.stdout!r} {result.stderr!r}")


def main():
    try:
        for name, function in sorted(globals().items()):
            if name.startswith("test_") and callable(function):
                function()
    finally:
        shutil.rmtree(SUITE_ROOT, ignore_errors=True)
    if failures:
        print(f"{len(failures)} failed: {', '.join(failures)}")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
