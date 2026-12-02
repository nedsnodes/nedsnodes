#!/usr/bin/env python3
"""Tests for nn-systems/cold-read/cold-read-cell-credential-files-outside-denied-directories-daily-check-user-alert-write.py.

Each case builds a scratch home directory and runs the program with HOME set to it, so the real home
directory, the real user-alerts directory and the real task lists are never read or written.

Run: python3 nn-systems/cold-read/tests/cold-read-cell-credential-files-outside-denied-directories-daily-check-user-alert-write-test.py
Prints one line per case and exits non-zero if any case fails.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = (Path(__file__).resolve().parents[1]
           / "cold-read-cell-credential-files-outside-denied-directories-daily-check-user-alert-write.py")
_specification = importlib.util.spec_from_file_location("credential_files_daily_check", PROGRAM)
program = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(program)

FAILURES = []
MESSAGES_NAMING_THE_PATTERNS = {}


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        print(f"      {detail!r}")
        FAILURES.append(name)


def make_file(home, relative):
    path = home / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("secret\n", encoding="utf-8")
    return path


def run(home):
    environment = dict(os.environ, HOME=str(home))
    return subprocess.run([sys.executable, str(PROGRAM)], env=environment, capture_output=True, text=True)


def pending_alerts(home):
    pending = home / ".local" / "state" / "nedsnodes" / "user-alerts" / "pending"
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(pending.glob("*.json"))]


@contextlib.contextmanager
def scratch_home():
    with tempfile.TemporaryDirectory() as directory:
        yield Path(directory).resolve()


@contextlib.contextmanager
def home_environment(home):
    saved = os.environ.get("HOME")
    os.environ["HOME"] = str(home)
    try:
        yield
    finally:
        os.environ["HOME"] = saved


with scratch_home() as home:
    # Files in what were once denied folders are reported too, since only the exact list protects a file now.
    reported = [make_file(home, "project/.env"), make_file(home, "a/b/github.token"),
                make_file(home, ".config/nedsnodes/new.token"), make_file(home, "nedsmessenger/secrets/a.token")]
    for relative in (".config/nedsnodes/ubuntu-claude.token", "nedsmessenger/.env", ".steam/steam.token",
                     "nedsnodes-logs/seats/test/.env", "project/.env.local", "project/token",
                     "other/.env/inside"):
        make_file(home, relative)
    result = run(home)
    alerts = pending_alerts(home)
    check("a *.token or .env file missing from CREDENTIAL_FILES_ON_NED_BOX is named in one user-alert, and no listed, "
          "ignored or log-store file, nor one merely like the patterns, is",
          result.returncode == 0 and len(alerts) == 1
          and alerts[0]["title"] == program.FOUND_TITLE and alerts[0]["action"] == program.FOUND_ACTION
          and alerts[0]["alert_text"].splitlines()[1:] == [str(path) for path in sorted(reported)],
          (result, alerts))
    MESSAGES_NAMING_THE_PATTERNS["the user-alert naming the files found"] = alerts[0]["alert_text"] if alerts else ""

with scratch_home() as home:
    make_file(home, ".config/nedsnodes/mac-claude.token")
    result = run(home)
    MESSAGES_NAMING_THE_PATTERNS["the report that no file was found"] = result.stdout
    check("with every credential-named file on the list, no user-alert is written and the exit is 0",
          result.returncode == 0 and pending_alerts(home) == [] and "The search found no file" in result.stdout,
          result)

if os.geteuid() != 0:
    with scratch_home() as home:
        make_file(home, "locked/.env")
        (home / "locked").chmod(0)
        try:
            result = run(home)
        finally:
            (home / "locked").chmod(0o755)
        check("a folder this user cannot read is skipped without failing, since the reviewers cannot read it either",
              result.returncode == 0 and pending_alerts(home) == [], result)

with scratch_home() as home:
    make_file(home, "project/.env")
    make_file(home, ".local/state/nedsnodes/user-alerts")
    result = run(home)
    check("when the user-alert naming the files cannot be written, the error is printed and the exit is 1",
          result.returncode == 1 and "could not be written" in result.stderr
          and str(home / "project" / ".env") in result.stdout, result)

check("a folder that vanished during the walk, like an unreadable one, is skipped",
      program._raise_unless_unreadable_or_gone(PermissionError()) is None
      and program._raise_unless_unreadable_or_gone(FileNotFoundError()) is None)
try:
    program._raise_unless_unreadable_or_gone(OSError(5, "Input/output error"))
    raised = False
except OSError:
    raised = True
check("an input/output error during the walk is raised", raised)


def walk_that_fails(home):
    raise OSError(5, "Input/output error")


def owner_tasks(home):
    tasks = home / ".claude" / "tasks" / f"nedsnodes-{JOB_OWNER}-tasks"
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(tasks.glob("*.json"))]


real_table = json.loads(program.SCHEDULED_JOBS_TABLE.read_text(encoding="utf-8"))
this_job = [job for job in real_table["jobs"] if job["name"] == program.JOB_NAME]
JOB_OWNER = this_job[0]["owner"] if this_job else None
check("the scheduled-jobs table names this program's job, runs this program under it, and gives it ned-box-helper "
      "as owner",
      len(this_job) == 1 and Path(this_job[0]["program"]).name == PROGRAM.name and JOB_OWNER == "ned-box-helper",
      this_job)


def task_write_that_fails(list_directory, subject, description):
    raise OSError(13, "Permission denied")


real_search = program.credential_named_files_missing_from_the_list
program.credential_named_files_missing_from_the_list = walk_that_fails
real_task_write = program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject
try:
    with scratch_home() as home, home_environment(home):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            exit_code = program.main([])
        tasks = owner_tasks(home)
        check("when the walk fails, a pending task on the job owner's task list says so, no user-alert is written, "
              "and the exit is 1",
              exit_code == 1 and pending_alerts(home) == [] and len(tasks) == 1
              and tasks[0]["subject"] == program.FAILED_TITLE and tasks[0]["status"] == "pending"
              and "Input/output error" in tasks[0]["description"]
              and program.FAILED_ACTION in tasks[0]["description"], (exit_code, tasks, errors.getvalue()))
        MESSAGES_NAMING_THE_PATTERNS["the task saying the walk failed"] = tasks[0]["description"] if tasks else ""
        MESSAGES_NAMING_THE_PATTERNS["the error printed when the walk failed"] = errors.getvalue()
        with contextlib.redirect_stderr(io.StringIO()):
            second_exit_code = program.main([])
        check("when the walk fails again while the task is open, no second task and no user-alert is written",
              second_exit_code == 1 and owner_tasks(home) == tasks and pending_alerts(home) == [],
              (second_exit_code, owner_tasks(home)))

    program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject = (
        task_write_that_fails)
    with scratch_home() as home, home_environment(home):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            exit_code = program.main([])
        alerts = pending_alerts(home)
        check("when the walk fails and the task write raises OSError, a user-alert says the walk failed and the "
              "exit is 1",
              exit_code == 1 and owner_tasks(home) == [] and len(alerts) == 1
              and alerts[0]["title"] == program.FAILED_TITLE and alerts[0]["action"] == program.FAILED_ACTION
              and "Input/output error" in alerts[0]["alert_text"] and "Permission denied" in errors.getvalue(),
              (exit_code, alerts, errors.getvalue()))
        MESSAGES_NAMING_THE_PATTERNS["the user-alert saying the walk failed"] = alerts[0]["alert_text"] if alerts else ""

    program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject = (
        real_task_write)
    real_table_path = program.SCHEDULED_JOBS_TABLE
    for case, table_text in (("is not JSON", "{"), ("does not list this job", '{"jobs": []}'),
                             ("gives this job no owner", json.dumps({"jobs": [{"name": program.JOB_NAME}]}))):
        with scratch_home() as home, home_environment(home):
            program.SCHEDULED_JOBS_TABLE = home / "scheduled-jobs-on-each-machine.json"
            program.SCHEDULED_JOBS_TABLE.write_text(table_text, encoding="utf-8")
            errors = io.StringIO()
            try:
                with contextlib.redirect_stderr(errors):
                    exit_code = program.main([])
            finally:
                program.SCHEDULED_JOBS_TABLE = real_table_path
            alerts = pending_alerts(home)
            check(f"when the walk fails and the scheduled-jobs table {case}, a user-alert says the walk failed and "
                  "the exit is 1",
                  exit_code == 1 and len(alerts) == 1 and alerts[0]["title"] == program.FAILED_TITLE
                  and "no \"owner\" agent-seat" in errors.getvalue(), (exit_code, alerts, errors.getvalue()))

    def task_linked_then_write_that_fails(list_directory, subject, description):
        raise program.agent_seat_task_list.AgentSeatTaskListNewPendingTaskLinkedThenWriteFailed(
            7, OSError(28, "No space left on device"))

    program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject = (
        task_linked_then_write_that_fails)
    with scratch_home() as home, home_environment(home):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            exit_code = program.main([])
        check("when the task writer puts the task on the list and then fails, no user-alert is written, the task's "
              "number and the error are printed, and the exit is 1",
              exit_code == 1 and pending_alerts(home) == [] and "task #7" in errors.getvalue()
              and "No space left on device" in errors.getvalue(), (exit_code, errors.getvalue()))
    program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject = (
        task_write_that_fails)

    real_write = program.user_alerts.user_alert_write_to_pending

    def write_that_fails(title, alert_text, action):
        raise OSError(28, "No space left on device")

    program.user_alerts.user_alert_write_to_pending = write_that_fails
    try:
        with scratch_home() as home, home_environment(home):
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                exit_code = program.main([])
            check("when the walk fails and neither the task nor the user-alert saying so can be written, every "
                  "error is printed and the exit is 1",
                  exit_code == 1 and "Input/output error" in errors.getvalue()
                  and "Permission denied" in errors.getvalue()
                  and "No space left on device" in errors.getvalue(), (exit_code, errors.getvalue()))
    finally:
        program.user_alerts.user_alert_write_to_pending = real_write
finally:
    program.credential_named_files_missing_from_the_list = real_search
    program.agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject = (
        real_task_write)

unnamed = {message: pattern for message, text in MESSAGES_NAMING_THE_PATTERNS.items()
           for pattern in program.cell_common.CREDENTIAL_FILE_NAME_PATTERNS if pattern not in text}
check("each message that says what the search looked for names every pattern of CREDENTIAL_FILE_NAME_PATTERNS",
      len(MESSAGES_NAMING_THE_PATTERNS) == 5 and not unnamed, (sorted(MESSAGES_NAMING_THE_PATTERNS), unnamed))

if FAILURES:
    print(f"\n{len(FAILURES)} case(s) FAILED:")
    for name in FAILURES:
        print(f"  - {name}")
    sys.exit(1)
print("\nall cases passed")
