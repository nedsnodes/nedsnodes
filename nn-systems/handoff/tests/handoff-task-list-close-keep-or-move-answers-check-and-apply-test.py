#!/usr/bin/env python3
"""Tests for handoff-task-list-close-keep-or-move-answers-check-and-apply.py.

Run: python3 nn-systems/handoff/tests/handoff-task-list-close-keep-or-move-answers-check-and-apply-test.py

Prints one line per case and exits non-zero if any case fails. Every task list, repository and
GHI-write stub lives in a temporary directory.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SYSTEM_DIRECTORY = Path(__file__).resolve().parent.parent
PROGRAM_PATH = SYSTEM_DIRECTORY / "handoff-task-list-close-keep-or-move-answers-check-and-apply.py"

REPOSITORY_ROOT = SYSTEM_DIRECTORY.parent.parent

_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    REPOSITORY_ROOT / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_fixture = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(_fixture)
_fixture.remove_git_redirecting_environment_variables_from_this_process()

_provisional_check_spec = importlib.util.spec_from_file_location(
    "merge_lane_ghi_md_edit_provisional_additions_only_check",
    REPOSITORY_ROOT / "scripts" / "merge-lane-ghi-md-edit-pull-requests-provisional-additions-only-check-approve-and-merge.py")
provisional_check = importlib.util.module_from_spec(_provisional_check_spec)
_provisional_check_spec.loader.exec_module(provisional_check)

_spec = importlib.util.spec_from_file_location("handoff_task_list_answers", PROGRAM_PATH)
program = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(program)

NOW = datetime(2026, 11, 30, 3, 0, 0, tzinfo=timezone.utc)
failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("     " + str(detail).replace("\n", "\n     "))


class FakeChecker:
    """Answers pr_merged and issue_closed conditions from a dict; a missing number is a gh failure."""

    def __init__(self, states):
        self.states = states
        self.queried = []

    def answer_all_in_one_query(self, conditions):
        self.queried.extend(conditions)

    def answer(self, kind, number):
        if number not in self.states:
            return {"met": False, "gh_failure": f"no answer for {number}"}
        return {"met": self.states[number]}


def write_task(directory: Path, task_id, status="pending", subject=None, blocked_by=(), metadata=None,
               description="what to do"):
    task = {"id": str(task_id), "subject": subject or f"subject {task_id}", "description": description,
            "status": status, "blocks": [], "blockedBy": [str(blocker) for blocker in blocked_by]}
    if metadata is not None:
        task["metadata"] = metadata
    (directory / f"{task_id}.json").write_text(json.dumps(task), encoding="utf-8")


def read_task(directory: Path, task_id):
    return json.loads((directory / f"{task_id}.json").read_text(encoding="utf-8"))


def new_list(workspace: Path, name: str) -> Path:
    directory = workspace / name / "tasks"
    directory.mkdir(parents=True)
    return directory


def run_which_tasks_need_an_answer_cases(workspace: Path):
    directory = new_list(workspace, "needing")
    write_task(directory, 1)
    write_task(directory, 2, status="in_progress")
    write_task(directory, 3, status="completed")
    write_task(directory, 4, blocked_by=[1])
    write_task(directory, 5, blocked_by=[3])
    write_task(directory, 6, metadata={"prerequisites": [{"pr_merged": 100}]})
    write_task(directory, 7, metadata={"prerequisites": [{"pr_merged": 101}]})
    write_task(directory, 8, metadata={"prerequisites": [{"issue_closed": 102}]})
    write_task(directory, 9, metadata={"prerequisites": "not a list"})
    write_task(directory, 10, blocked_by=[99])
    checker = FakeChecker({100: False, 101: True})
    tasks = program.read_task_list(directory)
    needing, unanswered = program.tasks_needing_an_answer(tasks, directory, checker)
    check("a pending and an in-progress task with no prerequisites need an answer",
          "1" in needing and "2" in needing, needing)
    check("a completed task needs no answer", "3" not in needing, needing)
    check("a task blocked by an open task waits", "4" not in needing, needing)
    check("a task blocked only by a completed task needs an answer", "5" in needing, needing)
    check("a task whose pull request has not merged waits", "6" not in needing, needing)
    check("a task whose pull request has merged needs an answer, and is not closed by itself",
          "7" in needing and read_task(directory, 7)["status"] == "pending", needing)
    check("a task whose condition GitHub did not answer counts as waiting, and is reported",
          "8" not in needing and any("task 8 counts as waiting" in line for line in unanswered), unanswered)
    check("a task whose prerequisites cannot be read needs an answer", "9" in needing, needing)
    check("a task blocked by a deleted task needs an answer", "10" in needing, needing)
    check("every GitHub condition is asked in one query",
          sorted(number for _kind, number in checker.queried) == [100, 101, 102], checker.queried)


def run_answer_parsing_cases(workspace: Path):
    directory = new_list(workspace, "parsing")
    write_task(directory, 1)
    write_task(directory, 2)
    write_task(directory, 3, subject='Open Walk some-walk Question: "Should the filter stay?"')
    write_task(directory, 4)
    tasks = program.read_task_list(directory)
    needing = ["1", "2", "3", "4"]
    answers, problems, ignored = program.parse_answers(
        "# task 1: subject 1\n1 CLOSE done\n2 KEEP\n3 CLOSE done\n4 MOVE new A title with # in it\n"
        "77 KEEP\n", tasks, needing)
    check("well-formed answers are read, and comment lines are skipped",
          not problems and answers["1"].text() == "CLOSE done" and answers["2"].word == "KEEP"
          and answers["4"].new_title == "A title with # in it", problems)
    check("an answer for a task that needs none is ignored and reported",
          any("task 77 needs no answer now" in line for line in ignored), ignored)
    check("a question waiting on the user may be answered CLOSE done", answers["3"].close_reason == "done")

    _answers, problems, _ignored = program.parse_answers("3 CLOSE not-needed\n", tasks, ["3"])
    check("a question waiting on the user is never answered CLOSE not-needed",
          any("question waiting on the user" in problem for problem in problems), problems)

    _answers, problems, _ignored = program.parse_answers(
        "1 CLOSE\n2 KEEP now\n4 MOVE soon\nnonsense\n", tasks, needing)
    check("CLOSE with no reason is refused", any("CLOSE must be followed by" in p for p in problems), problems)
    check("KEEP with words after it is refused", any("KEEP must have nothing" in p for p in problems), problems)
    check("MOVE with no number or new title is refused", any("MOVE must be followed by" in p for p in problems), problems)
    check("a line in no answer form is refused", any("line 4 of the answers file is not in any of the forms" in p for p in problems), problems)
    check("a task whose only line was refused is not also reported as unanswered",
          not any(p.startswith("task 1 has no answer") for p in problems), problems)
    check("a task with no line is reported as unanswered",
          any(p.startswith("task 3 has no answer") for p in problems), problems)

    _answers, problems, _ignored = program.parse_answers("1 KEEP\n1 CLOSE done\n", tasks, ["1"])
    check("a second answer for one task is refused", any("a second time" in p for p in problems), problems)

    write_task(directory, 5, subject="Restored branch restored-1-2-abc: open its pull request or delete it")
    tasks = program.read_task_list(directory)
    for move in ("MOVE 940", "MOVE new Restored branch work"):
        answers, problems, _ignored = program.parse_answers(f"5 {move}\n", tasks, ["5"])
        check(f"a restored branch's task is never answered {move}, since only the task list's copy is closed by code",
              "5" not in answers and any("restored branch's task" in p and "answer it KEEP" in p
                                         and "CLOSE done" not in p for p in problems)
              and not any(p.startswith("task 5 has no answer") for p in problems), problems)
    answers, problems, _ignored = program.parse_answers("5 KEEP\n", tasks, ["5"])
    check("a restored branch's task may be answered KEEP", not problems and answers["5"].word == "KEEP", problems)


def run_review_cases(workspace: Path):
    directory = new_list(workspace, "review")
    write_task(directory, 1)
    write_task(directory, 2)
    write_task(directory, 3)
    write_task(directory, 4)
    write_task(directory, 5)
    before = {name: (directory / name).read_bytes() for name in os.listdir(directory)}
    code, text = program.review(directory, None, "testseat", NOW, workspace, checker=FakeChecker({}))
    check("with no answers file, every task needing an answer is named and nothing changes",
          code == program.EXIT_ANSWER_MISSING_OR_MALFORMED and "# task 5: subject 5" in text
          and "MOVE new <title>" in text
          and before == {name: (directory / name).read_bytes() for name in os.listdir(directory)}, text)

    code, text = program.review(directory, "1 CLOSE done\n", "testseat", NOW, workspace, checker=FakeChecker({}))
    check("a partial answers file changes nothing",
          code == program.EXIT_ANSWER_MISSING_OR_MALFORMED and read_task(directory, 1)["status"] == "pending"
          and "task 2 has no answer" in text, text)

    moves = []

    def fake_mover(target, task_ids, tasks, agent_seat, now, repository_root):
        moves.append((target, list(task_ids)))
        if target == 13:
            raise program.MoveFailed("ghi-issue-write.py exited 1: refused")
        number = target if isinstance(target, int) else 900
        return {"ghi": number, "pull_request": 5000 + number, "rerun_command": f"rerun {number}"}

    code, text = program.review(
        directory, "1 CLOSE done\n2 CLOSE not-needed\n3 KEEP\n4 MOVE 12\n5 MOVE 13\n", "testseat", NOW,
        workspace, checker=FakeChecker({}), mover=fake_mover)
    check("CLOSE marks the task completed and records the answer",
          read_task(directory, 1)["status"] == "completed"
          and read_task(directory, 2)["metadata"]["handoff_task_list_answer"].startswith("CLOSE not-needed"), text)
    check("KEEP leaves the task as it was", read_task(directory, 3)["status"] == "pending", text)
    rerun_ids = [name for name in os.listdir(directory)
                 if name.endswith(".json") and read_task(directory, name[:-5])["subject"]
                 == "Rerun ghi-issue-write.py for GHI 12"]
    check("a moved task is closed and replaced by one rerun task waiting on the pull request",
          read_task(directory, 4)["status"] == "completed" and len(rerun_ids) == 1
          and read_task(directory, rerun_ids[0][:-5])["metadata"]["prerequisites"] == [{"pr_merged": 5012}]
          and "rerun 12" in read_task(directory, rerun_ids[0][:-5])["description"], text)
    check("a failed move keeps its task open, reports it, and does not stop the review",
          code == program.EXIT_ANSWERS_CARRIED_OUT and read_task(directory, 5)["status"] == "pending"
          and "were not moved into GHI 13" in text, text)

    directory = new_list(workspace, "review-grouped")
    write_task(directory, 1)
    write_task(directory, 2)
    moves.clear()
    program.review(directory, "1 MOVE new Same title\n2 MOVE new Same title\n", "testseat", NOW, workspace,
                   checker=FakeChecker({}), mover=fake_mover)
    reruns = [name for name in os.listdir(directory) if name.endswith(".json")
              and read_task(directory, name[:-5])["subject"].startswith("Rerun ghi-issue-write.py")]
    check("tasks moved into one GHI make one move and one rerun task",
          moves == [("Same title", ["1", "2"])] and len(reruns) == 1, (moves, reruns))

    directory = new_list(workspace, "review-none")
    write_task(directory, 1, status="completed")
    code, text = program.review(directory, None, "testseat", NOW, workspace, checker=FakeChecker({}))
    check("a list with no task needing an answer passes with no answers file",
          code == program.EXIT_ANSWERS_CARRIED_OUT and "no open task needs an answer" in text, text)


def run_ghi_md_text_cases():
    text = "# A GHI\n\nBody.\n\n## Next action\n\nDo it.\n"
    added = program.ghi_md_with_tasks_added(text, ["### Task #1 of agent-seat s: x\n\nmoved\n"])
    check("a GHI-MD with no provisional additions gets the heading at its end, with the task under it",
          added.endswith("## Provisional additions (not yet vetted by the user)\n\n### Task #1 of agent-seat s: x\n\nmoved\n")
          and "## Next action\n\nDo it.\n" in added, added)
    existing = ("# A GHI\n\n## Provisional additions (not yet vetted by the user)\n\nearlier\n\n"
                "## Later section\n\ntext\n")
    added = program.ghi_md_with_tasks_added(existing, ["### Task #2 of agent-seat s: y\n"])
    check("a task goes at the end of an existing provisional additions section, before the next section",
          added.index("### Task #2") < added.index("## Later section")
          and added.index("earlier") < added.index("### Task #2"), added)
    fenced = ("# A GHI\n\n## Provisional additions (not yet vetted by the user)\n\nearlier\n\n"
              "```sh\n# a comment\nls\n```\n\n## Later section\n\ntext\n")
    task = {"subject": "z", "description": "moved"}
    added = program.ghi_md_with_tasks_added(fenced, [program.task_section_markdown("3", task, "s")])
    problem = provisional_check.provisional_additions_only_problem(
        provisional_check.markdown_parser(), fenced, added)
    check("a task goes after a fenced block holding a `#` line in the provisional section, and the check accepts it",
          "```\n\n**Task #3" in added and added.find("**Task #3") < added.index("## Later section")
          and problem is None, (problem, added))
    twice = ("# A GHI\n\n## Provisional additions (not yet vetted by the user)\n\na\n\n"
             "## Provisional additions (not yet vetted by the user)\n\nb\n")
    try:
        program.ghi_md_with_tasks_added(twice, ["x\n"])
        raised = None
    except program.MoveFailed as error:
        raised = str(error)
    check("a GHI-MD with the provisional additions heading twice fails the move",
          raised is not None and "2 times" in raised, raised)
    real_parser = program.provisional_additions_check.markdown_parser

    def unloadable_parser():
        raise program.provisional_additions_check.Stopped("the Markdown parser could not be loaded: test")

    program.provisional_additions_check.markdown_parser = unloadable_parser
    try:
        program.ghi_md_with_tasks_added(existing, ["x\n"])
        raised = None
    except program.MoveFailed as error:
        raised = str(error)
    finally:
        program.provisional_additions_check.markdown_parser = real_parser
    check("a Markdown parser that cannot be loaded fails the move",
          raised is not None and "could not be loaded" in raised, raised)
    section = program.task_section_markdown("4", {"subject": "w", "description": "x = (1,  \n     2)  \n\nend"}, "s")
    check("a moved description keeps each line's trailing spaces, and its blank lines stay empty",
          "    x = (1,  \n         2)  \n\n    end\n" in section, repr(section))
    section = program.task_section_markdown("5", {"subject": "v", "description": "  body  \n"}, "s", "##")
    check("a new GHI's description is trimmed whole, as the pairing key of a retried filing needs",
          section.endswith("session-handoff.\n\nbody\n"), repr(section))
    for description in ("moved", "", "  \n "):
        task = {"subject": "u", "description": description}
        for name, base in (
                ("two blank lines before the next heading",
                 "# A GHI\n\n## Provisional additions (not yet vetted by the user)\n\nearlier\n\n\n## Later\n\ntext\n"),
                ("a trailing blank line after the provisional section",
                 "# A GHI\n\n## Provisional additions (not yet vetted by the user)\n\nearlier\n\n"),
                ("a trailing blank line and no provisional section", "# A GHI\n\nBody.\n\n")):
            added = program.ghi_md_with_tasks_added(base, [program.task_section_markdown("6", task, "s")])
            problem = provisional_check.provisional_additions_only_problem(
                provisional_check.markdown_parser(), base, added)
            check(f"the check accepts a task with description {description!r} added to a GHI-MD with {name}",
                  problem is None and "**Task #6" in added, (problem, added))


def git(directory: Path, *arguments):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    return subprocess.run(["git", *arguments], cwd=str(directory), capture_output=True, text=True,
                          check=True, env=environment)


GHI_ISSUE_WRITE_STUB = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path
# Limits of its own, larger than the real writer's, so a test can tell which copy set the run's limit.
ADJUDICATION_TIMEOUT_SECONDS = 100000


def push_time_limit_seconds(environment):
    return 20000


if __name__ == "__main__":
    record = Path(os.environ["HANDOFF_TASK_LIST_TEST_GHI_ISSUE_WRITE_CALLS"])
    operation, path = sys.argv[1], Path(sys.argv[2])
    with record.open("a", encoding="utf-8") as stream:
        stream.write(operation + "\\n" + path.read_text(encoding="utf-8") + "\\n=====\\n")
    if "RULINGFAILS" in path.read_text(encoding="utf-8"):
        print("x" * 3000)
        print("Edited GHI 42. ghi-guide-agent thinks it repeats GHI 9.")
        print("Dispatch a forked subagent now to settle the entry in that file.")
        print("an open pull request already holds this file", file=sys.stderr)
        sys.exit(1)
    if "FAIL" in path.read_text(encoding="utf-8"):
        print("refused: too similar to GHI 7", file=sys.stderr)
        sys.exit(1)
    if "NOLINK" in path.read_text(encoding="utf-8"):
        sys.exit(0)
    if "STOPAFTERFILING" in path.read_text(encoding="utf-8"):
        print("https://github.com/nedsnodes/nedsnodes/issues/321")
        print("git push failed", file=sys.stderr)
        sys.exit(1)
    number = 321 if operation == "create" else int(path.name.split("-")[0])
    if operation == "create":
        print("https://github.com/nedsnodes/nedsnodes/issues/321")
    print("https://github.com/nedsnodes/nedsnodes/pull/654")
    if "LINKAFTER" in path.read_text(encoding="utf-8"):
        print("Ruling question: is this a duplicate of https://github.com/nedsnodes/nedsnodes/issues/888, "
              "as https://github.com/nedsnodes/nedsnodes/pull/999 asked?")
    if "NORESULT" in path.read_text(encoding="utf-8"):
        sys.exit(0)
    print(f"ghi-issue-write result: issue {number} pull request 654")
    print("Once the pull request from step 4 merges, pull main and rerun: scripts/ghi-issue-write.py "
          f"{operation} {path}")
    if "RULING" in path.read_text(encoding="utf-8"):
        print(f"{'Filed' if operation == 'create' else 'Edited'} GHI {number}. ghi-guide-agent thinks it repeats GHI 9.")
        print("The question is entry E1 of nedlern@ned-box:/home/nedlern/nedsnodes-logs/ghi-guide-agent/x.md, "
              "in the log-store, not in the pull request.")
        print("Dispatch a forked subagent now to settle the entry in that file.")
"""


def run_move_into_ghi_real_git_cases(workspace: Path):
    """move_tasks_into_ghi against a real git repository with a stub ghi-issue-write.py."""
    origin = workspace / "move" / "origin.git"
    seed = workspace / "move" / "seed"
    clone = workspace / "move" / "clone"
    origin.parent.mkdir(parents=True)
    git(origin.parent, "init", "--quiet", "--bare", "-b", "main", str(origin))
    git(origin.parent, "clone", "--quiet", str(origin), str(seed))
    (seed / "docs" / "issues").mkdir(parents=True)
    (seed / "docs" / "issues" / "42-an-open-ghi.md").write_text("# An open GHI\n\nBody.\n", encoding="utf-8")
    sub_headed = ("# A GHI with a subheading\n\nBody.\n\n## Provisional additions (not yet vetted by the user)\n\n"
                  "### An earlier addition\n\nOld.\n\n## Later section\n\nText.\n")
    (seed / "docs" / "issues" / "44-a-ghi-with-a-subheading.md").write_text(sub_headed, encoding="utf-8")
    (seed / "docs" / "issues" / "archived").mkdir()
    (seed / "docs" / "issues" / "archived" / "42-an-old-draft.md").write_text("# Old\n", encoding="utf-8")
    (seed / "docs" / "issues" / "archived" / "43-only-archived.md").write_text("# Old\n", encoding="utf-8")
    (seed / "scripts").mkdir()
    (seed / "scripts" / "ghi-issue-write.py").write_text(GHI_ISSUE_WRITE_STUB, encoding="utf-8")
    git(seed, "add", ".")
    git(seed, "commit", "--quiet", "-m", "seed")
    git(seed, "push", "--quiet", "origin", "main")
    git(origin.parent, "clone", "--quiet", str(origin), str(clone))
    calls = workspace / "move" / "ghi-issue-write-calls.txt"
    os.environ["HANDOFF_TASK_LIST_TEST_GHI_ISSUE_WRITE_CALLS"] = str(calls)
    tasks = {"4": {"id": "4", "subject": "Fix the thing", "description": "The whole story.", "status": "pending"},
             "5": {"id": "5", "subject": "FAIL this one", "description": "", "status": "pending"},
             "6": {"id": "6", "subject": "NOLINK", "description": "", "status": "pending"},
             "7": {"id": "7", "subject": "LINKAFTER", "description": "", "status": "pending"},
             "8": {"id": "8", "subject": "NORESULT", "description": "", "status": "pending"},
             "9": {"id": "9", "subject": "RULING", "description": "", "status": "pending"},
             "10": {"id": "10", "subject": "STOPAFTERFILING", "description": "", "status": "pending"},
             "11": {"id": "11", "subject": "A task whose description has headings",
                    "description": "## Reproduction\n\nRun it.\n\nSetext\n------\n\n[x]: https://example.com",
                    "status": "pending"},
             "12": {"id": "12", "subject": "RULINGFAILS", "description": "", "status": "pending"}}

    move = program.move_tasks_into_ghi(42, ["4"], tasks, "testseat", NOW, clone)
    recorded = calls.read_text(encoding="utf-8")
    check("an existing GHI's GHI-MD gets the task under the provisional additions heading, through edit",
          recorded.startswith("edit\n# An open GHI") and "## Provisional additions (not yet vetted by the user)" in recorded
          and "**Task #4 of agent-seat testseat: Fix the thing**" in recorded and "The whole story." in recorded
          and "### Task" not in recorded, recorded)
    edited = recorded[len("edit\n"):recorded.index("\n=====\n")]
    problem = provisional_check.provisional_additions_only_problem(
        provisional_check.markdown_parser(), "# An open GHI\n\nBody.\n", edited)
    check("the merge-lane's provisional-additions check accepts an edit that moves a task into a GHI",
          problem is None, problem)
    check("the move returns the GHI, its pull request and the rerun command",
          move == {"ghi": 42, "pull_request": 654,
                   "rerun_command": "scripts/ghi-issue-write.py edit docs/issues/42-an-open-ghi.md",
                   "ruling_question": ""}, move)
    check("the move leaves no worktree behind",
          len(git(clone, "worktree", "list").stdout.strip().splitlines()) == 1,
          git(clone, "worktree", "list").stdout)

    calls.unlink()
    program.move_tasks_into_ghi(44, ["11"], tasks, "testseat", NOW, clone)
    recorded = calls.read_text(encoding="utf-8")
    edited = recorded[len("edit\n"):recorded.index("\n=====\n")]
    problem = provisional_check.provisional_additions_only_problem(
        provisional_check.markdown_parser(), sub_headed, edited)
    check("the merge-lane's provisional-additions check accepts a task moved into a provisional section that "
          "holds a ### subheading, with a description holding headings and a link reference definition",
          problem is None and "## Reproduction" in edited, (problem, edited))

    calls.unlink()
    move = program.move_tasks_into_ghi("A new GHI", ["4"], tasks, "testseat", NOW, clone)
    recorded = calls.read_text(encoding="utf-8")
    check("a new GHI is filed through create, from a GHI-MD with the title and the task",
          recorded.startswith("create\n# A new GHI\n") and "## Task #4 of agent-seat testseat" in recorded, recorded)
    check("a new GHI's rerun command names the file create lands",
          move["ghi"] == 321 and move["pull_request"] == 654
          and move["rerun_command"].startswith("scripts/ghi-issue-write.py create docs/issues/321-"), move)

    try:
        program.move_tasks_into_ghi(42, ["5"], tasks, "testseat", NOW, clone)
        check("a ghi-issue-write.py that exits nonzero fails the move", False)
    except program.MoveFailed as error:
        check("a ghi-issue-write.py that exits nonzero fails the move, saying what it said",
              "exited 1" in str(error) and "too similar to GHI 7" in str(error), error)

    try:
        program.move_tasks_into_ghi(42, ["12"], tasks, "testseat", NOW, clone)
        check("a ghi-issue-write.py that raises a ruling question and then fails fails the move", False)
    except program.MoveFailed as error:
        check("a ruling question ghi-issue-write.py printed past the cut excerpt reaches a failed move's report",
              "ghi-guide-agent thinks it repeats GHI 9" in str(error)
              and "Dispatch a forked subagent now" in str(error), error)

    try:
        program.move_tasks_into_ghi(42, ["6"], tasks, "testseat", NOW, clone)
        check("a ghi-issue-write.py that prints nothing fails the move", False)
    except program.MoveFailed as error:
        check("a ghi-issue-write.py that prints nothing fails the move",
              "names no pull request it opened" in str(error), error)

    for target, created in ((42, 42), ("Another new GHI", 321)):
        move = program.move_tasks_into_ghi(target, ["7"], tasks, "testseat", NOW, clone)
        check(f"a link printed after the pull request link, in a ruling question, is not taken "
              f"as the move's pull request or GHI ({target!r})",
              move["ghi"] == created and move["pull_request"] == 654, move)

    try:
        program.move_tasks_into_ghi(42, ["8"], tasks, "testseat", NOW, clone)
        check("a ghi-issue-write.py that prints a pull request link but no result line fails the move", False)
    except program.MoveFailed as error:
        check("a ghi-issue-write.py that prints a pull request link but no result line fails the move",
              "names no pull request it opened" in str(error), error)

    try:
        program.move_tasks_into_ghi(43, ["4"], tasks, "testseat", NOW, clone)
        check("a GHI whose only file named for it is archived fails the move", False)
    except program.MoveFailed as error:
        check("a GHI whose only file named for it is archived fails the move",
              "0 GHI-MDs named for GHI 43" in str(error), error)

    for target in (42, "A ruled GHI"):
        calls.unlink()
        move = program.move_tasks_into_ghi(target, ["9"], tasks, "testseat", NOW, clone)
        check(f"ghi-guide-agent's ruling question, printed after the result line, is kept with the move ({target!r})",
              "ghi-guide-agent thinks it repeats GHI 9" in move["ruling_question"]
              and "Dispatch a forked subagent now" in move["ruling_question"], move)

    calls.unlink()
    later = datetime(2026, 12, 7, 3, 0, 0, tzinfo=timezone.utc)
    for when in (NOW, later):
        try:
            program.move_tasks_into_ghi("A stopped GHI", ["10"], tasks, "testseat", when, clone)
            check("a create that stops after filing fails the move", False)
        except program.MoveFailed:
            pass
    drafts = [entry.split("\n", 1)[1] for entry in calls.read_text(encoding="utf-8").split("\n=====\n") if entry]
    check("a create that stopped after filing is retried a week later with the same text, so "
          "ghi-issue-write.py's pairing key resumes the filed issue",
          len(drafts) == 2 and drafts[0] == drafts[1], drafts)

    try:
        program.move_tasks_into_ghi(42, ["4"], tasks, "testseat", NOW, workspace / "move")
        check("a fetch that fails fails the move", False)
    except program.MoveFailed as error:
        check("a fetch that fails fails the move", "git fetch origin main exited" in str(error), error)
    check("a failed move leaves no worktree behind",
          len(git(clone, "worktree", "list").stdout.strip().splitlines()) == 1,
          git(clone, "worktree", "list").stdout)


def run_ruling_question_carried_into_report_and_rerun_task_case(workspace: Path):
    directory = new_list(workspace, "ruling-question")
    write_task(directory, 1)
    tasks = program.read_task_list(directory)
    question = ("Edited GHI 12. ghi-guide-agent thinks it repeats GHI 9.\n"
                "Dispatch a forked subagent now to settle the entry in that file: run `printf 'a  b'`.")

    def mover(target, task_ids, tasks, agent_seat, now, repository_root):
        return {"ghi": 12, "pull_request": 77, "rerun_command": "rerun 12", "ruling_question": question}

    report = program.carry_out_answers({"1": program.Answer("MOVE", ghi_number=12)}, tasks, directory,
                                       "testseat", NOW, workspace, mover=mover)
    rerun = [task for task in program.read_task_list(directory).values()
             if task.get("subject") == program.RERUN_TASK_SUBJECT_TEMPLATE.format(number=12)]
    check("a ruling question ghi-issue-write.py raised at the move reaches the report, its lines as they were, "
          "and the rerun task",
          any(question in line for line in report)
          and len(rerun) == 1 and question in rerun[0].get("description", ""), (report, rerun))


def run_ruling_question_block_of_a_run_that_stopped_early_found_case(workspace: Path):
    module = program.ghi_issue_write_module()
    for name, number, operation, unknown in (("not fully filed", 12, "filed", False),
                                             ("not fully edited", 12, "edited", False),
                                             ("this run filed no GHI", None, "filed", False),
                                             ("whether a GHI was filed is unknown", None, "filed", True)):
        opening = module.ghi_issue_write_ruling_question_report_opening_words_build_from_whether_the_write_finished(
            number, operation, False, unknown)
        block = (f"{opening} ghi-guide-agent thinks "
                 "it repeats GHI 9.\nDispatch a forked subagent now to settle the entry in that file.")
        stdout = "wrote ghi-guide-agent's ruling question to somewhere\n" + block + "\n"
        check(f"the block ghi-issue-write.py prints when a run stopped early saying {name} is found whole",
              program.ruling_question_lines(stdout) == block, program.ruling_question_lines(stdout))


def run_ghi_issue_write_timeout_case(workspace: Path):
    module = program.ghi_issue_write_module()
    real = program.ghi_issue_write_timeout_seconds(program.REPOSITORY_ROOT / program.GHI_ISSUE_WRITE_RELATIVE_PATH)
    check("ghi-issue-write.py's run is allowed its adjudication, its push and its other calls",
          real >= module.ADJUDICATION_TIMEOUT_SECONDS + module.push_time_limit_seconds(os.environ) + 1, real)
    newer = workspace / "newer-ghi-issue-write.py"
    newer.write_text(GHI_ISSUE_WRITE_STUB, encoding="utf-8")
    check("the run's limit comes from the ghi-issue-write.py copy that runs, not this checkout's",
          program.ghi_issue_write_timeout_seconds(newer)
          == 100000 + 20000 + program.GHI_ISSUE_WRITE_OTHER_CALLS_SECONDS,
          program.ghi_issue_write_timeout_seconds(newer))


def run_rerun_task_write_failure_case(workspace: Path):
    directory = new_list(workspace, "rerun-write-fails")
    write_task(directory, 1)
    tasks = program.read_task_list(directory)

    def mover(target, task_ids, tasks, agent_seat, now, repository_root):
        os.chmod(directory, 0o555)
        return {"ghi": 12, "pull_request": 77, "rerun_command": "rerun 12"}

    try:
        report = program.carry_out_answers({"1": program.Answer("MOVE", ghi_number=12)}, tasks, directory,
                                           "testseat", NOW, workspace, mover=mover)
    finally:
        os.chmod(directory, 0o755)
    check("when the rerun task cannot be written, the moved task stays open and the report says what to run",
          read_task(directory, 1)["status"] == "pending"
          and any("rerun task could not be written" in line and "rerun 12" in line for line in report), report)


with tempfile.TemporaryDirectory() as temporary_directory_name:
    temporary_directory = Path(temporary_directory_name).resolve()
    run_which_tasks_need_an_answer_cases(temporary_directory)
    run_answer_parsing_cases(temporary_directory)
    run_review_cases(temporary_directory)
    run_ghi_md_text_cases()
    run_move_into_ghi_real_git_cases(temporary_directory)
    run_ruling_question_carried_into_report_and_rerun_task_case(temporary_directory)
    run_ruling_question_block_of_a_run_that_stopped_early_found_case(temporary_directory)
    run_ghi_issue_write_timeout_case(temporary_directory)
    if os.geteuid() != 0:
        run_rerun_task_write_failure_case(temporary_directory)

print()
if failures:
    print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("all cases passed")
