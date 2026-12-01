#!/usr/bin/env python3
"""Cases for the Stop hook that bumps the oldest unshown approval-walk item with an `#approval_walk_item_blocks_work`
line to be shown next and refuses once to end the turn. Each case runs the hook as a subprocess in a scratch checkout
this suite made."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[4]
WALK_SKILL_DIRECTORY = Path(__file__).resolve().parents[1]


def load(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


load("git_redirecting_environment_removal_test_fixture", REPOSITORY / "scripts" / "git-redirecting-environment-removal-test-fixture.py"
     ).remove_git_redirecting_environment_variables_from_this_process()
attendance_check = load("agent_session_unattended_by_user_check_common",
                        REPOSITORY / "nn-systems" / "general-tools" / "agent-session-unattended-by-user-check-common.py")
HOOK_SCRIPT = WALK_SKILL_DIRECTORY / "walk-me-through-approval-walk-blocking-item-shown-next-turn-end-refusal-stop-hook.py"
SUITE_ROOT = Path(tempfile.mkdtemp(prefix="walk-blocking-item-stop-hook-test-")).resolve()
CATEGORY = "#approval_walk_item_in_category_fix_next"
BLOCKS = "#approval_walk_item_blocks_work merge-lane-2: about 90 merges on main"
WALK_DOCUMENT = ("# A walk\n\n## Item 1 of 9: one\n\n#case_against none.\n\nRecommendation: approve.\n\n"
                 f"## two\n\n{CATEGORY}\n\n#case_against none.\n\nRecommendation: approve.\n\n"
                 f"## three\n\n{CATEGORY}\n\n{BLOCKS}\n\n#case_against none.\n\nRecommendation: approve.\n\n"
                 "## Summary\n\nThe walk in short.\n")
failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


class Case:
    counter = 0

    def __init__(self, document=WALK_DOCUMENT, extra_minutes=""):
        Case.counter += 1
        self.checkout = SUITE_ROOT / f"case-{Case.counter}"
        self.walk = self.checkout / "docs" / "walk"
        self.walk.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        self.document = self.walk / "poem.md"
        self.document.write_text(document)
        self.minutes = self.walk / "poem-minutes.md"
        self.minutes.write_text(f"# Minutes\n\n#next_to_present item 1 of 9\n{extra_minutes}")

    def run(self, stop_hook_active=False, environment_extra=None, stdin_text=None):
        payload = {"hook_event_name": "Stop", "session_id": "test-session", "cwd": str(self.checkout),
                   "transcript_path": str(self.checkout / "no-transcript.jsonl"), "stop_hook_active": stop_hook_active}
        environment = attendance_check.environment_without_agent_session_attendance_variables(os.environ)
        environment["NEDSNODES_EMERGENCY_STOP_FOLDER"] = str(self.checkout / "no-emergency-stop")
        environment.update(environment_extra or {})
        return subprocess.run([sys.executable, str(HOOK_SCRIPT)],
                              input=json.dumps(payload) if stdin_text is None else stdin_text,
                              capture_output=True, text=True, env=environment, cwd=self.checkout)


def reason(result):
    if result.returncode != 0 or not result.stdout.strip():
        return None
    output = json.loads(result.stdout)
    return output["reason"] if output.get("decision") == "block" else None


def check_silent(case_name, result):
    check(case_name, result.returncode == 0 and result.stdout == "", f"{result!r}")


def test_an_unshown_blocking_item_is_bumped_next_and_the_turn_refused_once():
    case = Case()
    refusal = reason(case.run())
    check("an unshown blocking item refuses the turn's end, opening with the rule id",
          refusal is not None and refusal.startswith("[rule walk-me-through-approval-walk-blocking-item-shown-next]"),
          refusal)
    check("the refusal says what is stopped, names the bumped item and says to show it now",
          refusal is not None and "merge-lane-2: about 90 merges on main" in refusal
          and "item 2 of 4 is now the waiting item, and item 1 of 9 comes right after it" in refusal
          and "Show the user the bumped item now" in refusal, refusal)
    minutes = case.minutes.read_text()
    check("the walk-minutes say the item was bumped because it blocks work, and name it next",
          "Bumped because it blocks work: item 2 of 4 is shown next, before item 1 of 9" in minutes
          and minutes.rstrip("\n").endswith("#next_to_present item 2 of 4"), minutes)
    document = case.document.read_text()
    check("the blocking item is numbered and stands right before the item that waited",
          document.index("## Item 2 of 4: three") < document.index("## Item 1 of 9: one"), document)
    check_silent("the next turn's end is not refused again, since the blocking item now waits", case.run())


def test_the_oldest_of_two_blocking_items_comes_first():
    document = WALK_DOCUMENT.replace(
        "## Summary", f"## four\n\n{CATEGORY}\n\n#approval_walk_item_first_entered 2026-11-01\n\n"
                      "#approval_walk_item_blocks_work a release\n\n#case_against none.\n\nRecommendation: approve.\n\n"
                      "## Summary").replace(BLOCKS, BLOCKS + "\n\n#approval_walk_item_first_entered 2026-11-20")
    case = Case(document)
    refusal = reason(case.run())
    check("of two unshown blocking items, the one first entered earlier is bumped, though it stands later",
          refusal is not None and "a release" in refusal and "## Item 2 of 5: four" in case.document.read_text(),
          f"{refusal}\n{case.document.read_text()}")


def test_nothing_is_bumped_while_the_user_s_letter_for_the_waiting_item_is_not_recorded():
    letter = ("#user_message_copied needs_no_outcome 2026-12-01T10:00:00Z item 1 of 9, in his words: `A`\n")
    case = Case(extra_minutes=letter)
    before = (case.document.read_text(), case.minutes.read_text())
    check_silent("silent while a copied A for the waiting item follows the last `#next_to_present` line", case.run())
    check("nothing is written while his letter is not recorded",
          (case.document.read_text(), case.minutes.read_text()) == before)
    rider = ("#user_message_copied 20261201100000000000 2026-12-01T10:00:00Z item 1 of 9 baseline none, "
             "in his words: `d, and say why`\n")
    check_silent("silent while a copied D with a rider follows it", Case(extra_minutes=rider).run())
    numbered = "#user_message_copied needs_no_outcome 2026-12-01T10:00:00Z item 1 of 9, in his words: `1 a`\n"
    check_silent("silent while a copied numbered approval follows it", Case(extra_minutes=numbered).run())
    more = "#user_message_copied needs_no_outcome 2026-12-01T10:00:00Z item 1 of 9, in his words: `M`\n"
    check("M decides nothing, so the blocking item is bumped", reason(Case(extra_minutes=more).run()) is not None)
    recorded = letter + "#next_to_present item 1 of 9\n"
    check("a letter before the last `#next_to_present` line is recorded already, so the blocking item is bumped",
          reason(Case(extra_minutes=recorded).run()) is not None)


def test_nothing_is_bumped_while_a_blocking_item_waits_or_none_is_unshown():
    document = WALK_DOCUMENT.replace("## Item 1 of 9: one\n\n", f"## Item 1 of 9: one\n\n{BLOCKS}\n\n")
    check_silent("silent while the waiting item is a blocking item itself", Case(document).run())
    check_silent("silent when no unshown item has the line", Case(WALK_DOCUMENT.replace(BLOCKS, "")).run())


def test_the_hook_is_silent_where_it_must_be():
    check_silent("silent while the agent answers a Stop hook", Case().run(stop_hook_active=True))
    check_silent("silent in an agent-session no user attends",
                 Case().run(environment_extra={"CLAUDE_CODE_SESSION_ATTENDED": "0"}))
    case = Case()
    stop_folder = case.checkout / "emergency-stop"
    stop_folder.mkdir()
    (stop_folder / "2026-10-30T01-00-00Z.md").write_text("# Emergency stop\ncoordinating agent-seat: test\n")
    check_silent("silent during an emergency stop",
                 case.run(environment_extra={"NEDSNODES_EMERGENCY_STOP_FOLDER": str(stop_folder)}))
    check_silent("silent with no cwd", case.run(stdin_text=json.dumps({"hook_event_name": "Stop", "session_id": "s"})))
    check_silent("silent once the approval-walk closed", Case(extra_minutes="#next_to_present none, closed\n").run())
    paused = Case(extra_minutes="#approval_walk_paused the user paused it\n")
    check_silent("silent while the approval-walk is paused", paused.run())
    check("a paused walk's walk-document is left as it was", "## three" in paused.document.read_text())
    case = Case()
    (case.walk / "other-minutes.md").write_text("#next_to_present item 1 of 2\n")
    check_silent("silent with two open approval-walks", case.run())


def test_a_fault_exits_1_and_names_the_hook():
    result = Case().run(stdin_text="not json")
    check("input that is not JSON exits 1 on stderr", result.returncode == 1 and HOOK_SCRIPT.stem in result.stderr
          and result.stdout == "", f"{result!r}")
    result = Case(WALK_DOCUMENT.replace(f"## two\n\n{CATEGORY}", "## two")).run()
    check("an unshown item the walk cannot place, with no category line, exits 1 on stderr",
          result.returncode == 1 and HOOK_SCRIPT.stem in result.stderr and result.stdout == "", f"{result!r}")


def main():
    try:
        for name, function in list(globals().items()):
            if name.startswith("test_"):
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
