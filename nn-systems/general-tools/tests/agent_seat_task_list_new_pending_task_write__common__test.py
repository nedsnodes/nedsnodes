#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/agent_seat_task_list_new_pending_task_write__common.py.

Run: python3 nn-systems/general-tools/tests/agent_seat_task_list_new_pending_task_write__common__test.py
Prints one line per case and exits non-zero if any case fails.
"""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "agent_seat_task_list_new_pending_task_write__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools"
    / "agent_seat_task_list_new_pending_task_write__common.py")
task_list = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(task_list)
write = task_list.agent_seat_task_list_new_pending_task_write

failures = 0


def check(name, condition, detail=None):
    global failures
    if condition:
        print(f"PASS  {name}")
    else:
        failures += 1
        print(f"FAIL  {name}: {detail!r}")


with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch)

    missing = root / "nedsnodes-gone-tasks"
    try:
        write(missing, "subject", "description")
        raised = None
    except FileNotFoundError as error:
        raised = str(error)
    check("a task list directory that does not exist raises FileNotFoundError naming it, and is "
          "not made", raised is not None and str(missing) in raised and not missing.exists(), raised)

    empty = root / "empty"
    empty.mkdir()
    task_id = write(empty, "the subject", "the description")
    written = json.loads((empty / "1.json").read_text(encoding="utf-8"))
    check("the first task of an empty list is 1, pending, with the subject and description given",
          task_id == 1 and written == {"id": "1", "subject": "the subject",
                                       "description": "the description", "status": "pending",
                                       "blocks": [], "blockedBy": []}, written)
    check("the high-water mark is raised to the new id, and no partial file is left",
          (empty / ".highwatermark").read_text(encoding="utf-8") == "1"
          and sorted(path.name for path in empty.iterdir()) == [".highwatermark", "1.json"],
          sorted(path.name for path in empty.iterdir()))

    with_metadata = root / "with-metadata"
    with_metadata.mkdir()
    write(with_metadata, "s", "d", {"branches": ["a-branch", "/a/worktree"]})
    write(with_metadata, "s", "d", {})
    first = json.loads((with_metadata / "1.json").read_text(encoding="utf-8"))
    second = json.loads((with_metadata / "2.json").read_text(encoding="utf-8"))
    check("metadata given is written as the task's metadata, an empty one included",
          first.get("metadata") == {"branches": ["a-branch", "/a/worktree"]}
          and first["status"] == "pending" and second.get("metadata", None) == {}, (first, second))

    numbered = root / "numbered"
    numbered.mkdir()
    for name in ("2.json", "9.json", "0.json", "10.json.bak", "notes.json", ".lock"):
        (numbered / name).write_text("{}", encoding="utf-8")
    check("the new id is one more than the highest task file, files not named <id>.json ignored",
          write(numbered, "s", "d") == 10, sorted(path.name for path in numbered.iterdir()))

    marked = root / "marked"
    marked.mkdir()
    (marked / "3.json").write_text("{}", encoding="utf-8")
    (marked / ".highwatermark").write_text("7\n", encoding="utf-8")
    check("a high-water mark above every task file, as after a deletion, is never reused",
          write(marked, "s", "d") == 8
          and (marked / ".highwatermark").read_text(encoding="utf-8") == "8",
          sorted(path.name for path in marked.iterdir()))

    raced = root / "raced"
    raced.mkdir()
    (raced / ".highwatermark").write_text("not a number", encoding="utf-8")
    (raced / "2.json").write_text("{}", encoding="utf-8")
    real_link = task_list.os.link
    links_tried = []

    def link_racing_claude_code(source, target):
        links_tried.append(target)
        if len(links_tried) > 5:
            raise RuntimeError("the task writer kept retrying one id")
        if Path(target).name == "3.json" and not Path(target).exists():
            Path(target).write_text('{"id": "3", "by": "claude code"}', encoding="utf-8")
        return real_link(source, target)

    task_list.os.link = link_racing_claude_code
    try:
        task_id = write(raced, "subject", "description")
    except RuntimeError as error:
        task_id = str(error)
    finally:
        task_list.os.link = real_link
    check("an id Claude Code takes at the same moment is skipped and its file kept, and a "
          "high-water mark that is not a number is ignored",
          task_id == 4 and json.loads((raced / "3.json").read_text())["by"] == "claude code"
          and json.loads((raced / "4.json").read_text())["subject"] == "subject"
          and not list(raced.glob("*.partial")), sorted(path.name for path in raced.iterdir()))

    refused = root / "refused"
    refused.mkdir()

    def link_refused(source, target):
        raise PermissionError(13, "Permission denied", str(target))

    task_list.os.link = link_refused
    try:
        write(refused, "subject", "description")
        raised = None
    except PermissionError as error:
        raised = error
    finally:
        task_list.os.link = real_link
    check("a task file that cannot be linked into place raises, not as a task that stands on the "
          "list, and leaves no partial file and no high-water mark",
          raised is not None and not isinstance(
              raised, task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError)
          and list(refused.iterdir()) == [], sorted(path.name for path in refused.iterdir()))

    # A second writer runs whole between the first writer's partial write and its rename.
    together = root / "together"
    together.mkdir()
    real_replace = task_list.os.replace
    second_writer = []

    def replace_after_a_second_writer(source, target):
        if not second_writer:
            second_writer.append(None)
            second_writer[0] = write(together, "second", "d")
        return real_replace(source, target)

    task_list.os.replace = replace_after_a_second_writer
    try:
        first_writer = write(together, "first", "d")
    except OSError as error:
        first_writer = error
    finally:
        task_list.os.replace = real_replace
    check("two writers on one list at once each write a task and raise nothing, and no partial "
          "file is left", first_writer == 1 and second_writer == [2]
          and json.loads((together / "1.json").read_text())["subject"] == "first"
          and json.loads((together / "2.json").read_text())["subject"] == "second"
          and not list(together.glob("*.partial")),
          (first_writer, second_writer, sorted(path.name for path in together.iterdir())))

    unwritable_mark = root / "unwritable-mark"
    unwritable_mark.mkdir()
    (unwritable_mark / ".highwatermark").mkdir()
    try:
        task_list.agent_seat_task_list_high_water_mark_write(unwritable_mark, 5)
        raised = None
    except OSError as error:
        raised = error
    check("a high-water mark that cannot be replaced raises OSError and leaves no partial file",
          raised is not None and sorted(path.name for path in unwritable_mark.iterdir())
          == [".highwatermark"], (raised, sorted(path.name for path in unwritable_mark.iterdir())))

    undecodable_mark = root / "undecodable-mark"
    undecodable_mark.mkdir()
    (undecodable_mark / ".highwatermark").write_bytes(b"\xff\xfe7")
    try:
        write(undecodable_mark, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    check("a high-water mark that is not UTF-8 raises OSError, keeps the mark and writes no task",
          raised is not None and not isinstance(raised, UnicodeDecodeError)
          and (undecodable_mark / ".highwatermark").read_bytes() == b"\xff\xfe7"
          and sorted(path.name for path in undecodable_mark.iterdir()) == [".highwatermark"],
          (raised, sorted(path.name for path in undecodable_mark.iterdir())))

    linked_then_failed = root / "linked-then-failed"
    linked_then_failed.mkdir()
    (linked_then_failed / ".highwatermark").mkdir()
    try:
        write(linked_then_failed, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    check("a writer that fails after linking the task raises the linked-then-failed error, an "
          "OSError carrying the task's id, with the task file in place and no partial file left",
          isinstance(raised, task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError)
          and raised.task_id == 1 and "task #1 stands on the list" in str(raised)
          and json.loads((linked_then_failed / "1.json").read_text())["subject"] == "subject"
          and not list(linked_then_failed.glob("*.partial")),
          (raised, sorted(path.name for path in linked_then_failed.iterdir())))

    unlink_failed = root / "unlink-failed"
    unlink_failed.mkdir()
    real_unlink = Path.unlink

    def unlink_refused(path, missing_ok=False):
        raise PermissionError(13, "Permission denied", str(path))

    Path.unlink = unlink_refused
    try:
        write(unlink_failed, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    finally:
        Path.unlink = real_unlink
    check("a writer that links the task, then cannot remove its partial file, raises the "
          "linked-then-failed error, carrying the id of the task on the list",
          isinstance(raised, task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError)
          and getattr(raised, "task_id", None) == 1 and "task #1 stands on the list" in str(raised)
          and json.loads((unlink_failed / "1.json").read_text())["subject"] == "subject",
          (raised, sorted(path.name for path in unlink_failed.iterdir())))

    # The writer's docstring names this case as not handled.
    updated = root / "updated"
    updated.mkdir()

    def task_updated_then_mark_write_failed(list_directory, value):
        task_path = Path(list_directory) / f"{value}.json"
        task = json.loads(task_path.read_text())
        task["status"] = "in_progress"
        new_path = Path(list_directory) / "update.partial"
        new_path.write_text(json.dumps(task))
        new_path.replace(task_path)
        raise OSError("disk full")

    real_mark_write = task_list.agent_seat_task_list_high_water_mark_write
    task_list.agent_seat_task_list_high_water_mark_write = task_updated_then_mark_write_failed
    try:
        write(updated, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    finally:
        task_list.agent_seat_task_list_high_water_mark_write = real_mark_write
    check("a writer whose task is updated by a replaced file after the link, then fails, raises "
          "the plain OSError, and the updated task stays on the list",
          type(raised) is OSError and str(raised) == "disk full"
          and json.loads((updated / "1.json").read_text())["status"] == "in_progress",
          (raised, sorted(path.name for path in updated.iterdir())))

    # The list is replaced by an empty one between the link and the high-water mark write.
    replaced = root / "replaced"
    replaced.mkdir()
    real_mark_write = task_list.agent_seat_task_list_high_water_mark_write

    def list_replaced_then_mark_write_failed(list_directory, value):
        Path(list_directory).rename(root / "replaced-moved-away")
        Path(list_directory).mkdir()
        raise OSError("the list was replaced")

    task_list.agent_seat_task_list_high_water_mark_write = list_replaced_then_mark_write_failed
    try:
        write(replaced, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    finally:
        task_list.agent_seat_task_list_high_water_mark_write = real_mark_write
    check("a writer whose list is replaced after the link, then fails, raises a plain OSError, "
          "not the error that says the task stands on the list",
          raised is not None and not isinstance(
              raised, task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError)
          and list(replaced.iterdir()) == [], (raised, sorted(path.name for path in replaced.iterdir())))

    # The replacement list already holds an unrelated task with the id just linked.
    replaced_holding_id = root / "replaced-holding-id"
    replaced_holding_id.mkdir()

    def list_replaced_by_one_holding_the_id_then_mark_write_failed(list_directory, value):
        Path(list_directory).rename(root / "replaced-holding-id-moved-away")
        Path(list_directory).mkdir()
        (Path(list_directory) / f"{value}.json").write_text(
            json.dumps({"id": str(value), "subject": "An unrelated task"}))
        raise OSError("the list was replaced")

    task_list.agent_seat_task_list_high_water_mark_write = (
        list_replaced_by_one_holding_the_id_then_mark_write_failed)
    try:
        write(replaced_holding_id, "subject", "description")
        raised = None
    except OSError as error:
        raised = error
    finally:
        task_list.agent_seat_task_list_high_water_mark_write = real_mark_write
    check("a writer whose list is replaced after the link by one already holding that id, then "
          "fails, raises a plain OSError, not the error that says the task stands on the list",
          raised is not None and not isinstance(
              raised, task_list.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError),
          (raised, sorted(path.name for path in replaced_holding_id.iterdir())))

    # --- A task written unless an open task has the subject ---
    find = task_list.agent_seat_task_list_open_task_with_subject_find
    write_unless = (
        task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject)

    absent = root / "absent"
    check("no open task is found on a list directory that does not exist",
          find(absent, "the subject") is None)
    try:
        write_unless(absent, "the subject", "description")
        raised = None
    except FileNotFoundError as error:
        raised = error
    check("writing unless an open task has the subject: a list directory that does not exist "
          "raises FileNotFoundError, and is not made",
          raised is not None and not absent.exists(), raised)

    unless = root / "unless"
    unless.mkdir()
    first = write_unless(unless, "the subject", "first")
    check("with no open task of the subject, the task is written, and its id and True are "
          "returned", first == (1, True)
          and json.loads((unless / "1.json").read_text())["description"] == "first", first)
    second = write_unless(unless, "the subject", "second")
    check("with an open task of the subject, none is written, and that task's id and False are "
          "returned", second == (1, False) and not (unless / "2.json").exists()
          and json.loads((unless / "1.json").read_text())["description"] == "first", second)
    other = write_unless(unless, "the subject, longer", "other")
    check("an open task of another subject does not stop the write", other == (2, True), other)

    task = json.loads((unless / "1.json").read_text())
    (unless / "1.json").write_text(json.dumps({**task, "status": "in_progress"}))
    found = find(unless, "the subject")
    check("a task marked in_progress is found, with its id",
          found == (1, {**task, "status": "in_progress"}), found)
    (unless / "1.json").write_text(json.dumps({**task, "status": "completed"}))
    found = find(unless, "the subject")
    check("a task marked completed is not found", found is None, found)
    again = write_unless(unless, "the subject", "again")
    check("after the subject's task is completed, a new one is written", again == (3, True), again)

    passed_over = root / "passed-over"
    passed_over.mkdir()
    (passed_over / "1.json").write_text("{not json")
    (passed_over / "2.json").write_text("[]")
    (passed_over / "3.json").write_bytes(b"\xff")
    (passed_over / "4.json").symlink_to(root / "file-deleted-since-the-listing")
    (passed_over / "notes.json").write_text(json.dumps({"subject": "the subject"}))
    for number in (10, 9):
        (passed_over / f"{number}.json").write_text(json.dumps(
            {"id": str(number), "subject": "the subject", "status": "pending"}))
    found = find(passed_over, "the subject")
    check("a file that holds no task, or is gone since the listing, is passed over, a file whose "
          "name is no task id is not read, and the lowest-numbered open task is found",
          found is not None and found[0] == 9, found)

    unreadable = root / "unreadable"
    unreadable.mkdir()
    (unreadable / "1.json").mkdir()
    for name, call in (("find", lambda: find(unreadable, "the subject")),
                       ("write", lambda: write_unless(unreadable, "the subject", "description"))):
        try:
            call()
            raised = None
        except OSError as error:
            raised = error
        check(f"a task file that cannot be read raises OSError ({name})",
              isinstance(raised, IsADirectoryError), raised)

if failures:
    print(f"\n{failures} case(s) failed")
    sys.exit(1)
print("\nall cases passed")
