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
import itertools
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
NOT_COPIED_RECORDS_VARIABLE = "WALK_ME_THROUGH_SHORT_ANSWER_NOT_COPIED_RECORDS_DIRECTORY"
WALK_NAME = "poem-page-2026-10-12"
RULE = "[rule walk-me-through-agent-turn-end-refused-once-to-show-approval-walk-item-blocking-work-next]"
failures = []

ITEM = "#case_against none.\n\nRecommendation: approve.\n\n"
BLOCKING_ITEM = ("## blocks\n\n#approval_walk_item_in_category_fix_next\n\n"
                 "#approval_walk_item_blocks_work merge-lane-2: about 90 merges on main\n\n" + ITEM)
WALK_DOCUMENT = ("# A walk\n\n## Item 1 of 9: one\n\n" + ITEM + "## Item 2 of 9: two\n\n" + ITEM
                 + BLOCKING_ITEM + "## Summary\n\nThe walk in short.\n")
WALK_DOCUMENT_ITEM_2_IN_PARTS = WALK_DOCUMENT.replace(
    "## Item 2 of 9: two\n\n", "## Item 2 of 9: two\n\nPart 1. Fix the title.\n\nPart 2. Fix the date.\n\nPart 3. Fix the byline.\n\n")


def answer_line(minute, words="A", item="item 2 of 9"):
    return (f"{item}: the user answered approved ({minute}Z) in his words \"`{words}`\", which makes its change. "
            f"Fast reads:\n{item}: approved; every text the change adds has had a fast read. <accepted>")


def minute_of(moment):
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")


def copied(words, moment=None, item="item 2 of 9"):
    """The short-answer hook's copy of a bare answer typed at moment, written within the second."""
    moment = moment or NOW
    return (f"#user_message_copied needs_no_outcome {moment.strftime('%Y-%m-%dT%H:%M:%SZ')} {item}, "
            f"in his words: `{words}`")


def settled_line(minute, item="item 4 of 9"):
    return (f"{item}: settled without asking the user, approved #case_against_none ({minute}Z), which makes its "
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

    def environment(self, **extra):
        environment = attendance.environment_without_agent_session_attendance_variables(os.environ)
        environment["NEDSNODES_EMERGENCY_STOP_FOLDER"] = str(self.root / "no-emergency-stop")
        environment[NOT_COPIED_RECORDS_VARIABLE] = str(self.root / "not-copied-records")
        environment.update(extra)
        return environment

    def payload(self, **fields):
        return json.dumps({"hook_event_name": "Stop", "session_id": "s",
                           "cwd": str(self.checkout), "stop_hook_active": False, **fields})

    def run(self, check_program=None, environment=None, **fields):
        return hook.run(self.payload(**fields), environment or self.environment(),
                        check_program=check_program or self.wrapper)

    def held(self, value="item 2 of 9", environment=None):
        return hook.letter_not_yet_recorded(self.minutes, value, hook.walk_finder.markdown_parser(),
                                            environment or self.environment(), hook.walk_parts_reader(self.checkout))

    def not_copied(self, prompt, value="item 2 of 9", line=None):
        hook.walk_finder.approval_walk_short_answer_not_copied_record_append(self.minutes, value, prompt, line,
                                                                             self.environment())

    def not_copied_records(self):
        return hook.walk_finder.approval_walk_short_answer_not_copied_records_read(self.minutes, self.environment())


def reason(output):
    return json.loads(output)["reason"] if output else None


def test_an_unshown_item_blocking_work_is_bumped_and_the_turn_end_refused_once():
    case = Case()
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


def own_words_copied(words, item="item 2 of 9"):
    return (f"#user_message_copied 20261202100000000000 {NOW.strftime('%Y-%m-%dT%H:%M:%SZ')} {item} baseline none, "
            f"in his words: `{words}`")


def test_nothing_is_bumped_while_a_copied_letter_is_not_yet_recorded():
    m = minute_of(NOW)
    two = "items 2 and 3 of 9"
    for case_name, value, minutes_lines, bumps in (
            ("a letter copied for the waiting item, with no answer line since, holds the bump", "item 2 of 9",
             copied("A"), False),
            ("an answer line for its item after the copy records the letter", "item 2 of 9",
             copied("A") + "\n" + answer_line(m), True),
            ("an answer line before the copy does not record it", "item 2 of 9",
             answer_line(m) + "\n" + copied("A"), False),
            ("an answer line for another item does not record it", "item 2 of 9",
             copied("A") + "\n" + answer_line(m, item="item 1 of 9"), False),
            ("an unasked settlement of its item records it", "item 2 of 9",
             copied("A") + "\n" + settled_line(m, item="item 2 of 9"), True),
            ("an unasked settlement of another item does not", "item 2 of 9",
             copied("A") + "\n" + settled_line(m), False),
            ("two letters for one item with one answer line hold the bump", "item 2 of 9",
             copied("A") + "\n" + copied("A") + "\n" + answer_line(m), False),
            ("two letters for one item with two answer lines are both recorded, a settlement between them or not",
             "item 2 of 9", copied("A") + "\n" + answer_line(m) + "\n" + settled_line(m) + "\n" + copied("A")
             + "\n" + answer_line(m), True),
            ("a numbered answer for two waiting items, only the first recorded, holds the bump", two,
             copied("2A 3A", item=two) + "\n" + answer_line(m, words="2A 3A"), False),
            ("a numbered answer for two waiting items, both recorded, is recorded", two,
             copied("2A 3A", item=two) + "\n" + answer_line(m, words="2A 3A")
             + "\n" + answer_line(m, words="2A 3A", item="item 3 of 9"), True),
            ("one letter while two items wait, only the first recorded, holds the bump", two,
             copied("A", item=two) + "\n" + answer_line(m), False),
            ("a queued letter does not borrow the line that recorded an earlier letter's second item", two,
             copied("A", item=two) + "\n" + answer_line(m) + "\n" + copied("A", item="item 3 of 9") + "\n"
             + answer_line(m, item="item 3 of 9"), False),
            ("an earlier turn's unrecorded letter holds the bump, whoever opened this turn", "item 2 of 9",
             copied("A", NOW - datetime.timedelta(minutes=3)), False),
            ("a letter for an item no longer waiting is resolved, as when it was closed or withdrawn", "item 2 of 9",
             copied("A", item="item 1 of 9"), True),
            ("a numbered answer giving only R records nothing", "item 2 of 9", copied("2 r"), True),
            ("R records nothing", "item 2 of 9", copied("R"), True),
            ("a reply in his own words is no letter", "item 2 of 9", own_words_copied("tell me more about two"),
             True),
            ("a copied line the hook cannot read holds the bump", "item 2 of 9",
             "#user_message_copied something else entirely", False),
            ("no copied line at all lets the bump through", "item 2 of 9", ANSWERED_BEFORE, True)):
        case = Case(minutes_lines=minutes_lines, value=value)
        check(case_name, case.held(value) != bumps, case.minutes.read_text())
    held = Case(minutes_lines=copied("A"))
    output = held.run()
    check("the hook bumps nothing while a copied letter waits", output is None
          and "Bumped because" not in held.minutes.read_text(), f"{output}\n{held.minutes.read_text()}")
    recorded = Case(minutes_lines=copied("A") + "\n" + answer_line(m))
    check("the hook bumps once the copied letter is recorded", reason(recorded.run()) is not None
          and "Bumped because" in recorded.minutes.read_text(), recorded.minutes.read_text())


def test_a_numbered_answer_is_read_as_part_numbers_or_item_numbers_as_the_short_answer_hook_reads_it():
    m = minute_of(NOW)
    for case_name, document, minutes_lines, bumps in (
            ("part answers to the one waiting item, unrecorded, hold the bump", WALK_DOCUMENT_ITEM_2_IN_PARTS,
             copied("1 a 2 d"), False),
            ("part answers to the one waiting item, recorded, let it through", WALK_DOCUMENT_ITEM_2_IN_PARTS,
             copied("1 a 2 d") + "\n" + answer_line(m, words="1 a 2 d"), True),
            ("an answer to part 1 alone holds the bump for the item", WALK_DOCUMENT_ITEM_2_IN_PARTS,
             copied("1 a"), False),
            ("part numbers that are no waiting item's number, `1 a 3 d`, hold the bump for the item",
             WALK_DOCUMENT_ITEM_2_IN_PARTS, copied("1 a 3 d"), False),
            ("`item 1 a` names item 1, which no longer waits, so it holds nothing", WALK_DOCUMENT_ITEM_2_IN_PARTS,
             copied("item 1 a"), True),
            ("with no parts, `1 a 2 d` names items 1 and 2, so it holds the bump for item 2",
             WALK_DOCUMENT, copied("1 a 2 d"), False),
            ("with no parts, `1 a` names item 1, which no longer waits", WALK_DOCUMENT, copied("1 a"), True)):
        case = Case(document=document, minutes_lines=minutes_lines)
        check(case_name, case.held() != bumps, case.minutes.read_text())
    case = Case(document=WALK_DOCUMENT_ITEM_2_IN_PARTS, minutes_lines=copied("1 a 2 d"))
    output = case.run()
    check("the hook bumps nothing while part answers to the waiting item are unrecorded",
          output is None and "Bumped because" not in case.minutes.read_text(), f"{output}\n{case.minutes.read_text()}")
    unreadable = Case(document=WALK_DOCUMENT_ITEM_2_IN_PARTS, minutes_lines=copied("1 a"))
    unreadable.document.unlink()
    check("a numbered answer to one waiting item whose parts cannot be read holds the bump", unreadable.held())


def test_a_short_answer_the_short_answer_hook_could_not_copy_holds_the_bump_until_its_item_moves_on():
    m = minute_of(NOW)
    case = Case()
    case.not_copied("A")
    output = case.run()
    check("a recorded, uncopied `A` for the waiting item holds the bump and keeps its record",
          output is None and "Bumped because" not in case.minutes.read_text() and len(case.not_copied_records()) == 1,
          f"{output}\n{case.minutes.read_text()}")
    case.minutes.write_text(case.minutes.read_text() + answer_line(m) + "\n")
    check("an answer line written after the record does not release it while its item still waits", case.held())
    check("once its item no longer waits, the record is dropped and the bump goes through",
          not case.held(value="item 4 of 9") and case.not_copied_records() == [])
    copied_since = Case()
    copied_since.not_copied("A", line=copied("A"))
    copied_since.minutes.write_text(copied_since.minutes.read_text() + copied("A") + "\n" + answer_line(m) + "\n")
    check("a record whose copied line the agent has since added is dropped, the copy holding the letter instead",
          not copied_since.held() and copied_since.not_copied_records() == [])
    for case_name, prompt, value, held in (("a reply that is no short answer holds nothing", "why two?", "item 2 of 9",
                                            False),
                                           ("R holds nothing", "R", "item 2 of 9", False),
                                           ("an unreadable value holds while the walk still waits on it",
                                            "A", "the next one", True)):
        case = Case(value=value if held else "item 2 of 9")
        case.not_copied(prompt, value=value)
        check(case_name, case.held(value) == held, case.not_copied_records())
    moved_on = Case(value="item 3 of 9")
    moved_on.not_copied("A", value="the next one")
    check("an unreadable value is dropped once the walk waits on another value",
          not moved_on.held("item 3 of 9") and moved_on.not_copied_records() == [])
    garbled = Case()
    records = hook.walk_finder.approval_walk_short_answer_not_copied_records_file(garbled.minutes,
                                                                                 garbled.environment())
    records.parent.mkdir(parents=True)
    records.write_text("not json\n")
    check("a record file the hook cannot read holds the bump", garbled.held())


def test_a_bump_that_changed_the_walk_document_but_not_the_walk_minutes_is_reported_as_such():
    if os.geteuid() == 0:  # root writes a mode-444 file, so the failure cannot be caused
        return
    case = Case()
    case.minutes.chmod(0o444)
    try:
        text = reason(case.run())
    finally:
        case.minutes.chmod(0o644)
    check("the hook's refusal carries the check program's word that the walk-document changed and the lines the "
          "walk-minutes still need",
          text is not None and text.startswith(RULE) and "bump half done: the walk-document" in text
          and "#next_to_present item 3 of 4" in text and "none was shown next" not in text, text)


def test_the_hook_is_silent_where_it_must_not_bump():
    case = Case()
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
    untagged = Case(document=WALK_DOCUMENT.replace("#approval_walk_item_blocks_work", "#approval_walk_item_note"))
    check("silent, without running the check program, when the walk-document holds no blocks-work line",
          untagged.run(check_program=untagged.stand_in(exit_code=3)) is None)


def test_the_hook_branches_on_the_check_programs_output_state():
    case = Case()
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


def test_no_walk_minutes_bump_while_a_copied_letter_is_unrecorded():
    """Every small run of copied letters, from this turn or earlier ones, for one or two waiting items, answered or
    not, in either order: the guard never lets a bump through while a letter waits for an item that still waits."""
    parser = hook.walk_finder.markdown_parser()
    environment = {NOT_COPIED_RECORDS_VARIABLE: str(SUITE_ROOT / "exhaustive-not-copied-records")}
    item_2_in_parts = lambda: {"2": [1, 2]}  # noqa: E731
    minutes = SUITE_ROOT / "exhaustive-minutes.md"
    minutes.parent.mkdir(parents=True, exist_ok=True)
    this_minute = minute_of(NOW)
    # (words, items named when he typed it, items its letter decides)
    letters = (("A", "item 2 of 9", ("2",)), ("A", "items 2 and 3 of 9", ("2", "3")),
               ("2A 3D", "items 2 and 3 of 9", ("2", "3")), ("A", "item 1 of 9", ("1",)), ("R", "item 2 of 9", ()),
               ("1A 2D", "item 2 of 9", ("2",)))
    runs = bumps = 0
    wrong = []
    for size in range(1, 4):
        for sequence in itertools.product(letters, repeat=size):
            pairs = [(position, item) for position, (_, _, items) in enumerate(sequence) for item in items]
            for recorded in itertools.product((False, True), repeat=len(pairs)):
                for value, answers_at_end, settlement in (("item 2 of 9", False, True), ("item 2 of 9", True, False),
                                                          ("items 2 and 3 of 9", False, False),
                                                          ("items 2 and 3 of 9", True, True)):
                    waiting = {"2"} if value == "item 2 of 9" else {"2", "3"}
                    lines, tail = [ANSWERED_BEFORE], []
                    for position, (words, named, _) in enumerate(sequence):
                        lines.append(copied(words, item=named))
                        for (pair_position, item), done in zip(pairs, recorded):
                            if pair_position == position and done:
                                (tail if answers_at_end else lines).append(
                                    answer_line(this_minute, words=words, item=f"item {item} of 9"))
                        if settlement and position == 0:
                            lines.append(settled_line(this_minute))
                    minutes.write_text("# Minutes\n\n" + "\n".join(lines + tail) + "\n")
                    unrecorded = any(item in waiting and not done for (_, item), done in zip(pairs, recorded))
                    held = hook.letter_not_yet_recorded(minutes, value, parser, environment, item_2_in_parts)
                    runs += 1
                    bumps += not held
                    if unrecorded and not held:
                        wrong.append((sequence, recorded, value, answers_at_end, settlement))
    check(f"no run of {runs} copied letters bumps while one is unrecorded ({bumps} runs let the bump through)",
          not wrong and bumps > 0, f"{len(wrong)} runs bumped too early, such as {wrong[:3]}")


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
