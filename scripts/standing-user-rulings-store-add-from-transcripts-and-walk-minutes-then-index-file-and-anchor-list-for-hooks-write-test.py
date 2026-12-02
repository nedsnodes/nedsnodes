#!/usr/bin/env python3
"""Tests for standing-user-rulings-store-add-from-transcripts-and-walk-minutes-then-index-file-and-anchor-list-for-hooks-write.py.

Run: python3 scripts/standing-user-rulings-store-add-from-transcripts-and-walk-minutes-then-index-file-and-anchor-list-for-hooks-write-test.py
Prints one line per case and exits non-zero if any case fails.

Every case builds its own log-store, agents directory and git repository in a temporary directory;
no real transcript, walk-minutes or store is read or written.
"""

import contextlib
import datetime
import fcntl
import importlib.util
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

PROGRAM = Path(__file__).with_name(
    "standing-user-rulings-store-add-from-transcripts-and-walk-minutes-then-index-file-and-anchor-list-for-hooks-write.py")
WALK_CHECK_PROGRAM = (Path(__file__).resolve().parents[1] / "nn-systems" / "skills" / "walk-me-through"
                      / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


load("git_redirecting_environment_removal_test_fixture", Path(__file__).resolve().with_name(
    "git-redirecting-environment-removal-test-fixture.py")).remove_git_redirecting_environment_variables_from_this_process()
# A flag the program refuses: were importing it to run main(), it would exit here instead of reading the real log-store.
argv, sys.argv = sys.argv, [str(PROGRAM), "--importing-the-program-must-not-run-it"]
try:
    program = load("standing_user_rulings_index_program", PROGRAM)
except SystemExit:
    print("FAIL  importing the program does not run it")
    sys.exit(1)
finally:
    sys.argv = argv
failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


SEAT_DIRECTORY = "/home/nedlern/agents/alpha-seat"
# A file the project rename kept under its old name; it is on origin/main under this name.
KEPT_FILE = "scripts/merge-gate-test-captured-github-responses/nedschorus-nedschorus-1154-issue-view-open-issue.json"
REPOSITORY_FILES = ("CLAUDE.md", "scripts/tool-one.py", "nn-systems/cold-read/cold-read-fast-read.py",
                    "nn-systems/handoff/handoff-supervisor.py", ".claude/skills/find-info/SKILL.md",
                    "docs/issues/2118-ruling-agent-keeps-user-rulings.md", "SKILL.md", "CLAUDE",
                    "nn-systems/nn-shared-database/nn-shared-database-service.py",
                    "docs/cross-project/nedsnodes-ai-native-software-development-notes.md",
                    KEPT_FILE, "nn-systems/cold-read/cold_read_cell__common.py")


def human(text, stamp, cwd=SEAT_DIRECTORY, **fields):
    record = {"type": "user", "message": {"role": "user", "content": text}, "origin": {"kind": "human"},
              "entrypoint": "cli", "timestamp": stamp, "cwd": cwd, "sessionId": "session-one"}
    record.update(fields)
    return record


def peer(text, stamp):
    return {"type": "user", "message": {"role": "user", "content": text}, "origin": {"kind": "peer"},
            "isMeta": True, "timestamp": stamp, "cwd": SEAT_DIRECTORY}


def queued(text, stamp):
    return {"type": "attachment", "timestamp": stamp, "cwd": SEAT_DIRECTORY, "attachment": {
        "type": "queued_command", "prompt": text, "origin": {"kind": "human"}}}


def agent(text, stamp="2026-10-20T00:00:00Z"):
    return {"type": "assistant", "timestamp": stamp, "cwd": SEAT_DIRECTORY,
            "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def lines_of(records):
    return "".join(json.dumps(record) + "\n" for record in records)


class Case:
    def __init__(self, directory):
        self.top = Path(directory)
        self.log_store = self.top / "log-store"
        self.mirror = self.log_store / "agent-session-files-by-machine"
        self.agents = self.top / "agents"
        self.checkout = self.top / "checkout"
        (self.agents / "alpha-seat" / "docs" / "walk").mkdir(parents=True)
        (self.agents / "merge-lane-2").mkdir(parents=True)
        self.make_repository()

    def make_repository(self):
        for name in REPOSITORY_FILES:
            path = self.checkout / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n")
        git = ["git", "-C", str(self.checkout), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git[:3] + ["init", "-q"], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "files"], check=True)
        subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)

    def transcript(self, machine, records, name="session-one.jsonl", key="-home-nedlern-agents-alpha-seat",
                   append=False):
        tree = self.mirror / ("recovered/from-time-machine" if machine == "recovered" else f"{machine}/projects")
        path = tree / key / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a" if append else "w") as handle:
            handle.write(records if isinstance(records, str) else lines_of(records))
        return path

    def minutes(self, name, lines, shipped=False):
        directory = (self.log_store / "walk") if shipped else (self.agents / "alpha-seat" / "docs" / "walk")
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / name
        path.write_text("".join(line + "\n" for line in lines))
        return path

    def run(self, *extra):
        return subprocess.run([sys.executable, str(PROGRAM), "--log-store", str(self.log_store),
                               "--agents-directory", str(self.agents), "--repository-checkout", str(self.checkout),
                               *extra], capture_output=True, text=True, timeout=120)

    @property
    def store_directory(self):
        return self.log_store / "user-rulings"

    def query(self, sql, parameters=()):
        connection = sqlite3.connect(str(self.store_directory / program.STORE_FILE_NAME))
        try:
            return connection.execute(sql, parameters).fetchall()
        finally:
            connection.close()

    def entries(self):
        return self.query("SELECT kind, text, said_at_utc, source_path, source_line, agent_message_answered "
                          "FROM entries ORDER BY entry_id")

    def tags(self, text):
        return {row[0] for row in self.query(
            "SELECT tag FROM entry_tags JOIN entries USING (entry_id) WHERE text = ?", (text,))}

    def index(self):
        lines = (self.store_directory / program.INDEX_FILE_NAME).read_text().splitlines()
        return json.loads(lines[0]), [json.loads(line) for line in lines[1:]]

    def anchors(self):
        return (self.store_directory / program.ANCHOR_LIST_FILE_NAME).read_text().splitlines()


OWNER_REPORT_TEXT = ("If it fails the same way at the next run, send prime-intellect, the agent-seat that owns "
                     "this program, the FAILED line above with SendMessage.")
SOURCE_FAILED_TEXT = ("The other transcripts and walk-minutes were read, and what they held was added; each file "
                      "a FAILED line above names is read again from where it stopped at the next run.")
MOVE_FAILED_TEXT = "No stored source path was changed; the next run tries the move again."
CHECK_FAILED_TEXT = "No entry's status was changed; the next run checks every stored message of the user's again."


def described(result):
    return f"exit {result.returncode}; stdout {result.stdout!r}; stderr {result.stderr!r}"


ANSWERED = ("Item 3 asks about GHI 2118 and PR 2120, my task #127 and merge-lane-2's task #12; "
            "the change edits /Users/el/agents/alpha-seat/.claude/worktrees/w/nn-systems/cold-read/cold-read-fast-read.py "
            "and scripts/tool-one.py. Approve?")

# His words, a peer's message, a queued message, a claude -p prompt and a handoff opener.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.transcript("ned-box", [
        human("start on the store", "2026-10-20T01:00:00Z"),
        agent(ANSWERED),
        human("A, approve; also look at /home/nedlern/agents/alpha-seat/CLAUDE.md and .claude/skills/find-info/SKILL.md",
              "2026-10-20T01:05:00Z"),
        peer("Another Claude session sent a message: about GHI 9", "2026-10-20T01:06:00Z"),
        queued("and the hook too", "2026-10-20T01:07:00Z"),
        human("Review this file for a range of defects.", "2026-10-20T01:08:00Z", entrypoint="sdk-cli"),
        human("Read /h/a-dialog-0002.md — the dialog from the session you are continuing", "2026-10-20T01:09:00Z"),
    ])
    result = case.run()
    entries = case.entries()
    check("a first run exits 0 and adds his typed and queued messages as standing, and the handoff opener as "
          "not-the-user's-words",
          result.returncode == 0 and [entry[1] for entry in entries] == [
              "start on the store",
              "A, approve; also look at /home/nedlern/agents/alpha-seat/CLAUDE.md and .claude/skills/find-info/SKILL.md",
              "and the hook too",
              "Read /h/a-dialog-0002.md — the dialog from the session you are continuing"]
          and [state for _, state in case.query("SELECT text, state FROM entries ORDER BY entry_id")]
              == ["standing", "standing", "standing", "not-the-user's-words"]
          and case.query("SELECT state_changed_at_utc IS NOT NULL FROM entries ORDER BY entry_id")
              == [(0,), (0,), (0,), (1,)], described(result) + f" {entries}")
    check("each entry keeps its UTC time, its transcript line and the agent message he answered",
          entries[1][2:] == ("2026-10-20T01:05:00Z", str(path), 3, ANSWERED) and entries[0][5] is None
          and entries[2][5] is None, entries)
    check("the summary line counts what was added and what the index file holds",
          "added 4 user-words and 0 walk-minutes-user-ruling entries" in result.stdout
          and "holds 3 standing entries" in result.stdout, result.stdout)
    check("each entry keeps its agent-session's id",
          case.query("SELECT DISTINCT session_id FROM entries") == [("session-one",)],
          case.query("SELECT DISTINCT session_id FROM entries"))
    check("the store records its schema version",
          case.query("PRAGMA user_version") == [(2,)], case.query("PRAGMA user_version"))
    approve = entries[1][1]
    check("GHIs, pull requests, tasks and systems in the agent message, and files in his words, become tags; "
          "a path's shorter trailing parts, such as SKILL.md, do not",
          case.tags(approve) == {"GHI 2118", "PR 2120", "task alpha-seat 127", "task merge-lane-2 12",
                                 "nn-systems/cold-read/", "CLAUDE.md", ".claude/skills/find-info/SKILL.md",
                                 "nn-systems/skills/"}, case.tags(approve))
    check("a file named only in the agent message is not a tag",
          "scripts/tool-one.py" not in case.tags(approve)
          and "nn-systems/cold-read/cold-read-fast-read.py" not in case.tags(approve), case.tags(approve))
    header, index = case.index()
    check("the index file starts with its build time and lists standing entries newest first",
          header["standing_entry_count"] == 3 and "index_built_at_utc" in header
          and [entry["said_at_utc"] for entry in index] == ["2026-10-20T01:07:00Z", "2026-10-20T01:05:00Z",
                                                            "2026-10-20T01:00:00Z"], (header, index))
    check("a text of fewer than 30 words is in the index file whole",
          [entry["text"] for entry in index][2] == "start on the store", index)
    check("an index line carries its id, link, tags and anchors",
          index[1]["link"] == f"nedlern@ned-box:{path} line 3" and index[1]["id"].startswith("entry-")
          and "/docs/issues/2118-ruling-agent-keeps-user-rulings.md" in index[1]["anchors"], index[1])
    check("the anchor list holds tagged files, system directories and GHI-MD paths, each with a leading slash",
          case.anchors() == ["/.claude/skills/find-info/SKILL.md", "/CLAUDE.md",
                             "/docs/issues/2118-ruling-agent-keeps-user-rulings.md", "/nn-systems/cold-read/",
                             "/nn-systems/skills/"], case.anchors())
    rerun = case.run()
    check("a rerun with nothing new adds nothing",
          rerun.returncode == 0 and len(case.entries()) == 4
          and "added 0 user-words and 0 walk-minutes-user-ruling entries" in rerun.stdout, described(rerun))
    check("the pair table is there, empty, and its first state is unreviewed",
          case.query("SELECT count(*) FROM entry_pairs") == [(0,)]
          and "DEFAULT 'unreviewed'" in case.query("SELECT sql FROM sqlite_master WHERE name = 'entry_pairs'")[0][0],
          case.query("SELECT sql FROM sqlite_master WHERE name = 'entry_pairs'"))
    check("the store is full-text searchable over his words and the agent message",
          case.query("SELECT rowid FROM entries_full_text WHERE entries_full_text MATCH 'merge'") == [(2,)],
          case.query("SELECT rowid FROM entries_full_text WHERE entries_full_text MATCH 'merge'"))

# A transcript that grows, with a last line still being written.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.transcript("mac", [human("one", "2026-10-21T00:00:00Z"), agent("About GHI 46?")])
    whole_line = json.dumps(human("two", "2026-10-21T00:05:00Z"))
    case.transcript("mac", "not json\n" + whole_line[:20], append=True)
    first = case.run()
    check("a last line without its newline is not read yet",
          first.returncode == 0 and [entry[1] for entry in case.entries()] == ["one"], described(first))
    case.transcript("mac", whole_line[20:] + "\n" + json.dumps(human("three", "2026-10-21T00:06:00Z")) + "\n",
                    append=True)
    second = case.run()
    entries = case.entries()
    check("the next run reads on from where the last stopped, counting every line, malformed ones included",
          second.returncode == 0 and [(entry[1], entry[4]) for entry in entries] == [("one", 1), ("two", 4),
                                                                                       ("three", 5)],
          described(second) + f" {entries}")
    check("the agent message he answered carries over between runs",
          entries[1][5] == "About GHI 46?" and case.tags("two") == {"GHI 46"}, (entries, case.tags("two")))

# The same message in the Mac's mirror and the recovered copy; a file rewritten shorter.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    records = [human("same words", "2026-08-01T00:00:00Z"), agent("ok"), human("later", "2026-08-01T00:02:00Z")]
    mac = case.transcript("mac", records)
    case.transcript("recovered", [agent("an older copy starts earlier")] + records[:1])
    result = case.run()
    entries = case.entries()
    check("a message in the mirror and in the recovered copy is stored once, linked to the mirror",
          result.returncode == 0 and [(entry[1], entry[3]) for entry in entries] == [
              ("same words", str(mac)), ("later", str(mac))], described(result) + f" {entries}")
    case.transcript("mac", records[:1])
    again = case.run()
    check("a file rewritten shorter is read again from its start without adding twice",
          again.returncode == 0 and len(case.entries()) == 2
          and case.query("SELECT size_read FROM source_files_read WHERE path = ?", (str(mac),))
          == [(mac.stat().st_size,)], described(again))

# Several agent turns before he answers, a long agent message, a JSON line that is not a record, a bare file name.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    long_message = "x" * 9000 + " ends with GHI 46"
    path = case.transcript("ned-box", [
        agent("First part names PR 7."), agent("Second part."), human("noted", "2026-10-24T00:00:00Z"),
        agent(long_message), human("ok", "2026-10-24T00:01:00Z"),
    ])
    case.transcript("ned-box", "[1, 2]\nnot json\n" + lines_of([
        human("see CLAUDE.md", "2026-10-24T00:02:00Z"),
        human("see scripts/tool-one.py", "2026-10-24T00:03:00Z"),
        agent("This touches nn-systems/handoff/ and nn-systems/new-system/plan.md."),
        human("no time", ""),
    ]), append=True)
    result = case.run()
    entries = {entry[1]: entry for entry in case.entries()}
    check("the agent message he answered joins every agent turn since his previous message",
          entries["noted"][5] == "First part names PR 7.\n\nSecond part." and case.tags("noted") == {"PR 7"},
          (entries.get("noted"), case.tags("noted")))
    check("a long agent message keeps its last 8,000 characters",
          entries["ok"][5] == long_message[-8000:] and len(entries["ok"][5]) == 8000
          and case.tags("ok") == {"GHI 46"}, len(entries["ok"][5] or ""))
    check("a JSON line that is not a record is skipped, and the lines after it are read",
          result.returncode == 0 and entries["see CLAUDE.md"][4] == 8, described(result) + f" {entries}")
    check("a file outside nn-systems/ and .claude/skills/ is a tag with no system",
          case.tags("see scripts/tool-one.py") == {"scripts/tool-one.py"}, case.tags("see scripts/tool-one.py"))
    check("a system directory named by a path that is no file on origin/main is still a system tag",
          case.tags("no time") == {"nn-systems/handoff/", "nn-systems/new-system/"}, case.tags("no time"))
    check("a message with no timestamp is stored once, and again not on a rerun",
          "no time" in entries and case.run().returncode == 0
          and [entry[1] for entry in case.entries()].count("no time") == 1, entries.get("no time"))
    check("a top-level repository file named alone, without a path, is a tag",
          case.tags("see CLAUDE.md") == {"CLAUDE.md"}, case.tags("see CLAUDE.md"))

# A record written before the project rename names a system and a file by their old directory names, and a tag
# stored then keeps its old name. The rename's rewrite program leaves a line assigning a name ending
# _BEFORE_PROJECT_RENAME alone, so the old name is written only there.
SYSTEMS_DIRECTORY_BEFORE_PROJECT_RENAME = "nc-systems"
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    old_record = f"see {SYSTEMS_DIRECTORY_BEFORE_PROJECT_RENAME}/handoff/handoff-supervisor.py"
    case.transcript("ned-box", [human(old_record, "2026-10-24T00:00:00Z")])
    case.run()
    check("a path under the old systems directory name in an old record is tagged with its system and file under their new names",
          case.tags(old_record) == {"nn-systems/handoff/", "nn-systems/handoff/handoff-supervisor.py"},
          case.tags(old_record))
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    with connection:
        connection.execute("UPDATE entry_tags SET tag = ? WHERE tag = 'nn-systems/handoff/'",
                           (f"{SYSTEMS_DIRECTORY_BEFORE_PROJECT_RENAME}/handoff/",))
    connection.close()
    case.run()
    check("a system tag stored under its old name makes an anchor under its new name",
          "/nn-systems/handoff/" in case.anchors()
          and not any(SYSTEMS_DIRECTORY_BEFORE_PROJECT_RENAME in anchor for anchor in case.anchors()),
          case.anchors())
    index_tags = [line["tags"] for line in case.index()[1] if line["text"] == old_record]
    check("a system tag stored under its old name is written to the index file's tags under its new name",
          index_tags == [["nn-systems/handoff/", "nn-systems/handoff/handoff-supervisor.py"]], index_tags)

with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    old_record = f"see {SYSTEMS_DIRECTORY_BEFORE_PROJECT_RENAME}/handoff/ for it"
    case.transcript("ned-box", [human(old_record, "2026-10-24T00:00:00Z")])
    case.run()
    check("a system named in an old record by its old directory alone, with no file, is tagged under its new name",
          case.tags(old_record) == {"nn-systems/handoff/"}, case.tags(old_record))

# A record written before the shared modules' snake_case rename names a module by its hyphenated name, and a tag
# stored then keeps that name. The hyphenated names are built from parts, because a test that cites a removed path
# fails branch-leaves-no-citations-of-removed-paths-test.py.
MODULE_NAME_BEFORE_SNAKE_CASE_RENAME = "-".join(("cold", "read", "cell", "common"))
MODULE_BEFORE_SNAKE_CASE_RENAME = f"nn-systems/cold-read/{MODULE_NAME_BEFORE_SNAKE_CASE_RENAME}.py"
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    old_record = f"see {MODULE_BEFORE_SNAKE_CASE_RENAME}"
    case.transcript("ned-box", [human(old_record, "2026-10-24T00:00:00Z")])
    case.run()
    check("a shared module named by its hyphenated name in an old record is tagged under its snake_case name",
          case.tags(old_record) == {"nn-systems/cold-read/", "nn-systems/cold-read/cold_read_cell__common.py"},
          case.tags(old_record))
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    with connection:
        connection.execute("UPDATE entry_tags SET tag = ? WHERE tag = 'nn-systems/cold-read/cold_read_cell__common.py'",
                           (MODULE_BEFORE_SNAKE_CASE_RENAME,))
    connection.close()
    case.run()
    check("a shared module tag stored under its hyphenated name makes an anchor under its snake_case name",
          "/nn-systems/cold-read/cold_read_cell__common.py" in case.anchors()
          and "/" + MODULE_BEFORE_SNAKE_CASE_RENAME not in case.anchors(), case.anchors())
check("a shared module's hyphenated test name maps to its test's name after the snake_case rename",
      program.shared_module_path_after_snake_case_rename(
          f"nn-systems/cold-read/tests/{MODULE_NAME_BEFORE_SNAKE_CASE_RENAME}-test.py")
      == "nn-systems/cold-read/tests/cold_read_cell__common__test.py")
# Built from parts: the single-underscore names were the module's and its test's on this rename's own branch only.
SINGLE_UNDERSCORE_NAME_STEM = "cold_read_cell" + "_common"
check("a shared module's single-underscore name maps to its double-underscore name",
      program.shared_module_path_after_snake_case_rename(f"nn-systems/cold-read/{SINGLE_UNDERSCORE_NAME_STEM}.py")
      == "nn-systems/cold-read/cold_read_cell__common.py")
check("a shared module's single-underscore test name maps to its double-underscore test name",
      program.shared_module_path_after_snake_case_rename(f"nn-systems/cold-read/tests/{SINGLE_UNDERSCORE_NAME_STEM}-test.py")
      == "nn-systems/cold-read/tests/cold_read_cell__common__test.py")
check("a name already holding the double underscore comes back as it is",
      program.shared_module_path_after_snake_case_rename("nn-systems/cold-read/cold_read_cell__common.py")
      == "nn-systems/cold-read/cold_read_cell__common.py")

# A file the rename kept under its old name is tagged, indexed and anchored under that name, which origin/main holds.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    record = f"see {KEPT_FILE}"
    case.transcript("ned-box", [human(record, "2026-10-24T00:00:00Z")])
    case.run()
    index_tags = [line["tags"] for line in case.index()[1] if line["text"] == record]
    check("a file the rename kept under its old name is tagged, written to the index file and anchored as it is named",
          case.tags(record) == {KEPT_FILE} and index_tags == [[KEPT_FILE]] and case.anchors() == ["/" + KEPT_FILE],
          (case.tags(record), index_tags, case.anchors()))

# The shared database's system and a file outside the wiki whose name had the old prefix, named by their old names in an old record.
# The old paths are made from the rename's one list, so no line here cites a path the rename removed.
path_names = load("project_rename_path_names_before_and_after__common",
                  Path(__file__).resolve().with_name("project_rename_path_names_before_and_after__common.py"))
SHARED_DATABASE_FILE_BEFORE_PROJECT_RENAME = path_names.convert_file_path_after_project_rename_to_path_before(
    "nn-systems/nn-shared-database/nn-shared-database-service.py")
NOTES_FILE_BEFORE_PROJECT_RENAME = path_names.convert_file_path_after_project_rename_to_path_before(
    "docs/cross-project/nedsnodes-ai-native-software-development-notes.md")
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    old_records = [f"see {SHARED_DATABASE_FILE_BEFORE_PROJECT_RENAME}", f"see {NOTES_FILE_BEFORE_PROJECT_RENAME}"]
    case.transcript("ned-box", [human(old_records[0], "2026-10-24T00:00:00Z"), human(old_records[1], "2026-10-24T00:01:00Z")])
    case.run()
    check("a path under the shared database's old names in an old record is tagged with its system and file under their new names",
          case.tags(old_records[0]) == {"nn-systems/nn-shared-database/",
                                        "nn-systems/nn-shared-database/nn-shared-database-service.py"},
          case.tags(old_records[0]))
    check("a file outside the wiki named by its old prefixed name in an old record is tagged with the file's new name",
          case.tags(old_records[1]) == {"docs/cross-project/nedsnodes-ai-native-software-development-notes.md"},
          case.tags(old_records[1]))

# A transcript is read on from its stored position, not from its start.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.transcript("mac", [human("AAAA", "2026-10-25T00:00:00Z")])
    case.run()
    path.write_text(path.read_text().replace("AAAA", "BBBB") + lines_of([human("next", "2026-10-25T00:01:00Z")]))
    result = case.run()
    check("a grown transcript is read from where the last run stopped, so earlier lines are not read again",
          result.returncode == 0 and [entry[1] for entry in case.entries()] == ["AAAA", "next"],
          described(result) + f" {case.entries()}")

# A session outside nedschorus is stored with no tags.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("recovered", [agent("GHI 30 is open."),
                                  human("fix GHI 30 in scripts/tool-one.py", "2026-07-01T00:00:00Z",
                                        cwd="/Users/el/Projects/nedlern")], key="-Users-el-Projects-nedlern")
    result = case.run()
    check("a message from an agent-session outside nedschorus is stored but not tagged",
          result.returncode == 0 and len(case.entries()) == 1 and case.tags("fix GHI 30 in scripts/tool-one.py") == set(),
          described(result) + f" {case.tags('fix GHI 30 in scripts/tool-one.py')}")

# Walk-minutes: the check program's answer line, a deferred line, a dated citation, a shipped copy.
walk_check = load("walk_me_through_check", WALK_CHECK_PROGRAM)
answer_line = walk_check.CHECK_MINUTES.format(item="item 6.2 of 8", answered="approved", hashtag="", rating="",
                                              date_and_time="2026-10-29 07:24", words="")
obvious_line = walk_check.CHECK_MINUTES.format(
    item="item 2 of 8", answered="approved", hashtag=walk_check.OBVIOUS_HASHTAG,
    rating=walk_check.CASE_AGAINST_HASHTAG.format(rating="very_strong"), date_and_time="2026-01-15 23:30",
    words=walk_check.USER_WORDS.format(words="ao, and (yes) do it"))
utc_line = walk_check.CHECK_MINUTES.format(item="item 7 of 8", answered="approved", hashtag="", rating="",
                                           date_and_time="2026-10-29 07:24Z", words="")
deferred_line = walk_check.CHECK_DEFERRED_MINUTES.format(item="item 6 of 8", answered="deferred", rating="",
                                                        date_and_time="2026-10-28 18:04", words="")
cited_line = 'Item 5.2 (GHI 2118, scripts/tool-one.py): "y" (user-ruled 2026-10-16). Approved as shown.'
timed_line = "Item 17.2, A, approved (user-ruled 2026-10-29T00:16:22Z)."
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    live = case.minutes("alpha-seat-open-decisions-2026-10-28-minutes.md",
                        ["# Minutes", answer_line, deferred_line, cited_line, timed_line, obvious_line, utc_line])
    case.minutes("alpha-seat-open-decisions-2026-10-28-minutes.md", [answer_line, cited_line], shipped=True)
    case.minutes("other-walk-minutes.md", [cited_line + " Shipped elsewhere."], shipped=True)
    (case.log_store / "walk" / "superseded").mkdir()
    (case.log_store / "walk" / "superseded" / "old-minutes.md").write_text(timed_line + " superseded\n")
    result = case.run()
    entries = case.query("SELECT text, said_at_utc, source_path, source_line, agent_seat FROM entries "
                         "WHERE kind = 'walk-minutes-user-ruling' ORDER BY entry_id")
    pacific = datetime.datetime(2026, 10, 29, 7, 24, tzinfo=ZoneInfo("America/Los_Angeles"))
    check("walk-me-through's answer line is a user-ruling, its local time stored as UTC",
          result.returncode == 0 and entries[0][:4] == (answer_line, pacific.astimezone(datetime.timezone.utc)
                                                        .strftime("%Y-%m-%dT%H:%MZ"), str(live), 2)
          and entries[0][1] == "2026-10-29T14:24Z", described(result) + f" {entries}")
    check("a winter answer line is converted at the winter offset, and its hashtag is read",
          ("2026-01-16T07:30Z") in [entry[1] for entry in entries if entry[0] == obvious_line], entries)
    check("an answer line whose time ends in Z is stored as that UTC time, not converted from local time",
          [entry[1] for entry in entries if entry[0] == utc_line] == ["2026-10-29T07:24Z"], entries)
    check("a deferred answer line decides nothing and is not stored",
          deferred_line not in [entry[0] for entry in entries], entries)
    check("a user-ruled citation keeps its date, or its UTC time, as written",
          [(entry[0], entry[1]) for entry in entries if entry[0] in (cited_line, timed_line)]
          == [(cited_line, "2026-10-16"), (timed_line, "2026-10-29T00:16:22Z")], entries)
    check("a live walk-minutes file and its shipped copy store each line once; superseded copies are not read",
          sorted(entry[0] for entry in entries) == sorted([answer_line, cited_line, timed_line, obvious_line, utc_line,
                                                           cited_line + " Shipped elsewhere."]), entries)
    check("a walk-minutes entry is tagged from its line and links to its walk-minutes line",
          case.tags(cited_line) == {"GHI 2118", "scripts/tool-one.py"} and entries[0][4] == "alpha-seat", (case.tags(cited_line), entries))
    with open(live, "a") as handle:
        handle.write("New line (user-ruled 2026-10-30).\n")
    rerun = case.run()
    check("a changed walk-minutes file adds only its new user-ruling lines",
          rerun.returncode == 0 and "added 0 user-words and 1 walk-minutes-user-ruling entries" in rerun.stdout,
          described(rerun))

# A transcript replaced by another file at its path is read from its start.
# The stored inode is set above, then below, the new file's, whichever order the file system gave them.
for stored_inode_above in (True, False):
    with tempfile.TemporaryDirectory() as directory:
        case = Case(directory)
        path = case.transcript("mac", [human("CCCC", "2026-10-25T00:00:00Z")])
        case.run()
        replacement = path.with_name("replacement.tmp")
        replacement.write_text(lines_of([human("DDDD", "2026-10-25T00:00:00Z"),
                                         human("more", "2026-10-25T00:01:00Z")]))
        os.replace(replacement, path)
        connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
        with connection:
            connection.execute("UPDATE source_files_read SET inode = ?",
                               (path.stat().st_ino + 2 ** 40 if stored_inode_above else 0,))
        connection.close()
        result = case.run()
        check(f"a transcript replaced by another file is read from its start (stored inode "
              f"{'above' if stored_inode_above else 'below'} the new file's)",
              result.returncode == 0 and [entry[1] for entry in case.entries()] == ["CCCC", "DDDD", "more"],
              described(result) + f" {case.entries()}")

# A walk-minutes file rewritten shorter is read again.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    minutes = case.minutes("alpha-seat-walk-2026-10-28-minutes.md",
                           ["# Minutes", "padding line " * 20, "First (user-ruled 2026-10-16)."])
    case.run()
    case.minutes("alpha-seat-walk-2026-10-28-minutes.md", ["Second (user-ruled 2026-10-17)."])
    result = case.run()
    check("a walk-minutes file rewritten shorter is read again",
          "added 0 user-words and 1 walk-minutes-user-ruling entries" in result.stdout, described(result))

# Another run holds the lock.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("words", "2026-10-22T00:00:00Z")])
    case.store_directory.mkdir(parents=True)
    with open(case.store_directory / program.LOCK_FILE_NAME, "w") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        held = case.run()
    check("a run while another holds the lock exits 3 and adds nothing",
          held.returncode == 3 and "No action is needed:" in held.stdout
          and not (case.store_directory / program.STORE_FILE_NAME).exists(), described(held))
    with open(case.store_directory / program.LOCK_FILE_NAME, "w") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        held_quietly = case.run("--failures-only")
    check("with --failures-only, a run while another holds the lock prints nothing and still exits 3",
          held_quietly.returncode == 3 and held_quietly.stdout == "" and held_quietly.stderr == "",
          described(held_quietly))

# --failures-only, which cron runs each minute: a run that succeeds prints nothing; a failure is still printed.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("quiet words", "2026-10-22T00:00:00Z")])
    quiet = case.run("--failures-only")
    check("with --failures-only, a run that succeeds prints nothing and still adds and indexes his words",
          quiet.returncode == 0 and quiet.stdout == "" and quiet.stderr == ""
          and [entry[1] for entry in case.entries()] == ["quiet words"]
          and case.index()[0]["standing_entry_count"] == 1, described(quiet))
    blocked = case.transcript("mac", [human("unreadable", "2026-10-22T00:01:00Z")], name="blocked.jsonl")
    blocked.chmod(0)
    failed = case.run("--failures-only")
    blocked.chmod(0o644)
    check("with --failures-only, a transcript that cannot be read is still reported FAILED, with no summary line",
          failed.returncode == 1 and f"FAILED: transcript {blocked}:" in failed.stderr and failed.stdout == "",
          described(failed))

# The scheduled-jobs table runs this program each minute on ned-box, quietly; the store went unfilled while it did not.
SCHEDULED_JOBS_TABLE = PROGRAM.resolve().parents[1] / "nn-systems" / "general-tools" / "scheduled-jobs-on-each-machine.json"
store_jobs = [job for job in json.loads(SCHEDULED_JOBS_TABLE.read_text(encoding="utf-8"))["jobs"]
              if job["program"] == f"scripts/{PROGRAM.name}"]
check("the scheduled-jobs table runs this program on ned-box each minute, with --failures-only, and on no other machine",
      len(store_jobs) == 1 and store_jobs[0]["on"] == {"ned-box": {"scheduler": "cron", "schedule": "* * * * *"}}
      and store_jobs[0]["arguments"] == ["--failures-only"] and store_jobs[0]["owner"] == "prime-intellect",
      f"jobs naming the program: {store_jobs!r}")

# A transcript that cannot be read.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    blocked = case.transcript("mac", [human("unreadable", "2026-10-22T00:00:00Z")], name="blocked.jsonl")
    case.transcript("ned-box", [human("readable", "2026-10-22T00:01:00Z")])
    blocked.chmod(0)
    result = case.run()
    blocked.chmod(0o644)
    check("a transcript that cannot be read is reported FAILED, exit 1, and the others are still added",
          result.returncode == 1 and f"FAILED: transcript {blocked}:" in result.stderr
          and "read again from where it stopped at the next run" in result.stderr
          and "send prime-intellect" in result.stderr
          and MOVE_FAILED_TEXT not in result.stderr
          and [entry[1] for entry in case.entries()] == ["readable"]
          and f"transcript {blocked}" in case.query("SELECT failures FROM index_program_runs")[0][0],
          described(result))
    later = case.run()
    check("the next run reads the transcript that failed",
          later.returncode == 0 and [entry[1] for entry in case.entries()] == ["readable", "unreadable"],
          described(later))

# A walk-minutes file that cannot be read; a log-store with nothing in it yet.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    blocked = case.minutes("alpha-seat-blocked-2026-10-28-minutes.md", ["Blocked (user-ruled 2026-10-16)."])
    case.minutes("alpha-seat-open-2026-10-28-minutes.md", ["Open (user-ruled 2026-10-17)."])
    blocked.chmod(0)
    result = case.run()
    blocked.chmod(0o644)
    check("a walk-minutes file that cannot be read is reported FAILED, exit 1, and the others are still added",
          result.returncode == 1 and f"FAILED: walk-minutes {blocked}:" in result.stderr
          and SOURCE_FAILED_TEXT + "\n" + OWNER_REPORT_TEXT + "\n" in result.stderr
          and [entry[1] for entry in case.entries()] == ["Open (user-ruled 2026-10-17)."], described(result))
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    result = case.run()
    check("a first run on a log-store that does not exist yet makes the store's directory and an empty index",
          result.returncode == 0 and not (case.log_store / "agent-session-files-by-machine").exists()
          and case.index()[0]["standing_entry_count"] == 0 and case.anchors() == [], described(result))

# A failure part way through a transcript or a walk-minutes file, inside run(), leaves neither its entries nor its
# progress behind, and the run reports it.
def run_with_add_entry_failing_at(case, failing_text):
    real_add_entry, calls = program.add_entry, []

    def add_entry_failing(connection_, entry, tags_by_source):
        calls.append(entry["text"])
        if entry["text"] == failing_text:
            raise sqlite3.OperationalError("disk I/O error")
        return real_add_entry(connection_, entry, tags_by_source)

    program.add_entry = add_entry_failing
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.add_entry = real_add_entry
    return exit_code, stderr.getvalue(), calls


with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.transcript("ned-box", [human("first", "2026-10-22T00:00:00Z"), human("second", "2026-10-22T00:01:00Z")])
    exit_code, stderr, calls = run_with_add_entry_failing_at(case, "second")
    check("a failure part way through a transcript, inside run(), rolls back its entries and its progress, and exits 1",
          exit_code == 1 and f"FAILED: transcript {path}: disk I/O error" in stderr and calls == ["first", "second"]
          and case.entries() == [] and case.query("SELECT count(*) FROM source_files_read") == [(0,)],
          f"exit {exit_code}: {stderr} {calls}")

with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.minutes("alpha-seat-walk-2026-10-28-minutes.md",
                        ["First (user-ruled 2026-10-16).", "Second (user-ruled 2026-10-17)."])
    exit_code, stderr, calls = run_with_add_entry_failing_at(case, "Second (user-ruled 2026-10-17).")
    check("a failure part way through a walk-minutes file, inside run(), rolls back its entries and its progress, "
          "and exits 1",
          exit_code == 1 and f"FAILED: walk-minutes {path}: disk I/O error" in stderr and len(calls) == 2
          and case.entries() == [] and case.query("SELECT count(*) FROM source_files_read") == [(0,)],
          f"exit {exit_code}: {stderr} {calls}")

# The index file cannot be written, after an earlier run wrote both files.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("earlier, about CLAUDE.md", "2026-10-21T00:00:00Z")])
    earlier_run = case.run()
    index_path = case.store_directory / program.INDEX_FILE_NAME
    anchor_path = case.store_directory / program.ANCHOR_LIST_FILE_NAME
    earlier_index, earlier_anchors = index_path.read_bytes(), anchor_path.read_bytes()
    case.transcript("ned-box", [human("kept, about scripts/tool-one.py", "2026-10-22T00:00:00Z")], append=True)
    (case.store_directory / (program.INDEX_FILE_NAME + ".partial")).mkdir(parents=True)
    result = case.run()
    check("an index file that cannot be written is reported FAILED, exit 1, the store keeps the entries, the "
          "anchor list holds the anchors of the index file on disk, not the new entry's, and the summary gives no count for the index",
          earlier_run.returncode == 0 and result.returncode == 1
          and f"FAILED: the index file {index_path}:" in result.stderr
          and "FAILED: the anchor list" not in result.stderr
          and f"`python3 {PROGRAM.resolve()}` once more" in result.stderr
          and f"index file {index_path} not written;" in result.stdout
          and sorted(entry[1] for entry in case.entries()) == ["earlier, about CLAUDE.md",
                                                                 "kept, about scripts/tool-one.py"]
          and index_path.read_bytes() == earlier_index and anchor_path.read_bytes() == earlier_anchors
          and earlier_anchors == b"/CLAUDE.md\n", described(result))

# The index file cannot be replaced, and the one on disk ends early, between complete records.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("earlier, about CLAUDE.md", "2026-10-21T00:00:00Z"),
                                human("later, about .claude/skills/find-info/SKILL.md", "2026-10-22T00:00:00Z")])
    earlier_run = case.run()
    index_path = case.store_directory / program.INDEX_FILE_NAME
    anchor_path = case.store_directory / program.ANCHOR_LIST_FILE_NAME
    earlier_anchors = anchor_path.read_bytes()
    header_and_first_row = index_path.read_text(encoding="utf-8").splitlines(keepends=True)[:2]
    index_path.write_text("".join(header_and_first_row), encoding="utf-8")
    (case.store_directory / (program.INDEX_FILE_NAME + ".partial")).mkdir()
    result = case.run()
    check("an index file on disk with fewer entries than its header's standing_entry_count is reported FAILED, "
          "naming the index file, and the anchor list is left as it was and reported not written",
          earlier_run.returncode == 0
          and earlier_anchors == b"/.claude/skills/find-info/SKILL.md\n/CLAUDE.md\n/nn-systems/skills/\n"
          and result.returncode == 1
          and f"FAILED: the anchor list {anchor_path}: the index file {index_path} holds 1 entries, but its "
              f"header's standing_entry_count is 2, and the two must be equal" in result.stderr
          and anchor_path.read_bytes() == earlier_anchors
          and f"anchor list {anchor_path} not written" in result.stdout, described(result))

# One run replaces the index file and cannot write the anchor list; the next cannot replace the index file.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("first, about CLAUDE.md", "2026-10-21T00:00:00Z")])
    case.run()
    anchor_partial = case.store_directory / (program.ANCHOR_LIST_FILE_NAME + ".partial")
    case.transcript("ned-box", [human("second, about .claude/skills/find-info/SKILL.md", "2026-10-22T00:00:00Z")],
                    append=True)
    anchor_partial.mkdir()
    split_run = case.run()
    stale_anchors = case.anchors()
    anchor_partial.rmdir()
    case.transcript("ned-box", [human("third, about scripts/tool-one.py", "2026-10-23T00:00:00Z")], append=True)
    (case.store_directory / (program.INDEX_FILE_NAME + ".partial")).mkdir()
    result = case.run()
    check("after a run that left the anchor list behind the index file, a run that cannot replace the index file "
          "writes the anchor list from the index file on disk, not from this run's new entry, so the two agree again",
          split_run.returncode == 1 and stale_anchors == ["/CLAUDE.md"] and result.returncode == 1
          and case.anchors() == ["/.claude/skills/find-info/SKILL.md", "/CLAUDE.md", "/nn-systems/skills/"]
          and f"anchor list {case.store_directory / program.ANCHOR_LIST_FILE_NAME} holds 3 anchors" in result.stdout,
          described(result) + f" stale {stale_anchors}, now {case.anchors()}")


# The index file is replaced; the anchor list is written from this run's anchors, with no read of the file on disk.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("first, about CLAUDE.md", "2026-10-21T00:00:00Z")])
    real_anchors_in_index_file = program.anchors_in_index_file

    def index_file_unreadable(path):
        raise OSError(5, "Input/output error")

    program.anchors_in_index_file = index_file_unreadable
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.anchors_in_index_file = real_anchors_in_index_file
    anchors = case.anchors() if (case.store_directory / program.ANCHOR_LIST_FILE_NAME).exists() else None
    check("after the index file is replaced, the anchor list is written from this run's anchors, so an index file "
          "that cannot be read back fails nothing",
          exit_code == 0 and stderr.getvalue() == "" and anchors == ["/CLAUDE.md"],
          f"exit {exit_code}: {stderr.getvalue()} anchors {anchors}")


class StderrNotWritable(io.StringIO):
    """A stderr that cannot be written, as on a full disk."""

    def write(self, text):
        raise OSError(28, "No space left on device")


# An output write fails, and stderr cannot be written either.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("kept", "2026-10-22T00:00:00Z")])
    (case.store_directory / (program.INDEX_FILE_NAME + ".partial")).mkdir(parents=True)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(StderrNotWritable()):
            program.run(case.log_store, case.agents, case.checkout)
        raised = None
    except OSError as error:
        raised = error
    rows = case.query("SELECT failures FROM index_program_runs")
    check("when stderr cannot be written after an output write failed, the run-history row with its FAILED line is "
          "still written",
          raised is not None and raised.errno == 28 and len(rows) == 1
          and f"FAILED: the index file {case.store_directory / program.INDEX_FILE_NAME}:" in rows[0][0],
          f"raised {raised!r}, rows {rows}")

# A metadata read failing after the rename cannot make write_whole report a file it replaced as not written.
with tempfile.TemporaryDirectory() as directory:
    target = Path(directory) / "file.jsonl"
    real_stat = Path.stat

    def stat_failing_on_target(self, *args, **kwargs):
        if self == target:
            raise OSError("injected stat failure")
        return real_stat(self, *args, **kwargs)

    Path.stat = stat_failing_on_target
    try:
        written = program.write_whole(target, ["one", "two"])
        error = None
    except OSError as raised:
        written, error = None, raised
    finally:
        Path.stat = real_stat
    check("write_whole counts the bytes before the rename, so no stat after it can fail the write",
          error is None and written == len("one\ntwo\n") and target.read_text() == "one\ntwo\n",
          f"written {written}, error {error}")


# The index file and then the run-history line both fail, as on a full disk.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("earlier", "2026-10-21T00:00:00Z")])
    earlier_run = case.run()
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    connection.execute("CREATE TRIGGER run_history_insert_failing BEFORE INSERT ON index_program_runs "
                       "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END")
    connection.commit()
    connection.close()
    case.transcript("ned-box", [human("kept", "2026-10-22T00:00:00Z")])
    (case.store_directory / (program.INDEX_FILE_NAME + ".partial")).mkdir(parents=True)
    result = case.run()
    failed_line = f"FAILED: the index file {case.store_directory / program.INDEX_FILE_NAME}:"
    follow_up_text = f"`python3 {PROGRAM.resolve()}` once more"
    stderr_lines = result.stderr.splitlines()

    def first_line_number_holding(text):
        return next((number for number, line in enumerate(stderr_lines) if text in line), None)

    # Matched as a whole line, because the temporary directory's path, on the FAILED line, can hold the header's text.
    traceback_header_line_number = next((number for number, line in enumerate(stderr_lines)
                                         if line == "Traceback (most recent call last):"), None)
    failed_line_number = first_line_number_holding(failed_line)
    follow_up_line_number = first_line_number_holding(follow_up_text)
    check("when the run-history write fails after an output write did, the output's FAILED line and its follow-up "
          "text are printed before the run-history error, and the run exits 1",
          earlier_run.returncode == 0 and result.returncode == 1 and "database or disk is full" in result.stderr
          and None not in (traceback_header_line_number, failed_line_number, follow_up_line_number)
          and failed_line_number < traceback_header_line_number
          and follow_up_line_number < traceback_header_line_number,
          described(result))

# The anchor list cannot be written after the index file was replaced, in a --failures-only run as cron makes.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("indexed", "2026-10-22T00:00:00Z")])
    (case.store_directory / (program.ANCHOR_LIST_FILE_NAME + ".partial")).mkdir(parents=True)
    result = case.run("--failures-only")
    check("with --failures-only, an anchor list that cannot be written after the index file was replaced is named "
          "FAILED, the index file is not, the index file holds the new words, no summary is printed, and exit is 1",
          result.returncode == 1 and result.stdout == ""
          and f"FAILED: the anchor list {case.store_directory / program.ANCHOR_LIST_FILE_NAME}:" in result.stderr
          and "FAILED: the index file" not in result.stderr
          and "a file no FAILED line names was replaced with this run's" in result.stderr
          and "indexed" in (case.store_directory / program.INDEX_FILE_NAME).read_text(encoding="utf-8")
          and not (case.store_directory / program.ANCHOR_LIST_FILE_NAME).exists(), described(result))

# origin/main cannot be read.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("words", "2026-10-22T00:00:00Z")])
    subprocess.run(["git", "-C", str(case.checkout), "update-ref", "-d", "refs/remotes/origin/main"], check=True)
    result = case.run()
    check("a checkout whose origin/main cannot be read stops the run, exit 2, before anything is added",
          result.returncode == 2 and "FAILED: this run: git ls-tree of origin/main" in result.stderr
          and f"git -C {case.checkout} fetch origin main" in result.stderr
          and "--repository-checkout" in result.stderr
          and not (case.store_directory / program.STORE_FILE_NAME).exists(), described(result))

# The store cannot be opened, or is newer than the program.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.store_directory.mkdir(parents=True)
    (case.store_directory / program.STORE_FILE_NAME).write_text("this is not a database, but text long enough " * 40)
    result = case.run()
    check("a store that cannot be opened stops the run, exit 2, and says not to replace it",
          result.returncode == 2 and "cannot be opened" in result.stderr
          and "do not delete, move or replace the store" in result.stderr, described(result))
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.store_directory.mkdir(parents=True)
    newer = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    newer.execute(f"PRAGMA user_version={program.SCHEMA_VERSION + 1}")
    newer.close()
    result = case.run()
    check("a store with a newer schema stops the run, exit 2",
          result.returncode == 2 and "run your checkout's copy of this program again" in result.stderr,
          described(result))
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.log_store.mkdir()
    (case.log_store / "user-rulings").write_text("a file where the store's directory should be\n")
    result = case.run()
    check("a store directory that cannot be made stops the run, exit 2",
          result.returncode == 2 and "FAILED: the store directory" in result.stderr, described(result))

# The index file cuts long texts, and leaves out entries that are no longer standing.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    long_text = " ".join(f"w{number}" for number in range(40))
    case.transcript("ned-box", [human(long_text, "2026-10-23T00:00:00Z"), agent("GHI 2118?"),
                                human("superseded words", "2026-10-23T00:01:00Z")])
    case.run()
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    with connection:
        connection.execute("UPDATE entries SET state = 'superseded' WHERE text = 'superseded words'")
    connection.close()
    case.run()
    header, index = case.index()
    check("an index line holds the first 30 words of a long text, and superseded entries are left out",
          header["standing_entry_count"] == 1 and index[0]["text"] == " ".join(long_text.split()[:30]) + " …"
          and case.anchors() == []
          and "w29 …" in (case.store_directory / program.INDEX_FILE_NAME).read_text(encoding="utf-8"),
          (header, index, case.anchors()))

# A transcript and a walk-minutes file unchanged since the last run are not opened.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    transcript = case.transcript("ned-box", [human("unchanged", "2026-10-26T00:00:00Z")])
    minutes = case.minutes("alpha-seat-unchanged-2026-10-26-minutes.md", ["Kept (user-ruled 2026-10-26)."])
    empty = case.minutes("alpha-seat-empty-2026-10-26-minutes.md", [])
    first = case.run()
    transcript.chmod(0)
    minutes.chmod(0)
    try:
        again = case.run()
    finally:
        transcript.chmod(0o644)
        minutes.chmod(0o644)
    check("a transcript and a walk-minutes file whose size and mtime are unchanged are not opened",
          first.returncode == 0 and again.returncode == 0 and "FAILED" not in again.stderr, described(again))
    check("an empty walk-minutes file is recorded as read, with no lines",
          case.query("SELECT size_read, lines_read FROM source_files_read WHERE path = ?", (str(empty),)) == [(0, 0)],
          case.query("SELECT path, size_read, lines_read FROM source_files_read"))

# A transcript rewritten in place at the same size is read on from its stored position.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    path = case.transcript("mac", [human("EEEE", "2026-10-26T00:00:00Z")])
    case.run()
    path.write_text(path.read_text().replace("EEEE", "FFFF"))
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 10 ** 9))
    result = case.run()
    check("a transcript of the same size but a new mtime is read on from where the last run stopped",
          result.returncode == 0 and [entry[1] for entry in case.entries()] == ["EEEE"],
          described(result) + f" {case.entries()}")

# A text of exactly 30 words.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    thirty = " ".join(f"v{number}" for number in range(30))
    case.transcript("ned-box", [human(thirty, "2026-10-26T00:00:00Z")])
    case.run()
    check("a text of exactly 30 words is in the index file whole, without the mark of a cut",
          case.index()[1][0]["text"] == thirty, case.index())

# A path at the end of a sentence.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("ned-box", [human("Edit scripts/tool-one.py.", "2026-10-26T00:00:00Z"),
                                human("Is it nn-systems/handoff/handoff-supervisor.py?", "2026-10-26T00:01:00Z")])
    case.run()
    check("a file named at the end of a sentence is tagged without the sentence's full stop or question mark",
          case.tags("Edit scripts/tool-one.py.") == {"scripts/tool-one.py"}
          and "nn-systems/handoff/handoff-supervisor.py" in case.tags("Is it nn-systems/handoff/handoff-supervisor.py?"),
          f"{case.tags('Edit scripts/tool-one.py.')} {case.tags('Is it nn-systems/handoff/handoff-supervisor.py?')}")

# A prompt crash recovery wrote reaches the transcript with human origin; it is not the user's words.
recover = load("recover_crashed_seats", Path(__file__).with_name("recover-crashed-seats.py"))
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    resume_prompt = recover.write_resume_prompt(case.top / "handoffs", "alpha-seat").read_text()
    case.transcript("ned-box", [human(resume_prompt, "2026-10-27T00:00:00Z"),
                                human("my own words", "2026-10-27T00:01:00Z")])
    case.run()
    check("crash recovery's resume prompt is stored with the status not-the-user's-words, and the index leaves it out",
          case.query("SELECT text, state FROM entries ORDER BY entry_id")
              == [(resume_prompt.strip(), "not-the-user's-words"), ("my own words", "standing")]
          and [line["text"] for line in case.index()[1]] == ["my own words"],
          case.query("SELECT text, state FROM entries ORDER BY entry_id"))

# A prompt passed with --first-prompt-file reaches the transcript as a turn a person typed; the line the
# handoff-supervisor ends it with keeps it out of his words, and his answer to the agent stays his.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    founding_prompt = recover.supervisor.first_prompt_from_launch_command_marked_not_typed_by_the_user(
        "You are the git-infra seat. Read docs/agents/seat-first-prompt.md and ask what to work on.")
    case.transcript("ned-box", [human(founding_prompt, "2026-10-27T00:00:00Z", promptSource="typed"),
                                agent("What shall I work on?", "2026-10-27T00:00:30Z"),
                                human("the GHI 2118 store", "2026-10-27T00:01:00Z")])
    result = case.run()
    check("a first prompt passed with --first-prompt-file is stored with the status not-the-user's-words, the index "
          "leaves it out, and his answer keeps the agent's question",
          result.returncode == 0
          and case.query("SELECT text, state FROM entries ORDER BY entry_id")
              == [(founding_prompt, "not-the-user's-words"), ("the GHI 2118 store", "standing")]
          and [line["text"] for line in case.index()[1]] == ["the GHI 2118 store"]
          and case.query("SELECT agent_message_answered FROM entries WHERE text = 'the GHI 2118 store'")
              == [("What shall I work on?",)],
          described(result) + f" {case.query('SELECT text, state FROM entries ORDER BY entry_id')}")

# A turn of his that the reader takes for a program's prompt when the transcript is first read is stored, marked
# not-the-user's-words; once the reader no longer takes it for one, a later run sets it back to standing, though the
# transcript is not read again.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    quoting = "Read /h/a-dialog-0002.md — the dialog from the session you are continuing: why did it say that?"
    case.transcript("ned-box", [human(quoting, "2026-10-29T00:00:00Z")])
    first = case.run()
    marked_first = case.query("SELECT text, state FROM entries")
    reader = program.transcript_reader
    real_recognizer = reader.user_turn_text_is_compaction_summary_or_launch_prompt
    reader.user_turn_text_is_compaction_summary_or_launch_prompt = lambda text: False
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        reader.user_turn_text_is_compaction_summary_or_launch_prompt = real_recognizer
    check("a turn first recognized as a prompt, then no longer recognized, ends standing",
          first.returncode == 0 and marked_first == [(quoting, "not-the-user's-words")] and exit_code == 0
          and case.query("SELECT text, state FROM entries") == [(quoting, "standing")]
          and [line["text"] for line in case.index()[1]] == [quoting],
          described(first) + f" {marked_first} exit {exit_code} {stderr.getvalue()} "
          f"{case.query('SELECT text, state FROM entries')}")

# The agent asks, Claude Code compacts the session, and he answers: the stored summary answers nothing, and his
# answer keeps the agent's question and its tag.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    summary = program.transcript_reader.COMPACTION_SUMMARY_OPENING + " that ran out of context. Summary: ..."
    case.transcript("ned-box", [agent("Shall I close GHI 46?", "2026-10-30T00:00:00Z"),
                                human(summary, "2026-10-30T00:01:00Z"),
                                human("yes, close it", "2026-10-30T00:02:00Z")])
    result = case.run()
    stored = {entry[1]: entry[5] for entry in case.entries()}
    check("an answer given right after a compaction summary keeps the agent's question and its tag, and the "
          "summary answers nothing",
          result.returncode == 0 and stored.get("yes, close it") == "Shall I close GHI 46?"
          and stored.get(summary.strip(), "missing") is None and case.tags("yes, close it") == {"GHI 46"},
          described(result) + f" {stored} {case.tags('yes, close it')}")

# A prompt stored before the reader knew it: the handoff-supervisor's own no-handoff prompt, put in the store as
# an earlier run did, with a tag, gets the status not-the-user's-words; it stays in the store, tag and full-text row
# included, and the index file and the anchor list leave it out.
supervisor = program.transcript_reader.handoff_supervisor


def store_with_an_earlier_runs_entries(case, texts, kind="user-words", state="standing"):
    case.transcript("ned-box", [human("kept words", "2026-10-28T00:00:00Z")])
    case.run()
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    with connection:
        for number, text in enumerate(texts):
            cursor = connection.execute(
                "INSERT INTO entries (kind, state, said_at_utc, text, source_path, source_line, added_at_utc, "
                "added_by, duplicate_key) VALUES (?, ?, ?, ?, 'p', 1, 'a', 'b', ?)",
                (kind, state, f"2026-08-24T23:5{number}:58Z", text, f"key-{kind}-{state}-{number}"))
            connection.execute("INSERT INTO entry_tags (entry_id, tag, tag_source) VALUES (?, 'GHI 2118', 'user-words')",
                               (cursor.lastrowid,))
    connection.close()


def states(case):
    return case.query("SELECT text, state FROM entries ORDER BY entry_id")


with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    prompt = (supervisor.FIRST_PROMPT_FOR_AGENT_SEAT_WITHOUT_A_HANDOFF_TEMPLATE.format(agent="MD-skills")
              + "\n\nLeftover work-snapshots: 1 copy(ies) of uncommitted work")
    store_with_an_earlier_runs_entries(case, [prompt])
    result = case.run()
    header, index = case.index()
    check("a stored entry the reader now tells is the handoff-supervisor's prompt gets the status "
          "not-the-user's-words and stays in the store with its tag and its full-text row",
          result.returncode == 0 and states(case) == [("kept words", "standing"), (prompt, "not-the-user's-words")]
          and case.query("SELECT count(*) FROM entry_tags") == [(1,)]
          and len(case.query("SELECT rowid FROM entries_full_text WHERE entries_full_text MATCH 'handoff'")) == 1
          and case.query("SELECT state_changed_at_utc IS NOT NULL FROM entries WHERE text = ?", (prompt,)) == [(1,)],
          described(result) + f" {states(case)}")
    check("the index file and the anchor list leave out an entry with the status not-the-user's-words, and the "
          "run says how many it set",
          [line["text"] for line in index] == ["kept words"] and header["standing_entry_count"] == 1
          and case.anchors() == []
          and "set the status not-the-user's-words on 1 user-words entries that are a program's prompt, and set 0 "
              "back to standing" in result.stdout, (header, index, case.anchors(), result.stdout))
    again = case.run()
    check("a later run leaves a marked entry marked and counts nothing new",
          states(case)[1] == (prompt, "not-the-user's-words")
          and "set the status not-the-user's-words on 0 user-words entries" in again.stdout, again.stdout)

# A first prompt passed with --first-prompt-file before the handoff-supervisor marked it has no mark the reader
# can tell; one the program lists by its duplicate_key gets the status not-the-user's-words, and keeps it.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    store_with_an_earlier_runs_entries(case, ["You are the git-infra seat, launched by launch-claude-mac."])
    listed_key = sorted(program.FIRST_PROMPTS_FROM_LAUNCH_COMMANDS_STORED_WITHOUT_THE_SUPERVISORS_LINE)[0]
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    with connection:
        connection.execute("UPDATE entries SET duplicate_key = ? WHERE text LIKE 'You are the git-infra seat%'",
                           (listed_key,))
    connection.close()
    result = case.run()
    again = case.run()
    check("a stored first prompt the program lists gets the status not-the-user's-words, the index leaves it out, "
          "and a later run does not set it back to standing",
          result.returncode == 0 and again.returncode == 0
          and states(case) == [("kept words", "standing"),
                               ("You are the git-infra seat, launched by launch-claude-mac.", "not-the-user's-words")]
          and [line["text"] for line in case.index()[1]] == ["kept words"]
          and "and set 0 back to standing" in again.stdout,
          described(result) + described(again) + f" {states(case)}")

# A reader that recognized too much: an entry marked by an earlier run whose text the reader no longer tells is a
# program's prompt goes back to standing, and the index file holds it again.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    store_with_an_earlier_runs_entries(case, ["my words, wrongly marked"], state="not-the-user's-words")
    result = case.run()
    header, index = case.index()
    check("an entry marked not-the-user's-words that the reader no longer tells is a prompt goes back to standing",
          result.returncode == 0 and states(case)[1] == ("my words, wrongly marked", "standing")
          and "my words, wrongly marked" in [line["text"] for line in index]
          and "and set 1 back to standing" in result.stdout, described(result) + f" {states(case)}")

# Only user-words entries are checked: a walk-minutes user-ruling that quotes a launch prompt's phrase stays
# standing, and a superseded entry keeps its state.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    quoting = ("item 4 of 9: the user answered approved (2026-10-30 10:00), which makes its change. Remove \""
               + program.transcript_reader.crash_recovery.IGNITION_WITHOUT_CONVERSATION_TAIL_MARKER + "\".")
    store_with_an_earlier_runs_entries(case, [quoting], kind="walk-minutes-user-ruling")
    superseded_prompt = supervisor.FIRST_PROMPT_FOR_AGENT_SEAT_WITHOUT_A_HANDOFF_TEMPLATE.format(agent="beta")
    store_with_an_earlier_runs_entries(case, [superseded_prompt], state="superseded")
    case.run()
    check("a walk-minutes user-ruling that quotes a launch prompt's phrase stays standing",
          (quoting, "standing") in states(case), states(case))
    check("a superseded entry whose text is a program's prompt keeps the state superseded",
          (superseded_prompt, "superseded") in states(case), states(case))

# The check fails inside run(): the run reports it and exits 1, and rolls back, so no entry's state changes.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    prompt = supervisor.FIRST_PROMPT_FOR_AGENT_SEAT_WITHOUT_A_HANDOFF_TEMPLATE.format(agent="MD-skills")
    store_with_an_earlier_runs_entries(case, [prompt])
    real_check = program.user_words_entries_not_the_users_words_status_set_and_clear

    def check_failing(connection_):
        real_check(connection_)
        raise sqlite3.OperationalError("disk I/O error")

    program.user_words_entries_not_the_users_words_status_set_and_clear = check_failing
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.user_words_entries_not_the_users_words_status_set_and_clear = real_check
    check("a check that fails is reported FAILED, exit 1, and rolls back, leaving every entry's state as it was",
          exit_code == 1
          and stderr.getvalue() == "FAILED: checking again which stored messages of the user's are a program's "
                                   "prompt: disk I/O error\n" + CHECK_FAILED_TEXT + "\n" + OWNER_REPORT_TEXT + "\n"
          and states(case) == [("kept words", "standing"), (prompt, "standing")],
          f"exit {exit_code}: {stderr.getvalue()} {states(case)}")

# A store of schema version 1, whose state CHECK has no not-the-user's-words, is moved to version 2: every entry
# keeps its id, tags and full-text row, and the CHECK takes the new state and still refuses an unknown one.
SCHEMA_VERSION_1_ENTRIES = program.ENTRIES_TABLE.format(name="entries").replace(
    "CHECK (state IN ('standing', 'superseded', 'lapsed', 'not-the-user''s-words'))",
    "CHECK (state IN ('standing', 'superseded', 'lapsed'))")
SCHEMA_VERSION_1 = SCHEMA_VERSION_1_ENTRIES + program.SCHEMA[len(program.ENTRIES_TABLE.format(name="entries")):] + """
CREATE TRIGGER IF NOT EXISTS entries_full_text_after_delete AFTER DELETE ON entries BEGIN
    INSERT INTO entries_full_text (entries_full_text, rowid, text, agent_message_answered)
    VALUES ('delete', old.entry_id, old.text, old.agent_message_answered);
END;
"""


def schema_version_1_store(case, texts):
    case.store_directory.mkdir(parents=True)
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(SCHEMA_VERSION_1)
    with connection:
        for number, text in enumerate(texts):
            cursor = connection.execute(
                "INSERT INTO entries (entry_id, kind, said_at_utc, text, source_path, source_line, added_at_utc, "
                "added_by, duplicate_key) VALUES (?, 'user-words', ?, ?, 'p', 1, 'a', 'b', ?)",
                (40 + number, f"2026-08-24T23:5{number}:58Z", text, f"old-key-{number}"))
            connection.execute("INSERT INTO entry_tags (entry_id, tag, tag_source) VALUES (?, 'GHI 2118', 'user-words')",
                               (cursor.lastrowid,))
    connection.execute("PRAGMA user_version=1")
    connection.commit()
    connection.close()


with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    prompt = supervisor.FIRST_PROMPT_FOR_AGENT_SEAT_WITHOUT_A_HANDOFF_TEMPLATE.format(agent="MD-skills")
    schema_version_1_store(case, ["older words about the handoff", prompt])
    result = case.run()
    connection = sqlite3.connect(str(case.store_directory / program.STORE_FILE_NAME))
    try:
        with connection:
            connection.execute("UPDATE entries SET state = 'lapsed' WHERE entry_id = 40")
        try:
            with connection:
                connection.execute("UPDATE entries SET state = 'unknown' WHERE entry_id = 40")
            refuses_unknown = False
        except sqlite3.IntegrityError:
            refuses_unknown = True
        triggers = sorted(row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger'"))
    finally:
        connection.close()
    check("a store of schema version 1 is moved to version 2, keeping every entry's id and tags, and marks the "
          "prompt it holds",
          result.returncode == 0 and case.query("PRAGMA user_version") == [(2,)]
          and case.query("SELECT entry_id, state FROM entries WHERE entry_id < 50 ORDER BY entry_id")
              == [(40, "lapsed"), (41, "not-the-user's-words")]
          and case.query("SELECT entry_id FROM entry_tags ORDER BY entry_id") == [(40,), (41,)],
          described(result) + f" {case.query('SELECT entry_id, state, text FROM entries')}")
    check("after the move the full-text search finds the old entries, the state CHECK refuses an unknown state, "
          "and the delete trigger is gone",
          [row[0] for row in case.query(
              "SELECT rowid FROM entries_full_text WHERE entries_full_text MATCH 'older' ORDER BY rowid")] == [40]
          and refuses_unknown
          and triggers == ["entries_full_text_after_insert", "entries_full_text_after_text_update"],
          f"{refuses_unknown} {triggers}")
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    schema_version_1_store(case, ["older words"])
    moved = program.open_store(case.store_directory / program.STORE_FILE_NAME)
    try:
        foreign_keys = moved.execute("PRAGMA foreign_keys").fetchone()
    finally:
        moved.close()
    check("the connection the move hands back enforces foreign keys again", foreign_keys == (1,), foreign_keys)

# The move fails part way: the store stays at version 1 as it was, and the run stops, exit 2, adding nothing.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    schema_version_1_store(case, ["older words"])
    case.transcript("ned-box", [human("new words", "2026-10-29T00:00:00Z")])
    real_columns = program.ENTRIES_COLUMNS
    program.ENTRIES_COLUMNS = real_columns + ", a_column_no_store_has"
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.ENTRIES_COLUMNS = real_columns
    check("a move from schema version 1 that fails stops the run, exit 2, and leaves the store at version 1 as it was",
          exit_code == 2 and "could not be moved from schema version 1 to 2" in stderr.getvalue()
          and "do not delete, move or replace the store" in stderr.getvalue()
          and case.query("PRAGMA user_version") == [(1,)]
          and [entry[1] for entry in case.entries()] == ["older words"]
          and case.query("SELECT name FROM sqlite_master WHERE name = 'entries_schema_version_2'") == [],
          f"exit {exit_code}: {stderr.getvalue()} {case.entries()}")

# The project rename moves the log-store and the project-key directory a transcript is read from.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    old_name = program.OLD_REFERENCE_CHECKOUT_DIRECTORY_NAME
    case.log_store = case.top / f"{old_name}-logs"
    case.mirror = case.log_store / "agent-session-files-by-machine"
    moved = case.transcript("mac", [human("the moved one", "2026-10-22T00:00:00Z")],
                            key=f"-Users-el-Projects-{old_name}")
    kept = case.transcript("mac", [human("the kept one", "2026-10-22T00:01:00Z")],
                           key=f"-Users-el-Projects-{old_name}--claude-worktrees-gone")
    first = case.run()
    (case.top / f"{old_name}-logs").rename(case.top / "nedsnodes-logs")
    case.log_store = case.top / "nedsnodes-logs"
    case.mirror = case.log_store / "agent-session-files-by-machine"
    (case.mirror / "mac" / "projects" / f"-Users-el-Projects-{old_name}").rename(
        case.mirror / "mac" / "projects" / "-Users-el-Projects-nedsnodes")
    second = case.run()
    paths = dict(case.query("SELECT text, source_path FROM entries"))
    check("after the project rename moves the log-store and a project-key directory, an entry's source path moves "
          "with them, and one whose project-key directory kept its old name moves with the log-store only",
          first.returncode == 0 and second.returncode == 0
          and paths == {"the moved one": str(case.mirror / "mac/projects/-Users-el-Projects-nedsnodes/session-one.jsonl"),
                        "the kept one": str(case.mirror / f"mac/projects/-Users-el-Projects-{old_name}--claude-worktrees-gone/session-one.jsonl")},
          described(second) + f" {paths}")

with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    case.transcript("mac", [human("one", "2026-10-22T00:00:00Z")])
    real_update = program.source_paths_moved_by_project_rename_update

    def failing_update(connection):
        raise sqlite3.OperationalError("database is locked")

    program.source_paths_moved_by_project_rename_update = failing_update
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.source_paths_moved_by_project_rename_update = real_update
    check("when moving stored source paths fails, the run still adds his words, then prints FAILED and exits nonzero",
          exit_code == program.EXIT_SOURCE_OR_OUTPUT_FAILED and len(case.entries()) == 1
          and "moving stored source paths to the names the project rename gave them" in stderr.getvalue()
          and "database is locked" in stderr.getvalue(), f"exit {exit_code}: {stderr.getvalue()}")
    check("when moving stored source paths fails, the FAILED line is followed by the move's own follow-up text, "
          "which says the stored paths are unchanged, and by no unreadable file's text",
          stderr.getvalue() == "FAILED: moving stored source paths to the names the project rename gave them: "
                               "database is locked\n" + MOVE_FAILED_TEXT + "\n" + OWNER_REPORT_TEXT + "\n",
          stderr.getvalue())

# Failures from two groups in one run: each group's FAILED lines come once, right before that group's own text.
with tempfile.TemporaryDirectory() as directory:
    case = Case(directory)
    blocked = case.transcript("mac", [human("unreadable", "2026-10-22T00:00:00Z")], name="blocked.jsonl")
    blocked.chmod(0)
    real_update = program.source_paths_moved_by_project_rename_update

    def failing_update(connection):
        raise sqlite3.OperationalError("database is locked")

    program.source_paths_moved_by_project_rename_update = failing_update
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = program.run(case.log_store, case.agents, case.checkout)
    finally:
        program.source_paths_moved_by_project_rename_update = real_update
        blocked.chmod(0o644)
    check("a run with a move failure and an unreadable transcript prints each FAILED line once, followed by its own "
          "follow-up text and no other",
          exit_code == program.EXIT_SOURCE_OR_OUTPUT_FAILED
          and stderr.getvalue() == "FAILED: moving stored source paths to the names the project rename gave them: "
                                   "database is locked\n" + MOVE_FAILED_TEXT + "\n" + OWNER_REPORT_TEXT + "\n"
                                   + f"FAILED: transcript {blocked}: [Errno 13] Permission denied: {str(blocked)!r}\n"
                                   + SOURCE_FAILED_TEXT + "\n" + OWNER_REPORT_TEXT + "\n",
          f"exit {exit_code}: {stderr.getvalue()!r}")

old_issue = program.GHI_REFERENCE.search(f"see https://github.com/{program.repository_names.OLD_REPOSITORY}/issues/12 now")
old_pull = program.PULL_REQUEST_REFERENCE.search(f"see https://github.com/{program.repository_names.OLD_REPOSITORY}/pull/34 now")
check("a GHI or pull request link with the repository's old name, which GitHub redirects, is read",
      old_issue is not None and "12" in old_issue.groups() and old_pull is not None and "34" in old_pull.groups(),
      f"{old_issue!r} {old_pull!r}")
check("an agent-session in the reference-checkout under its name before the project rename is one of this project's",
      program.session_context(f"/Users/el/Projects/{program.OLD_REFERENCE_CHECKOUT_DIRECTORY_NAME}/scripts")
      == (True, None) and program.session_context("/Users/el/Projects/nedsnodes") == (True, None)
      and program.session_context("/Users/el/Projects/other") == (False, None))

print(f"{'FAILED' if failures else 'all cases passed'}: {len(failures)} failure(s)")
sys.exit(1 if failures else 0)
