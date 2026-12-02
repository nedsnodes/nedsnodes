#!/usr/bin/env python3
"""Cases for nn-systems/cold-read/cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run.py,
each run as a subprocess with a scratch HOME, so its state and the user-alerts it writes stay in the scratch
directory: the first run starts the 14 days; a run before they pass waits; the run after writes the count as one
user-alert and every later run writes none; a count that cannot be made becomes one pending task for
cold-read-improvement, or a user-alert when the task cannot be written, and the run that then makes the count marks
the task completed, even when another task file on the list cannot be read; a task the writer links and then fails
after stands, with no user-alert; a record of the task's id that cannot be read makes a failed count write a new task
and record it, with no user-alert, and lets a count that is made write its user-alert, as does a record that is a directory; a recorded task whose file
cannot be read is kept, with no new task, and one deleted between the check that it is there and its read is
taken as gone; a task list whose .highwatermark is not UTF-8 makes a failed count write a
user-alert; and each failure, a count that cannot be made, a state file that cannot be read, an alert that
cannot be written and a state file that cannot be written after it, exits 1.

Run: python3 nn-systems/cold-read/tests/cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run-test.py
Prints one line per case and exits non-zero if any case fails.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

JOB_NAME = "cold-read-fast-read-finding-outcomes-count-as-user-alert-once-14-days-after-own-first-cron-run"
PROGRAM = Path(__file__).resolve().parents[1] / f"{JOB_NAME}.py"
FIRST_RUN = "2026-12-01T08:15:00+00:00"
THIRTEEN_DAYS_LATER = "2026-12-14T08:15:00+00:00"
FOURTEEN_DAYS_LATER = "2026-12-15T08:15:00+00:00"

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def described(result):
    return f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}"


def run(home, now, records):
    return subprocess.run([sys.executable, str(PROGRAM), "--now", now, "--cold-read-records", str(records)],
                          capture_output=True, text=True, env=dict(os.environ, HOME=str(home)))


def state(home):
    return home / ".local" / "state" / "nedsnodes" / JOB_NAME


def tasks(home):
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    return [json.loads(path.read_text()) for path in sorted(task_list.glob("*.json"))] if task_list.is_dir() else []


def pending_alerts(home):
    pending = home / ".local" / "state" / "nedsnodes" / "user-alerts" / "pending"
    return [json.loads(path.read_text()) for path in sorted(pending.glob("*.json"))] if pending.is_dir() else []


with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch)
    records = scratch / "cold-read-records"
    (records / "a-2026-12-02").mkdir(parents=True)
    (records / "a-2026-12-02" / "cold-read-fast-read.md").write_text("## Question 2: Where you struggled\n\n1. x\n")
    (records / "a-2026-12-02" / "cold-read-fast-read-finding-outcomes.json").write_text(json.dumps(
        {"findings": [{"finding": "Q2.1", "question": 2, "number": 1, "outcome": "applied"}]}))

    home = scratch / "home"
    first = run(home, FIRST_RUN, records)
    check("the first run records its time, says when the count is due, writes no alert, and exits 0",
          first.returncode == 0 and "the count is made 14 days from now, 2026-12-15" in first.stdout
          and json.loads((state(home) / "first-run.json").read_text())["first_run"] == FIRST_RUN
          and pending_alerts(home) == [], described(first))
    waiting = run(home, THIRTEEN_DAYS_LATER, records)
    check("a run before the 14 days have passed waits, writing no alert",
          waiting.returncode == 0 and "Waiting: the count is made on 2026-12-15." in waiting.stdout
          and pending_alerts(home) == [], described(waiting))
    due = run(home, FOURTEEN_DAYS_LATER, records)
    alerts = pending_alerts(home)
    check("the run once 14 days have passed writes the count's table as one user-alert, whose action asks for "
          "this job's removal, records that it did, and exits 0",
          due.returncode == 0 and len(alerts) == 1
          and alerts[0]["title"] == ("How often agents applied each cold-read-fast-read question's findings, "
                                     "over two weeks")
          and "| Question 2, Where you struggled | 1 | 0 | 100% |" in alerts[0]["alert_text"]
          and f"remove the job {JOB_NAME}" in alerts[0]["action"]
          and json.loads((state(home) / "user-alert-written.json").read_text())["user_alert_id"] == alerts[0]["id"],
          described(due))
    later = run(home, "2026-12-16T08:15:00+00:00", records)
    check("every later run writes no alert and says the count's alert was written before",
          later.returncode == 0 and len(pending_alerts(home)) == 1 and "was written before" in later.stdout,
          described(later))

    home = scratch / "home-count-fails"
    run(home, FIRST_RUN, records)
    failed = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    written = tasks(home)
    check("a count that cannot be made writes one pending task for cold-read-improvement, whose subject holds no "
          "date or error, and no user-alert; it records no count, and exits 1, so the next run tries again",
          failed.returncode == 1 and len(written) == 1 and written[0]["status"] == "pending"
          and written[0]["subject"].startswith(
              "The two-week count of cold-read-fast-read finding outcomes could not be made")
          and "2026" not in written[0]["subject"] and "cannot be listed" not in written[0]["subject"]
          and "cannot be listed" in written[0]["description"]
          and pending_alerts(home) == [] and not (state(home) / "user-alert-written.json").exists(),
          described(failed))
    again = run(home, "2026-12-16T08:15:00+00:00", scratch / "no-such-records")
    check("a second day's failed count leaves the open task as it is, writing no second task and no alert, exit 1",
          again.returncode == 1 and len(tasks(home)) == 1 and pending_alerts(home) == []
          and "Task #1 in " in again.stderr and "is still open, so this run's failed count writes no new task" in again.stderr, described(again))
    recovered = run(home, "2026-12-17T08:15:00+00:00", records)
    check("the run that then makes the count marks the open task completed and writes the count's user-alert",
          recovered.returncode == 0 and [task["status"] for task in tasks(home)] == ["completed"]
          and len(pending_alerts(home)) == 1 and "Marked task #1" in recovered.stdout, described(recovered))

    home = scratch / "home-count-fails-and-task-unwritable"
    run(home, FIRST_RUN, records)
    (home / ".claude").mkdir()
    (home / ".claude" / "tasks").write_text("a file where the folder should be")
    no_task = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    alerts = pending_alerts(home)
    check("a count that cannot be made, whose task cannot be written, writes a user-alert saying so instead, exit 1",
          no_task.returncode == 1 and len(alerts) == 1
          and alerts[0]["title"] == "The two-week count of cold-read-fast-read finding outcomes could not be made"
          and "cannot be listed" in alerts[0]["alert_text"]
          and "could not be written, so a user-alert is written instead" in no_task.stderr, described(no_task))

    home = scratch / "home-count-fails-and-task-and-alert-unwritable"
    run(home, FIRST_RUN, records)
    (home / ".claude").mkdir()
    (home / ".claude" / "tasks").write_text("a file where the folder should be")
    (home / ".local" / "state" / "nedsnodes" / "user-alerts").write_text("a file where the folder should be")
    neither = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    check("a count that cannot be made, whose task and alert cannot be written either, says all three on stderr, "
          "exit 1",
          neither.returncode == 1 and "No finding outcomes were counted" in neither.stderr
          and "could not be written, so a user-alert is written instead" in neither.stderr
          and "The user-alert saying so could not be written either" in neither.stderr, described(neither))

    home = scratch / "home-open-task-unmarkable"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    task_list.chmod(0o500)
    try:
        unmarked = run(home, "2026-12-16T08:15:00+00:00", records)
    finally:
        task_list.chmod(0o700)
    check("a count made whose earlier failure's open task cannot be marked completed says so on stderr, writes no "
          "count alert yet, and exits 1, so the next run tries again",
          unmarked.returncode == 1 and "could not be read or marked completed" in unmarked.stderr
          and pending_alerts(home) == [] and [task["status"] for task in tasks(home)] == ["pending"],
          described(unmarked))

    home = scratch / "home-unrelated-task-unreadable"
    run(home, FIRST_RUN, records)
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    task_list.mkdir(parents=True)
    unrelated = task_list / "1.json"
    unrelated.write_text(json.dumps({"id": "1", "subject": "another program's task", "status": "pending"}))
    unrelated.chmod(0o000)
    try:
        failed = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
        made = run(home, "2026-12-16T08:15:00+00:00", records)
    finally:
        unrelated.chmod(0o600)
    check("while a task file this job did not write cannot be read, a failed count writes its own task, and the "
          "count made the next day marks that task completed, writes the count's user-alert, and exits 0",
          failed.returncode == 1 and "Wrote task #2" in failed.stderr
          and made.returncode == 0 and len(pending_alerts(home)) == 1 and "Marked task #2" in made.stdout
          and json.loads((task_list / "2.json").read_text())["status"] == "completed",
          f"{described(failed)}; {described(made)}")

    home = scratch / "home-task-record-unwritable"
    run(home, FIRST_RUN, records)
    (state(home) / "failed-count-task.json").mkdir()
    unrecorded = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    check("a failed count whose task is written but whose task id cannot be recorded says so, asks for no hand edit "
          "of the state file, writes no user-alert, and exits 1",
          unrecorded.returncode == 1 and "Task #1 was written" in unrecorded.stderr
          and "leaves task #1 open" in unrecorded.stderr and "by hand" not in unrecorded.stderr
          and pending_alerts(home) == [] and [task["status"] for task in tasks(home)] == ["pending"],
          described(unrecorded))

    home = scratch / "home-task-record-empty-on-failed-count"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    (state(home) / "failed-count-task.json").write_text("")
    empty_record = run(home, "2026-12-16T08:15:00+00:00", scratch / "no-such-records")
    check("a failed count whose task-id record is empty names that file, writes a new task and records its id there, "
          "writes no user-alert, and exits 1",
          empty_record.returncode == 1 and "failed-count-task.json, which records the id" in empty_record.stderr
          and "could not be written" not in empty_record.stderr and "Wrote task #2" in empty_record.stderr
          and pending_alerts(home) == [] and len(tasks(home)) == 2
          and json.loads((state(home) / "failed-count-task.json").read_text()) == {"task_id": "2"},
          described(empty_record))

    home = scratch / "home-task-record-not-json-on-made-count"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    (state(home) / "failed-count-task.json").write_text("not json")
    malformed_record = run(home, "2026-12-16T08:15:00+00:00", records)
    check("a count made whose task-id record is not JSON names that file and the open task's subject, writes the "
          "count's user-alert, and exits 0",
          malformed_record.returncode == 0 and "failed-count-task.json, which records the id" in malformed_record.stderr
          and "The two-week count of cold-read-fast-read finding outcomes could not be made" in malformed_record.stderr
          and len(pending_alerts(home)) == 1 and [task["status"] for task in tasks(home)] == ["pending"],
          described(malformed_record))

    home = scratch / "home-recorded-task-unreadable-on-failed-count"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    (task_list / "1.json").write_text("garbage")
    kept = run(home, "2026-12-16T08:15:00+00:00", scratch / "no-such-records")
    check("a failed count whose recorded task's file cannot be read keeps the recorded id, says so, writes no new "
          "task and no user-alert, and exits 1",
          kept.returncode == 1 and "Task #1's file" in kept.stderr and "writes no new task" in kept.stderr
          and sorted(path.name for path in task_list.glob("*.json")) == ["1.json"] and pending_alerts(home) == []
          and json.loads((state(home) / "failed-count-task.json").read_text()) == {"task_id": "1"},
          described(kept))

    home = scratch / "home-recorded-task-deleted-during-read"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    spec = importlib.util.spec_from_file_location("count_job_under_test", PROGRAM)
    count_job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(count_job)
    real_home, real_read_text = os.environ["HOME"], Path.read_text

    def read_text_after_deletion(path, *arguments, **keywords):
        if path.name == "1.json":
            path.unlink()
        return real_read_text(path, *arguments, **keywords)

    os.environ["HOME"], Path.read_text = str(home), read_text_after_deletion
    try:
        deleted_during_read = count_job.failed_count_task_open("1")
    except OSError as error:
        deleted_during_read = error
    finally:
        os.environ["HOME"], Path.read_text = real_home, real_read_text
    check("a recorded task whose file is deleted after the check that it is there and before its read is taken as "
          "gone, not as unreadable", deleted_during_read is None, deleted_during_read)

    home = scratch / "home-highwatermark-not-utf-8"
    run(home, FIRST_RUN, records)
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    task_list.mkdir(parents=True)
    (task_list / ".highwatermark").write_bytes(b"\xff")
    undecodable = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    check("a failed count whose task list's .highwatermark is not UTF-8 writes the fallback user-alert, exit 1",
          undecodable.returncode == 1 and len(pending_alerts(home)) == 1
          and "could not be written, so a user-alert is written instead" in undecodable.stderr,
          described(undecodable))

    home = scratch / "home-task-record-a-directory-on-made-count"
    run(home, FIRST_RUN, records)
    run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    (state(home) / "failed-count-task.json").unlink()
    (state(home) / "failed-count-task.json").mkdir()
    directory_record = run(home, "2026-12-16T08:15:00+00:00", records)
    check("a count made whose task-id record is a directory names that file, writes the count's user-alert, and "
          "exits 0",
          directory_record.returncode == 0
          and "failed-count-task.json, which records the id" in directory_record.stderr
          and len(pending_alerts(home)) == 1, described(directory_record))

    home = scratch / "home-task-linked-then-writer-failed"
    run(home, FIRST_RUN, records)
    task_list = home / ".claude" / "tasks" / "nedsnodes-cold-read-improvement-tasks"
    (task_list / ".highwatermark" / "a-directory-where-the-file-should-be").mkdir(parents=True)
    linked = run(home, FOURTEEN_DAYS_LATER, scratch / "no-such-records")
    check("a failed count whose task the writer links and then fails after says the task stands, writes no "
          "user-alert, records the task, and exits 1",
          linked.returncode == 1 and "Wrote task #1" in linked.stderr and "the task stands" in linked.stderr
          and "could not be written" not in linked.stderr and pending_alerts(home) == []
          and [task["status"] for task in tasks(home)] == ["pending"]
          and json.loads((state(home) / "failed-count-task.json").read_text()) == {"task_id": "1"},
          described(linked))

    home = scratch / "home-state-unreadable"
    state(home).mkdir(parents=True)
    (state(home) / "first-run.json").write_text("not json")
    unreadable = run(home, FOURTEEN_DAYS_LATER, records)
    check("a first-run file that cannot be read is reported on stderr, with no count and no alert, exit 1",
          unreadable.returncode == 1 and "could not be read or written, so no count was made" in unreadable.stderr
          and pending_alerts(home) == [], described(unreadable))

    home = scratch / "home-alert-unwritable"
    run(home, FIRST_RUN, records)
    (home / ".local" / "state" / "nedsnodes" / "user-alerts").write_text("a file where the folder should be")
    unwritable = run(home, FOURTEEN_DAYS_LATER, records)
    check("an alert that cannot be written is reported on stderr, the count not recorded as done, exit 1",
          unwritable.returncode == 1 and "The count's user-alert could not be written" in unwritable.stderr
          and not (state(home) / "user-alert-written.json").exists(), described(unwritable))

    home = scratch / "home-done-file-unwritable"
    run(home, FIRST_RUN, records)
    (state(home) / "user-alert-written.json").mkdir()
    not_recorded = run(home, FOURTEEN_DAYS_LATER, records)
    check("an alert written whose record of being written cannot be saved is reported on stderr, exit 1",
          not_recorded.returncode == 1 and len(pending_alerts(home)) == 1
          and "could not be, so the next run writes the count again" in not_recorded.stderr, described(not_recorded))

print()
if failures:
    print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("all cases passed")
