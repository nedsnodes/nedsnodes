#!/usr/bin/env python3
"""Tests for scripts/ruling-guide-ask.py.

Nothing real runs: each case builds a scratch log-store and a scratch repository whose origin/main holds a few
agent-instructions, and ruling-guide's turns are answered by a fake run_claude, so no model, no ssh and no real store
is touched.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture", HERE / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()
spec = importlib.util.spec_from_file_location("ruling_guide_ask", HERE / "ruling-guide-ask.py")
ask = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ask)
index_program = ask.index_program

failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print(f"      {str(detail)[:2000]}")


WALK = "demo-seat-rulings-walk-2026-12-01"
ANSWER_LINE = ('item 1 of 2: the user answered approved (2026-12-01 16:02Z) in his words "`A`", '
               "which makes its change. Fast reads:")
WALK_DOCUMENT = ("# Walk\n\n## Item 1 of 2: After a merge, run only the suites whose inputs changed\n\n"
                 "Main runs only the test suites whose recorded inputs changed.\n\n"
                 "## Item 2 of 2: Other\n\nOther text.\n")
STALE_SENTENCE = "Verify main green on a clean checkout after every merge."
REPOSITORY_FILES = {
    "CLAUDE.md": "# Rules\n\n- After each merge, run every test suite.\n\nUnrelated paragraph\nwrapped over two lines.\n",
    ".claude/skills/demo/SKILL.md": "Steps:\n\n1. Ship it.\n",
    "docs/notes-for-people.md": "After each merge, run every test suite.\n",
}
SEAT_BRIEF = f"# merge-lane-2\n\nAfter a merge:\n{STALE_SENTENCE}\nThen report.\n"


def git(checkout, *arguments):
    subprocess.run(["git", "-C", str(checkout), *arguments], check=True, capture_output=True)


def scratch_world(root):
    """Return (log_store, agents_directory, checkout, task_list) under root, with the walk shipped."""
    checkout = root / "checkout"
    for path, text in REPOSITORY_FILES.items():
        (checkout / path).parent.mkdir(parents=True, exist_ok=True)
        (checkout / path).write_text(text, encoding="utf-8")
    git(checkout, "init", "-q")
    git(checkout, "add", ".")
    git(checkout, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "files")
    git(checkout, "update-ref", "refs/remotes/origin/main", "HEAD")
    log_store = root / "logs"
    walk_directory = log_store / "walk"
    walk_directory.mkdir(parents=True)
    (walk_directory / f"{WALK}-minutes.md").write_text(f"# minutes\n\n{ANSWER_LINE}\n", encoding="utf-8")
    (walk_directory / f"{WALK}.md").write_text(WALK_DOCUMENT, encoding="utf-8")
    seat_briefs = log_store / "agent-session-files-by-machine" / "ned-box" / "seat-briefs" / "merge-lane-2"
    seat_briefs.mkdir(parents=True)
    (seat_briefs / "CLAUDE.local.md").write_text(SEAT_BRIEF, encoding="utf-8")
    agents_directory = root / "agents"
    (agents_directory / "demo-seat").mkdir(parents=True)
    task_list = root / "tasks" / "nedsnodes-agent-instructions-editor-tasks"
    task_list.mkdir(parents=True)
    return log_store, agents_directory, checkout, task_list


PARAGRAPH_SHOWN = re.compile(r"^\[(p\d+)\] (\S+) \(([^)]+)\)\n(.*)$", re.MULTILINE)


def fake_claude(answers):
    """A run_claude whose answers come from answers(prompt), which returns a structured output, or a
    (None, error) pair to fail the turn. Records each call."""
    calls = []

    def run_claude(prompt, resume_session_id, directory, timeout_seconds, schema, **keywords):
        calls.append({"prompt": prompt, "resume": resume_session_id, "keywords": keywords})
        answer = answers(prompt)
        if isinstance(answer, tuple):
            return answer
        return {"session_id": "session-1", "structured_output": answer}, None
    run_claude.calls = calls
    return run_claude


def stale_search_answers(verdict_for=None):
    def answers(prompt):
        if "Write from 1 to" in prompt and "agent-instructions" in prompt:
            return {"phrases": ["after a merge", "after each merge"]}
        if "judge whether a sentence" in prompt:
            verdicts = []
            for paragraph, live_path, machine, text in PARAGRAPH_SHOWN.findall(prompt):
                verdict = (verdict_for or default_verdict)(paragraph, live_path, machine, text)
                verdicts.append(verdict)
            return {"verdicts": verdicts}
        raise AssertionError(f"unexpected prompt: {prompt[:200]}")
    return answers


def default_verdict(paragraph, live_path, machine, text):
    if STALE_SENTENCE in text:
        return {"paragraph": paragraph, "state": "STALE", "sentence": STALE_SENTENCE}
    if "run every test suite" in text:
        return {"paragraph": paragraph, "state": "STALE", "sentence": "After each merge, run every test suite."}
    return {"paragraph": paragraph, "state": "NOT_STALE", "sentence": ""}


def run_walk_closed(world, run_claude, timeout=60):
    log_store, agents_directory, checkout, task_list = world
    session = ask.RulingGuideSession(log_store, timeout, projects_root=log_store / "no-projects",
                                     run_claude=run_claude)
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            result = ask.walk_closed(WALK, log_store, agents_directory, checkout, task_list, session)
        except ask.RulingGuideFailed as error:
            result = ("failed", str(error))
    return result, stdout.getvalue(), stderr.getvalue()


def tasks_in(task_list):
    return [json.loads(path.read_text()) for path in sorted(task_list.glob("*.json"), key=lambda p: int(p.stem))]


def store_rows(log_store, query, parameters=()):
    connection = index_program.sqlite3.connect(str(ask.store_path(log_store)))
    try:
        return connection.execute(query, parameters).fetchall()
    finally:
        connection.close()


# --- --walk-closed: the search for stale sentences --------------------------------------------------------------

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store, _, _, task_list = world
    claude = fake_claude(stale_search_answers())
    (status, summary), stdout, stderr = run_walk_closed(world, claude)
    tasks = tasks_in(task_list)
    check("--walk-closed stores the walk's user-ruling, searches it, and exits 0 with its summary",
          status == ask.EXIT_OK and "1 user-rulings in the store" in summary and "searched 1" in summary
          and "delivered 2 requests" in summary, (summary, stderr))
    paths = sorted(task["subject"] for task in tasks)
    check("each stale sentence becomes a pending task on agent-instructions-editor's task list, naming the live path "
          "and the line: the seat-brief by its ~ path on its machine, the repository file by its path",
          len(tasks) == 2 and all(task["status"] == "pending" for task in tasks)
          and paths == ["Stale sentence from ruling-guide: CLAUDE.md line 3",
                        "Stale sentence from ruling-guide: ~/agents/merge-lane-2/CLAUDE.local.md line 4"], paths)
    seat_task = next((task for task in tasks if "merge-lane-2" in task["subject"]), {})
    check("a request carries the sentence, the user-ruling's words, date and source, and the closing agent-seat",
          STALE_SENTENCE in seat_task.get("description", "") and ANSWER_LINE in seat_task.get("description", "")
          and "2026-12-01T16:02Z" in seat_task.get("description", "") and "on ned-box" in seat_task.get("description", "")
          and "tell demo-seat the outcome" in seat_task.get("description", ""), seat_task)
    check("each request written is printed as a delivered: line",
          stdout.count("delivered: task #") == 2, stdout)
    check("a file that is not agent-instructions is not read: docs/notes-for-people.md is never shown",
          not any("docs/notes-for-people.md" in call["prompt"] for call in claude.calls))
    check("the key-phrase prompt is given the text of the approval-walk item the user-ruling answered",
          "Main runs only the test suites whose recorded inputs changed." in claude.calls[0]["prompt"],
          claude.calls[0]["prompt"])
    check("the first turn starts a session with the cold-start preamble, and later turns resume it",
          claude.calls[0]["resume"] is None and ask.COLD_START_PREAMBLE in claude.calls[0]["prompt"]
          and claude.calls[1]["resume"] == "session-1"
          and claude.calls[0]["keywords"] == {"model": ask.RULING_GUIDE_MODEL, "effort": ask.RULING_GUIDE_EFFORT,
                                              "reincarnation_owner": ask.THIS_PROGRAM}, claude.calls[:2])
    check("the session's id is kept for the next run",
          json.loads((log_store / "user-rulings" / "ruling-guide-session"
                      / ask.SESSION_STATE_FILE_NAME).read_text())[ask.SESSION_ID_STATE_KEY] == "session-1")
    check("the store records the requests delivered and the search finished",
          store_rows(log_store, "SELECT COUNT(*) FROM stale_agent_instructions_sentence_edit_requests_written_as_tasks")[0][0] == 2
          and store_rows(log_store, "SELECT requests_delivered FROM stale_agent_instructions_sentence_searches_finished_per_entry")[0][0] == 2)

    calls_before = len(claude.calls)
    (status, summary), stdout, _ = run_walk_closed(world, claude)
    check("a rerun searches no user-ruling whose search finished, and writes no request twice",
          status == ask.EXIT_OK and "searched 0" in summary and len(tasks_in(task_list)) == 2
          and len(claude.calls) == calls_before, summary)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store, _, _, task_list = world
    index_program.run(log_store, world[1], world[2], failures_only=True)
    (entry_id,) = store_rows(log_store, "SELECT entry_id FROM entries")[0]
    connection = index_program.sqlite3.connect(str(ask.store_path(log_store)))
    with connection:
        connection.execute("INSERT INTO entries (kind, said_at_utc, text, source_path, source_line, added_at_utc, "
                           "added_by, duplicate_key) VALUES ('user-words', '2026-12-01T00:00Z', 'x', 'p', 1, "
                           "'now', 't', 'k')")
        connection.execute("INSERT INTO entry_pairs (first_entry_id, second_entry_id, linked_at_utc, linked_by) "
                           "VALUES (?, ?, 'now', 'test')", (entry_id, entry_id + 1))
    connection.close()
    claude = fake_claude(stale_search_answers())
    (status, summary), _, _ = run_walk_closed(world, claude)
    check("a user-ruling that is one entry of an unreviewed pair is not searched",
          status == ask.EXIT_OK and "searched 0" in summary and not claude.calls, summary)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store, _, _, task_list = world

    def copies_a_sentence_not_in_its_paragraph(paragraph, live_path, machine, text):
        if STALE_SENTENCE in text:
            return {"paragraph": paragraph, "state": "STALE", "sentence": "Run every suite after merging."}
        return {"paragraph": paragraph, "state": "NOT_STALE", "sentence": ""}
    (status, summary), _, stderr = run_walk_closed(world, fake_claude(
        stale_search_answers(copies_a_sentence_not_in_its_paragraph)))
    check("a sentence not word for word in its paragraph is dropped, said on stderr, and the search still finishes",
          status == ask.EXIT_OK and "delivered 0" in summary and not tasks_in(task_list)
          and "dropped a sentence" in stderr and "Run every suite after merging." in stderr, (summary, stderr))

# Each answer that breaks the fixed output states fails the run, with nothing recorded as finished.
BROKEN_ANSWERS = {
    "a turn that fails": lambda prompt: (None, "claude exited 1: injected"),
    "an answer with no structured output": lambda prompt: (
        {"session_id": "s", "structured_output": None}, None),
    "key phrases that are not a list of texts": lambda prompt: {"phrases": []},
    "a verdict whose state is not listed": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt
        else {"verdicts": [{"paragraph": p, "state": "MAYBE", "sentence": ""}
                           for p, *_ in PARAGRAPH_SHOWN.findall(prompt)]}),
    "a verdict on a paragraph it was not shown": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt
        else {"verdicts": [{"paragraph": "p999", "state": "NOT_STALE", "sentence": ""}]}),
    "a paragraph left unjudged": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt else {"verdicts": []}),
    "a paragraph judged twice": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt
        else {"verdicts": [{"paragraph": p, "state": "NOT_STALE", "sentence": ""}
                           for p, *_ in PARAGRAPH_SHOWN.findall(prompt) * 2]}),
    "a STALE verdict without its sentence": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt
        else {"verdicts": [{"paragraph": p, "state": "STALE", "sentence": " "}
                           for p, *_ in PARAGRAPH_SHOWN.findall(prompt)]}),
    "verdicts that are not a list": lambda prompt: (
        {"phrases": ["after a merge"]} if "Write from" in prompt else {"verdicts": "none"}),
}
EXPECTED_REASON = {
    "a turn that fails": "injected", "an answer with no structured output": "no answer in the form",
    "key phrases that are not a list of texts": "key phrases are not", "a verdict whose state is not listed":
    "neither STALE nor NOT_STALE", "a verdict on a paragraph it was not shown": "not shown: p999",
    "a paragraph left unjudged": "unjudged", "a paragraph judged twice": "twice",
    "a STALE verdict without its sentence": "without copying", "verdicts that are not a list": "not a list",
}
for case, answers in BROKEN_ANSWERS.items():
    with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
        world = scratch_world(Path(directory))
        result, _, _ = run_walk_closed(world, fake_claude(answers))
        check(f"--walk-closed fails on {case}, and records no search finished",
              result[0] == "failed" and EXPECTED_REASON[case] in result[1]
              and not store_rows(world[0], "SELECT * FROM stale_agent_instructions_sentence_searches_finished_per_entry"), result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store, agents_directory, checkout, task_list = world
    blocked = Path(directory) / "not-a-directory"
    blocked.write_text("x")
    result, _, _ = run_walk_closed((log_store, agents_directory, checkout, blocked), fake_claude(stale_search_answers()))
    check("a request that cannot be written to the task list fails the run, and is not recorded delivered",
          result[0] == "failed" and "could not be written to agent-instructions-editor's task list" in result[1]
          and not store_rows(log_store, "SELECT * FROM stale_agent_instructions_sentence_edit_requests_written_as_tasks"), result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()), timeout=0)
    check("a run whose time is spent before a turn fails, saying so",
          result[0] == "failed" and "were spent before" in result[1], result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    (world[0] / "walk" / f"{WALK}-minutes.md").unlink()
    result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()))
    check("--walk-closed of a walk whose walk-minutes are not in the log-store fails, saying to ship them",
          result[0] == "failed" and "are not in the log-store" in result[1], result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    real_index_program_run = ask.index_program_run
    ask.index_program_run = lambda *arguments, **keywords: None
    try:
        result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()))
    finally:
        ask.index_program_run = real_index_program_run
    check("a user-ruling line not in the store after the index program ran fails the run, naming it",
          result[0] == "failed" and "are not in the store" in result[1] and ANSWER_LINE in result[1], result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    real_agent_instruction_files = ask.agent_instruction_files

    def unreadable_mirror(*arguments):
        raise PermissionError("injected: the mirror cannot be read")
    ask.agent_instruction_files = unreadable_mirror
    try:
        result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()))
    finally:
        ask.agent_instruction_files = real_agent_instruction_files
    check("a file the search cannot read fails the run with the OS's reason",
          result[0] == "failed" and "injected: the mirror cannot be read" in result[1], result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    real_finished = ask.rulings.entry_ids_with_finished_search_for_stale_agent_instructions_sentences

    def store_error(*arguments):
        raise index_program.sqlite3.OperationalError("injected: database is locked")
    ask.rulings.entry_ids_with_finished_search_for_stale_agent_instructions_sentences = store_error
    try:
        result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()))
    finally:
        ask.rulings.entry_ids_with_finished_search_for_stale_agent_instructions_sentences = real_finished
    check("a store that cannot be read or written mid-run fails the run with SQLite's reason",
          result[0] == "failed" and "injected: database is locked" in result[1], result)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    git(world[2], "update-ref", "-d", "refs/remotes/origin/main")
    result, _, _ = run_walk_closed(world, fake_claude(stale_search_answers()))
    check("a repository checkout whose origin/main cannot be read fails the run",
          result[0] == "failed" and "index program could not run" in result[1], result)

# --- the index program, run first ---------------------------------------------------------------------------------

real_index_run = index_program.run
slept = []
try:
    index_program.run = lambda *arguments, **keywords: index_program.EXIT_LOCK_HELD
    try:
        ask.index_program_run("/nowhere", "/nowhere", "/nowhere", sleep=slept.append)
        outcome = "ran"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    check("an index program lock held through every attempt fails the run, after waiting between attempts",
          "stayed held" in outcome and len(slept) == ask.INDEX_PROGRAM_LOCK_ATTEMPTS - 1, (outcome, slept))
    answers = iter([index_program.EXIT_LOCK_HELD, index_program.EXIT_OK])
    index_program.run = lambda *arguments, **keywords: next(answers)
    ask.index_program_run("/nowhere", "/nowhere", "/nowhere", sleep=lambda seconds: None)
    check("a lock held once is waited out, and the run goes on", True)
    index_program.run = lambda *arguments, **keywords: index_program.EXIT_COULD_NOT_RUN
    try:
        ask.index_program_run("/nowhere", "/nowhere", "/nowhere", sleep=lambda seconds: None)
        outcome = "ran"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    check("an index program that could not run fails the run", "could not run" in outcome, outcome)
    index_program.run = lambda *arguments, **keywords: index_program.EXIT_SOURCE_OR_OUTPUT_FAILED
    ask.index_program_run("/nowhere", "/nowhere", "/nowhere", sleep=lambda seconds: None)
    check("an index program that failed to read some file is no failure here: what it read is stored", True)
finally:
    index_program.run = real_index_run

# --- a question -------------------------------------------------------------------------------------------------

def question_answers(state="FOUND", entries=None):
    def answers(prompt):
        if "An agent asks for the user's words on this" in prompt and "Write from" in prompt:
            return {"phrases": ["merge suites"]}
        offered = re.findall(r"^\[(entry-\d+)\]", prompt, re.MULTILINE)
        return {"state": state, "entries": offered if entries is None else entries}
    return answers


def run_question(world, run_claude, question="Did he approve running only the merge suites? GHI 2118"):
    log_store, agents_directory, checkout, _ = world
    session = ask.RulingGuideSession(log_store, 60, projects_root=log_store / "no-projects", run_claude=run_claude)
    try:
        return ask.question_ask(question, log_store, agents_directory, checkout, session)
    except ask.RulingGuideFailed as error:
        return "failed", str(error)


with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store = world[0]
    (log_store / "walk" / f"{WALK}-minutes.md").write_text(
        f"# minutes\n\n{ANSWER_LINE}\nitem 2 of 2: the user answered approved (2026-12-01 17:00Z) in his words "
        "\"`run only the merge suites`\", which makes its change. Fast reads:\n", encoding="utf-8")
    claude = fake_claude(question_answers())
    status, text = run_question(world, claude)
    check("a question whose entries answer it exits 0 with FOUND and each entry's date, link and words from the store",
          status == ask.EXIT_OK and text.startswith("FOUND: 1 of the 1 newest of the 1 entries") and "2026-12-01T17:00Z" in text
          and "run only the merge suites" in text and "nedlern@ned-box:" in text, text)
    check("the question's tags, taken by the index program's own patterns, are looked up with its key phrases",
          "tags looked up: GHI 2118" in text and "key phrases: merge suites" in text, text)

    status, text = run_question(world, fake_claude(question_answers("NOT_FOUND", [])))
    check("entries the prompt judges not to answer it exit 3 with NOT_FOUND",
          status == ask.EXIT_NOT_FOUND and text.startswith("NOT_FOUND: ruling-guide judged"), text)

    def phrase_that_finds_nothing(prompt):
        return {"phrases": ["nothing stored says this"]}
    status, text = run_question(world, fake_claude(phrase_that_finds_nothing), question="Something else entirely")
    check("a lookup that finds nothing exits 3 with NOT_FOUND, with no judging turn",
          status == ask.EXIT_NOT_FOUND and text.startswith("NOT_FOUND: no standing entry"), text)

    for case, answers, reason in (
            ("an entry it was not shown", question_answers("FOUND", ["entry-999"]), "not shown: entry-999"),
            ("a state not listed", question_answers("PERHAPS", []), "no state FOUND or NOT_FOUND"),
            ("FOUND with no entries", question_answers("FOUND", []), "answered FOUND with 0 entries"),
            ("NOT_FOUND with entries", question_answers("NOT_FOUND", None), "answered NOT_FOUND with")):
        status, text = run_question(world, fake_claude(answers))
        check(f"a question fails when ruling-guide answers {case}", status == "failed" and reason in text,
              (status, text))

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    real_open = ask.rulings.open_store_read_only

    def unreadable(path, log_store):
        raise ask.rulings.CouldNotRun("injected: the store cannot be read", "")
    ask.rulings.open_store_read_only = unreadable
    try:
        status, text = run_question(world, fake_claude(question_answers()))
    finally:
        ask.rulings.open_store_read_only = real_open
    check("a question fails when the store cannot be read", status == "failed" and "injected" in text, text)

# --- a note he approved -----------------------------------------------------------------------------------------

NOTE = {"text": "Run only the changed suites after a merge.", "tags": ["GHI 2118", "nn-systems/skills/"],
        "triggers": ["edit"], "walk_minutes_path": "/home/nedlern/agents/demo-seat/docs/walk/w-minutes.md",
        "walk_minutes_line": 12, "approved_at_utc": "2026-12-02T05:39Z", "agent_seat": "demo-seat"}

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    log_store, agents_directory, checkout, _ = world
    status, text = ask.approved_note_store(ask.approved_note_checked(json.dumps(NOTE)), log_store, agents_directory,
                                           checkout)
    rows = store_rows(log_store, "SELECT entry_id, kind, state, said_at_utc FROM entries WHERE kind = 'approved-note'")
    check("a note he approved is stored as one standing approved-note entry, with its tags and triggers",
          status == ask.EXIT_OK and len(rows) == 1 and rows[0][2] == "standing" and rows[0][3] == "2026-12-02T05:39Z"
          and sorted(tag for (tag,) in store_rows(log_store, "SELECT tag FROM entry_tags WHERE entry_id = ?",
                                                    (rows[0][0],))) == ["GHI 2118", "nn-systems/skills/"]
          and store_rows(log_store, "SELECT note_trigger FROM approved_note_show_triggers") == [("edit",)], (text, rows))
    index_file = (log_store / "user-rulings" / index_program.INDEX_FILE_NAME).read_text()
    check("the index program runs after the write, so the index file holds the note", NOTE["text"] in index_file)
    ask.approved_note_store(ask.approved_note_checked(json.dumps(NOTE)), log_store, agents_directory, checkout)
    check("the same note sent twice is stored once",
          len(store_rows(log_store, "SELECT 1 FROM entries WHERE kind = 'approved-note'")) == 1)
    check("the store has no review date for a note",
          not any("review" in column for (_, column, *_) in store_rows(log_store, "PRAGMA table_info(entries)")))

for case, note in (("not JSON", "{"), ("a missing field", json.dumps({k: v for k, v in NOTE.items() if k != "tags"})),
                   ("a field of the wrong type", json.dumps({**NOTE, "walk_minutes_line": "12"})),
                   ("an unknown trigger", json.dumps({**NOTE, "triggers": ["write"]})),
                   ("no tags", json.dumps({**NOTE, "tags": []})),
                   ("an empty text", json.dumps({**NOTE, "text": " "})),
                   ("a time that is not UTC", json.dumps({**NOTE, "approved_at_utc": "2026-12-02 05:39"}))):
    try:
        ask.approved_note_checked(note)
        outcome = "accepted"
    except ask.RefusedInput as error:
        outcome = f"refused: {error}"
    check(f"a note with {case} is refused", outcome.startswith("refused"), outcome)

# --- the command line, ssh and the session ----------------------------------------------------------------------

def run_main(argv, stdin_text=""):
    stdout, stderr = io.StringIO(), io.StringIO()
    real_stdin = sys.stdin
    sys.stdin = io.StringIO(stdin_text)
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                status = ask.main(argv)
            except SystemExit as exit_:
                status = exit_.code
    finally:
        sys.stdin = real_stdin
    return status, stdout.getvalue(), stderr.getvalue()


status, _, _ = run_main(["question", "--walk-closed", "w"])
check("two forms at once are refused as a bad argument", status == 2)
status, _, stderr = run_main(["--approved-note-file", "-"], "{")
check("a malformed note is refused with exit 2 and a REFUSED line", status == 2 and "REFUSED" in stderr, stderr)
status, _, stderr = run_main(["--approved-note-file", "/nonexistent/note.json"])
check("a note file that cannot be read is refused, saying why", status == 2 and "could not be read" in stderr, stderr)

real_on_ned_box = ask.running_on_ned_box
with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    fake_ssh = Path(directory) / "ssh"
    fake_ssh.write_text("#!/bin/sh\necho \"$@\" > \"$0.arguments\"\ncat > \"$0.stdin\"\n"
                        "echo 'ssh: connect to host ned-box: No route to host' >&2\nexit 255\n")
    fake_ssh.chmod(0o755)
    os.environ[ask.SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE] = str(fake_ssh)
    ask.running_on_ned_box = lambda: False
    try:
        status, _, stderr = run_main(["Did he approve it?"])
        check("off ned-box, an unreachable ned-box fails the run with ssh's words and exit 1",
              status == 1 and "ned-box could not be reached" in stderr and "No route to host" in stderr, stderr)
        sent = Path(str(fake_ssh) + ".arguments").read_text()
        check("off ned-box, ned-box's copy runs with the same arguments, in batch mode",
              "BatchMode=yes" in sent and ask.NED_BOX_PROGRAM_PATH in sent and "Did he approve it?" in sent, sent)
        note_path = Path(directory) / "note.json"
        note_path.write_text(json.dumps(NOTE))
        run_main(["--approved-note-file", str(note_path)])
        sent = Path(str(fake_ssh) + ".arguments").read_text()
        check("off ned-box, a note file is sent over ssh's stdin and read there from -",
              "--approved-note-file -" in sent and str(note_path) not in sent
              and json.loads(Path(str(fake_ssh) + ".stdin").read_text()) == NOTE, sent)
        real_run = ask.subprocess.run
        for case, raised, reason in (
                ("an ssh call that outlasts its timeout", subprocess.TimeoutExpired("ssh", 1), "did not finish"),
                ("an ssh that cannot be started", OSError("injected: no ssh"), "injected: no ssh")):
            def raising(*arguments, **keywords):
                raise raised
            ask.subprocess.run = raising
            try:
                status, _, stderr = run_main(["Did he approve it?"])
            finally:
                ask.subprocess.run = real_run
            check(f"off ned-box, {case} fails the run", status == 1 and reason in stderr, stderr)
    finally:
        ask.running_on_ned_box = real_on_ned_box
        del os.environ[ask.SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE]

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    blocked = Path(directory) / "logs"
    (blocked / "user-rulings").mkdir(parents=True)
    (blocked / "user-rulings" / ask.SESSION_DIRECTORY_NAME).write_text("a file where the directory should be")
    try:
        with ask.RulingGuideSession(blocked, 60):
            outcome = "entered"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    check("a session directory that cannot be made fails the run", "is not usable" in outcome, outcome)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    log_store = Path(directory) / "logs"
    session_directory = log_store / "user-rulings" / ask.SESSION_DIRECTORY_NAME
    session_directory.mkdir(parents=True)
    (session_directory / ask.SESSION_STATE_FILE_NAME).write_text(json.dumps({ask.SESSION_ID_STATE_KEY: "old"}))
    real_size = ask.ghi_guide_ask.transcript_size_bytes
    ask.ghi_guide_ask.transcript_size_bytes = lambda *arguments: ask.ghi_guide_ask.TRANSCRIPT_SIZE_THRESHOLD_BYTES
    try:
        with ask.RulingGuideSession(log_store, 60) as session:
            too_large = session.session_id
    finally:
        ask.ghi_guide_ask.transcript_size_bytes = real_size
    with ask.RulingGuideSession(log_store, 60, projects_root=log_store / "none") as session:
        kept = session.session_id
    check("a stored session is resumed, and one whose transcript passed the size threshold is started afresh",
          kept == "old" and too_large is None, (kept, too_large))
    with ask.RulingGuideSession(log_store, 60, projects_root=log_store / "none") as holder:
        with ask.RulingGuideSession(log_store, 60, projects_root=log_store / "none",
                                    run_claude=fake_claude(lambda prompt: {"phrases": ["x"]})) as contended:
            contended.turn("p", ask.KEY_PHRASES_SCHEMA)
            contended_state = (contended.locked, contended.session_id)
    check("a run that finds the session's lock held runs a session of its own and stores nothing of it",
          contended_state == (False, "session-1")
          and json.loads((session_directory / ask.SESSION_STATE_FILE_NAME).read_text())[ask.SESSION_ID_STATE_KEY]
          == "old", contended_state)
    (session_directory / ask.SESSION_STATE_FILE_NAME).unlink()
    (session_directory / (ask.SESSION_STATE_FILE_NAME + ".partial")).mkdir()
    try:
        with ask.RulingGuideSession(log_store, 60, projects_root=log_store / "none",
                                    run_claude=fake_claude(lambda prompt: {"phrases": ["x"]})) as session:
            session.turn("p", ask.KEY_PHRASES_SCHEMA)
        outcome = "saved"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    check("a session state that cannot be written fails the run", "could not be written" in outcome, outcome)

# --- the remaining failure branches -----------------------------------------------------------------------------

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    blocked_store = Path(directory) / "logs"
    blocked_store.mkdir()
    (blocked_store / "user-rulings").write_text("a file where the store's directory should be")
    try:
        ask.open_store_for_writing(blocked_store)
        outcome = "opened"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    check("a store whose directory cannot be made fails the run", "cannot be made" in outcome, outcome)

with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
    world = scratch_world(Path(directory))
    real_add = ask.rulings.approved_note_add_to_standing_user_rulings_store

    def add_that_fails(connection, note):
        raise index_program.sqlite3.OperationalError("injected: disk I/O error")
    ask.rulings.approved_note_add_to_standing_user_rulings_store = add_that_fails
    try:
        ask.approved_note_store(ask.approved_note_checked(json.dumps(NOTE)), *world[:3])
        outcome = "stored"
    except ask.RulingGuideFailed as error:
        outcome = str(error)
    finally:
        ask.rulings.approved_note_add_to_standing_user_rulings_store = real_add
    check("a note the store cannot take fails the run with SQLite's reason",
          "could not be written" in outcome and "injected: disk I/O error" in outcome, outcome)

    real_lookup = ask.rulings.lookup

    def lookup_that_fails(*arguments):
        raise index_program.sqlite3.OperationalError("injected: database disk image is malformed")
    ask.rulings.lookup = lookup_that_fails
    try:
        status, text = run_question(world, fake_claude(question_answers()))
    finally:
        ask.rulings.lookup = real_lookup
    check("a question fails when the lookup's read of the store fails",
          status == "failed" and "injected: database disk image is malformed" in text, text)

    real_index_program_run = ask.index_program_run
    ask.index_program_run = lambda *arguments, **keywords: None
    git(world[2], "update-ref", "-d", "refs/remotes/origin/main")
    try:
        status, text = run_question(world, fake_claude(question_answers()))
        try:
            ask.agent_instruction_files(world[2], world[0] / "agent-session-files-by-machine")
            listed = "listed"
        except ask.RulingGuideFailed as error:
            listed = str(error)
    finally:
        ask.index_program_run = real_index_program_run
    check("a question fails when origin/main cannot be read for its tags",
          status == "failed" and "origin/main" in text, text)
    check("the agent-instructions cannot be listed when git fails, and the run fails saying which git command",
          "git ls-tree" in listed and "failed" in listed, listed)

# Off ned-box the program hops to ned-box before it loads the modules only ned-box's run uses, which need a newer
# python3 than the Mac's.
real_hostname = ask.socket.gethostname
ask.socket.gethostname = lambda: "the-mac.local"
try:
    mac_spec = importlib.util.spec_from_file_location("ruling_guide_ask_on_the_mac", HERE / "ruling-guide-ask.py")
    on_the_mac = importlib.util.module_from_spec(mac_spec)
    mac_spec.loader.exec_module(on_the_mac)
    loaded_at_import = on_the_mac.index_program
    with tempfile.TemporaryDirectory(prefix="ruling-guide-ask-test-") as directory:
        fake_ssh = Path(directory) / "ssh"
        fake_ssh.write_text("#!/bin/sh\necho FOUND from ned-box\n")
        fake_ssh.chmod(0o755)
        os.environ[on_the_mac.SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE] = str(fake_ssh)
        on_the_mac.socket.gethostname = lambda: "the-mac.local"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = on_the_mac.main(["Did he approve it?"])
        del os.environ[on_the_mac.SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE]
finally:
    ask.socket.gethostname = real_hostname
check("off ned-box the program runs ned-box's copy without loading the modules only ned-box's run uses",
      loaded_at_import is None and on_the_mac.index_program is None and status == 0
      and "FOUND from ned-box" in stdout.getvalue(), (loaded_at_import, status, stdout.getvalue()))

# --- the parts the search is built from --------------------------------------------------------------------------

paragraphs = ask.paragraphs_of("Intro line\nwrapped.\n\n- item one\n  continued\n- item two\n| a | b |\n# Head\nText\n")
check("paragraphs split at blank lines, list items, table rows and headings, and keep a wrapped paragraph's lines",
      [ask.joined(lines) for lines in paragraphs]
      == ["Intro line wrapped.", "- item one continued", "- item two", "| a | b |", "# Head", "Text"],
      [ask.joined(lines) for lines in paragraphs])
check("a sentence's line is the line it starts on",
      ask.line_of_sentence([(3, "First sentence. Second"), (4, "sentence here.")], "Second sentence here.") == 3
      and ask.line_of_sentence([(3, "First."), (4, "Second sentence.")], "Second sentence.") == 4)
check("a paragraph in a repository file an anchor names is kept without a key phrase",
      len(ask.kept_paragraphs([("origin/main", "nn-systems/skills/x/SKILL.md", "nn-systems/skills/x/SKILL.md",
                                "Nothing matching.\n")], ["absent"], {"/nn-systems/skills/"})) == 1)
check("the agent-instruction file list holds what the design names and nothing else",
      all(ask.is_agent_instruction_path(path) for path in (
          "CLAUDE.md", "nn-systems/x/AGENTS.md", "docs/a-prompt.md", "b-instructions.md",
          ".claude/skills/find-info/SKILL.md", "nn-systems/skills/walk-me-through/notes.md"))
      and not any(ask.is_agent_instruction_path(path) for path in (
          "docs/nedsnodes-wiki/page.md", "scripts/x.py", ".claude/skills/x/run.py")))
guard = (HERE.parent / ".claude" / "guard-hooks" / "instruction-file-guard.py").read_text()
guard_basenames = re.search(r"^PROTECTED_BASENAMES = \((.*)\)$", guard, re.MULTILINE).group(1)
guard_suffixes = re.search(r"^REUSABLE_PROMPT_SUFFIXES = \((.*)\)$", guard, re.MULTILINE).group(1)
check("the instruction-file guard's basenames that hold agent-instructions in the repository, and its reusable-prompt "
      "suffixes, are all read by the search",
      set(re.findall(r'"([^"]+)"', guard_suffixes)) == set(ask.AGENT_INSTRUCTION_SUFFIXES)
      and set(re.findall(r'"([^"]+)"', guard_basenames)) - {"CLAUDE.local.md"} <= set(ask.AGENT_INSTRUCTION_BASENAMES),
      (guard_basenames, guard_suffixes))

print()
if failures:
    print(f"{len(failures)} case(s) failed")
    sys.exit(1)
print("all cases passed")
