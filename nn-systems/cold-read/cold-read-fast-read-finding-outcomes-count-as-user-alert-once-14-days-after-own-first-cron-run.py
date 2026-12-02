#!/usr/bin/env python3
"""On the first run at least 14 days (14 times 24 hours) after this program's own first run, count how often each
cold-read-fast-read question's findings were applied and declined, and write that count, a table with a row per
question, as one user-alert, which becomes an item of the user's approval-walk; every later run only says that the
alert was written before.

    python3 <this file>

It runs once a day on ned-box, from the table nn-systems/general-tools/scheduled-jobs-on-each-machine.json,
which nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py installs as this cron line:
    15 8 * * * /usr/bin/python3 /home/nedlern/Projects/nedsnodes/nn-systems/cold-read/cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run.py >> /home/nedlern/.claude/cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run.log 2>&1

Cron has no schedule that runs once, so the program keeps its own state, in STATE_RELATIVE_TO_HOME under the home
directory read from HOME: `first-run.json`, written on its first run with that time, which starts the 14 days;
`user-alert-written.json`, written once the alert is, with the alert's id, after which every run only says the alert
was written before; and
`failed-count-task.json`, with the id of the task a failed count wrote, as the next paragraph says. The count is
nn-systems/cold-read/cold-read-fast-read-finding-outcomes-applied-and-declined-count-per-question.py's, over the
log-store's cold-read-records, and the alert is written through
nn-systems/general-tools/user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py. The
alert's action asks for this job's removal from the table, since it has done its one count.

A count that cannot be made is not the user's to hear of: it becomes a pending task on OWNING_AGENT_SEAT's task
list, `~/.claude/tasks/nedsnodes-<OWNING_AGENT_SEAT>-tasks/`, one task however many days it fails, and a user-alert
only when that task cannot be written. The program records the task's id in `failed-count-task.json` and reads only
that task, never the rest of the list, so a task file it did not write that cannot be read delays nothing. When an
agent has marked that task completed or deleted it, the next failed count writes a new one. The first run that makes
the count marks that task completed, before it writes the count's user-alert. When `failed-count-task.json` cannot be
read, as when it is empty, a failed count writes a new task and records that task's id in its place, and a count that
is made writes its user-alert and names the file, since it cannot tell which task to mark completed. When it is a
directory, the id cannot be recorded either, so every failed count writes another task until the directory is removed.
When the task file it names cannot be read, a failed count keeps the recorded id and writes no new task, since that
task may still be open.

Two cases are not handled. The program trusts the recorded id without checking the task's subject, so a task of
another program that reused the id would be marked completed. And a task file the program cannot look at, as when the
task list's directory denies search, is taken as deleted.

Exit status: 0 when the program waits, wrote the alert, or wrote it before. 1 when the count could not be made,
trying again on the next day's run; when `first-run.json` cannot be read; or when a task, an alert or a state file
could not be written, or the earlier failed count's task could not be marked completed. Its output
goes to the cron log above.
"""
import argparse
import datetime
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
THIS_PROGRAM = "nn-systems/cold-read/cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run.py"
JOB_NAME = "cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run"
STATE_RELATIVE_TO_HOME = Path(".local") / "state" / "nedsnodes" / JOB_NAME
FIRST_RUN_FILE_NAME = "first-run.json"
USER_ALERT_WRITTEN_FILE_NAME = "user-alert-written.json"
FAILED_COUNT_TASK_FILE_NAME = "failed-count-task.json"
DAYS_AFTER_FIRST_RUN = 14


def _load(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


outcomes_count = _load("cold_read_fast_read_finding_outcomes_applied_and_declined_count_per_question",
                       HERE / "cold-read-fast-read-finding-outcomes-applied-and-declined-count-per-question.py")
agent_seat_task_list = _load(
    "agent_seat_task_list_new_pending_task_write__common",
    HERE.parent / "general-tools" / "agent_seat_task_list_new_pending_task_write__common.py")
agent_seat_task_file = _load(
    "agent_seat_task_list_task_file_rewrite__common",
    HERE.parent / "general-tools" / "agent_seat_task_list_task_file_rewrite__common.py")
user_alerts = _load(
    "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common",
    HERE.parent / "general-tools" / "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py")

COUNT_TITLE = "How often agents applied each cold-read-fast-read question's findings, over two weeks"
COUNT_TEXT_OPENING = (
    "Since cold-read-fast-read.py began asking agents to record whether they applied or declined each finding of a "
    "fast read, and the approval-walk began refusing to present an item until they had, two weeks have passed. "
    "The table counts every finding outcome in the log-store's cold-read-records, by the question that raised the "
    "finding. An \"applied\" is the agent's own word; nothing checks it.\n\n")
COUNT_ACTION = (
    "Only the user can decide, from the table, whether to keep, change or drop a question of the cold-read-fast-read, "
    "and whether agents keep recording outcomes. Present the table with a recommendation for each question. An "
    f"agent on ned-box should also remove the job {JOB_NAME} from "
    "nn-systems/general-tools/scheduled-jobs-on-each-machine.json in a pull request, since it has made its one count "
    "and only says so on each later run.")
OWNING_AGENT_SEAT = "cold-read-improvement"
# No date or error in the subject, which stays the same on each failed day's task.
THIS_PROGRAM_ON_NED_BOX = f"/home/nedlern/Projects/nedsnodes/{THIS_PROGRAM}"
FAILED_TASK_SUBJECT = (f"The two-week count of cold-read-fast-read finding outcomes could not be made: run "
                       f"{THIS_PROGRAM_ON_NED_BOX} by hand on ned-box and fix the cause")
FAILED_TITLE = "The two-week count of cold-read-fast-read finding outcomes could not be made"
FAILED_ACTION = (
    f"An agent on ned-box can run python3 {THIS_PROGRAM_ON_NED_BOX} by hand, read the error it prints, and fix its cause; the job "
    "tries again each day, and writes the count's user-alert once a run succeeds.")


def owning_agent_seat_task_list_directory():
    return Path.home() / ".claude" / "tasks" / f"nedsnodes-{OWNING_AGENT_SEAT}-tasks"


def failed_count_task_record():
    return state_directory() / FAILED_COUNT_TASK_FILE_NAME


def failed_count_task_id_recorded():
    """Return the task id FAILED_COUNT_TASK_FILE_NAME records, or None when there is no such file. Raises OSError,
    ValueError and KeyError."""
    try:
        text = failed_count_task_record().read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return json.loads(text)["task_id"]


def failed_count_task_file(task_id):
    return owning_agent_seat_task_list_directory() / f"{task_id}.json"


def failed_count_task_open(task_id):
    """Return the task with that id when it is on the list and not marked completed; otherwise None. Raises OSError
    and ValueError."""
    task_file = failed_count_task_file(task_id)
    if not task_file.is_file():
        return None
    try:
        text = task_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    task = json.loads(text)
    return None if task.get("status") == "completed" else task


def failed_count_task_or_user_alert_write(text):
    """Write the failed count as a pending task for OWNING_AGENT_SEAT, unless the task an earlier failed count wrote
    is still open, and record its id; when the task cannot be written, write a user-alert instead. Print which, on
    stderr."""
    list_directory, record = owning_agent_seat_task_list_directory(), failed_count_task_record()
    try:
        open_task_id = failed_count_task_id_recorded()
    except (OSError, ValueError, KeyError) as record_error:
        print(f"The state file {record}, which records the id of the task an earlier failed count wrote, could not be "
              f"read ({record_error!r}), so this run writes a new task and records its id in that file in place of "
              f"what it holds.", file=sys.stderr)
        open_task_id = None
    if open_task_id is not None:
        try:
            still_open = failed_count_task_open(open_task_id) is not None
        except (OSError, ValueError) as task_read_error:
            print(f"Task #{open_task_id}'s file {failed_count_task_file(open_task_id)}, which an earlier failed count "
                  f"wrote, could not be read ({task_read_error!r}). That task may still be open, so this run writes no "
                  f"new task and keeps its id in {record}; a count that is made fails the same way until the cause "
                  f"the error names is fixed.", file=sys.stderr)
            return
        if still_open:
            print(f"Task #{open_task_id} in {list_directory}, which an earlier failed count wrote for agent-seat "
                  f"{OWNING_AGENT_SEAT}, is still open, so this run's failed count writes no new task; that task already says "
                  f"to run python3 {THIS_PROGRAM_ON_NED_BOX} by hand on ned-box and fix the cause.", file=sys.stderr)
            return
    try:
        list_directory.mkdir(parents=True, exist_ok=True)
        try:
            task_id = agent_seat_task_list.agent_seat_task_list_new_pending_task_write(
                list_directory, FAILED_TASK_SUBJECT, f"{text}\n\n{FAILED_ACTION} That run marks this task completed.")
        except agent_seat_task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError as linked_error:
            task_id = linked_error.task_id
            print(f"Wrote task #{task_id} in {list_directory} for agent-seat {OWNING_AGENT_SEAT}. The task-list "
                  f"writer then failed to update the list's .highwatermark ({linked_error!r}), but the task stands, so "
                  f"no user-alert is written and nothing needs doing about the failed update.", file=sys.stderr)
        else:
            print(f"Wrote task #{task_id} in {list_directory} for agent-seat {OWNING_AGENT_SEAT}.", file=sys.stderr)
    except OSError as task_error:
        print(f"The task for {OWNING_AGENT_SEAT} saying so could not be written, so a user-alert is written "
              f"instead: {task_error!r}", file=sys.stderr)
        try:
            user_alerts.user_alert_write_to_pending(FAILED_TITLE, text, FAILED_ACTION)
        except OSError as alert_error:
            print(f"The user-alert saying so could not be written either, so no alert reached pending/: "
                  f"{alert_error!r}", file=sys.stderr)
        return
    try:
        write_json(record, {"task_id": str(task_id)})
    except OSError as error:
        print(f"Task #{task_id} was written in {list_directory}, but the state file {record}, which records the task's "
              f"id, could not be written ({error!r}). So the next failed two-week count of cold-read-fast-read finding "
              f"outcomes writes another task and tries this file again, and a count that is made leaves task "
              f"#{task_id} open, for an agent of {OWNING_AGENT_SEAT} to mark completed. Fix the cause the error names.",
              file=sys.stderr)


def failed_count_open_task_mark_completed(task_id):
    """Mark the task with that id completed when it is open; return whether it was. Raises OSError and ValueError."""
    task = failed_count_task_open(task_id)
    if task is None:
        return False
    agent_seat_task_file.agent_seat_task_list_task_file_rewrite(failed_count_task_file(task_id),
                                                               {**task, "status": "completed"})
    return True


def state_directory():
    return Path.home() / STATE_RELATIVE_TO_HOME


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cold-read-records", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--now", type=datetime.datetime.fromisoformat, help=argparse.SUPPRESS)
    arguments = parser.parse_args(argv)
    now = arguments.now or datetime.datetime.now(datetime.timezone.utc)
    state = state_directory()
    written_file, first_run_file = state / USER_ALERT_WRITTEN_FILE_NAME, state / FIRST_RUN_FILE_NAME
    try:
        if written_file.is_file():
            print(f"The count's user-alert was written before, as {written_file} says; nothing to do. The job "
                  f"{JOB_NAME} can be removed from the scheduled jobs table.")
            return 0
        if not first_run_file.is_file():
            write_json(first_run_file, {"first_run": now.isoformat(timespec="seconds")})
            print(f"First run: the count is made {DAYS_AFTER_FIRST_RUN} days from now, "
                  f"{(now + datetime.timedelta(days=DAYS_AFTER_FIRST_RUN)).date().isoformat()}.")
            return 0
        due = (datetime.datetime.fromisoformat(json.loads(first_run_file.read_text(encoding="utf-8"))["first_run"])
               + datetime.timedelta(days=DAYS_AFTER_FIRST_RUN))
    except (OSError, ValueError, KeyError) as error:
        print(f"The state in {state} could not be read or written, so no count was made: {error!r}", file=sys.stderr)
        return 1
    if now < due:
        print(f"Waiting: the count is made on {due.date().isoformat()}.")
        return 0
    directory, tried = (arguments.cold_read_records, None) if arguments.cold_read_records else (
        outcomes_count.log_store_cold_read_records_directory())
    try:
        if directory is None:
            raise outcomes_count.RecordsDirectoryUnreadable(
                f"the log-store's cold-read-records directory is not reachable at "
                f"{' or '.join(str(path) for path in tried)}")
        table, unreadable = outcomes_count.cold_read_fast_read_finding_outcomes_count_table(directory)
    except outcomes_count.RecordsDirectoryUnreadable as error:
        text = f"No finding outcomes were counted: {error.args[0]}"
        print(text, file=sys.stderr)
        failed_count_task_or_user_alert_write(text)
        return 1
    try:
        task_id = failed_count_task_id_recorded()
    except (OSError, ValueError, KeyError) as error:
        print(f"The state file {failed_count_task_record()}, which records the id of the task an earlier failed count "
              f"wrote, could not be read ({error!r}), so this run cannot tell which task to mark completed and writes "
              f"the count's user-alert without doing so. A task in {owning_agent_seat_task_list_directory()} whose "
              f"subject begins {FAILED_TITLE!r} and whose status is not completed is that task: an agent of "
              f"{OWNING_AGENT_SEAT} marks it completed.", file=sys.stderr)
        task_id = None
    if task_id is not None:
        task_file = failed_count_task_file(task_id)
        try:
            completed = failed_count_open_task_mark_completed(task_id)
        except (OSError, ValueError) as error:
            print(f"The two-week count of cold-read-fast-read finding outcomes was made, but task #{task_id}, which an "
                  f"earlier failed count wrote, could not be read or marked completed in its file {task_file} "
                  f"({error!r}), so the count's user-alert was not written. Each day's run makes the count again and "
                  f"retries, and fails the same way until the cause the error names is fixed. Fix it, or set the "
                  f"task's \"status\" to \"completed\" in that file; the next run, or python3 {THIS_PROGRAM_ON_NED_BOX} "
                  f"run by hand on ned-box, then writes the alert, exits 0 and prints that it wrote it.", file=sys.stderr)
            return 1
        if completed:
            print(f"Marked task #{task_id} of {OWNING_AGENT_SEAT}, an earlier failed count, completed.")
    text = COUNT_TEXT_OPENING + table + (
        "\nThese outcomes files could not be read, so the table leaves them out:\n" + "\n".join(unreadable)
        if unreadable else "")
    print(text)
    try:
        alert_id = user_alerts.user_alert_write_to_pending(COUNT_TITLE, text, COUNT_ACTION)
    except OSError as error:
        print(f"The count's user-alert could not be written, so no alert reached pending/; the next run tries "
              f"again: {error!r}", file=sys.stderr)
        return 1
    try:
        write_json(written_file, {"user_alert_id": alert_id, "written_at": now.isoformat(timespec="seconds")})
    except OSError as error:
        print(f"User-alert {alert_id} was written, but {written_file} could not be, so the next run writes the "
              f"count again: {error!r}", file=sys.stderr)
        return 1
    print(f"This program wrote user-alert {alert_id} into the user-alerts pending/ folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
