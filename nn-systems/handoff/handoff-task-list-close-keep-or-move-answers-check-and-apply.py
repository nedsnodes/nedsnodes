#!/usr/bin/env python3
"""At a session-handoff, take the retiring agent's CLOSE, KEEP or MOVE answer for each open task
that waits on nothing, and carry the answers out.

The session-handoff writer, handoff-write-and-check-supervisor.py, calls this before it prunes
completed tasks; run alone, it prints which tasks need an answer.

WHICH TASKS NEED AN ANSWER. Every open task (pending or in_progress) of the agent-seat's task
list, except one that waits: a task whose blockedBy holds a task not completed, or whose
metadata.prerequisites holds a pull request not merged, a GHI not closed or an approval-walk
item not decided. Prerequisites are read as agent-seat-due-task-raise-hook.py reads them. A
condition GitHub did not answer counts as waiting, and is reported. A prerequisites list that
cannot be read waits on nothing it can name, so its task needs an answer. No task is closed
without an answer: a task's merged pull request or closed GHI can mean its work is due, not
done.

THE ANSWERS, one line per task in the answers file; a line that opens with `#` is ignored:

  <id> CLOSE done              the task's work is done
  <id> CLOSE not-needed        the task is no longer wanted
  <id> KEEP                    only this agent-seat can do it
  <id> MOVE <GHI number>       its text goes into that open GHI's GHI-MD
  <id> MOVE new <title>        its text becomes a new GHI with that title

A task that is a question waiting on the user, a commitment to him, or a user-ruling not yet
carried out is answered CLOSE only when its work is done. The program refuses `CLOSE
not-needed` for a task whose subject marks it as an approval-walk's unanswered question, and
refuses MOVE for a task `uncommitted-work-snapshots.py restore` opened, because
scripts/clean-worktrees.py closes that task on the task list and would never close a GHI;
answer that task KEEP. A refused answer counts as malformed.

WHAT EACH ANSWER DOES. CLOSE marks the task completed, recording the answer in its metadata, so
the writer's prune copies it to the log-store and removes it. KEEP changes nothing. MOVE groups
the tasks by GHI and runs scripts/ghi-issue-write.py once per GHI from a throwaway worktree cut
from origin/main: `edit` after adding each task, as a paragraph with no heading of its own, under the GHI-MD's
heading "Provisional additions (not yet vetted by the user)", or `create` on a new GHI-MD. The
added text holds no date, so a `create` that filed the issue and stopped before its pull request
is resumed, not refused, by the next session-handoff that moves the same tasks under the same
title. Not handled: a filing that stopped before its pull request while this program's added text
still held the session-handoff's date; ghi-issue-write.py refuses that one as already being
filed, so finish it by hand. Only when that run exits 0
and ghi-issue-write.py's result line names the pull request it opened are the
moved tasks marked completed and replaced by one task, "Rerun ghi-issue-write.py for GHI <number>", whose prerequisites wait on that pull request
merging, because the GHI does not show the text until the rerun after the merge. A failed move
keeps its tasks open and is reported; it does not stop the session-handoff. Not handled: another
writer changing a task's text while its MOVE runs, so that the task closed holds newer text than
the pull request.

Usage:
  handoff-task-list-close-keep-or-move-answers-check-and-apply.py [--answers-file <path>]
      --agent-seat <name>

Without --answers-file it lists the tasks that need an answer and changes nothing. With it, it
carries the answers out, or, when an answer is missing or malformed, changes nothing.

Exit codes: 0 the answers were carried out, a failed move included, or no task needs an answer,
or, without --answers-file, the tasks that need one were listed; 3 an answer is missing or
malformed, and nothing was changed; 1 no task list was found.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _load_module_by_path(module_name: str, path: Path):
    specification = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


due_task_hook = _load_module_by_path(
    "agent_seat_due_task_raise_hook", REPOSITORY_ROOT / "scripts" / "agent-seat-due-task-raise-hook.py")
new_task_write = _load_module_by_path(
    "agent_seat_task_list_new_pending_task_write__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools" / "agent_seat_task_list_new_pending_task_write__common.py")
work_snapshots = _load_module_by_path(
    "uncommitted_work_snapshots", REPOSITORY_ROOT / "nn-systems" / "handoff" / "uncommitted-work-snapshots.py")
task_file_rewrite = _load_module_by_path(
    "agent_seat_task_list_task_file_rewrite__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools" / "agent_seat_task_list_task_file_rewrite__common.py")
# The section's bounds come from the merge-lane's own check, so the tasks land where it looks for them.
provisional_additions_check = _load_module_by_path(
    "merge_lane_ghi_md_edit_provisional_additions_only_check",
    REPOSITORY_ROOT / "scripts"
    / "merge-lane-ghi-md-edit-pull-requests-provisional-additions-only-check-approve-and-merge.py")

GHI_ISSUE_WRITE_RELATIVE_PATH = Path("scripts") / "ghi-issue-write.py"
# Covers ghi-issue-write.py's gh and git calls other than its adjudication and its push, which
# ghi_issue_write_timeout_seconds adds from that program's own limits.
GHI_ISSUE_WRITE_OTHER_CALLS_SECONDS = 900
GIT_TIMEOUT_SECONDS = 120
GITHUB_REPOSITORY = due_task_hook.GITHUB_REPOSITORY
PROVISIONAL_ADDITIONS_HEADING = provisional_additions_check.PROVISIONAL_HEADING
ANSWER_METADATA_KEY = "handoff_task_list_answer"
RERUN_TASK_SUBJECT_TEMPLATE = "Rerun ghi-issue-write.py for GHI {number}"
# The openings of the blocks ghi-issue-write.py's report_open_ruling_questions prints last.
RULING_QUESTION_BLOCK_FIRST_LINE = re.compile(
    r"^(?:(?:Filed|Edited) GHI \d+\. ghi-guide-agent thinks "
    r"|GHI \d+ was not fully (?:filed|edited): |This run filed no GHI: "
    r"|Whether this run filed a GHI is unknown: "
    r"|could not read ghi-guide-agent's questions)")
# walk-me-through SKILL.md files an unanswered question as a task under this subject.
UNANSWERED_WALK_QUESTION_SUBJECT = re.compile(r"^Open Walk .*\bQuestion:")

CLOSE, KEEP, MOVE = "CLOSE", "KEEP", "MOVE"
CLOSE_REASONS = ("done", "not-needed")
ANSWER_LINE = re.compile(r"^(?P<id>[1-9][0-9]*)\s+(?P<word>CLOSE|KEEP|MOVE)(?:\s+(?P<rest>.*?))?\s*$")
TASKS_NEEDING_AN_ANSWER_HEADING = "The tasks needing an answer:"
EXIT_ANSWERS_CARRIED_OUT = 0
EXIT_REVIEW_FAILED = 1
EXIT_ANSWER_MISSING_OR_MALFORMED = 3

ANSWER_FORMAT_LINES = (
    "  <id> CLOSE done              the task's work is done",
    "  <id> CLOSE not-needed        the task is no longer wanted",
    "  <id> KEEP                    only this agent-seat can do it, because its CLAUDE.local.md "
    "gives it the file or skill the task concerns",
    "  <id> MOVE <GHI number>       anything else that an open GHI covers, its number in digits only: "
    "the session-handoff writer adds the task's text to that GHI's GHI-MD through scripts/ghi-issue-write.py",
    "  <id> MOVE new <title>        anything else: the session-handoff writer files a new GHI holding the "
    "task's text, titled with the rest of the line, unquoted",
    "<id> is the task's number alone, such as 412. The session-handoff writer closes, keeps and moves "
    "the tasks as answered; do not change them yourself.",
)


class Answer:
    def __init__(self, word: str, close_reason=None, ghi_number=None, new_title=None):
        self.word = word
        self.close_reason = close_reason
        self.ghi_number = ghi_number
        self.new_title = new_title

    def text(self) -> str:
        if self.word == CLOSE:
            return f"{CLOSE} {self.close_reason}"
        if self.word == MOVE:
            return f"{MOVE} {self.ghi_number}" if self.ghi_number else f"{MOVE} new {self.new_title}"
        return self.word


def single_line(text) -> str:
    return " ".join(str(text).split())


def task_sort_key(task_id: str):
    return (len(task_id), task_id)


def read_task_list(list_directory: Path) -> dict:
    """Every readable task by id, closed ones included for the blockedBy checks; raises OSError."""
    return due_task_hook.read_tasks(list_directory)


def waiting_conditions(task: dict):
    """The task's prerequisites as conditions, or None when it has none or they cannot be read."""
    metadata = task.get("metadata") if isinstance(task.get("metadata"), dict) else {}
    value = metadata.get(due_task_hook.PREREQUISITES_KEY)
    if value is None:
        return None
    try:
        return due_task_hook.parse_prerequisites(value)
    except due_task_hook.UnreadablePrerequisites:
        return None


def github_condition_checker():
    return due_task_hook.GitHubConditionChecker({}, time.time())


def tasks_needing_an_answer(tasks: dict, list_directory: Path, checker) -> "tuple[list, list]":
    """([open task ids needing an answer], [lines naming conditions GitHub did not answer])."""
    candidates = []
    github_conditions = []
    for task_id, task in tasks.items():
        if task.get("status") not in due_task_hook.OPEN_TASK_STATUSES:
            continue
        if due_task_hook.is_held_by_blockers(task, tasks, list_directory):
            continue
        conditions = waiting_conditions(task)
        candidates.append((task_id, conditions))
        github_conditions.extend((kind, number) for kind, number in conditions or []
                                 if kind in due_task_hook.CONDITION_KINDS)
    checker.answer_all_in_one_query(github_conditions)
    needing, unanswered = [], []
    for task_id, conditions in candidates:
        waits = False
        for kind, condition in conditions or []:
            answer = due_task_hook.condition_answer(kind, condition, checker)
            if "gh_failure" in answer:
                unanswered.append(f"task {task_id} counts as waiting, because GitHub did not say "
                                  f"whether its condition {kind} {condition} is met: {answer['gh_failure']}")
            if answer.get("met") is not True:
                waits = True
        if not waits:
            needing.append(task_id)
    return sorted(needing, key=task_sort_key), unanswered


def parse_answer(rest: str, word: str) -> "Answer | str":
    """The Answer, or a clause saying what is wrong with the line."""
    rest = rest or ""
    if word == KEEP:
        return Answer(KEEP) if not rest else "KEEP must have nothing after it"
    if word == CLOSE:
        if rest in CLOSE_REASONS:
            return Answer(CLOSE, close_reason=rest)
        return "CLOSE must be followed by done or not-needed"
    if re.fullmatch(r"[1-9][0-9]*", rest):
        return Answer(MOVE, ghi_number=int(rest))
    new_title = re.fullmatch(r"new\s+(\S.*)", rest)
    if new_title:
        return Answer(MOVE, new_title=new_title.group(1).strip())
    return "MOVE must be followed by a GHI number, or by new and the new GHI's title"


def parse_answers(text: str, tasks: dict, needing: list) -> "tuple[dict, list, list]":
    """({task id: Answer} for the tasks needing one, [problem lines], [lines ignored as not needed])."""
    answers, problems, ignored = {}, [], []
    refused_ids = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = ANSWER_LINE.match(stripped)
        if not match:
            problems.append(f"line {line_number} of the answers file is not in any of the forms below: {stripped}")
            continue
        task_id = match.group("id")
        parsed = parse_answer(match.group("rest"), match.group("word"))
        if isinstance(parsed, str):
            problems.append(f"line {line_number} of the answers file was refused, because {parsed}: {stripped}")
            refused_ids.add(task_id)
            continue
        if task_id not in needing:
            ignored.append(f"task {task_id} needs no answer now, so line {line_number} was ignored")
            continue
        if task_id in answers:
            problems.append(f"line {line_number} answers task {task_id} a second time")
            continue
        if (parsed.word == CLOSE and parsed.close_reason == "not-needed"
                and UNANSWERED_WALK_QUESTION_SUBJECT.search(str(tasks[task_id].get("subject", "")))):
            problems.append(f"line {line_number} of the answers file was refused, because task {task_id} "
                            "is a question waiting on the user: answer it CLOSE done once he has "
                            "answered it, and until then KEEP or MOVE")
            refused_ids.add(task_id)
            continue
        if (parsed.word == MOVE and str(tasks[task_id].get("subject", "")).startswith(
                work_snapshots.RESTORED_BRANCH_TASK_SUBJECT_PREFIX)):
            problems.append(f"line {line_number} of the answers file was refused, because task {task_id} "
                            "is a restored branch's task, which scripts/clean-worktrees.py closes on "
                            "this task list once its restore commit is on origin/main or held by no ref, "
                            "and a GHI it would never close: answer it KEEP, and leave the closing to "
                            "scripts/clean-worktrees.py")
            refused_ids.add(task_id)
            continue
        answers[task_id] = parsed
    for task_id in needing:
        if task_id not in answers and task_id not in refused_ids:
            problems.append(f'task {task_id} has no answer: "{single_line(tasks[task_id].get("subject", ""))}"')
    return answers, problems, ignored


def refusal_text(problems: list, tasks: dict, needing: list) -> str:
    lines = [
        "The session-handoff was not written, because these open tasks of yours wait on no open "
        "pull request, GHI or approval-walk item and each needs a CLOSE, KEEP or MOVE answer:",
        *(f"  {problem}" for problem in problems),
        "",
        "Write one answer per line for every task listed below, in one of these forms:",
        *ANSWER_FORMAT_LINES,
        "Some tasks are a question waiting on the user, a commitment to him, or a user-ruling not yet "
        "carried out. Answer such a task CLOSE only when its work is done; until then, answer it KEEP "
        "or MOVE.",
        "Lines that open with # and blank lines are ignored, and answers may stand anywhere in the file.",
        "",
        TASKS_NEEDING_AN_ANSWER_HEADING,
        *(f'# task {task_id}: {single_line(tasks[task_id].get("subject", ""))}' for task_id in needing),
    ]
    return "\n".join(lines)


def answer_metadata(answer: Answer, now: datetime) -> str:
    return f"{answer.text()} at the session-handoff of {now.strftime('%Y-%m-%dT%H:%M:%SZ')}"


def mark_completed(list_directory: Path, task_id: str, answer_record: str) -> None:
    """Rewrite the task as completed, re-reading it first so a change made since is kept."""
    path = list_directory / f"{task_id}.json"
    task = json.loads(path.read_text(encoding="utf-8"))
    task["status"] = due_task_hook.COMPLETED_TASK_STATUS
    metadata = task.get("metadata") if isinstance(task.get("metadata"), dict) else {}
    metadata[ANSWER_METADATA_KEY] = answer_record
    task["metadata"] = metadata
    task_file_rewrite.agent_seat_task_list_task_file_rewrite(path, task)


def run_command(command, cwd, timeout):
    return subprocess.run(command, cwd=str(cwd), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)


def task_section_markdown(task_id: str, task: dict, agent_seat: str, heading_level=None) -> str:
    """The task's text; under a heading of `heading_level`, or, with None, opening with a bold line
    and with the description indented as a code block, because the merge-lane's
    provisional-additions check refuses any added heading or link reference definition, and a
    description may hold either."""
    description = str(task.get("description") or "")
    # A new GHI's description is trimmed whole, because its text sets the filing's pairing key,
    # and a retried filing must make the key its first run made.
    if heading_level:
        description = description.strip()
    description = description.strip("\n") if description.strip() else ""
    name = f"Task #{task_id} of agent-seat {agent_seat}: {single_line(task.get('subject', ''))}"
    if description and not heading_level:
        description = "\n".join("    " + line if line else line for line in description.splitlines())
    return ((f"{heading_level} {name}" if heading_level else f"**{name}**") + "\n\n"
            "Moved here from that agent-seat's task list at a session-handoff.\n\n"
            + (description + "\n" if description else ""))


def ghi_md_with_tasks_added(text: str, sections: list) -> str:
    """The GHI-MD with each task section added at the end of its provisional additions section, as
    the merge-lane's provisional-additions check bounds it. Every line of `text` is kept as it is,
    blank lines included, because that check refuses an edit that changes a line outside the
    section. Raises MoveFailed when that check cannot parse the GHI-MD or finds the heading more
    than once."""
    insertion = "".join("\n" + section for section in sections).split("\n")
    # The check counts blank lines at the insertion's end as outside the section, and a section
    # whose description is empty ends in one.
    while insertion and not insertion[-1].strip(" \t"):
        insertion.pop()
    try:
        section = provisional_additions_check.provisional_section(
            provisional_additions_check.markdown_parser(), text, "tip of main")
    except provisional_additions_check.Stopped as error:
        raise MoveFailed(str(error)) from error
    if isinstance(section, str):
        raise MoveFailed(section)
    lines, _headings, _definitions, start, end = section
    if start is None:
        # The new section goes before the file's trailing blank lines, which the check counts
        # as outside it.
        end = next((index + 1 for index in range(len(lines) - 1, -1, -1) if lines[index].strip(" \t")), 0)
        insertion = ["", PROVISIONAL_ADDITIONS_HEADING] + insertion
    return "\n".join(lines[:end] + insertion + lines[end:])


def new_ghi_md(title: str, sections: list, agent_seat: str) -> str:
    return (f"# {title}\n\n"
            f"Filed from agent-seat {agent_seat}'s task list at a session-handoff; not yet vetted by the user.\n"
            + "".join("\n" + section for section in sections))


def ghi_issue_write_module():
    return _load_module_by_path("ghi_issue_write", REPOSITORY_ROOT / GHI_ISSUE_WRITE_RELATIVE_PATH)


def ghi_issue_write_timeout_seconds(writer_path: Path) -> float:
    """The limit for one run of the ghi-issue-write.py at writer_path, from that copy's own limits,
    since a checkout behind main can hold older ones."""
    module = _load_module_by_path("ghi_issue_write_that_runs", writer_path)
    return (module.ADJUDICATION_TIMEOUT_SECONDS + module.push_time_limit_seconds(os.environ)
            + GHI_ISSUE_WRITE_OTHER_CALLS_SECONDS)


def filed_ghi_md_path(worktree: Path, number: int) -> "Path | str":
    """The one GHI-MD named for the GHI, found by ghi-issue-write.py's own rule, or a clause saying
    why there is not one. A landed design that rule also finds carries no number in its name."""
    module = ghi_issue_write_module()
    try:
        paths = module.ghi_md_paths_for_issue(number, worktree, module.run, revision="HEAD")
    except (module.Refused, subprocess.SubprocessError, OSError) as error:
        return f"listing the GHI-MDs of GHI {number} on main failed: {single_line(error)}"
    matches = [path for path in paths if Path(path).name.startswith(f"{number}-")]
    if len(matches) != 1:
        return f"main holds {len(matches)} GHI-MDs named for GHI {number}, not one"
    return worktree / matches[0]


def ruling_question_lines(stdout: str) -> str:
    """ghi-issue-write.py's closing blocks about ghi-guide-agent's open ruling questions, or ""."""
    lines = (stdout or "").splitlines()
    start = next((index for index, line in enumerate(lines) if RULING_QUESTION_BLOCK_FIRST_LINE.match(line)), None)
    return "" if start is None else "\n".join(lines[start:]).strip()


def landed_path_of_new_ghi_md(number: int, title: str, source_name: str) -> str:
    return ghi_issue_write_module().create_ghi_landing_path_for_ghi_md(number, title, source_name)


class MoveFailed(Exception):
    """A move into a GHI did not finish; its tasks stay open."""


def move_tasks_into_ghi(target, task_ids, tasks, agent_seat, now, repository_root: Path) -> dict:
    """Run ghi-issue-write.py for one GHI from a throwaway worktree; return
    {"ghi": number, "pull_request": number, "rerun_command": text, "ruling_question": text or ""}.
    Raises MoveFailed."""
    fetched = run_command(["git", "fetch", "--quiet", "origin", "main"], repository_root, GIT_TIMEOUT_SECONDS)
    if fetched.returncode != 0:
        raise MoveFailed(f"git fetch origin main exited {fetched.returncode}: {single_line(fetched.stderr)}")
    parent = Path(tempfile.mkdtemp(prefix="handoff-task-list-move-"))
    worktree = parent / "worktree"
    added = run_command(["git", "worktree", "add", "--quiet", "--detach", str(worktree), "origin/main"],
                        repository_root, GIT_TIMEOUT_SECONDS)
    try:
        if added.returncode != 0:
            raise MoveFailed(f"git worktree add exited {added.returncode}: {single_line(added.stderr)}")
        if isinstance(target, int):
            sections = [task_section_markdown(task_id, tasks[task_id], agent_seat) for task_id in task_ids]
            path = filed_ghi_md_path(worktree, target)
            if isinstance(path, str):
                raise MoveFailed(path)
            path.write_text(ghi_md_with_tasks_added(path.read_text(encoding="utf-8"), sections), encoding="utf-8")
            relative = path.relative_to(worktree)
            command = [sys.executable, str(worktree / GHI_ISSUE_WRITE_RELATIVE_PATH), "edit", str(path),
                       "--why", f"adds tasks {', '.join('#' + task_id for task_id in task_ids)} of agent-seat "
                                f"{agent_seat}, moved at its session-handoff"]
        else:
            sections = [task_section_markdown(task_id, tasks[task_id], agent_seat, "##") for task_id in task_ids]
            path = worktree / "handoff-task-list-moved-tasks-new-ghi.md"
            path.write_text(new_ghi_md(target, sections, agent_seat), encoding="utf-8")
            command = [sys.executable, str(worktree / GHI_ISSUE_WRITE_RELATIVE_PATH), "create", str(path)]
        completed = run_command(command, worktree,
                                ghi_issue_write_timeout_seconds(worktree / GHI_ISSUE_WRITE_RELATIVE_PATH))
        said = (completed.stdout or "") + "\n" + (completed.stderr or "")
        ruling_question = ruling_question_lines(completed.stdout)
        # Kept whole, apart from the cut excerpt, so a ruling question for the user survives a failed move.
        also_said = ("\nBefore it failed, scripts/ghi-issue-write.py printed this question for the user; "
                     f"do what it says:\n{ruling_question}" if ruling_question else "")
        if completed.returncode != 0:
            raise MoveFailed(f"scripts/ghi-issue-write.py exited {completed.returncode}: {single_line(said)[:1500]}"
                             + also_said)
        result = ghi_issue_write_module().issue_and_pull_request_from_result_line(completed.stdout)
        if result is None or result[1] is None:
            raise MoveFailed("scripts/ghi-issue-write.py exited 0 but its result line names no pull request it "
                             f"opened: {single_line(said)[:1500]}" + also_said)
        number, pull_request = result
        if isinstance(target, int):
            rerun = f"scripts/ghi-issue-write.py edit {relative}"
        else:
            rerun = f"scripts/ghi-issue-write.py create {landed_path_of_new_ghi_md(number, target, path.name)}"
        return {"ghi": number, "pull_request": pull_request, "rerun_command": rerun,
                "ruling_question": ruling_question}
    finally:
        run_command(["git", "worktree", "remove", "--force", str(worktree)], repository_root, GIT_TIMEOUT_SECONDS)
        shutil.rmtree(parent, ignore_errors=True)


def rerun_task_description(move: dict, task_ids, tasks) -> str:
    moved = "; ".join(f'#{task_id} "{single_line(tasks[task_id].get("subject", ""))}"' for task_id in task_ids)
    return (f"The session-handoff moved these tasks into GHI {move['ghi']} through pull request "
            f"{move['pull_request']}: {moved}. Once that pull request merges, from a checkout of main, "
            f"run `{move['rerun_command']}`, so the GHI's body links the file that holds them."
            + (f"\n\nghi-issue-write.py also said, at the move:\n{move['ruling_question']}"
               if move.get("ruling_question") else ""))


def carry_out_answers(answers: dict, tasks: dict, list_directory: Path, agent_seat: str, now: datetime,
                      repository_root: Path, mover=move_tasks_into_ghi) -> list:
    """Carry the answers out; return one report line per change or failure."""
    report = []
    groups = {}
    for task_id in sorted(answers, key=task_sort_key):
        answer = answers[task_id]
        if answer.word == CLOSE:
            try:
                mark_completed(list_directory, task_id, answer_metadata(answer, now))
                report.append(f"task {task_id} closed ({answer.text()})")
            except (OSError, ValueError) as error:
                report.append(f"task {task_id} could not be closed and stays open: {error}")
        elif answer.word == MOVE:
            groups.setdefault(answer.ghi_number or answer.new_title, []).append(task_id)
    kept = sum(1 for answer in answers.values() if answer.word == KEEP)
    if kept:
        report.append(f"{kept} task(s) kept")
    for target, task_ids in groups.items():
        named = f"GHI {target}" if isinstance(target, int) else f'a new GHI "{target}"'
        try:
            move = mover(target, task_ids, tasks, agent_seat, now, repository_root)
        except (MoveFailed, OSError, subprocess.SubprocessError) as error:
            report.append(f"tasks {', '.join(task_ids)} were not moved into {named} and stay open: {error}. "
                          "The next session-handoff asks for their answers again.")
            continue
        rerun_id = None
        try:
            rerun_id = new_task_write.agent_seat_task_list_new_pending_task_write(
                list_directory, RERUN_TASK_SUBJECT_TEMPLATE.format(number=move["ghi"]),
                rerun_task_description(move, task_ids, tasks),
                metadata={due_task_hook.PREREQUISITES_KEY: [{due_task_hook.PULL_REQUEST_KIND: move["pull_request"]}]})
        except OSError as error:
            report.append(f"tasks {', '.join(task_ids)} are in pull request {move['pull_request']} for "
                          f"GHI {move['ghi']}, but the rerun task could not be written ({error}), so they "
                          f"stay open. Once that pull request merges, run `{move['rerun_command']}` "
                          "from a checkout of main, then close them.")
            continue
        for task_id in task_ids:
            try:
                mark_completed(list_directory, task_id,
                               f"MOVE into GHI {move['ghi']}, pull request {move['pull_request']}, "
                               f"rerun task #{rerun_id}, at the session-handoff of "
                               f"{now.strftime('%Y-%m-%dT%H:%M:%SZ')}")
            except (OSError, ValueError) as error:
                report.append(f"task {task_id} is moved into GHI {move['ghi']} but could not be closed: {error}")
        report.append(f"tasks {', '.join(task_ids)} moved into GHI {move['ghi']} by pull request "
                      f"{move['pull_request']}; task #{rerun_id} reruns ghi-issue-write.py once it merges"
                      + (f". ghi-issue-write.py also said:\n{move['ruling_question']}"
                         if move.get("ruling_question") else ""))
    return report


def review(list_directory: Path, answers_text, agent_seat: str, now: datetime, repository_root: Path,
           checker=None, mover=move_tasks_into_ghi) -> "tuple[int, str]":
    """(exit code, text): the refusal text on EXIT_ANSWER_MISSING_OR_MALFORMED, else the report."""
    tasks = read_task_list(list_directory)
    needing, unanswered = tasks_needing_an_answer(tasks, list_directory,
                                                  checker if checker is not None else github_condition_checker())
    if not needing:
        return EXIT_ANSWERS_CARRIED_OUT, "; ".join(["no open task needs an answer", *unanswered])
    answers, problems, ignored = parse_answers(answers_text or "", tasks, needing)
    if answers_text is None:
        problems = [f"{len(needing)} task(s), listed at the end, have no answer yet"]
    if problems:
        return EXIT_ANSWER_MISSING_OR_MALFORMED, refusal_text(problems, tasks, needing)
    report = carry_out_answers(answers, tasks, list_directory, agent_seat, now, repository_root, mover=mover)
    return EXIT_ANSWERS_CARRIED_OUT, "; ".join([*report, *ignored, *unanswered])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--answers-file", help="the file of CLOSE, KEEP or MOVE answers to carry out")
    parser.add_argument("--agent-seat", required=True, help="the agent-seat whose task list this is")
    parser.add_argument("--task-list-directory",
                        help="the task list directory; defaults to the one CLAUDE_CODE_TASK_LIST_ID names")
    arguments = parser.parse_args(argv)
    directory = (Path(arguments.task_list_directory) if arguments.task_list_directory
                 else due_task_hook.task_list_directory(Path.home(), os.environ))
    if directory is None:
        print("no task list: CLAUDE_CODE_TASK_LIST_ID is unset and --task-list-directory was not given",
              file=sys.stderr)
        return EXIT_REVIEW_FAILED
    if arguments.answers_file:
        answers_text = Path(arguments.answers_file).expanduser().read_text(encoding="utf-8")
        code, text = review(directory, answers_text, arguments.agent_seat, datetime.now(timezone.utc),
                            REPOSITORY_ROOT)
        print(text)
        return code
    tasks = read_task_list(directory)
    needing, unanswered = tasks_needing_an_answer(tasks, directory, github_condition_checker())
    for line in unanswered:
        print(line)
    if not needing:
        print("no open task needs an answer")
        return EXIT_ANSWERS_CARRIED_OUT
    print(f"{len(needing)} task(s) need an answer. Write one answer per line into a file, in one of these forms:")
    print("\n".join(ANSWER_FORMAT_LINES))
    print("\n".join(f'# task {task_id}: {single_line(tasks[task_id].get("subject", ""))}' for task_id in needing))
    return EXIT_ANSWERS_CARRIED_OUT


if __name__ == "__main__":
    sys.exit(main())
