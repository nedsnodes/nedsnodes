#!/usr/bin/env python3
"""Tests for cold-read-grid.py — what a grid run tells the agent reading it.

HOW A CASE RUNS. Each case builds a throwaway git repository holding a copy
of the whole scripts/ directory and of the prompt templates, and runs the grid
inside it with stub `claude`, `codex` and `agy` executables first on PATH. Two seams
make that work. The grid and the cells take their repository root from their
own location on disk, so a copy is a grid whose record directories and whose
`git status` are the scratch tree's and never this checkout's. And the stubs
are the models: each finds the report path in the prompt it was handed — the
Claude leg on stdin, the Codex and agy legs as an argument — writes a line to it and
exits 0, so seven cells complete in seconds without a model call. A real grid
run is seven reviews and half an hour; these cases are about what the grid says,
not about what a reviewer finds.

WHAT IS PINNED HERE.

  - A run in which the stray-write check never ran does not read like a clean
    one. The check lives in the cell, which writes its outcome to a stderr
    log; the grid's success path lifts lines out of that log and then deletes
    it. Until nedschorus#167 it lifted only the line naming changed files, so
    a cell whose `git status` could not answer — an index.lock held by
    another agent in the same checkout is the ordinary way — had both of its
    warnings deleted with the log, and the grid's output was byte-identical
    to a run where the detector ran and found nothing. Reproduced by pointing
    GIT_DIR at a directory that does not exist: eight `saved:` lines, and not
    one word saying nothing had been checked.

  - A failed cell is retried once, with the same model (user-ruled
    2026-09-11; the design is
    nn-systems/cold-read/cold-read-grid-cell-failure-handling.tool.design.md, whose
    section 8 lists the cases below). The first failure prints RETRYING:
    with the attempt's cause and keeps the attempt-1 log; a retry that
    lands prints saved: and its log is deleted; a retry that fails prints
    FAILED (exit N): with the second attempt's cause, keeps both logs, and
    the report is absent. One failure is neither retried nor absent: Gemini
    refusing the Gemini cell on its quota, on agy's own error line, skips the
    cell, on its first attempt or its retry, does not count its report as
    absent, so it alone puts no INCOMPLETE SET marker on the run, and closes with a sentence saying so; another agy error, and the same line in a
    Codex cell, are retried and absent as any failure is. Two first failures
    are not retried: a cause the
    user can clear, whose FAILED line tells the user at once while the other
    cells read, once per agent-binary and cause; and an attempt the grid
    stopped at its time limit, shortened here to seconds, whose cause is
    timed-out, and whose report, when it had written one before hanging, is
    deleted as unfinished. Every run closes with ONE closing text in four
    variants built from what landed -- all landed, some landed (the set is
    valid and incomplete, and is triaged), none landed, or the target
    changed -- replacing the Opus-absent and Fable-only branches of
    2026-09-04 ("why is opus special? I don't think it should be"). Absent
    reports are listed with their causes, every .md file in the record is
    marked INCOMPLETE SET, an agent-binary whose every cell is absent for one
    agent-binary-wide cause gets one AGENT-BINARY DOWN: line, and a cause the user
    can clear ends the text with "Tell the user:". Apart from the retry, a
    cause changes what is reported, never what is decided: the cases below
    drive the stub through the real limit texts and check that the closing
    text and the exit code turn only on what landed. The grid's FELL BACK
    line (2026-08-25, "I just don't want it to fail silently") has no
    positive control through the grid since no pinned chain has a second
    model; the lift machinery stays.

  - The read is seven cells: the defect-hunt pass on both tiers of both
    agent-binaries, the terminology pass (user-ruled 2026-09-05) on the
    `deep` tier of both, and the defect-hunt pass on agy, on Gemini Neon at
    high. The terminology cells and the agy cell run
    at the effort the grid pins, which the stub reads off its own command
    line; the agy cell runs inside the fixture's pass-through stand-in for
    the sandbox program, bwrap or sandbox-exec, so this suite runs inside
    the nn-test-sandbox, where the real bwrap cannot start.

  - The model's echoed words are not the cell's status. The cell re-emits its
    agent-binary's stderr into the log the grid lifts from, and the Codex CLI
    copies the model's own text onto stderr — so on 2026-09-02 a reviewed
    document that quoted a code comment containing "fell back to" made two
    cells read as fallen back when both had run on the models asked for
    (nedschorus#244). The grid now lifts a phrase only from a line the cell
    program itself began. The case echoes a passage carrying all four lifted
    phrases while one cell really falls back: the real line is lifted, the
    echo is not.

  - The line that names changed files still reaches the grid's output, and
    the log is still deleted on success. Those are the two halves the fix
    must not trade against each other: lifting more lines is worthless if the
    lift stops happening, and keeping the log would leave four files in
    every record set for the reviewing agent to sort through.

  - A cell that recovered a near-miss report says so on the grid's output.
    `RECOVERED:` is lifted out of the cell's log by the same branch that
    deletes that log, so a line not lifted there is a line destroyed on the
    one path that produces it. The case drives the real cells: the stub
    writes each report into a record directory one character from the one it
    was given, exactly as the model did on 2026-08-25, and what is checked is
    that the recovery reaches the reader.

  - A target edited while the reviewers read it compromises the whole set.
    On 2026-08-24 the merge-lane seat had to mark a record set COMPROMISED by
    hand; the only tell was a clean-looking report whose "clean sections"
    quietly omitted the sections that had changed underneath it. The reports
    are kept — they are evidence of what a reviewer read — but every one is
    marked, the grid says so on its output, and the run exits 3.

    A move seen while reviewers are still reading stops the run there
    (user-ruled 2026-09-23: "n, and yes abort early"): the reviewers still
    running are stopped with their children, a report a stopped one had
    written is deleted as unfinished and its line says so, the closing text
    names them, the reports the set holds are marked, and the run exits 3 long before the
    readers would have finished. A move seen only after the last reviewer
    finished stops nothing and is reported by the end-of-run comparison as
    before, and a target nobody edits survives several polls untouched.

    A reviewer that edits the document under review trips both signals at
    once, and the stray-write case below is that run: it is reported as a
    stray write AND as a changed target, and the exit code is 3 rather than
    0. The case after it keeps the other path pinned — a reviewer that
    strays into some other file is reported and the run still exits 0, so a
    stray write on its own is a warning and not a failure.

  - Every file the grid writes into a record directory is a bare role name
    (user-ruled 2026-09-18) — `<runtime>-<pass>-<tier>.md` for a report, the
    model in place of the tier for a cell the grid gives a model, and
    `cold-read-reference-check.md` for the pre-pass; the directory's name says which
    read. From 2026-09-15 to 2026-09-18 every file carried the record's name
    as a prefix, added because two cold-read runs going at once in one
    checkout each held a file of every one of those names and a cell's
    near-miss recovery could take the other run's; that case is now met in
    the recovery itself (nn-systems/cold-read/tests/cold_read_cell__common__test.py pins it). The
    cases below assert the bare names on every file in the set.

  - A record directory is named `<file stem>-<YYYY-MM-DD>`, or
    `SKILL-<skill name>-<YYYY-MM-DD>` for a skill (user-ruled 2026-09-18,
    reversing the date-first order of 2026-09-16), and a second run of the
    same document on the same day takes -2. The name function is handed a
    clock reading in-process, and every grid run here is given
    COLD_READ_RECORD_CLOCK_OVERRIDE, so no case reads the wall clock.

  - An unreviewable target is refused before anything is created. Documents
    whose stem ends in `-log`, `-report` or `-capture` only record what
    happened, and nedschorus#152 takes them out of the review path; the same
    issue rules that the skip be announced rather than silent — "A suffix
    list can miss a genre nobody anticipated; announcing the skip is what
    makes that visible instead of silent." All three suffixes are cased, and
    so is a name ending in none of them, because a check that refused every
    target would pass every refusal case.

Run: python3 nn-systems/cold-read/tests/cold-read-grid-test.py
"""

import contextlib
import datetime
import hashlib
import importlib.util
import inspect
import io
import json
import re
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

# This suite sits in nn-systems/cold-read/tests/; the programs it tests are
# one directory up.
SYSTEM_DIRECTORY = Path(__file__).resolve().parent.parent
REPO_ROOT = SYSTEM_DIRECTORY.parent.parent
PROMPTS_DIR = REPO_ROOT / ".claude" / "skills" / "cold-read" / "prompts"

# A variable that redirects git, left in this process, would send the scratch
# repositories' git writes into the repository it names. Removed before any
# git runs, so the programs this suite starts inherit the removal too.
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    REPO_ROOT / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

# The scratch repository every cold-read suite builds, defined once.
_scratch_repository_fixture_spec = importlib.util.spec_from_file_location(
    "cold_read_scratch_repository_test_fixture",
    SYSTEM_DIRECTORY / "tests" / "cold-read-scratch-repository-test-fixture.py")
scratch_repository_fixture = importlib.util.module_from_spec(
    _scratch_repository_fixture_spec)
_scratch_repository_fixture_spec.loader.exec_module(scratch_repository_fixture)

# The shared cell module, whose own suite pins its wording; the cases here take that wording from it.
_cell_common_spec = importlib.util.spec_from_file_location(
    "cold_read_cell__common", SYSTEM_DIRECTORY / "cold_read_cell__common.py")
cell_common = importlib.util.module_from_spec(_cell_common_spec)
_cell_common_spec.loader.exec_module(cell_common)

# Every run here ships its record to a scratch log-store inside the scratch
# repository, through the shipper's destination override, so no case reaches
# ned-box; the store is real, the copy is the real rsync. A case that wants the
# shipping to fail overrides the override with an unreachable host.
RECORD_SHIP_DESTINATION_VARIABLE = "COLD_READ_RECORD_SHIP_DESTINATION"
SCRATCH_LOG_STORE_RELATIVE = Path("log-store") / "cold-read-records"
# Every run here is given this clock instead of the wall clock, through the
# grid's override; a case that needs another minute overrides it in turn.
RECORD_CLOCK_OVERRIDE_VARIABLE = "COLD_READ_RECORD_CLOCK_OVERRIDE"
FIXED_RECORD_CLOCK_FOR_TESTS = "2026-09-16T10:42"
# A case whose subject is the END-OF-RUN comparison is given this, so no poll
# looks at the target mid-run: every stub edits the target as it exits, and a
# poll landing between one cell's edit and another's exit would otherwise stop
# cells at random. A case about the mid-run stop leaves it unset.
TARGET_CHECK_INTERVAL_OVERRIDE_VARIABLE = "COLD_READ_GRID_TARGET_CHECK_INTERVAL_SECONDS"
END_OF_RUN_COMPARISON_ONLY = {TARGET_CHECK_INTERVAL_OVERRIDE_VARIABLE: "86400"}
# Every run here polls its cells this often instead of every 5 seconds, through
# the grid's override: the stubs finish at once, so the production poll is only
# waiting.
CELL_POLL_INTERVAL_OVERRIDE_VARIABLE = "COLD_READ_GRID_CELL_POLL_INTERVAL_SECONDS"
CELL_POLL_INTERVAL_FOR_TESTS_SECONDS = "0.1"

TARGET_RELATIVE_PATH = "docs/drafts/cold-read-grid-test-target.md"

# The cell that answers Question 4 runs beside the reviews and prints its own
# saved: line; a case that counts the reviews leaves that line out.
QUESTION_4_REPORT_NAME = "question-4-what-should-be-code-answer.md"


def reviews_saved_lines(result):
    return [line for line in result.stdout.splitlines()
            if line.startswith("saved:") and not line.endswith("/" + QUESTION_4_REPORT_NAME)]

# A stand-in for both agent-binaries. It takes the report path from the prompt it
# was given rather than from the environment, because the grid gives each of
# its four cells a different one and only the prompt carries which: the
# Claude leg feeds the prompt on stdin, the Codex leg passes it as an
# argument, so the stub reads both and looks for a path under the records
# tree. COLD_READ_GRID_TEST_STUB_EDIT_PATH, when set, is a file to append to
# — a reviewer editing the document instead of reviewing it.
# COLD_READ_GRID_TEST_STUB_FAILING_MODEL, when set, is a comma-separated list
# of model ids the stub refuses to be: launched as one of them it writes
# nothing and exits 1, which is what sends a cell down its chain to the next
# model. Naming one model makes a cell fall back; naming a cell's whole chain
# makes the cell fail outright. Since the second pass, one model serves two
# cells (Opus is the `deep` Claude cell of both passes), so
# COLD_READ_GRID_TEST_STUB_FAILING_REPORT_NAME_FRAGMENT, when set, fails
# exactly the cells whose report name contains it -- the way to fail one
# pass's cell and not the other's.
# COLD_READ_GRID_TEST_STUB_EFFORT_LOG, when set, is a file the stub appends
# one line to per launch: the report name it found and the effort on its
# command line, so a case can check what effort each cell was launched at.
# COLD_READ_GRID_TEST_STUB_NEAR_MISS_CHARACTER, when set, is the character the
# stub puts in place of the last one of the record directory's name before
# writing its report there — the 2026-08-25 accident, in which a model created
# a directory one character from the one it was given and wrote a complete
# review into it. The cell's recovery is what puts the report back.
# COLD_READ_GRID_TEST_STUB_ECHO_STDERR_TEXT, when set, is text the stub writes
# to its stderr before doing anything else — the Codex CLI's habit of copying
# the model's own words onto stderr, which the cell re-emits into the log the
# grid reads (nedschorus#244).
# COLD_READ_GRID_TEST_STUB_ATTEMPT_COUNTER_DIRECTORY is a directory outside
# the scratch repository (inside it, the counter file would be a stray write)
# where the stub counts its launches per report name, which is how it knows
# whether it is a cell's first attempt or its retry: the grid launches the
# same command twice and the stub keeps no other state.
# COLD_READ_GRID_TEST_STUB_FAILURE_PLAN, when set, is a JSON list of entries
# {"fragment", "attempts", "stdout", "stdout_by_attempt", "stderr",
# "stderr_by_attempt", "edit"}: a cell
# whose report name contains "fragment" (the first matching entry wins)
# writes nothing and exits 1 on its first "attempts" launches, printing
# "stdout" on stdout first -- the real texts of the cases below -- or the
# attempt's own text from "stdout_by_attempt" ({"2": ...}), and "stderr" on
# stderr, where agy prints its error line, or the attempt's own from
# "stderr_by_attempt", and appending to the file
# "edit" before failing, for a stray write by a failed first attempt.
# COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS, when set, is how long the stub waits
# before writing its report -- a reviewer still reading -- except in a cell
# whose report name contains COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT,
# which does not wait. One fast cell that edits the target while six slow
# ones read is how a case moves the target mid-run.
# COLD_READ_GRID_TEST_STUB_STARTED_READING_MARKER_DIRECTORY, when set, gets a nonempty
# file named for the report once the stub has made its writes outside the report and
# starts that wait.
# COLD_READ_GRID_TEST_STUB_SHIP_RECORD_FIRST_LINE_FILE, when set, is a file outside
# the scratch repository: the fast cell runs the real shipper on its record
# before writing its report, as the pre-remove hook does when an agent-seat
# removes a worktree mid-run, and saves the shipper's stdout there.
# COLD_READ_GRID_TEST_STUB_HANG_AFTER_WRITING_REPORT_SECONDS, when set, is how long the
# stub hangs after writing its report: a reviewer that wrote and never exited.
# The fast cell does not hang either, so it can still edit the target.
# COLD_READ_GRID_TEST_STUB_ANOTHER_READ_STORE_RECORDS_DIRECTORY, when set, is a
# log-store's records directory: the stub first writes another read's report
# under its own report's name into the store's directory of its record's name,
# as a read that took the name without claiming it would ship there.
# COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET_AFTER_THESE_REPORT_FILES_EXIST, when set, is a
# comma-separated list of report names in the stub's own record directory;
# the stub that edits its given target first waits, for at most 30 seconds,
# until every one of them exists, so the edit cannot come before a slow
# launcher has written its report.
STUB_MODEL_RUNTIME = r'''#!/usr/bin/env python3
import json, os, pathlib, re, sys, time

echoed_text = os.environ.get("COLD_READ_GRID_TEST_STUB_ECHO_STDERR_TEXT")
if echoed_text:
    sys.stderr.write(echoed_text + "\n")
prompt = ""
try:
    prompt = sys.stdin.read()
except OSError:
    pass
prompt += " " + " ".join(sys.argv)
failing_models = os.environ.get("COLD_READ_GRID_TEST_STUB_FAILING_MODEL", "")
if any(model in sys.argv for model in failing_models.split(",") if model):
    sys.stderr.write("stub runtime: this model is unavailable today\n")
    sys.exit(1)
# The report path and the cold-read-target's path are BOTH inside the record
# since the cells were pointed at the frozen copy (2026-09-22), and both end
# in .md. The copy is the one under <record>/target/, so it is excluded here:
# without that, this stub writes its report over the document it was asked to
# review, which is a defect in the stub and looks exactly like a product one.
report_candidates = [
    found for found in re.findall(r"[^\s\"']+cold-read-records/[^\s\"']+\.md", prompt)
    if "/target/" not in found
]
# A terminology cell asks for a JSON answer and names no report: the runner
# writes the report. Its report name is rebuilt from the frozen copy's record
# directory, so the plans below that pick a cell by report name still work.
answers_in_json = "--json-schema" in sys.argv or "--output-schema" in sys.argv
if answers_in_json:
    frozen = re.search(r"[^\s\"']+cold-read-records/[^\s\"']+?/target/", prompt)
    if frozen:
        report_candidates = [frozen.group(0)[:-len("target/")]
                             + os.path.basename(sys.argv[0]) + "-terminology-deep.md"]
if not report_candidates:
    sys.stderr.write("stub runtime: no report path found in the prompt\n")
    sys.exit(3)
given = pathlib.Path(report_candidates[0])
failing_fragment = os.environ.get("COLD_READ_GRID_TEST_STUB_FAILING_REPORT_NAME_FRAGMENT")
if failing_fragment and failing_fragment in given.name:
    sys.stderr.write("stub runtime: this cell is refused by report name\n")
    sys.exit(1)
attempt = 1
counter_directory = os.environ.get("COLD_READ_GRID_TEST_STUB_ATTEMPT_COUNTER_DIRECTORY")
if counter_directory:
    counter = pathlib.Path(counter_directory) / given.name
    counter.parent.mkdir(parents=True, exist_ok=True)
    attempt = len(counter.read_text().splitlines()) + 1 if counter.is_file() else 1
    with open(counter, "a", encoding="utf-8") as handle:
        handle.write(f"attempt {attempt}\n")
for entry in json.loads(os.environ.get("COLD_READ_GRID_TEST_STUB_FAILURE_PLAN") or "[]"):
    if entry["fragment"] not in given.name:
        continue
    if attempt <= entry.get("attempts", 1):
        text = entry.get("stdout_by_attempt", {}).get(str(attempt), entry.get("stdout", ""))
        if text:
            sys.stdout.write(text + "\n")
        error_text = entry.get("stderr_by_attempt", {}).get(str(attempt), entry.get("stderr", ""))
        if error_text:
            sys.stderr.write(error_text + "\n")
        if entry.get("edit"):
            with open(entry["edit"], "a", encoding="utf-8") as handle:
                handle.write("The reviewer's own edit on a failed attempt.\n")
        sys.stderr.write(f"stub runtime: attempt {attempt} of this cell fails by plan\n")
        sys.exit(1)
    break
effort_log = os.environ.get("COLD_READ_GRID_TEST_STUB_EFFORT_LOG")
if effort_log:
    effort = ""
    for index, argument in enumerate(sys.argv):
        if argument == "--effort" and index + 1 < len(sys.argv):
            effort = sys.argv[index + 1]
        elif argument.startswith("model_reasoning_effort="):
            effort = argument.split("=", 1)[1]
    with open(effort_log, "a", encoding="utf-8") as handle:
        handle.write(f"{given.name} {effort}\n")
for written_path in filter(None, os.environ.get(
        "COLD_READ_GRID_TEST_STUB_WRITE_PATHS_BEFORE_SLEEPING", "").split(",")):
    with open(written_path, "a", encoding="utf-8") as handle:
        handle.write("A reviewer's write outside its report, made before it was stopped.\n")
started_marker_directory = os.environ.get("COLD_READ_GRID_TEST_STUB_STARTED_READING_MARKER_DIRECTORY")
if started_marker_directory:
    pathlib.Path(started_marker_directory).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(started_marker_directory) / given.name).write_text("reading\n", encoding="utf-8")
sleep_seconds = float(os.environ.get("COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS") or 0)
fast_fragment = os.environ.get("COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT")
if sleep_seconds and not (fast_fragment and fast_fragment in given.name):
    time.sleep(sleep_seconds)
ship_line_file =os.environ.get("COLD_READ_GRID_TEST_STUB_SHIP_RECORD_FIRST_LINE_FILE")
if ship_line_file and fast_fragment and fast_fragment in given.name:
    import subprocess
    shipped = subprocess.run(
        [sys.executable, str(given.parent.parent.parent / "nn-systems" / "cold-read" / "cold-read-record-ship.py"),
         str(given.parent)], capture_output=True, text=True, check=False)
    pathlib.Path(ship_line_file).write_text(shipped.stdout, encoding="utf-8")
another_read_store = os.environ.get("COLD_READ_GRID_TEST_STUB_ANOTHER_READ_STORE_RECORDS_DIRECTORY")
if another_read_store:
    another_read_report = pathlib.Path(another_read_store) / given.parent.name / given.name
    another_read_report.parent.mkdir(parents=True, exist_ok=True)
    another_read_report.write_text("ANOTHER READ'S REPORT\n", encoding="utf-8")
near_miss_character = os.environ.get("COLD_READ_GRID_TEST_STUB_NEAR_MISS_CHARACTER")
if near_miss_character and not answers_in_json:
    given = (given.parent.parent / (given.parent.name[:-1] + near_miss_character)
             / given.name)
    given.parent.mkdir(parents=True, exist_ok=True)
STUB_ANSWER = {"document_kind": "a stub's test document", "key_terms": [], "flags": [],
               "proposed_definitions": [], "terms_kept": []}
if "--json-schema" in sys.argv:
    sys.stdout.write(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                                 "structured_output": STUB_ANSWER}) + "\n")
    sys.stdout.flush()
elif "--output-schema" in sys.argv:
    pathlib.Path(sys.argv[sys.argv.index("-o") + 1]).write_text(json.dumps(STUB_ANSWER))
else:
    with open(given, "w", encoding="utf-8") as handle:
        handle.write("STUB REVIEW: one restatement\n")
wrote_marker_directory = os.environ.get("COLD_READ_GRID_TEST_STUB_WROTE_REPORT_OR_ANSWER_MARKER_DIRECTORY")
if wrote_marker_directory:
    pathlib.Path(wrote_marker_directory).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(wrote_marker_directory) / given.name).write_text("wrote\n", encoding="utf-8")
if not (fast_fragment and fast_fragment in given.name):
    time.sleep(float(os.environ.get("COLD_READ_GRID_TEST_STUB_HANG_AFTER_WRITING_REPORT_SECONDS") or 0))
edited_path = os.environ.get("COLD_READ_GRID_TEST_STUB_EDIT_PATH")
if edited_path:
    with open(edited_path, "a", encoding="utf-8") as handle:
        handle.write("The reviewer's own edit, which it should not have made.\n")
target_match = re.search(r"[^\s\"']+cold-read-grid-test-target\.md", prompt)
target_log = os.environ.get("COLD_READ_GRID_TEST_STUB_TARGET_LOG")
if target_log and target_match:
    with open(target_log, "a", encoding="utf-8") as handle:
        handle.write(target_match.group(0) + "\n")
prompt_log = os.environ.get("COLD_READ_GRID_TEST_STUB_PROMPT_LOG")
if prompt_log:
    with open(prompt_log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(prompt) + "\n")
if os.environ.get("COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET") and target_match:
    awaited_reports = [given.parent / name for name in filter(None, os.environ.get(
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET_AFTER_THESE_REPORT_FILES_EXIST", "").split(","))]
    deadline = time.monotonic() + 30
    while (not all(report.is_file() for report in awaited_reports)
           and time.monotonic() < deadline):
        time.sleep(0.1)
    # A reviewer editing the very document it was handed. The frozen copy is
    # read-only, so this forces the mode first: the point of the case is the
    # fingerprint catching an edit to the copy, not the mode bit stopping a
    # determined writer.
    given_target = pathlib.Path(target_match.group(0))
    os.chmod(given_target, 0o644)
    with open(given_target, "a", encoding="utf-8") as handle:
        handle.write("The reviewer's edit to the document it was given.\n")
sys.exit(0)
'''

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def build_scratch_repository(scratch, name):
    """This suite's own seeding only; the scripts copy and the seed commit
    are the fixture's."""
    repository = scratch / name
    scratch_prompts = repository / ".claude" / "skills" / "cold-read" / "prompts"
    scratch_prompts.mkdir(parents=True)
    # The terminology cell's answer schema is a .json file beside the prompts.
    for prompt_path in PROMPTS_DIR.glob("*"):
        shutil.copy2(prompt_path, scratch_prompts / prompt_path.name)
    target = repository / TARGET_RELATIVE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Target\n\nOne committed line.\n", encoding="utf-8")
    # The terminology cell looks terms up in the project glossary, and refuses to run without one.
    scratch_glossary = repository / "docs" / "nedsnodes-wiki" / "nedsnodes-glossary.md"
    scratch_glossary.parent.mkdir(parents=True, exist_ok=True)
    scratch_glossary.write_text("# Glossary\n", encoding="utf-8")
    return scratch_repository_fixture.commit_seeded_cold_read_scratch_repository(
        repository)


def write_target(repository, relative_path):
    """A second document in the scratch repository, for a case that needs a
    target of its own name — the genre-suffix cases below turn entirely on
    what the file is called."""
    target = repository / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Target\n\nOne uncommitted line.\n", encoding="utf-8")
    return target


# Runs the grid with its clock jumped past any attempt time limit once the record holds
# this many nonempty reports, so a limit cannot expire before a slow cell has written.
GRID_WITH_CLOCK_JUMPED_ONCE_FILES_EXIST = r'''import pathlib, runpy, sys, time
grid, watched_directory, watched_pattern, file_count, jump_seconds = sys.argv[1:6]
real_monotonic = time.monotonic
jumped = False
def monotonic():
    global jumped
    jumped = jumped or sum(path.stat().st_size > 0 for path in pathlib.Path(watched_directory).glob(watched_pattern)
                           if path.name != "cold-read-reference-check.md") >= int(file_count)
    return real_monotonic() + (float(jump_seconds) if jumped else 0)
time.monotonic = monotonic
sys.argv = [grid, *sys.argv[6:]]
sys.path.insert(0, str(pathlib.Path(grid).parent))
runpy.run_path(grid, run_name="__main__")
'''


def run_grid(repository, stub_directory, environment_overrides=None,
             target_relative_path=TARGET_RELATIVE_PATH, extra_arguments=(),
             current_directory=None, launcher_arguments_before_grid=None, timeout_seconds=None):
    """The grid in `repository` as a subprocess, run from `current_directory`,
    by default `repository`. `launcher_arguments_before_grid`, when given, is
    (launcher file, watched directory, glob of the watched files inside it, their count, jump seconds) for
    GRID_WITH_CLOCK_JUMPED_ONCE_FILES_EXIST. Past `timeout_seconds` the grid is
    killed and subprocess.TimeoutExpired raised; its cells keep running."""
    stub_directory.mkdir(parents=True, exist_ok=True)
    for runtime_name in ("claude", "codex", "agy"):
        stub = stub_directory / runtime_name
        stub.write_text(STUB_MODEL_RUNTIME, encoding="utf-8")
        stub.chmod(0o755)
    scratch_repository_fixture.install_fake_sandbox_programs(stub_directory)
    # A scratch HOME, so every cell's credential rules name paths in it, not
    # the real home's.
    scratch_home = repository.parent / "scratch-home"
    scratch_home.mkdir(exist_ok=True)
    environment = dict(os.environ)
    environment["HOME"] = str(scratch_home)
    environment["PATH"] = f"{stub_directory}{os.pathsep}{environment.get('PATH', '')}"
    environment[RECORD_SHIP_DESTINATION_VARIABLE] = str(repository / SCRATCH_LOG_STORE_RELATIVE)
    # The grid lists the store to count earlier runs, and a store it cannot list stops it.
    (repository / SCRATCH_LOG_STORE_RELATIVE).mkdir(parents=True, exist_ok=True)
    environment[RECORD_CLOCK_OVERRIDE_VARIABLE] = FIXED_RECORD_CLOCK_FOR_TESTS
    environment[CELL_POLL_INTERVAL_OVERRIDE_VARIABLE] = CELL_POLL_INTERVAL_FOR_TESTS_SECONDS
    environment["COLD_READ_GRID_TEST_STUB_ATTEMPT_COUNTER_DIRECTORY"] = str(
        repository.parent / "stub-attempt-counts" / repository.name / str(time.time_ns()))
    environment.update(environment_overrides or {})
    return subprocess.run(
        [sys.executable,
         *([str(launcher_arguments_before_grid[0]),
            str(repository / "nn-systems" / "cold-read" / "cold-read-grid.py"),
            *map(str, launcher_arguments_before_grid[1:])]
           if launcher_arguments_before_grid
           else [str(repository / "nn-systems" / "cold-read" / "cold-read-grid.py")]),
         "--target", target_relative_path, *extra_arguments],
        capture_output=True, text=True, check=False, env=environment,
        cwd=current_directory or repository, timeout=timeout_seconds,
    )


def own_temporary_directory(scratch, case_name):
    """A temporary directory for one case's cells, given as TMPDIR, so another
    run's cold-read-answer-* directories cannot be counted in that case."""
    directory = scratch / f"temporary-directory-{case_name}"
    directory.mkdir()
    return directory


def answer_directories_left_in(directory):
    return sorted(path.name for path in directory.glob("cold-read-answer-*"))


def seed_log_store_record(repository, directory_name, file_names,
                          frozen_relative=TARGET_RELATIVE_PATH, written_at=None,
                          tree=SCRATCH_LOG_STORE_RELATIVE):
    """A record as an earlier run would have left it: its files, and the
    document it froze under target/."""
    directory = repository / tree / directory_name
    for relative in [*file_names, f"target/{frozen_relative}"]:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("earlier run\n", encoding="utf-8")
        if written_at is not None:
            os.utime(path, (written_at, written_at))


def record_directory_of(repository):
    """The record directory the run just made. One per case, by construction."""
    directories = sorted((repository / "cold-read-records").glob("*"))
    return directories[-1] if directories else None


def processes_running_programs_under(*directories):
    """The `ps` lines of processes whose program, or the script their Python runs, is under a
    directory. Another process that only names such a path, such as `tail -F` on a log there,
    is not the case's to report or stop."""
    prefixes = tuple(f"{path}/" for directory in directories
                     for path in (Path(directory), Path(directory).resolve()))
    # -ww: without it `ps` may cut a piped line to the terminal's width, hiding a long scratch path.
    listing = subprocess.run(["ps", "-A", "-ww", "-o", "pid=", "-o", "command="],
                             capture_output=True, text=True, check=True).stdout
    found = []
    for line in listing.splitlines():
        program = program_word_of_command(line.split()[1:])
        if program is not None and program.startswith(prefixes):
            found.append(line.strip())
    return found


ENV_OPTIONS_TAKING_AN_OPERAND = {"-u", "--unset", "-C", "--chdir"}
PYTHON_OPTIONS_TAKING_AN_OPERAND = {"-W", "-X", "--check-hash-based-pycs"}


def program_word_of_command(words):
    """The program a `ps` command line runs, or the script file its Python runs; None when there is
    neither, as for `python3 -c ...`, `python3 -m ...` or `python3 -` reading a program from stdin."""
    # A `#!/usr/bin/env python3` script is listed as `env python3 <script>` until env execs.
    if words and Path(words[0]).name == "env":
        rest = iter(words[1:])
        words = []
        for word in rest:
            if word in ENV_OPTIONS_TAKING_AN_OPERAND:
                next(rest, None)
            elif not (word.startswith("-") or "=" in word):
                words = [word, *rest]
    if not words:
        return None
    if "python" not in Path(words[0]).name.lower():
        return words[0]
    rest = iter(words[1:])
    for word in rest:
        if word == "-" or word.startswith(("-c", "-m")):
            return None
        if word in PYTHON_OPTIONS_TAKING_AN_OPERAND:
            next(rest, None)
        elif not word.startswith("-"):
            return word
    return words[0]


def kill_processes_running_programs_under(*directories):
    for line in processes_running_programs_under(*directories):
        with contextlib.suppress(ProcessLookupError):
            os.kill(int(line.split()[0]), signal.SIGKILL)


def run_grid_stopped_at_deadline(repository, stub_directory, environment_overrides, deadline_seconds,
                                 **run_grid_arguments):
    """(the grid's result, the lines of its processes left running), after stopping them. A grid
    past the deadline gets a result with exit -SIGKILL and stdout saying so."""
    try:
        result = run_grid(repository, stub_directory, environment_overrides,
                          timeout_seconds=deadline_seconds, **run_grid_arguments)
    except subprocess.TimeoutExpired as expired:
        result = subprocess.CompletedProcess(
            expired.cmd, -signal.SIGKILL, f"the grid had not returned after {deadline_seconds} s", "")
    finally:
        left_running = processes_running_programs_under(stub_directory, repository)
        kill_processes_running_programs_under(stub_directory, repository)
    return result, left_running


def run_grid_with_every_stub_timed_out_once_all_are_reading(repository, stub_directory, environment_overrides):
    """(the grid's result, the lines of its processes left running), after stopping them, for a grid
    whose eight stubs each make their writes and then read until stopped, and whose clock passes
    the attempt time limit only once all eight are reading. However loaded the machine, no stub
    finishes before the grid stops it, and none is stopped before it has made its writes."""
    started_reading_markers = repository.parent / f"{repository.name}-stubs-started-reading"
    clock_launcher = repository.parent / f"{repository.name}-grid-with-clock-jumped-once-files-exist.py"
    clock_launcher.write_text(GRID_WITH_CLOCK_JUMPED_ONCE_FILES_EXIST, encoding="utf-8")
    attempt_limit_seconds = 3600
    return run_grid_stopped_at_deadline(repository, stub_directory, {
        "COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS": "86400",
        "COLD_READ_GRID_TEST_STUB_STARTED_READING_MARKER_DIRECTORY": str(started_reading_markers),
        "COLD_READ_GRID_CELL_ATTEMPT_TIMEOUT_SECONDS": str(attempt_limit_seconds),
        **environment_overrides}, 240,
        launcher_arguments_before_grid=(clock_launcher, started_reading_markers, "*", 8, attempt_limit_seconds))


def wrote_then_hung_checks(result, left_running, repository, elapsed):
    """The (case name, condition, detail) checks of the wrote-then-hung run. A grid stopped at the
    deadline gets only the first: it may have made no record for the others to read."""
    stopped_at_deadline = f"; {result.stdout}" if result.returncode == -signal.SIGKILL else ""
    checks = [("the grid returned and left no hung stub or launcher running",
               result.returncode != -signal.SIGKILL and left_running == [],
               f"exit {result.returncode}; still running: {left_running}{stopped_at_deadline}")]
    if result.returncode == -signal.SIGKILL:
        return checks
    failed_lines = lines_opening(result, "FAILED")
    # A terminology cell's runner writes the report after the model exits, so
    # a hung terminology model has written none.
    report_writing_lines = [line for line in failed_lines if "-terminology-" not in line]
    checks.append(("a timed-out cell that had written its report: FAILED says the unfinished report is deleted",
                   lines_opening(result, "saved:") == []
                   and len(failed_lines) == 8 and len(report_writing_lines) == 6
                   and all(" — timed-out — timed out after 2 hours (stderr kept: " in line
                           for line in failed_lines)
                   and all(line.endswith(".stderr.log); the unfinished report it had written is deleted")
                           for line in report_writing_lines),
                   f"elapsed {elapsed:.1f}s; stdout={result.stdout!r}"))
    record_directory = record_directory_of(repository)
    report_names = sorted(path.name for path in record_directory.glob("*.md")) if record_directory else None
    checks.append(("the hung cells' unfinished reports are not left in the record",
                   report_names == ["cold-read-reference-check.md"], report_names))
    return checks


def frozen_target_path_in_scratch_repository(repository, record_directory):
    """Where the grid in `repository` froze TARGET_RELATIVE_PATH inside
    `record_directory`, as frozen_target_path() itself answers it.

    Loaded from the scratch repository's own copy of
    nn-systems/cold-read/cold_read_record_names__common.py, not from this checkout's:
    the function makes the target relative to its module's REPO_ROOT, so this
    checkout's copy would find the scratch target outside its repository and
    return the absolute-path fallback. The scratch copy is also the very file
    the grid under test loaded."""
    record_names_spec = importlib.util.spec_from_file_location(
        "cold_read_record_names_in_scratch_repository",
        repository / "nn-systems" / "cold-read" / "cold_read_record_names__common.py")
    record_names = importlib.util.module_from_spec(record_names_spec)
    record_names_spec.loader.exec_module(record_names)
    return record_names.frozen_target_path(
        repository / TARGET_RELATIVE_PATH, record_directory)


_scratch_directory_common_spec = importlib.util.spec_from_file_location(
    "test_scratch_directory_whose_earlier_killed_runs_leftovers_are_removed_first__common",
    REPO_ROOT / "nn-systems" / "general-tools"
    / "test_scratch_directory_whose_earlier_killed_runs_leftovers_are_removed_first__common.py")
_scratch_directory_common = importlib.util.module_from_spec(_scratch_directory_common_spec)
_scratch_directory_common_spec.loader.exec_module(_scratch_directory_common)
SCRATCH_ROOT = _scratch_directory_common.make_test_scratch_directory_after_removing_killed_runs_leftovers(
    "cold-read-grid-test-")


def stopped_by_sigterm(*_):
    raise SystemExit(1)  # So the finally below removes SCRATCH_ROOT.


signal.signal(signal.SIGTERM, stopped_by_sigterm)
try:
    scratch = SCRATCH_ROOT
    stubs = scratch / "stub-bin"

    # --- The check that could not run ---------------------------------------
    # GIT_DIR points at nothing, so every cell's baseline snapshot fails and
    # every cell says the run was not checked. Before nedschorus#167 the grid
    # deleted all eight of those lines with the logs that carried them.
    repository = build_scratch_repository(scratch, "checkout-detector-unavailable")
    result = run_grid(repository, stubs,
                      {"GIT_DIR": str(scratch / "no-such-git-directory")})
    saved_lines = reviews_saved_lines(result)
    not_checked_lines = [line for line in result.stdout.splitlines()
                         if "WRITE CHECK DID NOT RUN" in line]
    check("a grid whose cells could not check for stray writes says so",
          not_checked_lines != [],
          f"stdout was {result.stdout!r}")
    check("the lifted line keeps the words that distinguish it from a clean run",
          any(cell_common.COLD_READ_CELL_STRAY_WRITE_CHECK_SKIPPED_IS_NOT_A_CLEAN_RESULT_PHRASE in line
              for line in not_checked_lines),
          f"lifted lines were {not_checked_lines!r}")
    check("every cell that could not be checked is named, the Question 4 cell's included",
          len(not_checked_lines) == 8, f"{len(not_checked_lines)} of 8: {not_checked_lines!r}")
    check("the seven reviews still land and the grid still exits 0",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")
    record_directory = record_directory_of(repository)
    check("the stderr logs are still deleted once their lines have been lifted",
          record_directory is not None
          and list(record_directory.glob("*.stderr.log")) == [],
          f"logs left in {record_directory}")

    # --- The check that ran and found something -----------------------------
    # The other half of the same loop, kept honest: the line naming changed
    # files still reaches the grid's output, and it is not confused with the
    # line above it.
    #
    # What the reviewer edits here is the original document, which every cell
    # read through its frozen copy. The copy did not move, so the set stands:
    # seven reviews, exit 0, no report marked, and one line naming the copy the
    # set reviewed.
    repository = build_scratch_repository(scratch, "checkout-stray-write")
    result = run_grid(
        repository, stubs,
        {"COLD_READ_GRID_TEST_STUB_EDIT_PATH": str(repository / TARGET_RELATIVE_PATH),
         **END_OF_RUN_COMPARISON_ONLY},
    )
    saved_lines = reviews_saved_lines(result)
    stray_lines = [line for line in result.stdout.splitlines()
                   if line.startswith("STRAY WRITE:")]
    check("a reviewer that edited the document is reported on the grid's output",
          stray_lines != [], f"stdout was {result.stdout!r}")
    check("the stray-write line names the file that was edited",
          all(TARGET_RELATIVE_PATH in line for line in stray_lines),
          f"lifted lines were {stray_lines!r}")
    check("a run whose check did run is not also reported as unchecked",
          "WRITE CHECK DID NOT RUN" not in result.stdout, repr(result.stdout))
    check("an edited original stops nothing: seven reviews land and the run exits 0",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")
    check("an edited original is not reported as a changed target",
          "#frozen_copy_changed_during_run" not in result.stdout, repr(result.stdout))
    original_lines = [line for line in result.stdout.splitlines()
                      if line.startswith("#cold_read_target_changed_during_run")]
    record_directory = record_directory_of(repository)
    frozen = frozen_target_path_in_scratch_repository(repository, record_directory)
    check("the grid says the original changed, in one line",
          len(original_lines) == 1, repr(result.stdout))
    check("the line names the frozen copy the set reviewed",
          original_lines != [] and str(frozen.resolve()) in original_lines[0]
          and "carry each fix to the document as it now stands" in original_lines[0],
          repr(original_lines))
    check("the frozen copy is the launch-time text, not the edited one",
          frozen.is_file() and b"reviewer's own edit" not in frozen.read_bytes()
          and b"reviewer's own edit" in (repository / TARGET_RELATIVE_PATH).read_bytes())
    check("an edited original still gets the closing instructions to triage",
          "All seven reports landed" in result.stdout
          and "Do not triage any finding in this set" not in result.stdout, repr(result.stdout))
    reports = sorted(record_directory.glob("*.md"))
    check("no report is marked when only the original changed",
          reports != [] and not any(
              "<!-- #frozen_copy_changed_during_run" in report.read_text(encoding="utf-8")
              for report in reports),
          [report.name for report in reports])
    stamped = record_directory / "claude-hunt-deep.md"
    stamped_text = stamped.read_text(encoding="utf-8") if stamped.is_file() else ""
    stamp = stamped_text.split("\n", 1)[0]
    frozen_sha256 = hashlib.sha256(frozen.read_bytes()).hexdigest() if frozen.is_file() else "absent"
    check("each report's stamp names the frozen copy it reviewed, by path and sha256",
          stamp.startswith("<!-- provenance:")
          and f"target_sha256={frozen_sha256} " in stamp
          and Path(stamp.rsplit("target=", 1)[-1].removesuffix(" -->")).resolve()
          == frozen.resolve(),
          repr(stamp))
    check("the reviewer's own text survives",
          "STUB REVIEW: one restatement" in stamped_text, repr(stamped_text[:200]))

    # --- A stray write that is not a target change --------------------------
    # A reviewer that writes somewhere other than the document under review is
    # reported and the run still exits 0: a stray write is cleanup for the
    # reviewing agent, not a failed run. Without this case the exit-0
    # stray-write path would have no pin at all, because the case above now
    # ends at 3.
    repository = build_scratch_repository(scratch, "checkout-stray-write-elsewhere")
    stray_relative_path = "docs/drafts/cold-read-grid-test-stray.md"
    result = run_grid(
        repository, stubs,
        {"COLD_READ_GRID_TEST_STUB_EDIT_PATH": str(repository / stray_relative_path)},
    )
    saved_lines = reviews_saved_lines(result)
    stray_lines = [line for line in result.stdout.splitlines()
                   if line.startswith("STRAY WRITE:")]
    check("a reviewer that strayed into another file is reported too",
          stray_lines != [] and all(stray_relative_path in line for line in stray_lines),
          f"lifted lines were {stray_lines!r}")
    check("a stray write outside the target is not a failure: seven reviews, exit 0",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")
    check("a target nobody edited is not reported as changed",
          "#frozen_copy_changed_during_run" not in result.stdout, repr(result.stdout))
    check("a settled target still gets the closing instructions to triage",
          "All seven reports landed" in result.stdout
          and "Stop editing the document" not in result.stdout, repr(result.stdout))
    # Line breaks collapsed first: the closing text is wrapped, and a check
    # that missed the sentence because of where its line ended would fail for
    # the wrong reason.
    closing_text = " ".join(result.stdout.split())
    check("the closing text says what the terminology reports are and how to triage them",
          "The terminology reports list the document's terms that fail one of "
          "five criteria, with the criteria numbers per item and a closing counts "
          "line; triage them the same way as the defect-hunt reports." in closing_text,
          repr(result.stdout))
    check("the closing text counts one reviewer's problem and defers to step 9 of the skill",
          "A problem one reviewer alone reports is real. Then apply your changes, "
          "and take to the user only what step 9 of the /cold-read skill sends to "
          "the user." in closing_text
          and "walk-me-through" not in closing_text,
          repr(result.stdout))

    # --- A frozen copy that moves while reviewers are still reading ----------
    # The run stops at the first poll that sees the copy move (user-ruled
    # 2026-09-23: "n, and yes abort early"), because no report can then say
    # which text it read. One cell edits the copy it was given and exits at
    # once; the other six would read for two minutes.
    # A separate stub directory, so a stub left running is this case's and can
    # be found by its path.
    repository = build_scratch_repository(scratch, "checkout-target-moves-mid-run")
    slow_stubs = scratch / "stub-bin-target-moves-mid-run"
    cells_temporary_directory = own_temporary_directory(scratch, "target-moves-mid-run")
    note_left_by_stopped_cells = "notes-left-before-the-frozen-copy-moved.md"
    started = time.monotonic()
    result = run_grid(repository, slow_stubs, {
        "TMPDIR": str(cells_temporary_directory),
        "COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS": "120",
        "COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT": "codex-hunt-second-strongest-model",
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
        "COLD_READ_GRID_TEST_STUB_WRITE_PATHS_BEFORE_SLEEPING": str(repository / note_left_by_stopped_cells)})
    elapsed = time.monotonic() - started
    check("a frozen copy moved mid-run stops the run long before the readers finish",
          elapsed < 60, f"{elapsed:.0f} s; stdout={result.stdout!r}")
    check("a run stopped for a moved frozen copy exits 3",
          result.returncode == 3, f"exit {result.returncode}; stdout={result.stdout!r}")
    check("the stopped run says the target changed, on its own output, in one line",
          result.stdout.count("#frozen_copy_changed_during_run") == 1, repr(result.stdout))
    check("the line says the run stopped the cells still reading",
          "run stopped those cells" in result.stdout
          and "the moment the last one finished" not in result.stdout, repr(result.stdout))
    # The editing cell itself lands or is stopped depending on whether a poll
    # fell between its edit and its exit; the six still reading are stopped
    # either way, and none of them lands.
    stopped_line = next((line for line in result.stdout.splitlines()
                         if line.startswith("Stopped before finishing:")), "")
    check("the closing text names the six cells still reading as stopped",
          all(name in stopped_line for name in (
              "claude-hunt-deep", "claude-hunt-second-strongest-model", "claude-terminology-deep",
              "codex-hunt-deep", "codex-terminology-deep", "agy-hunt-gemini-4-neon-high")), repr(stopped_line))
    saved_lines = [line for line in result.stdout.splitlines() if line.startswith("saved:")]
    check("no cell that was still reading lands",
          all("codex-hunt-second-strongest-model" in line for line in saved_lines), repr(saved_lines))
    check("a stopped run is told not to triage and to start a new cold-read run",
          "Do not triage any finding in this set" in result.stdout
          and "Start a new cold-read run" in result.stdout, repr(result.stdout))
    check("a stopped run's closing text names the frozen copy and how to compare it with the original",
          "Before any new run, find what edited the frozen copy" in result.stdout
          and "diff " in result.stdout and "frozen copy /" in result.stdout, repr(result.stdout))
    record_directory = record_directory_of(repository)
    reports = sorted(record_directory.glob("*.md")) if record_directory else []
    check("every report the stopped set holds carries the marker",
          reports != [] and all(
              "<!-- #frozen_copy_changed_during_run" in report.read_text(encoding="utf-8")
              for report in reports),
          [report.name for report in reports])
    check("the stopped run leaves the stop marker file, which keeps it out of every later count",
          record_directory is not None
          and (record_directory / "frozen-copy-changed-during-run-stop-marker.txt").is_file(),
          f"record {record_directory}")
    check("the first stop is told it does not count and is stop 1 of 3, and to start a new run",
          "Start a new cold-read run once nothing but cold-read-grid.py will write "
          "under the record directory, or once the user says to. "
          "This run does not count toward the 3 cold-read-full-runs: "
          "it is stop 1 of 3 in a row because the frozen copy changed." in result.stdout,
          repr(result.stdout))
    check("no stopped reviewer or its launcher is left running",
          processes_running_programs_under(slow_stubs, repository) == [],
          processes_running_programs_under(slow_stubs, repository))
    check("a terminology cell stopped for a moved frozen copy removes its answer directory",
          answer_directories_left_in(cells_temporary_directory) == [],
          answer_directories_left_in(cells_temporary_directory))
    # A stopped cell never reaches its own stray-write check, so the grid checks for it.
    # The edit to the frozen copy is under the gitignored record, so the check reports
    # only the note the cells wrote outside their reports.
    check("every stopped cell is named as stopped",
          all(f"{name}.md: stopped before it finished" in result.stdout
              for name in ("claude-hunt-deep", "claude-hunt-second-strongest-model",
                           "claude-terminology-deep", "codex-hunt-deep",
                           "codex-terminology-deep")),
          repr(result.stdout))
    # The cell that finished ran its own check and reports the note in its own line too.
    check("the grid's check ran for the cells stopped when the frozen copy moved, and lists only "
          "their write outside the record",
          "WRITE CHECK DID NOT RUN" not in result.stdout
          and [line.split(" ", 3)[2] for line in result.stdout.splitlines()
               if line.startswith("STRAY WRITE:") and " changed after the cells launched. " in line]
          == [note_left_by_stopped_cells],
          repr(result.stdout))

    # --- A frozen copy that moves while reviewers have written but not exited
    # Five cells write their reports and hang; the sixth edits the copy and
    # exits, so the five are stopped mid-report.
    repository = build_scratch_repository(scratch, "checkout-target-moves-mid-report")
    hung_stubs = scratch / "stub-bin-target-moves-mid-report"
    hang_seconds = 120
    # The terminology cells hang too, but their runner writes the report only
    # after the model exits, so they leave no unfinished report.
    hung_cells = ("claude-hunt-deep", "claude-hunt-second-strongest-model", "codex-hunt-deep")
    started = time.monotonic()
    result = run_grid(repository, hung_stubs, {
        "COLD_READ_GRID_TEST_STUB_HANG_AFTER_WRITING_REPORT_SECONDS": str(hang_seconds),
        "COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT": "codex-hunt-second-strongest-model",
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET_AFTER_THESE_REPORT_FILES_EXIST":
            ",".join(f"{name}.md" for name in hung_cells)})
    elapsed = time.monotonic() - started
    check("a frozen copy moved mid-report stops the run before the hung cells exit, exit 3",
          elapsed < 60 and result.returncode == 3,
          f"{elapsed:.0f} s, exit {result.returncode}; stdout={result.stdout!r}")
    record_directory = record_directory_of(repository)
    check("the stopped cells' unfinished reports are not left in the record",
          record_directory is not None
          and not any((record_directory / f"{name}.md").exists() for name in hung_cells),
          sorted(path.name for path in record_directory.glob("*.md")) if record_directory else None)
    check("each stopped cell's line says its unfinished report is deleted",
          all(f"{name}.md: stopped before it finished; the unfinished report it had written is deleted."
              in result.stdout.splitlines()
              for name in hung_cells),
          repr(result.stdout))
    check("no cell stopped mid-report or its launcher is left running",
          processes_running_programs_under(hung_stubs, repository) == [],
          processes_running_programs_under(hung_stubs, repository))

    # --- An original that moves while reviewers are still reading ------------
    # The other side of the same rule: one cell edits the original at once
    # while six read on; every cell reads the frozen copy,
    # so nothing is stopped and all seven land.
    repository = build_scratch_repository(scratch, "checkout-original-moves-mid-run")
    still_reading_seconds = 10 * float(CELL_POLL_INTERVAL_FOR_TESTS_SECONDS)
    result = run_grid(repository, scratch / "stub-bin-original-moves-mid-run", {
        "COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS": str(still_reading_seconds),
        "COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT": "codex-hunt-second-strongest-model",
        "COLD_READ_GRID_TEST_STUB_EDIT_PATH": str(repository / TARGET_RELATIVE_PATH)})
    check("an original edited mid-run lets every cell finish: seven reviews, exit 0",
          result.returncode == 0
          and len(reviews_saved_lines(result)) == 7,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("an original edited mid-run stops no cell",
          "Stopped before finishing" not in result.stdout
          and "#frozen_copy_changed_during_run" not in result.stdout, repr(result.stdout))
    check("an original edited mid-run is named in one line",
          result.stdout.count("#cold_read_target_changed_during_run") == 1, repr(result.stdout))

    # --- A target nobody touches, across several polls ------------------------
    # The other side of the same check: readers slow enough to be polled more
    # than once, and a target nobody edits, finish as an ordinary run.
    repository = build_scratch_repository(scratch, "checkout-target-still-over-polls")
    # Readers that take ten of this suite's polls to finish.
    still_reading_seconds = 10 * float(CELL_POLL_INTERVAL_FOR_TESTS_SECONDS)
    result = run_grid(repository, scratch / "stub-bin-target-still-over-polls",
                      {"COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS": str(still_reading_seconds)})
    check("a settled target over several polls stops nothing: seven reviews, exit 0",
          result.returncode == 0
          and len(reviews_saved_lines(result)) == 7,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("a settled target over several polls is not reported as changed",
          "#frozen_copy_changed_during_run" not in result.stdout
          and "Stopped before finishing" not in result.stdout, repr(result.stdout))

    # --- Every failure case below, in the design's terms ---------------------
    # nn-systems/cold-read/cold-read-grid-cell-failure-handling.tool.design.md, section
    # 8. The logged-out line (section 4) is a fixture: the 2026-09-18 capture on ned-box.
    LOGGED_OUT_LINE = "Not logged in · Please run /login"

    def lines_opening(result, prefix):
        return [line for line in result.stdout.splitlines() if line.startswith(prefix)]

    def lines_opening_with_their_next_step(result, prefix):
        """Each line opening prefix, joined to the line after it, which says what to do."""
        lines = result.stdout.splitlines()
        return [f"{line}\n{lines[index + 1] if index + 1 < len(lines) else ''}"
                for index, line in enumerate(lines) if line.startswith(prefix)]

    def markers_in(record_directory, prefix):
        """The .md files of the set carrying a marker that opens `prefix`."""
        return [path.name for path in sorted(record_directory.glob("*.md"))
                if any(line.startswith(prefix)
                       for line in path.read_text(encoding="utf-8").split("\n"))]

    # --- A cell fails once and lands on retry --------------------------------
    repository = build_scratch_repository(scratch, "checkout-retry-lands")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-hunt-second-strongest-model.md", "attempts": 1}])})
    saved_lines = reviews_saved_lines(result)
    retrying_lines = lines_opening(result, "RETRYING:")
    check("a first failure prints RETRYING: naming the cell and its cause",
          len(retrying_lines) == 1
          and retrying_lines[0].startswith("RETRYING: claude-hunt-second-strongest-model — exit-1 — ")
          and "first attempt's log kept:" in retrying_lines[0],
          f"stdout was {result.stdout!r}")
    check("the retry lands: seven saved, no FAILED line, the all-landed text, exit 0",
          result.returncode == 0 and len(saved_lines) == 7
          and lines_opening(result, "FAILED") == []
          and "All seven reports landed" in result.stdout,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")
    record_directory = record_directory_of(repository)
    check("the attempt-1 log is kept and the attempt-2 log is deleted with the landed cells'",
          sorted(path.name for path in record_directory.glob("*.stderr.log"))
          == ["claude-hunt-second-strongest-model.md.attempt-1.stderr.log"],
          sorted(path.name for path in record_directory.glob("*.stderr.log")))
    check("a set with no absent report carries no INCOMPLETE SET marker",
          markers_in(record_directory, "<!-- INCOMPLETE SET:") == [])

    # --- A failed first attempt's stray write is still reported ---------------
    # The retry takes its own baseline after the first attempt's write, so
    # the line has to be lifted from the first attempt's log before relaunch.
    repository = build_scratch_repository(scratch, "checkout-stray-write-on-failed-attempt")
    stray_relative_path = "docs/drafts/cold-read-grid-test-stray.md"
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "codex-hunt-deep.md", "attempts": 1,
          "edit": str(repository / stray_relative_path)}])})
    stray_lines = lines_opening(result, "STRAY WRITE:")
    check("a stray write by a failed first attempt reaches the grid's output",
          stray_lines != [] and all(stray_relative_path in line for line in stray_lines),
          f"stdout was {result.stdout!r}")
    check("the stray line comes before the RETRYING line, from the attempt that wrote it",
          result.stdout.index("STRAY WRITE:") < result.stdout.index("RETRYING:"),
          repr(result.stdout))
    check("that run still lands seven and exits 0",
          result.returncode == 0 and len(reviews_saved_lines(result)) == 7,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- A cell fails both attempts: absent, the some-landed text, the marker -
    repository = build_scratch_repository(scratch, "checkout-one-cell-absent")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-terminology-deep.md", "attempts": 2}])})
    failed_lines = lines_opening(result, "FAILED")
    check("RETRYING: then FAILED (exit 1) with the second attempt's cause",
          len(lines_opening(result, "RETRYING:")) == 1 and len(failed_lines) == 1
          and failed_lines[0].startswith("FAILED (exit 1): claude-terminology-deep — exit-1 — ")
          and "attempt-2.stderr.log" in failed_lines[0],
          f"stdout was {result.stdout!r}")
    check("six land and the grid exits 1",
          result.returncode == 1 and len(reviews_saved_lines(result)) == 6,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("the some-landed text: valid and incomplete, triage what landed",
          "6 of 7 reports landed in" in result.stdout
          and "The set is valid and incomplete: triage the reports that landed." in result.stdout
          and "All seven reports landed" not in result.stdout
          and "Stop here" not in result.stdout and "Wait for Opus" not in result.stdout,
          repr(result.stdout))
    check("the absent report is listed with its cause and its attempt-2 log",
          any(line.startswith("- claude-terminology-deep: exit-1 — ")
              and line.endswith("claude-terminology-deep.md.attempt-2.stderr.log)")
              for line in result.stdout.splitlines()),
          repr(result.stdout))
    closing_text = " ".join(result.stdout.split())
    check("the triage instructions read to every report that landed and record the absence",
          "until you have read every report that landed" in closing_text
          and "Record each absent report and its cause in cold-read-triage.md." in closing_text
          and "read all seven" not in closing_text, repr(result.stdout))
    check("an exit-N cause is not one the user can clear: no Tell the user sentence, no AGENT-BINARY DOWN",
          "Tell the user:" not in result.stdout and "AGENT-BINARY DOWN:" not in result.stdout,
          repr(result.stdout))
    record_directory = record_directory_of(repository)
    check("the INCOMPLETE SET marker is in all eight .md files of the record, the Question 4 report's included",
          len(markers_in(record_directory, "<!-- INCOMPLETE SET: 1 of 7 reports absent — "
                                            "claude-terminology-deep (exit-1 — ")) == 8,
          markers_in(record_directory, "<!-- INCOMPLETE SET:"))
    stamped = (record_directory / "claude-hunt-deep.md").read_text(encoding="utf-8").split("\n")
    check("the marker goes after the provenance stamp",
          stamped[0].startswith("<!-- provenance:") and stamped[1].startswith("<!-- INCOMPLETE SET:"),
          repr(stamped[:2]))
    check("both attempts' logs of the absent cell are kept, the landed cells' deleted",
          sorted(path.name for path in record_directory.glob("*.stderr.log"))
          == ["claude-terminology-deep.md.attempt-1.stderr.log",
              "claude-terminology-deep.md.attempt-2.stderr.log"],
          sorted(path.name for path in record_directory.glob("*.stderr.log")))

    # --- All three Claude cells fail both attempts logged out -----------------
    # The 2026-09-10 outage, eight records of three unrelated FAILED lines.
    repository = build_scratch_repository(scratch, "checkout-claude-down")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-", "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    down_lines = lines_opening(result, "AGENT-BINARY DOWN:")
    check("one AGENT-BINARY DOWN line, naming claude, the class and the logged-out line",
          down_lines == ["AGENT-BINARY DOWN: claude — logged-out — Not logged in · Please run /login; 3 reports absent"],
          f"down lines were {down_lines!r}; stdout={result.stdout!r}")
    failed_lines = lines_opening(result, "FAILED")
    check("a logged-out cell is not retried: no RETRYING line, three FAILED lines naming it",
          lines_opening(result, "RETRYING:") == [] and len(failed_lines) == 3
          and all("logged-out — Not logged in · Please run /login" in line for line in failed_lines),
          repr(result.stdout))
    check("the first FAILED line alone tells the user, naming the attempt's log",
          [line for line in failed_lines if "Tell the user:" in line] == failed_lines[:1]
          and failed_lines[0].endswith(".md.stderr.log).")
          and ". Tell the user: claude logged-out — Not logged in · Please run /login (log: " in failed_lines[0],
          repr(failed_lines))
    check("the closing text restates the down line without the prefix, once",
          result.stdout.count("- claude is down: logged-out — Not logged in · Please run /login; 3 reports absent") == 1
          and result.stdout.count("AGENT-BINARY DOWN:") == 1, repr(result.stdout))
    check("the closing text ends by telling the user the cause, with the log to check",
          result.stdout.rstrip().splitlines()[-1].startswith(
              "Tell the user: claude logged-out — Not logged in · Please run /login (log: ")
          and result.stdout.rstrip().endswith(".md.stderr.log)."),
          repr(result.stdout.rstrip().splitlines()[-1]))
    check("four land, the some-landed text, exit 1",
          result.returncode == 1 and len(reviews_saved_lines(result)) == 4
          and "4 of 7 reports landed in" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- Two Claude cells log out after the third landed ----------------------
    # The rule as the user revised it at item 3 of the design's walk
    # (2026-09-16): the down line prints when a cell becomes absent with an
    # agent-binary-wide class and every other cell of its agent-binary has either
    # LANDED or is absent with the same class -- a report that landed before
    # the cause hit does not stop the agent-binary from being reported down.
    repository = build_scratch_repository(scratch, "checkout-claude-down-after-one-landed")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-hunt-second-strongest-model.md", "attempts": 0},
         {"fragment": "claude-", "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    check("one landed Claude cell and two absent logged out is still claude down",
          lines_opening(result, "AGENT-BINARY DOWN:")
          == ["AGENT-BINARY DOWN: claude — logged-out — Not logged in · Please run /login; 2 reports absent"]
          and "- claude is down: logged-out — Not logged in · Please run /login; 2 reports absent" in result.stdout
          and result.returncode == 1 and len(reviews_saved_lines(result)) == 5,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- Two Claude cells are logged out; one fails otherwise twice -----------
    repository = build_scratch_repository(scratch, "checkout-mixed-causes")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-hunt-second-strongest-model.md", "attempts": 2},
         {"fragment": "claude-", "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    retrying_lines = lines_opening(result, "RETRYING:")
    check("only the exit-1 cell is retried",
          len(retrying_lines) == 1
          and retrying_lines[0].startswith("RETRYING: claude-hunt-second-strongest-model — exit-1 — "),
          repr(retrying_lines))
    check("the retried cell is FAILED as exit-1, the others as logged-out",
          any(line.startswith("FAILED (exit 1): claude-hunt-second-strongest-model — exit-1 — ")
              for line in lines_opening(result, "FAILED"))
          and sum("logged-out" in line for line in lines_opening(result, "FAILED")) == 2,
          repr(lines_opening(result, "FAILED")))
    check("differing causes on one agent-binary are three facts, not one down line",
          "AGENT-BINARY DOWN:" not in result.stdout, repr(result.stdout))

    # --- A logged-out cell is not retried, and the user is told at once -------
    # The other five read for a few seconds, so a Tell the user line printed
    # only when the run ends would come after their saved: lines.
    repository = build_scratch_repository(scratch, "checkout-logged-out-not-retried")
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_SLEEP_SECONDS": "3",
        "COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
            [{"fragment": "claude-hunt-deep.md", "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    failed_lines = lines_opening(result, "FAILED")
    check("a logged-out first attempt is not retried: FAILED at once, no RETRYING line",
          lines_opening(result, "RETRYING:") == [] and len(failed_lines) == 1
          and failed_lines[0].startswith(f"FAILED (exit 1): claude-hunt-deep — logged-out — {LOGGED_OUT_LINE} "),
          repr(result.stdout))
    launch_counts = [path.read_text().count("attempt") for path in
                     (repository.parent / "stub-attempt-counts" / repository.name).glob("*/claude-hunt-deep.md")]
    check("the logged-out cell's agent-binary was launched once",
          launch_counts == [1], repr(launch_counts))
    check("its FAILED line tells the user, before any other cell's report is saved",
          f". Tell the user: claude logged-out — {LOGGED_OUT_LINE} (log: " in failed_lines[0]
          and failed_lines[0].endswith("claude-hunt-deep.md.stderr.log).")
          and "saved:" in result.stdout
          and result.stdout.index("Tell the user:") < result.stdout.index("saved:"),
          repr(result.stdout))
    check("the closing text still ends by telling the user, and six land, exit 1",
          result.stdout.rstrip().splitlines()[-1].startswith(
              f"Tell the user: claude logged-out — {LOGGED_OUT_LINE} (log: ")
          and result.returncode == 1 and len(reviews_saved_lines(result)) == 6,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    record_directory = record_directory_of(repository)
    check("the one attempt's log is kept under the report's own name",
          sorted(path.name for path in record_directory.glob("*.stderr.log"))
          == ["claude-hunt-deep.md.stderr.log"],
          sorted(path.name for path in record_directory.glob("*.stderr.log")))

    # --- A retry that fails logged-out tells the user too ----------------------
    repository = build_scratch_repository(scratch, "checkout-logged-out-on-retry")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-hunt-deep.md", "attempts": 2,
          "stdout_by_attempt": {"1": "", "2": LOGGED_OUT_LINE}}])})
    failed_lines = lines_opening(result, "FAILED")
    check("an exit-1 first attempt is retried, and a logged-out retry tells the user on its FAILED line",
          len(lines_opening(result, "RETRYING:")) == 1 and len(failed_lines) == 1
          and f"logged-out — {LOGGED_OUT_LINE} " in failed_lines[0]
          and ". Tell the user: claude logged-out — " in failed_lines[0]
          and failed_lines[0].endswith("attempt-2.stderr.log)."),
          repr(result.stdout))

    # --- An attempt that runs past the time limit is stopped, not retried -----
    repository = build_scratch_repository(scratch, "checkout-attempts-timed-out")
    cells_temporary_directory = own_temporary_directory(scratch, "attempts-timed-out")
    timed_out_stubs = scratch / "stub-bin-attempts-timed-out"
    started = time.monotonic()
    result, left_running = run_grid_with_every_stub_timed_out_once_all_are_reading(
        repository, timed_out_stubs, {"TMPDIR": str(cells_temporary_directory)})
    elapsed = time.monotonic() - started
    failed_lines = lines_opening(result, "FAILED")
    check("every attempt past the limit, the Question 4 cell's included, is FAILED as timed out, "
          "with no RETRYING line",
          lines_opening(result, "RETRYING:") == [] and len(failed_lines) == 8
          and all(" — timed-out — timed out after 2 hours (stderr kept: " in line
                  for line in failed_lines),
          repr(result.stdout))
    check("no timed-out cell's report is saved, none landed, exit 1",
          result.returncode == 1
          and lines_opening(result, "saved:") == [] and "No report landed in" in result.stdout,
          f"elapsed {elapsed:.1f}s, exit {result.returncode}; stdout={result.stdout!r}")
    check("the grid checks for the timed-out cells, finds nothing, and prints no Tell the user line",
          lines_opening(result, "WRITE CHECK DID NOT RUN:") == []
          and lines_opening(result, "STRAY WRITE:") == []
          and "Tell the user:" not in result.stdout, repr(result.stdout))
    record_directory = record_directory_of(repository)
    check("the stopped stubs never wrote their reports",
          sorted(path.name for path in record_directory.glob("*.md")) == ["cold-read-reference-check.md"],
          sorted(path.name for path in record_directory.glob("*.md")))
    check("the grid stopped every timed-out stub instead of waiting for it to finish, and none is left running",
          result.returncode != -signal.SIGKILL and left_running == [],
          f"exit {result.returncode}; still running: {left_running}")
    check("a terminology cell stopped past the time limit removes its answer directory",
          answer_directories_left_in(cells_temporary_directory) == [],
          answer_directories_left_in(cells_temporary_directory))

    # --- Stopped cells that wrote outside their reports ------------------------
    # Every cell writes two files before it is stopped: a new file, and a committed one
    # unchanged before the run. A file already untracked before the run stays untouched, so
    # it withholds no undo command. The grid lists each written file once, with the undo
    # command its kind allows.
    repository = build_scratch_repository(scratch, "checkout-stopped-cells-stray-writes")
    new_file = "notes-a-reviewer-left.md"
    already_untracked = "already-untracked-before-the-run.md"
    (repository / already_untracked).write_text("The agent's own draft.\n", encoding="utf-8")
    result, _ = run_grid_with_every_stub_timed_out_once_all_are_reading(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_WRITE_PATHS_BEFORE_SLEEPING": ",".join(
            str(repository / name) for name in (new_file, TARGET_RELATIVE_PATH))})
    stray_lines = lines_opening_with_their_next_step(result, "STRAY WRITE:")
    check("each path the stopped cells changed is listed once, and nothing says the check did not run",
          sorted(line.split(" ", 3)[2] for line in stray_lines)
          == sorted([new_file, TARGET_RELATIVE_PATH])
          and lines_opening(result, "WRITE CHECK DID NOT RUN:") == [],
          repr(result.stdout))
    check("a stopped cell's STRAY WRITE line ends at its finding, and what to do is on the next "
          "line, where the Monitor tool filter the cold-read skill sets shows it",
          stray_lines != [] and all(
              line.split("\n")[0].endswith("cannot tell who changed it.")
              and "If its content shows a reviewer wrote it" in line.split("\n")[1]
              for line in stray_lines), repr(stray_lines))
    # The commands name the repository in full, so they hit the same file from any directory.
    resolved_repository = repository.resolve()
    check("a new file gets a delete command naming its absolute path",
          any(line.startswith(f"STRAY WRITE: {new_file} ")
              and f"`rm -r -- {shlex.quote(str(resolved_repository / new_file))}`" in line
              for line in stray_lines), repr(stray_lines))
    check("a committed file gets a restore command run in the repository",
          any(line.startswith(f"STRAY WRITE: {TARGET_RELATIVE_PATH} ")
              and f"`git -C {shlex.quote(str(resolved_repository))} --literal-pathspecs restore --staged --worktree -- "
                  f"{TARGET_RELATIVE_PATH}`" in line
              for line in stray_lines), repr(stray_lines))

    # --- Stopped cells, and no snapshot to check them against -----------------
    # GIT_DIR points at nothing, so the grid's own snapshot fails as well as each cell's.
    repository = build_scratch_repository(scratch, "checkout-stopped-cells-no-snapshot")
    result, _ = run_grid_with_every_stub_timed_out_once_all_are_reading(repository, stubs, {
        "GIT_DIR": str(scratch / "no-such-git-directory")})
    unchecked_lines = lines_opening(result, "WRITE CHECK DID NOT RUN:")
    unchecked_lines_with_next_step = lines_opening_with_their_next_step(result, "WRITE CHECK DID NOT RUN:")
    check("a stopped cell's WRITE CHECK DID NOT RUN line has what to do on the next line",
          unchecked_lines_with_next_step != [] and all(
              line.split("\n")[1].startswith("Before you do anything else")
              for line in unchecked_lines_with_next_step), repr(unchecked_lines_with_next_step))
    check("with no snapshot, every stopped cell says no check ran, why, and that it is not a clean result",
          len(unchecked_lines) == 8 and all(
              "its snapshot of the working tree before the cells launched failed" in line
              and cell_common.COLD_READ_CELL_STRAY_WRITE_CHECK_SKIPPED_IS_NOT_A_CLEAN_RESULT_PHRASE in line
              for line in unchecked_lines),
          repr(unchecked_lines))

    # --- A cell that writes its report and then hangs is stopped, report deleted
    # The clock jumps only once all eight have written, so no stub may exit before the last
    # writes, however loaded the machine: each hangs until stopped. The deadline is this
    # driver's, and short of a 600-second suite limit, so a grid that never stops them fails here.
    hang_seconds = 86400
    grid_deadline_seconds = 240
    repository = build_scratch_repository(scratch, "checkout-wrote-then-hung")
    hung_after_writing_stubs = scratch / "stub-bin-wrote-then-hung"
    attempt_limit_seconds = 3600
    clock_launcher = scratch / "grid-with-clock-jumped-once-reports-exist.py"
    clock_launcher.write_text(GRID_WITH_CLOCK_JUMPED_ONCE_FILES_EXIST, encoding="utf-8")
    started = time.monotonic()
    cells_temporary_directory = own_temporary_directory(scratch, "wrote-then-hung")
    wrote_markers = scratch / "stubs-wrote-then-hung-markers"
    result, left_running = run_grid_stopped_at_deadline(repository, hung_after_writing_stubs, {
        "TMPDIR": str(cells_temporary_directory),
        "COLD_READ_GRID_TEST_STUB_WROTE_REPORT_OR_ANSWER_MARKER_DIRECTORY": str(wrote_markers),
        "COLD_READ_GRID_TEST_STUB_HANG_AFTER_WRITING_REPORT_SECONDS": str(hang_seconds),
        "COLD_READ_GRID_CELL_ATTEMPT_TIMEOUT_SECONDS": str(attempt_limit_seconds)}, grid_deadline_seconds,
        launcher_arguments_before_grid=(clock_launcher, wrote_markers, "*", 8, attempt_limit_seconds))
    for case_name, condition, detail in wrote_then_hung_checks(
            result, left_running, repository, time.monotonic() - started):
        check(case_name, condition, detail)
    check("a terminology cell stopped after its model wrote the answer removes its answer directory",
          answer_directories_left_in(cells_temporary_directory) == [],
          answer_directories_left_in(cells_temporary_directory))

    # --- The clock launcher finds its watched files in a directory whose name is a glob pattern ---
    bracketed_directory = scratch / "watched[local]"
    bracketed_directory.mkdir()
    (bracketed_directory / "report.md").write_text("written\n", encoding="utf-8")
    clock_probe = scratch / "print-whether-the-clock-jumped.py"
    clock_probe.write_text("import time\nprint(time.monotonic() > 10**8)\n", encoding="utf-8")
    bracket_launcher = scratch / "grid-with-clock-jumped-once-files-exist-in-bracketed-directory.py"
    bracket_launcher.write_text(GRID_WITH_CLOCK_JUMPED_ONCE_FILES_EXIST, encoding="utf-8")
    probe = subprocess.run(
        [sys.executable, str(bracket_launcher), str(clock_probe), str(bracketed_directory), "*.md", "1",
         str(10**9)], capture_output=True, text=True, timeout=60)
    check("the clock launcher counts the watched files in a directory whose name holds [ and ]",
          probe.stdout.strip() == "True", f"stdout {probe.stdout!r} stderr {probe.stderr[-500:]!r}")

    # --- The deadline passes before the grid has made a record -----------------
    repository = build_scratch_repository(scratch, "checkout-deadline-before-any-record")
    # The launcher sleeps instead of starting the grid, so no record exists when the deadline passes,
    # however loaded the machine.
    deadline_stubs = scratch / "stub-bin-deadline-before-any-record"
    deadline_stubs.mkdir()
    holding_launcher = deadline_stubs / "hold-instead-of-starting-the-grid.py"
    holding_launcher.write_text("import time\ntime.sleep(86400)\n", encoding="utf-8")
    deadline_seconds = 2
    result, left_running = run_grid_stopped_at_deadline(
        repository, deadline_stubs, {}, deadline_seconds,
        launcher_arguments_before_grid=(holding_launcher, "", "", 0, 0))
    deadline_checks = wrote_then_hung_checks(result, left_running, repository, deadline_seconds)
    check("a grid stopped at the deadline before making a record fails on the deadline alone",
          result.returncode == -signal.SIGKILL and record_directory_of(repository) is None
          and [(name, condition) for name, condition, _ in deadline_checks]
          == [("the grid returned and left no hung stub or launcher running", False)],
          f"exit {result.returncode}; checks: {deadline_checks}")
    check("the deadline failure's detail says the grid was stopped at the deadline",
          f"the grid had not returned after {deadline_seconds} s" in deadline_checks[0][2], deadline_checks)

    # --- A script started through `#!/usr/bin/env python3` is found while env is still starting it
    env_listing_directory = scratch / "stub-bin-started-through-env"
    env_listing = subprocess.CompletedProcess(["ps"], 0, (
        f"  4242 /usr/bin/env python3 {env_listing_directory}/claude --print\n"
        f"  4243 /usr/bin/env -S PYTHONUNBUFFERED=1 python3 -u {env_listing_directory}/codex\n"
        f"  4244 /usr/bin/env tail -F {env_listing_directory}/watched.log\n"
        f"  4245 /usr/bin/env -u PYTHONPATH python3 {env_listing_directory}/gemini\n"
        f"  4246 /usr/bin/env -C {env_listing_directory}/checkout tail -F watched.log\n"
        f"  4247 python3 - {env_listing_directory}/report.md\n"
        f"  4248 python3 -c 'import sys' {env_listing_directory}/report.md\n"
        f"  4249 python3 -m json.tool {env_listing_directory}/report.json\n"
        f"  4250 python3 -W ignore {env_listing_directory}/claude\n"), "")
    with mock.patch.object(subprocess, "run", return_value=env_listing):
        listed_through_env = processes_running_programs_under(env_listing_directory)
    check("a stub that env is still starting is found, past env -u NAME, and env running tail on a log there,"
          " env -C into it, or a Python reading a program from stdin, -c or -m is not",
          [int(line.split()[0]) for line in listed_through_env] == [4242, 4243, 4245, 4250], listed_through_env)

    # --- Which processes a case reports and stops ------------------------------
    long_directory = scratch / ("directory-longer-than-a-terminal-line-" + "x" * 100)
    long_directory.mkdir()
    sleeper_script = long_directory / "sleeper.py"
    sleeper_script.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    watched_log = long_directory / "watched.log"
    watched_log.write_text("", encoding="utf-8")
    started_processes = []
    try:
        sleeper = subprocess.Popen([sys.executable, str(sleeper_script)])  # pylint: disable=consider-using-with
        started_processes.append(sleeper)
        watcher = subprocess.Popen(  # pylint: disable=consider-using-with
            ["tail", "-F", str(watched_log)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        started_processes.append(watcher)
        with mock.patch.dict(os.environ, {"COLUMNS": "80"}):
            listed = processes_running_programs_under(long_directory)
            kill_processes_running_programs_under(long_directory)
        check("a process running a script under a long path is found at a width of 80 columns",
              [int(line.split()[0]) for line in listed] == [sleeper.pid], listed)
        check("the case's process is stopped", sleeper.wait(timeout=10) == -signal.SIGKILL, sleeper.returncode)
        check("a process that only names a path there, tail -F on a log, is left running",
              watcher.poll() is None, watcher.returncode)
    finally:
        for process in started_processes:
            process.kill()
            process.wait()

    # --- Three Codex cells fail both attempts with exit-N ----------------------
    repository = build_scratch_repository(scratch, "checkout-codex-exits")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "codex-", "attempts": 2}])})
    check("three exit-1 absences on codex: listed one by one, no down line, no Tell the user",
          result.returncode == 1 and len(lines_opening(result, "- codex-")) == 3
          and all("exit-1 — " in line for line in lines_opening(result, "- codex-"))
          and "AGENT-BINARY DOWN:" not in result.stdout and "Tell the user:" not in result.stdout,
          repr(result.stdout))

    # --- All seven fail both attempts: the none-landed text -------------------
    repository = build_scratch_repository(scratch, "checkout-none-landed")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "-", "attempts": 2}])})
    check("no report landed: the none-landed text, seven absences, exit 1",
          result.returncode == 1 and reviews_saved_lines(result) == []
          and "No report landed in" in result.stdout
          and "so there is nothing to triage." in result.stdout
          and len(lines_opening(result, "- ")) == 7
          and "Start a new cold-read-full-run once the causes above that the user can "
              "clear are cleared, or at once if none of them is." in result.stdout
          and "Read every report in full" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    record_directory = record_directory_of(repository)
    check("the marker still goes into the reference-check file, the set's one .md",
          markers_in(record_directory, "<!-- INCOMPLETE SET: 7 of 7 reports absent") == ["cold-read-reference-check.md"],
          markers_in(record_directory, "<!-- INCOMPLETE SET:"))

    # --- A cell program the grid cannot start (user-ruled 2026-09-16) --------
    # The copied Claude launcher loses its execute permission, so Popen
    # raises for all three Claude cells. Each is a failed attempt like any
    # other: retried, then absent as program-unstartable, which is not
    # agent-binary-wide; the run goes on rather than ending in a traceback.
    repository = build_scratch_repository(scratch, "checkout-unstartable")
    (repository / "nn-systems" / "cold-read" / "cold-read-claude-cell.py").chmod(0o644)
    result = run_grid(repository, stubs)
    failed_lines = lines_opening(result, "FAILED")
    check("an unstartable program is RETRYING then FAILED (exit none) as program-unstartable, "
          "for the three Claude cells and the Question 4 cell",
          len(lines_opening(result, "RETRYING:")) == 4 and len(failed_lines) == 4
          and all(line.startswith(("FAILED (exit none): claude-",
                                   "FAILED (exit none): question-4-what-should-be-code-answer"))
                  and "program-unstartable — " in line for line in failed_lines),
          f"stdout={result.stdout!r}; stderr={result.stderr[-400:]!r}")
    check("the three Codex cells and the agy cell are unaffected: four land, some-landed text, exit 1",
          result.returncode == 1 and len(reviews_saved_lines(result)) == 4
          and "4 of 7 reports landed in" in result.stdout, repr(result.stdout))
    check("program-unstartable says nothing about the agent-binary: no down line",
          "AGENT-BINARY DOWN:" not in result.stdout, repr(result.stdout))
    record_directory = record_directory_of(repository)
    check("the unstartable attempts' logs hold the start error and are kept",
          (record_directory / "claude-hunt-deep.md.attempt-1.stderr.log").is_file()
          and "could not start" in (record_directory / "claude-hunt-deep.md.attempt-2.stderr.log")
          .read_text(encoding="utf-8"),
          sorted(path.name for path in record_directory.glob("*.stderr.log")))

    # --- The target changes during a run that has an absent report ------------
    # The two conditions are independent and land together often enough to
    # write down: the Fable cell fails both attempts (what the account's Fable
    # limit does) while the other six land and edit the frozen copy they read.
    repository = build_scratch_repository(scratch, "checkout-changed-and-absent")
    result = run_grid(
        repository, stubs,
        {"COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
         "COLD_READ_GRID_TEST_STUB_FAILING_MODEL": "claude-fable-5-2",
         **END_OF_RUN_COMPARISON_ONLY},
    )
    check("a run can lose a cell and its target at once: six saved, exit 3",
          result.returncode == 3 and len(reviews_saved_lines(result)) == 6,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("the target-changed text prints, then the absent report",
          "Do not triage any finding in this set" in result.stdout
          and result.stdout.index("Do not triage any finding in this set")
          < result.stdout.index("- claude-hunt-second-strongest-model: exit-1 — "),
          repr(result.stdout))
    check("the changed-target path carries no triage instructions",
          "reports landed in" not in result.stdout and "Read every report in full" not in result.stdout,
          repr(result.stdout))
    record_directory = record_directory_of(repository)
    marked = (record_directory / "claude-hunt-deep.md").read_text(encoding="utf-8").split("\n")
    check("both markers are written, the target-changed marker first, after the stamp",
          marked[0].startswith("<!-- provenance:")
          and marked[1].startswith("<!-- #frozen_copy_changed_during_run")
          and marked[2].startswith("<!-- INCOMPLETE SET: 1 of 7 reports absent"),
          repr(marked[:3]))

    # --- A Codex attempt's output holds the Claude logged-out text -----------
    # No Codex text is recognised, so the class is exit-1 whatever the line
    # says, and the run is otherwise the same as that failure without the
    # line: the cause changes what is reported, never what is decided.
    repository = build_scratch_repository(scratch, "checkout-codex-quotes-limit")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "codex-terminology-deep.md", "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    repository_plain = build_scratch_repository(scratch, "checkout-codex-plain-failure")
    result_plain = run_grid(repository_plain, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "codex-terminology-deep.md", "attempts": 2}])})
    check("a Codex failure whose output starts with the Claude logged-out text is exit-1",
          any(line.startswith("FAILED (exit 1): codex-terminology-deep — exit-1 — ")
              for line in lines_opening(result, "FAILED"))
          and "logged-out" not in result.stdout and "AGENT-BINARY DOWN:" not in result.stdout,
          repr(result.stdout))
    def decisions(text):
        return (text.count("RETRYING:"), text.count("FAILED (exit"), text.count("saved:"),
                "6 of 7 reports landed in" in text, "Tell the user:" in text)
    check("the retry, the closing text and the exit code are the same as without the line",
          result.returncode == result_plain.returncode == 1
          and decisions(result.stdout) == decisions(result_plain.stdout),
          f"{decisions(result.stdout)} vs {decisions(result_plain.stdout)}")

    # --- The terminology cells run at the effort the grid pins ---------------
    # max on both agent-binaries (user-ruled 2026-09-05, measured on the final
    # prompt: opus-max 20/15/28 flags on three targets, sol-max 44/41/49).
    # The grid passes it explicitly; the defect-hunt cells carry no override
    # and run at their launchers' own pins, which this case does not restate.
    repository = build_scratch_repository(scratch, "checkout-terminology-effort")
    effort_log = scratch / "terminology-effort.log"
    result = run_grid(
        repository, stubs, {"COLD_READ_GRID_TEST_STUB_EFFORT_LOG": str(effort_log)},
    )
    effort_by_report = dict(
        line.split(" ", 1) for line in
        (effort_log.read_text(encoding="utf-8").splitlines() if effort_log.is_file() else [])
        if " " in line)
    terminology_efforts = {name: effort for name, effort in effort_by_report.items()
                           if "-terminology-" in name}
    check("both terminology cells are launched at max",
          result.returncode == 0 and len(terminology_efforts) == 2
          and set(terminology_efforts.values()) == {"max"},
          f"exit {result.returncode}; efforts={effort_by_report!r}")
    record_directory = record_directory_of(repository)
    terminology_stamps = [
        path.read_text(encoding="utf-8").splitlines()[0]
        for path in sorted(record_directory.glob("*-terminology-deep.md"))] if record_directory else []
    check("both terminology stamps record effort=max and cell=terminology",
          len(terminology_stamps) == 2
          and all("effort=max" in stamp and "cell=terminology" in stamp
                  for stamp in terminology_stamps),
          repr(terminology_stamps))

    # --- The agy cell is a defect-hunt on Gemini Neon at high ---------------
    # agy serves only the fast tier, so the grid gives the model and effort.
    agy_report = record_directory / "agy-hunt-gemini-4-neon-high.md" if record_directory else None
    agy_stamp = (agy_report.read_text(encoding="utf-8").splitlines()[0]
                 if agy_report and agy_report.is_file() else "")
    check("the agy cell runs defect-hunt on gemini-4-neon-high at high, tier fast",
          agy_stamp.startswith("<!-- provenance: runtime=agy model=gemini-4-neon-high ")
          and "effort=high cell=defect-hunt tier=fast " in agy_stamp
          and effort_by_report.get("agy-hunt-gemini-4-neon-high.md") == "high",
          f"stamp={agy_stamp!r}; efforts={effort_by_report!r}")

    # --- The agy cell fails both attempts: the other six stand ---------------
    repository = build_scratch_repository(scratch, "checkout-agy-cell-absent")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "agy-hunt-gemini-4-neon-high.md", "attempts": 2}])})
    check("an absent agy cell is RETRYING then FAILED from agy's own cause line",
          len(lines_opening(result, "RETRYING:")) == 1
          and any(line.startswith("FAILED (exit 1): agy-hunt-gemini-4-neon-high — exit-1 — ")
                  for line in lines_opening(result, "FAILED")),
          repr(result.stdout))
    check("an absent agy cell leaves six of seven landed, exit 1",
          result.returncode == 1 and len(reviews_saved_lines(result)) == 6
          and "6 of 7 reports landed in" in result.stdout
          and any(line.startswith("- agy-hunt-gemini-4-neon-high: exit-1 — ")
                  for line in result.stdout.splitlines()),
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- Gemini's quota refusal skips the Gemini cell, unretried and not absent
    # agy prints Gemini's refusal on its own error line, on stderr, in the
    # words agy's own log records.
    gemini_quota_agy_error_line = (
        'AGY_ERROR: {"short_error":"agent executor error: generating and executing: '
        'RESOURCE_EXHAUSTED (code 429): Individual quota reached. Please upgrade your '
        'subscription to increase your limits. Resets in 2h27m27s.",'
        '"error_code":429,"retryable":true}')
    gemini_spending_cap_agy_error_line = (
        'AGY_ERROR: {"short_error":"agent executor error: generating and executing: '
        'Error 429, Message: Your project has exceeded its monthly spending cap. '
        'Please go to AI Studio at https://ai.studio/spend to manage your project '
        'spend cap.","error_code":429,"retryable":true}')
    gemini_quota_skipped_sentence_opening = (
        "The Gemini cell agy-hunt-gemini-4-neon-high was skipped because Gemini's quota "
        "was used up: its quota error was not retried, and its report is not counted as absent (log: ")
    repository = build_scratch_repository(scratch, "checkout-agy-cell-gemini-quota")
    attempt_counts = scratch / "gemini-quota-attempt-counts"
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_ATTEMPT_COUNTER_DIRECTORY": str(attempt_counts),
        "COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
            [{"fragment": "agy-hunt-gemini-4-neon-high.md", "attempts": 2,
              "stderr": gemini_quota_agy_error_line}])})
    record_directory = record_directory_of(repository)
    agy_attempts = attempt_counts / "agy-hunt-gemini-4-neon-high.md"
    check("a Gemini quota refusal is not retried: one launch, no RETRYING, no FAILED",
          agy_attempts.is_file() and len(agy_attempts.read_text().splitlines()) == 1
          and lines_opening(result, "RETRYING:") == [] and lines_opening(result, "FAILED") == [],
          repr(result.stdout))
    check("a Gemini quota refusal leaves the run complete: six saved, exit 0, no absent list",
          result.returncode == 0 and len(reviews_saved_lines(result)) == 6
          and "All 6 reports of the other cells landed in" in result.stdout
          and "the set is complete without the Gemini cell's report." in result.stdout
          and "All seven reports landed" not in result.stdout
          and "- agy-hunt-gemini-4-neon-high:" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("the closing text says the Gemini cell was skipped on Gemini's quota, with its log",
          any(line.startswith(gemini_quota_skipped_sentence_opening)
              and line.endswith("agy-hunt-gemini-4-neon-high.md.stderr.log).")
              for line in result.stdout.splitlines()),
          repr(result.stdout))
    check("a Gemini quota refusal puts no INCOMPLETE SET marker in any report",
          record_directory is not None
          and markers_in(record_directory, "<!-- INCOMPLETE SET:") == [],
          markers_in(record_directory, "<!-- INCOMPLETE SET:") if record_directory else "no record")

    # --- Gemini's quota refusal on the retry skips the Gemini cell too ------
    repository = build_scratch_repository(scratch, "checkout-agy-cell-gemini-quota-on-retry")
    attempt_counts = scratch / "gemini-quota-on-retry-attempt-counts"
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_ATTEMPT_COUNTER_DIRECTORY": str(attempt_counts),
        "COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
            [{"fragment": "agy-hunt-gemini-4-neon-high.md", "attempts": 2,
              "stderr_by_attempt": {"2": gemini_quota_agy_error_line}}])})
    record_directory = record_directory_of(repository)
    agy_attempts = attempt_counts / "agy-hunt-gemini-4-neon-high.md"
    check("a Gemini quota refusal on the retry: two launches, one RETRYING, no FAILED, "
          "the skip sentence with the retry's log, exit 0, no marker",
          agy_attempts.is_file() and len(agy_attempts.read_text().splitlines()) == 2
          and len(lines_opening(result, "RETRYING:")) == 1
          and lines_opening(result, "FAILED") == []
          and result.returncode == 0
          and "All 6 reports of the other cells landed in" in result.stdout
          and any(line.startswith(gemini_quota_skipped_sentence_opening)
                  and line.endswith("agy-hunt-gemini-4-neon-high.md.attempt-2.stderr.log).")
                  for line in result.stdout.splitlines())
          and record_directory is not None
          and markers_in(record_directory, "<!-- INCOMPLETE SET:") == [],
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- A skipped Gemini cell beside an absent one: counts stay of seven -----
    repository = build_scratch_repository(scratch, "checkout-agy-cell-gemini-quota-and-one-absent")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "agy-hunt-gemini-4-neon-high.md", "attempts": 2,
          "stderr": gemini_quota_agy_error_line},
         {"fragment": "claude-terminology-deep.md", "attempts": 2}])})
    record_directory = record_directory_of(repository)
    check("a skipped Gemini cell and an absent cell: 5 of 7 landed, marker 1 of 7, the skip sentence, exit 1",
          result.returncode == 1 and "5 of 7 reports landed in" in result.stdout
          and record_directory is not None
          and len(markers_in(record_directory, "<!-- INCOMPLETE SET: 1 of 7 reports absent — "
                                               "claude-terminology-deep (")) == 7
          and any(line.startswith(gemini_quota_skipped_sentence_opening)
                  for line in result.stdout.splitlines()),
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- Another agy error is retried and absent, as any failure is ----------
    repository = build_scratch_repository(scratch, "checkout-agy-cell-other-agy-error")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "agy-hunt-gemini-4-neon-high.md", "attempts": 2,
          "stderr": gemini_spending_cap_agy_error_line}])})
    record_directory = record_directory_of(repository)
    check("an agy error other than the quota is RETRYING, then FAILED, absent, marked, exit 1",
          len(lines_opening(result, "RETRYING:")) == 1
          and any(line.startswith("FAILED (exit 1): agy-hunt-gemini-4-neon-high — ")
                  for line in lines_opening(result, "FAILED"))
          and result.returncode == 1 and "6 of 7 reports landed in" in result.stdout
          and record_directory is not None
          and len(markers_in(record_directory, "<!-- INCOMPLETE SET: 1 of 7 reports absent — "
                                               "agy-hunt-gemini-4-neon-high (")) == 8
          and "was skipped because Gemini's quota" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- The quota line in another agent-binary's cell changes nothing --------
    repository = build_scratch_repository(scratch, "checkout-codex-cell-gemini-quota-text")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "codex-hunt-deep.md", "attempts": 2,
          "stderr": gemini_quota_agy_error_line}])})
    record_directory = record_directory_of(repository)
    check("Gemini's quota line in a Codex cell's output: RETRYING, FAILED, absent, marked, exit 1",
          len(lines_opening(result, "RETRYING:")) == 1
          and any(line.startswith("FAILED (exit 1): codex-hunt-deep — ")
                  for line in lines_opening(result, "FAILED"))
          and result.returncode == 1 and "6 of 7 reports landed in" in result.stdout
          and record_directory is not None
          and len(markers_in(record_directory, "<!-- INCOMPLETE SET: 1 of 7 reports absent — "
                                               "codex-hunt-deep (")) == 8
          and "was skipped because Gemini's quota" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # --- The model's echoed words are not the cell's status -----------------
    # The 2026-09-02 false positive (nedschorus#244): the Codex CLI copies the
    # model's text onto stderr, the cell re-emits that stderr into the log the
    # grid reads, and a reviewed document that quoted a comment containing
    # "fell back to" made two cells read as fallen back. Here every agent-binary
    # echoes a passage carrying all four lifted phrases mid-line, and nothing
    # is lifted. This case used to carry its own positive control, one cell
    # that really fell back; since the 2026-09-04 ruling no pinned chain has
    # a second model, so the positive control for the program-prefix matcher
    # is the stray-write case above, where a real STRAY WRITE line is lifted
    # through the same `cell_status_line` test.
    echoed_passage = (
        f"As the document says: the supervisor {cell_common.FELL_BACK_PHRASE} its own default, "
        f"then {cell_common.STRAY_WRITE_CHECK_SKIPPED_PHRASE}, then {cell_common.STRAY_WRITE_PHRASE}, "
        f"and it {cell_common.NEAR_MISS_RECOVERY_PHRASE}."
    )
    repository = build_scratch_repository(scratch, "checkout-echoed-phrases")
    result = run_grid(
        repository, stubs,
        {"COLD_READ_GRID_TEST_STUB_ECHO_STDERR_TEXT": echoed_passage},
    )
    saved_lines = reviews_saved_lines(result)
    check("echoed text carrying the four lifted phrases lifts nothing",
          not any(line.startswith(("FELL BACK:", "STRAY WRITE:", "RECOVERED:",
                                   "WRITE CHECK DID NOT RUN:"))
                  for line in result.stdout.splitlines()),
          f"stdout was {result.stdout!r}")
    check("the echo costs nothing: seven reviews land, grid exits 0",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")

    # --- Question 4 is asked once, with the cold-read-fast-read's prompt -----
    # One more cell beside the reviews, on the model and effort the fast read
    # asks it of, with the fast read's own prompt, so the two runs cannot
    # drift apart. Its answer is a file of the record under the question's
    # heading, and the closing text points the reviewing agent at it.
    _fast_read_spec = importlib.util.spec_from_file_location(
        "cold_read_fast_read_for_grid_test", SYSTEM_DIRECTORY / "cold-read-fast-read.py")
    fast_read = importlib.util.module_from_spec(_fast_read_spec)
    _fast_read_spec.loader.exec_module(fast_read)
    repository = build_scratch_repository(scratch, "checkout-question-4-answered")
    prompt_log = scratch / "question-4-answered-prompts.log"
    effort_log = scratch / "question-4-answered-efforts.log"
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_PROMPT_LOG": str(prompt_log),
        "COLD_READ_GRID_TEST_STUB_EFFORT_LOG": str(effort_log)})
    record_directory = record_directory_of(repository)
    question_4_report = record_directory / QUESTION_4_REPORT_NAME
    check("a run whose Question 4 cell answered lands the seven too and exits 0",
          result.returncode == 0 and len(reviews_saved_lines(result)) == 7
          and f"saved: {question_4_report.resolve()}" in result.stdout.splitlines()
          and "All seven reports landed" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    prompts = ([json.loads(line) for line in prompt_log.read_text(encoding="utf-8").splitlines()]
               if prompt_log.is_file() else [])
    question_4_prompts = [prompt for prompt in prompts
                          if fast_read.WHAT_SHOULD_BE_CODE_QUESTION in prompt]
    template_pieces = [
        piece
        for part in fast_read.COLD_READ_FAST_READ_WHAT_SHOULD_BE_CODE_QUESTION_PROMPT_TEMPLATE.split(
            "{TARGET_PATH}")
        for piece in part.split("{REPORT_PATH}")]

    def holds_in_order(text, pieces):
        position = 0
        for piece in pieces:
            position = text.find(piece, position)
            if position < 0:
                return False
            position += len(piece)
        return True

    question_4_prompt = question_4_prompts[0] if len(question_4_prompts) == 1 else ""
    question_4_prompt_conditions = {
        "exactly one prompt asks it": len(question_4_prompts) == 1,
        "the template pieces in order": holds_in_order(question_4_prompt, template_pieces),
        # The grid names the resolved path, as its saved line does; the
        # nn-test-sandbox's TMPDIR is a symlink, so the two spellings differ there.
        f"the report path {question_4_report.resolve()}":
            str(question_4_report.resolve()) in question_4_prompt,
        "'is a frozen copy of'": "is a frozen copy of" in question_4_prompt,
    }
    failed_question_4_prompt_conditions = [
        name for name, held in question_4_prompt_conditions.items() if not held]
    check("exactly one cell is asked Question 4, with the cold-read-fast-read's prompt word for word",
          failed_question_4_prompt_conditions == [],
          f"{len(question_4_prompts)} of {len(prompts)} prompts ask it; failed: "
          f"{failed_question_4_prompt_conditions!r}; prompt={question_4_prompt!r}")
    efforts = dict(line.split(" ", 1) for line in
                   (effort_log.read_text(encoding="utf-8").splitlines()
                    if effort_log.is_file() else []) if " " in line)
    report_lines = (question_4_report.read_text(encoding="utf-8").split("\n")
                    if question_4_report.is_file() else [])
    check("the Question 4 cell runs on the fast read's model at the fast read's effort",
          efforts.get(QUESTION_4_REPORT_NAME) == fast_read.WHAT_SHOULD_BE_CODE_QUESTION_REVIEWER_EFFORT
          and report_lines != []
          and f"model={fast_read.WHAT_SHOULD_BE_CODE_QUESTION_REVIEWER_MODEL_ID} " in report_lines[0],
          f"efforts={efforts!r}; stamp={report_lines[:1]!r}")
    check("the answer sits under the question's heading, below the provenance stamp",
          len(report_lines) > 2 and report_lines[0].startswith("<!-- provenance:")
          and report_lines[1] == fast_read.WHAT_SHOULD_BE_CODE_QUESTION_REPORT_SECTION_HEADING
          and "STUB REVIEW: one restatement" in "\n".join(report_lines[2:]),
          repr(report_lines[:4]))
    check("the closing text says where Question 4 is answered",
          f"Question 4, What should be code, is answered in {question_4_report.resolve()}, "
          in result.stdout and "was not answered" not in result.stdout, repr(result.stdout))
    shipped_report = (repository / SCRATCH_LOG_STORE_RELATIVE / record_directory.name
                      / QUESTION_4_REPORT_NAME)
    check("the record ships the Question 4 answer with its heading",
          shipped_report.is_file()
          and shipped_report.read_bytes() == question_4_report.read_bytes(),
          f"{shipped_report} missing or different")

    # --- A failed Question 4 cell fails no run --------------------------------
    # Retried by the reviews' rules, then reported; the reviews stand without it, so
    # the run's closing text, markers and exit code are an all-landed run's.
    repository = build_scratch_repository(scratch, "checkout-question-4-not-answered")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": QUESTION_4_REPORT_NAME, "attempts": 2}])})
    record_directory = record_directory_of(repository)
    failed_lines = lines_opening(result, "FAILED")
    check("a Question 4 cell that fails twice is RETRYING then FAILED, with its cause",
          len(lines_opening(result, "RETRYING:")) == 1
          and lines_opening(result, "RETRYING:")[0].startswith(
              "RETRYING: question-4-what-should-be-code-answer — exit-1 — ")
          and len(failed_lines) == 1
          and failed_lines[0].startswith("FAILED (exit 1): question-4-what-should-be-code-answer — "
                                         "exit-1 — "),
          repr(result.stdout))
    check("a failed Question 4 cell leaves the run all-landed: seven saved, exit 0",
          result.returncode == 0 and len(reviews_saved_lines(result)) == 7
          and "All seven reports landed" in result.stdout
          and "of 7 reports landed" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("a failed Question 4 cell marks no report INCOMPLETE SET",
          markers_in(record_directory, "<!-- INCOMPLETE SET:") == [],
          markers_in(record_directory, "<!-- INCOMPLETE SET:"))
    check("the closing text says Question 4 was not answered, why, and where its log is",
          "Question 4, What should be code, was not answered: exit-1 — " in result.stdout
          and f"{QUESTION_4_REPORT_NAME}.attempt-2.stderr.log). The other reports do not "
          "depend on it: go on without its answer." in result.stdout
          and "is answered in" not in result.stdout, repr(result.stdout))

    # A cause the user can clear is not retried, as for the reviews, but neither
    # its FAILED line nor the closing text tells the user: nothing waits on it.
    repository = build_scratch_repository(scratch, "checkout-question-4-logged-out")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": QUESTION_4_REPORT_NAME, "attempts": 2, "stdout": LOGGED_OUT_LINE}])})
    record_directory = record_directory_of(repository)
    failed_lines = lines_opening(result, "FAILED")
    check("a logged-out Question 4 cell is FAILED at once, not retried",
          lines_opening(result, "RETRYING:") == [] and len(failed_lines) == 1
          and failed_lines[0].startswith("FAILED (exit 1): question-4-what-should-be-code-answer — "
                                         "logged-out — "),
          repr(result.stdout))
    check("a logged-out Question 4 cell tells the user nothing and downs no agent-binary",
          "Tell the user:" not in result.stdout and "AGENT-BINARY DOWN:" not in result.stdout
          and result.returncode == 0 and "All seven reports landed" in result.stdout
          and markers_in(record_directory, "<!-- INCOMPLETE SET:") == [],
          f"exit {result.returncode}; stdout={result.stdout!r}")
    check("the closing text gives the logged-out line as why Question 4 was not answered",
          "Question 4, What should be code, was not answered: logged-out — Not logged in · Please run /login (log: "
          in result.stdout
          and f"{QUESTION_4_REPORT_NAME}.stderr.log). The other reports do not depend on it: "
          "go on without its answer." in result.stdout, repr(result.stdout))

    # A run in which only the Question 4 cell landed reviewed nothing, so it
    # must not count among the three cold-read-full-runs.
    _counting_grid_spec = importlib.util.spec_from_file_location(
        "cold_read_grid_question_4_counting", SYSTEM_DIRECTORY / "cold-read-grid.py")
    counting_grid = importlib.util.module_from_spec(_counting_grid_spec)
    _counting_grid_spec.loader.exec_module(counting_grid)
    check("the Question 4 report's file name is the grid's own",
          counting_grid.COLD_READ_FULL_RUN_WHAT_SHOULD_BE_CODE_QUESTION_ANSWER_REPORT_FILE_NAME == QUESTION_4_REPORT_NAME)
    counted_runs, _ = counting_grid.full_run_history_since_count_start(
        {TARGET_RELATIVE_PATH}, None,
        [f"only-question-4-landed/target/{TARGET_RELATIVE_PATH}\t100.0",
         f"only-question-4-landed/{QUESTION_4_REPORT_NAME}\t101.0",
         f"one-review-landed/target/{TARGET_RELATIVE_PATH}\t100.0",
         "one-review-landed/claude-hunt-deep.md\t101.0"])
    check("a run whose only report is the Question 4 answer is not counted",
          counted_runs == ["one-review-landed"], repr(counted_runs))

    # --- A cell that recovered a near-miss says so -------------------------
    # The 2026-08-25 accident, driven through the real cells: every stub
    # writes its report into a record directory one character from the one it
    # was given, having created that directory itself, and each cell's
    # recovery moves it back. What is pinned here is the reader's end of it —
    # `RECOVERED:` is lifted by the same branch that deletes the cell's log,
    # so a line not lifted there is a line nobody can ever read.
    repository = build_scratch_repository(scratch, "checkout-recovered")
    result = run_grid(
        repository, stubs,
        {"COLD_READ_GRID_TEST_STUB_NEAR_MISS_CHARACTER": "X"},
    )
    saved_lines = reviews_saved_lines(result)
    recovered_lines = [line for line in result.stdout.splitlines()
                       if line.startswith("RECOVERED:")]
    check("a run whose cells recovered a near-miss still succeeds",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stdout={result.stdout!r}")
    # The two terminology cells write no report to misplace: their runner writes it.
    check("the grid prints RECOVERED: for each cell that recovered a report, the Question 4 cell's included",
          len(recovered_lines) == 6, f"lifted lines were {recovered_lines!r}")
    # Two directories now: the one the grid made and the one the stubs
    # invented. The grid's is the one holding the reference-integrity
    # pre-pass, which no stub ever writes — the invented one's name differs by
    # a character, so picking either by sort order would be picking by luck.
    record_directories = sorted(
        directory for directory in (repository / "cold-read-records").iterdir()
        if directory.is_dir())
    grid_record_directories = [
        directory for directory in record_directories
        if (directory / "cold-read-reference-check.md").is_file()]
    recovered_record_directory_name = (
        grid_record_directories[0].name if grid_record_directories else "")
    check("the RECOVERED line names the cell it belongs to",
          any(line.startswith("RECOVERED: claude-hunt-deep.md")
              for line in recovered_lines),
          f"lifted lines were {recovered_lines!r}")
    check("the recovered reports are back in the directory the grid made",
          len(grid_record_directories) == 1
          and len(list(grid_record_directories[0].glob("*.md"))) == 9,
          [directory.name for directory in record_directories])
    check("the reports are moved out of the mistyped directory, not copied",
          all(list(directory.glob("*.md")) == [] for directory in record_directories
              if directory not in grid_record_directories),
          "two directories hold one review each, which is the ambiguity "
          "recovery exists to remove")
    check("the stderr logs are deleted once the recovery line has been lifted",
          grid_record_directories != []
          and list(grid_record_directories[0].glob("*.stderr.log")) == [],
          f"logs left in {grid_record_directories}")

    # --- The target this instrument will not review ------------------------
    # nedschorus#152 takes a `-log`, `-report` or `-capture` out of the review
    # path: those documents only record what happened, and the rulings they
    # carry are content rather than defects. The refusal comes before the
    # record directory is created and before any reviewer is launched, so
    # these cases never wait on the grid's polling loop.
    repository = build_scratch_repository(scratch, "checkout-genre-suffix")
    for genre_suffix in ("-log", "-report", "-capture"):
        genre_relative_path = f"docs/drafts/the-thing-that-happened{genre_suffix}.md"
        write_target(repository, genre_relative_path)
        result = run_grid(repository, stubs,
                          target_relative_path=genre_relative_path)
        check(f"a `{genre_suffix}` target is refused with exit 2",
              result.returncode == 2,
              f"exit {result.returncode}; stderr={result.stderr!r}")
        check(f"the `{genre_suffix}` refusal names the suffix that fired",
              f"`{genre_suffix}`" in result.stderr, repr(result.stderr))
        check(f"the `{genre_suffix}` refusal names the issue that rules it",
              "nedschorus#152" in result.stderr, repr(result.stderr))
        check(f"a `{genre_suffix}` refusal creates no record directory",
              not (repository / "cold-read-records").exists(),
              "the refusal ran after the record directory was made")

    # The other half of the check: a name ending in none of the suffixes is
    # not refused. Without this case a check that refused every target would
    # pass every case above.
    result = run_grid(repository, stubs)
    saved_lines = reviews_saved_lines(result)
    check("a name ending in no genre suffix is not refused",
          result.returncode == 0 and len(saved_lines) == 7,
          f"exit {result.returncode}, {len(saved_lines)} saved; stderr={result.stderr!r}")
    check("an accepted run says nothing about a genre suffix",
          "genre suffix" not in result.stderr, repr(result.stderr))

    # --- The record-name rule: document stem, then date, then a count -------
    # User-ruled 2026-09-18 (walk cold-read-and-walk-file-names-and-dispositions,
    # item 4): `<file stem>-<YYYY-MM-DD>`, and `SKILL-<skill name>-<YYYY-MM-DD>`
    # for a skill, whose stem is always SKILL. It reverses the date-first,
    # parent-directory form of 2026-09-16 so that every read of one document
    # sits together in the store's listing, and accepts what that form
    # bought: same-stem documents in different directories read on one day
    # become -2 of each other, and the count says nothing about which draft
    # each read was. The name function is handed its clock.
    grid_spec = importlib.util.spec_from_file_location(
        "cold_read_grid_under_test", SYSTEM_DIRECTORY / "cold-read-grid.py")
    grid_module = importlib.util.module_from_spec(grid_spec)
    grid_spec.loader.exec_module(grid_module)

    def failing_working_tree_state():
        raise grid_module.cell_common.WriteDetectorUnavailable("injected git status failure")

    # Each lifted status line is followed by the line that says what to do, so the agent reads
    # the instruction when the event happens rather than from the skill before the run.
    program = sorted(grid_module.CELL_PROGRAM_NAMES)[0]
    lifted_cases = (
        (grid_module.cell_common.STRAY_WRITE_PHRASE, "STRAY WRITE:",
         grid_module.COLD_READ_CELL_STRAY_WRITE_STATUS_LINE_NEXT_STEP_INSTRUCTION),
        (grid_module.cell_common.STRAY_WRITE_CHECK_SKIPPED_PHRASE, "WRITE CHECK DID NOT RUN:",
         grid_module.COLD_READ_CELL_STRAY_WRITE_CHECK_SKIPPED_STATUS_LINE_NEXT_STEP_INSTRUCTION),
        (grid_module.cell_common.FELL_BACK_PHRASE, "FELL BACK:",
         grid_module.COLD_READ_CELL_FELL_BACK_TO_ANOTHER_MODEL_STATUS_LINE_NEXT_STEP_INSTRUCTION),
        (grid_module.cell_common.NEAR_MISS_RECOVERY_PHRASE, "RECOVERED:",
         grid_module.COLD_READ_CELL_NEAR_MISS_REPORT_RECOVERED_STATUS_LINE_NEXT_STEP_INSTRUCTION),
    )
    for phrase, marker, instruction in lifted_cases:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            grid_module.lift_cell_status_lines(
                scratch / "claude-hunt-deep.md", [f"{program}: {phrase} something\n"])
        printed_lines = printed.getvalue().splitlines()
        check(f"the lifted {marker} line is followed by its instruction line",
              len(printed_lines) == 2 and printed_lines[0].startswith(marker)
              and printed_lines[1] == instruction, repr(printed_lines))
    # The grid reads the cell log with str.splitlines, which also splits at U+2028, U+2029 and
    # U+0085; a git reason holding one, as in a path, must reach the lifted line whole.
    cell_log = io.StringIO()
    with contextlib.redirect_stderr(cell_log):
        grid_module.cell_common.report_stray_writes(program, grid_module.cell_common.WriteDetectorUnavailable(
            "fatal: detected dubious ownership in repository at '/x/a\u2028b\u2029c\x85d'\nTo add an exception, run:"))
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        grid_module.lift_cell_status_lines(scratch / "claude-hunt-deep.md", cell_log.getvalue().splitlines())
    printed_lines = printed.getvalue().splitlines()
    check("a failed snapshot's git reason holding U+2028, U+2029 and U+0085 is lifted whole on one line",
          len(printed_lines) == 2 and printed_lines[0].startswith("WRITE CHECK DID NOT RUN:")
          and "'/x/a\\u2028b\\u2029c\\x85d' To add an exception, run:" in printed_lines[0],
          repr(printed_lines))
    check("the FELL BACK instruction is the text item 24 of the approval-walk approved",
          grid_module.COLD_READ_CELL_FELL_BACK_TO_ANOTHER_MODEL_STATUS_LINE_NEXT_STEP_INSTRUCTION
          == "If this report drives a change, name the model that wrote it in cold-read-triage.md.",
          grid_module.COLD_READ_CELL_FELL_BACK_TO_ANOTHER_MODEL_STATUS_LINE_NEXT_STEP_INSTRUCTION)

    real_working_tree_state = grid_module.cell_common.working_tree_state
    grid_module.cell_common.working_tree_state = failing_working_tree_state
    try:
        lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], set(), None, set())
    finally:
        grid_module.cell_common.working_tree_state = real_working_tree_state
    check("a git status that fails at check time is reported as no check, with its error",
          len(lines) == 1 and lines[0].startswith("WRITE CHECK DID NOT RUN: claude-hunt-deep.md — ")
          and "git status failed when it checked (injected git status failure)" in lines[0],
          repr(lines))

    # Git's dubious-ownership message runs over several lines; printed as given, its later
    # lines would sit where the agent's Monitor shows the instruction.
    def failing_working_tree_state_with_several_lines():
        raise grid_module.cell_common.WriteDetectorUnavailable(
            "fatal: detected dubious ownership in repository\nTo add an exception, run:\n\n"
            "\tgit config --global --add safe.directory /somewhere")

    grid_module.cell_common.working_tree_state = failing_working_tree_state_with_several_lines
    try:
        several_lines_reason_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], set(), None, set())
    finally:
        grid_module.cell_common.working_tree_state = real_working_tree_state
    several_lines_printed = "\n".join(several_lines_reason_lines).splitlines()
    check("a git error of several lines stays on the WRITE CHECK DID NOT RUN line, "
          "so the next line is the instruction",
          len(several_lines_printed) == 2
          and "dubious ownership in repository To add an exception, run: git config" in several_lines_printed[0]
          and several_lines_printed[1].startswith("Before you do anything else"),
          repr(several_lines_printed))

    # Git's -z output keeps a newline in a path; the STRAY WRITE line and its undo command
    # must each stay one line, and the command must still name that one file.
    newline_repository = (scratch / "checkout-stopped-cell-writes-a-path-with-a-newline").resolve()
    newline_repository.mkdir()
    subprocess.run(["git", "-C", str(newline_repository), "init", "--quiet"], check=True)
    (newline_repository / "seed.md").write_text("Seed.\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(newline_repository), "add", "seed.md"], check=True)
    subprocess.run(["git", "-C", str(newline_repository), "-c", "user.name=grid test",
                    "-c", "user.email=grid-test@example.invalid", "commit", "--quiet", "-m", "seed"],
                   check=True)
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", newline_repository):
        newline_baseline = grid_module.cell_common.working_tree_state()
        (newline_repository / "stray\nwrite's.md").write_text("Stray.\n", encoding="utf-8")
        newline_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], newline_baseline, None, set())
    newline_printed = "\n".join(newline_lines).splitlines()
    newline_commands = re.findall(r"`(rm -r -- [^`]*)`", newline_printed[-1]) if newline_printed else []
    check("a path holding a newline gives a STRAY WRITE line and an undo line, one line each",
          len(newline_printed) == 2
          and newline_printed[0].startswith("STRAY WRITE: $'stray\\x0awrite\\'s.md' changed")
          and len(newline_commands) == 1, repr(newline_printed))
    if newline_commands:
        subprocess.run(["bash", "-c", newline_commands[0]], check=True)
    check("the one-line undo command deletes the file whose path holds a newline",
          not (newline_repository / "stray\nwrite's.md").exists()
          and (newline_repository / "seed.md").exists(), repr(newline_commands))

    # A path that names a checkout may hold two spaces in a row; joining the error's lines
    # must not collapse them, or the printed safe.directory command names another path.
    def failing_working_tree_state_with_a_doubled_space():
        raise grid_module.cell_common.WriteDetectorUnavailable(
            "fatal: detected dubious ownership in repository at '/x/two  spaces'\n"
            "\tgit config --global --add safe.directory '/x/two  spaces'")

    grid_module.cell_common.working_tree_state = failing_working_tree_state_with_a_doubled_space
    try:
        doubled_space_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], set(), None, set())
    finally:
        grid_module.cell_common.working_tree_state = real_working_tree_state
    check("a doubled space inside one line of a git error is kept",
          len(doubled_space_lines) == 1
          and "safe.directory '/x/two  spaces'" in doubled_space_lines[0], repr(doubled_space_lines))

    # str.splitlines also splits at U+2028, U+2029 and U+0085; such a path is escaped like a newline.
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", newline_repository):
        separator_baseline = grid_module.cell_common.working_tree_state()
        (newline_repository / "stray write.md").write_text("Stray.\n", encoding="utf-8")
        separator_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], separator_baseline, None, set())
    separator_printed = "\n".join(separator_lines).splitlines()
    separator_commands = re.findall(r"`(rm -r -- [^`]*)`", separator_printed[-1]) if separator_printed else []
    check("a path holding U+2028 gives a STRAY WRITE line and an undo line, one line each",
          len(separator_printed) == 2
          and separator_printed[0].startswith("STRAY WRITE: $'stray\\xe2\\x80\\xa8write.md' changed")
          and len(separator_commands) == 1, repr(separator_printed))
    # Under LC_ALL=C, as in bash 3.2, bash leaves $'\u2028' as the literal text, so the command must use bytes.
    undo_exit = (subprocess.run(["bash", "-c", separator_commands[0]],
                                env={**os.environ, "LC_ALL": "C"}).returncode
                 if separator_commands else None)
    check("the one-line undo command, run with LC_ALL=C, deletes the file whose path holds U+2028",
          undo_exit == 0, repr(undo_exit))
    check("...and leaves the other files",
          not (newline_repository / "stray write.md").exists()
          and (newline_repository / "seed.md").exists(), repr(separator_commands))

    # A stopped cell that moves a file the agent had already edited: restoring or deleting the
    # destination would delete it, and the agent's edits with it. Git pairs the move as a
    # rename only for a `git mv` of similar content, and a cell may re-create the old name,
    # so each kind of move is checked.
    committed_lines = [f"Committed line {number}.\n" for number in range(20)]
    lightly_edited = "".join(committed_lines[:19]) + "The agent's own uncommitted line.\n"
    much_edited = "".join(f"The agent's own uncommitted line {number}.\n" for number in range(20))
    # (case, the agent's edit, whether it is staged, how the cell moves it, whether it re-creates the old name)
    for case, agent_edit, staged, plain_mv, re_create in (
            ("git-mv-paired-as-a-rename", lightly_edited, False, False, False),
            ("git-mv-of-a-much-edited-staged-file", much_edited, True, False, False),
            ("plain-mv", lightly_edited, False, True, False),
            ("git-mv-then-the-old-name-re-created", lightly_edited, False, False, True),
            ("plain-mv-then-the-old-name-re-created", lightly_edited, False, True, True)):
        repository_of_case = (scratch / f"checkout-stopped-cell-moves-an-edited-file-{case}").resolve()
        repository_of_case.mkdir()

        def git(*arguments):
            return subprocess.run(["git", "-C", str(repository_of_case), "-c", "user.name=grid test",
                                   "-c", "user.email=grid-test@example.invalid", *arguments],
                                  check=True, capture_output=True, text=True).stdout

        git("init", "--quiet")
        (repository_of_case / "agent-draft.md").write_text("".join(committed_lines), encoding="utf-8")
        git("add", "agent-draft.md")
        git("commit", "--quiet", "-m", "seed")
        (repository_of_case / "agent-draft.md").write_text(agent_edit, encoding="utf-8")
        if staged:
            git("add", "agent-draft.md")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", repository_of_case):
            baseline_of_case = grid_module.cell_common.working_tree_state()
            if plain_mv:
                (repository_of_case / "agent-draft.md").rename(repository_of_case / "moved-by-a-reviewer.md")
            else:
                git("mv", "agent-draft.md", "moved-by-a-reviewer.md")
            if re_create:
                (repository_of_case / "agent-draft.md").write_text("A new file under the old name.\n",
                                                                     encoding="utf-8")
            status_of_case = git("status", "--porcelain")
            reported_of_case = set()
            lines_of_case = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], baseline_of_case, None, reported_of_case)
            (repository_of_case / "moved-by-a-reviewer.md").write_text("A later write.\n", encoding="utf-8")
            later_lines_of_case = grid_module.stopped_cells_write_check_lines(
                [scratch / "codex-hunt-deep.md"], baseline_of_case, None, reported_of_case)
        check(f"{case}: git pairs the move as a rename only where the case says so",
              ("R" in status_of_case) == (case in ("git-mv-paired-as-a-rename",
                                                   "git-mv-then-the-old-name-re-created")),
              repr(status_of_case))
        destination_lines = [line for line in lines_of_case
                             if line.startswith("STRAY WRITE: moved-by-a-reviewer.md ")]
        check(f"{case}: a file moved from one the agent had edited gets no undo command, and the "
              "edited file is named",
              len(destination_lines) == 1 and "No undo command is given" in destination_lines[0]
              and "has changed or gone since: agent-draft.md." in destination_lines[0]
              and "restore" not in destination_lines[0] and "rm -r" not in destination_lines[0],
              repr(lines_of_case))
        check(f"{case}: a path already listed is not listed again when later cells are stopped",
              later_lines_of_case == [], repr(later_lines_of_case))

    # A stopped cell that moves a file the agent had created before launch, untracked or staged
    # as new: the old name leaves git status altogether, so only the launch snapshot shows that
    # the agent's file is gone, and the destination must get no undo command.
    for case, staged_new in (("untracked-source-plain-mv", False), ("staged-new-source-git-mv", True)):
        created_repository = (scratch / f"checkout-stopped-cell-moves-a-created-file-{case}").resolve()
        created_repository.mkdir()

        def created_git(*arguments):
            return subprocess.run(["git", "-C", str(created_repository), "-c", "user.name=grid test",
                                   "-c", "user.email=grid-test@example.invalid", *arguments],
                                  check=True, capture_output=True, text=True).stdout

        created_git("init", "--quiet")
        (created_repository / "seed.md").write_text("Seed.\n", encoding="utf-8")
        created_git("add", "seed.md")
        created_git("commit", "--quiet", "-m", "seed")
        (created_repository / "agent-new.md").write_text("The agent's new file.\n", encoding="utf-8")
        if staged_new:
            created_git("add", "agent-new.md")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", created_repository):
            created_baseline = grid_module.cell_common.working_tree_state()
            if staged_new:
                created_git("mv", "agent-new.md", "moved-by-a-reviewer.md")
            else:
                (created_repository / "agent-new.md").rename(created_repository / "moved-by-a-reviewer.md")
            created_status = created_git("status", "--porcelain", "--untracked-files=all")
            created_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], created_baseline, None, set())
        check(f"{case}: the agent's created file has left git status",
              "agent-new.md" not in created_status and "moved-by-a-reviewer.md" in created_status,
              repr(created_status))
        created_destination_lines = [line for line in created_lines
                                     if line.startswith("STRAY WRITE: moved-by-a-reviewer.md ")]
        check(f"{case}: a file moved from one the agent created before launch gets no undo command",
              len(created_destination_lines) == 1
              and "has changed or gone since: agent-new.md." in created_destination_lines[0]
              and "restore" not in created_destination_lines[0]
              and "rm -r" not in created_destination_lines[0],
              repr(created_lines))

    # A file the agent had already deleted before launch, and has not touched since, holds no
    # edits a stray write could carry away, so a reviewer's new file still gets its undo command.
    deleted_repository = (scratch / "checkout-stopped-cell-writes-beside-a-deletion").resolve()
    deleted_repository.mkdir()
    subprocess.run(["git", "-C", str(deleted_repository), "init", "--quiet"], check=True)
    (deleted_repository / "agent-deleted.md").write_text("Committed text.\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(deleted_repository), "add", "agent-deleted.md"], check=True)
    subprocess.run(["git", "-C", str(deleted_repository), "-c", "user.name=grid test",
                    "-c", "user.email=grid-test@example.invalid", "commit", "--quiet", "-m", "seed"],
                   check=True)
    (deleted_repository / "agent-deleted.md").unlink()
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", deleted_repository):
        deleted_baseline = grid_module.cell_common.working_tree_state()
        (deleted_repository / "written-by-a-reviewer.md").write_text("Stray.\n", encoding="utf-8")
        deleted_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], deleted_baseline, None, set())
    check("a file deleted before launch and untouched since does not withhold another path's undo",
          len(deleted_lines) == 1 and "rm -r -- " in deleted_lines[0], repr(deleted_lines))

    # A cell that writes to a file the agent had already changed: that file gets no undo
    # command, since one would also undo the agent's changes, and nor does any other path
    # the cell wrote, since the agent's changes may have been moved to it.
    edited_repository = (scratch / "checkout-stopped-cell-writes-to-an-edited-file").resolve()
    edited_repository.mkdir()
    subprocess.run(["git", "-C", str(edited_repository), "init", "--quiet"], check=True)
    (edited_repository / "agent-draft.md").write_text("The agent's own draft.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", edited_repository):
        edited_baseline = grid_module.cell_common.working_tree_state()
        (edited_repository / "agent-draft.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        (edited_repository / "written-by-a-reviewer.md").write_text("Stray.\n", encoding="utf-8")
        edited_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], edited_baseline, None, set())
    edited_file_lines = [line for line in edited_lines if line.startswith("STRAY WRITE: agent-draft.md ")]
    other_lines = [line for line in edited_lines if line.startswith("STRAY WRITE: written-by-a-reviewer.md ")]
    check("a file already changed before the run gets no undo command",
          len(edited_file_lines) == 1 and "so no undo command is given" in edited_file_lines[0]
          and "rm -r" not in edited_file_lines[0] and "restore" not in edited_file_lines[0],
          repr(edited_lines))
    check("a file untracked before the run is to be read itself, with no git diff, which would print nothing",
          len(edited_file_lines) == 1
          and f"Read {edited_repository / 'agent-draft.md'} itself, which git does not track," in edited_file_lines[0]
          and "diff" not in edited_file_lines[0], repr(edited_lines))

    def repository_with_committed_file(name):
        repository = (scratch / name).resolve()
        repository.mkdir()

        def run(*arguments):
            return subprocess.run(["git", "-C", str(repository), "-c", "user.name=grid test",
                                   "-c", "user.email=grid-test@example.invalid", *arguments],
                                  capture_output=True, text=True,
                                  # A developer's merge.default or merge.renames would change the conflicts built here.
                                  env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})
        run("init", "--quiet", "--initial-branch=main")
        (repository / "tracked.md").write_text("Committed.\n", encoding="utf-8")
        run("add", "tracked.md")
        run("commit", "--quiet", "-m", "base")
        return repository, run

    def commands_in_line(line):
        return re.findall(r"`(git -C [^`]+)`", line)

    # `git rm --cached` of an edited tracked file, then a rewrite: status lists it as D and ??.
    removed_repository, removed_git = repository_with_committed_file("checkout-stopped-cell-unstages-an-edited-file")
    (removed_repository / "tracked.md").write_text("The agent's edit.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", removed_repository):
        removed_baseline = grid_module.cell_common.working_tree_state()
        removed_git("rm", "--cached", "--quiet", "tracked.md")
        (removed_repository / "tracked.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        removed_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], removed_baseline, None, set())
    removed_line = next((line for line in removed_lines if line.startswith("STRAY WRITE: tracked.md ")), "")
    removed_commands = commands_in_line(removed_line)
    check("a path that is both a staged deletion and untracked is given its cached diff and its absolute on-disk path",
          len(removed_commands) == 1 and "-Committed." in subprocess.run(
              shlex.split(removed_commands[0]), capture_output=True, text=True).stdout
          and f"{removed_repository / 'tracked.md'}, the copy on disk" in removed_line, repr(removed_lines))

    # A clean file a cell unstaged and rewrote is tracked at HEAD, so `rm` alone would not undo it.
    clean_removed_repository, clean_removed_git = repository_with_committed_file(
        "checkout-stopped-cell-unstages-a-clean-file")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", clean_removed_repository):
        clean_removed_baseline = grid_module.cell_common.working_tree_state()
        clean_removed_git("rm", "--cached", "--quiet", "tracked.md")
        (clean_removed_repository / "tracked.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        clean_removed_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], clean_removed_baseline, None, set())
    clean_removed_commands = commands_in_line(clean_removed_lines[0]) if clean_removed_lines else []
    if clean_removed_commands:
        subprocess.run(shlex.split(clean_removed_commands[0]), capture_output=True, text=True)
    check("the undo given for a clean file unstaged and rewritten restores it, where rm would leave it deleted",
          len(clean_removed_commands) == 1 and " restore " in clean_removed_commands[0]
          and (clean_removed_repository / "tracked.md").read_text(encoding="utf-8") == "Committed.\n"
          and clean_removed_git("status", "--porcelain").stdout == "", repr(clean_removed_lines))

    # A clean file renamed and re-created: status lists its name as a rename source and as ??.
    renamed_repository, renamed_git = repository_with_committed_file("checkout-stopped-cell-renames-a-clean-file")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", renamed_repository):
        renamed_baseline = grid_module.cell_common.working_tree_state()
        renamed_git("mv", "tracked.md", "moved.md")
        (renamed_repository / "tracked.md").write_text("A reviewer's new file.\n", encoding="utf-8")
        renamed_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], renamed_baseline, None, set())
    renamed_commands = [command for line in renamed_lines for command in commands_in_line(line)]
    renamed_removals = [line for line in renamed_lines if "rm -r -- " in line]
    for command in renamed_commands:
        subprocess.run(shlex.split(command), capture_output=True, text=True)
    check("the undo given for a clean file renamed and re-created restores it and removes the rename's new name",
          len(renamed_lines) == 2 and len(renamed_commands) == 2 and not renamed_removals
          and (renamed_repository / "tracked.md").read_text(encoding="utf-8") == "Committed.\n"
          and not (renamed_repository / "moved.md").exists()
          and renamed_git("status", "--porcelain").stdout == "", repr(renamed_lines))

    # A rename source's restore must read a glob-named path literally, or it discards a neighbor's edits.
    renamed_glob_repository, renamed_glob_git = repository_with_committed_file(
        "checkout-stopped-cell-renames-a-glob-named-file")
    (renamed_glob_repository / "ch[1].md").write_text("Committed bracket chapter.\n", encoding="utf-8")
    (renamed_glob_repository / "ch1.md").write_text("Committed plain chapter, other words.\n", encoding="utf-8")
    renamed_glob_git("add", "ch[1].md", "ch1.md")
    renamed_glob_git("commit", "--quiet", "-m", "chapters")
    (renamed_glob_repository / "ch1.md").write_text("The agent's uncommitted edit.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", renamed_glob_repository):
        renamed_glob_baseline = grid_module.cell_common.working_tree_state()
        renamed_glob_git("mv", "--", "ch[1].md", "moved.md")
        (renamed_glob_repository / "ch[1].md").write_text("A reviewer's new file.\n", encoding="utf-8")
        renamed_glob_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], renamed_glob_baseline, None, set())
    renamed_glob_commands = [command for line in renamed_glob_lines for command in commands_in_line(line)]
    for command in renamed_glob_commands:
        subprocess.run(shlex.split(command), capture_output=True, text=True)
    check("the undo given for a glob-named file renamed and re-created keeps a matching file's uncommitted edits",
          len(renamed_glob_commands) == 2
          and all(" restore " in command for command in renamed_glob_commands)
          and (renamed_glob_repository / "ch[1].md").read_text(encoding="utf-8") == "Committed bracket chapter.\n"
          and (renamed_glob_repository / "ch1.md").read_text(encoding="utf-8") == "The agent's uncommitted edit.\n"
          and not (renamed_glob_repository / "moved.md").exists(), repr(renamed_glob_lines))

    # A glob character in a path must not widen the undo to a file with uncommitted edits.
    glob_repository, glob_git = repository_with_committed_file("checkout-stopped-cell-unstages-a-glob-named-file")
    (glob_repository / "chapter[1].md").write_text("Committed.\n", encoding="utf-8")
    (glob_repository / "chapter1.md").write_text("Committed.\n", encoding="utf-8")
    glob_git("add", "chapter[1].md", "chapter1.md")
    glob_git("commit", "--quiet", "-m", "chapters")
    (glob_repository / "chapter1.md").write_text("The agent's own edit.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", glob_repository):
        glob_baseline = grid_module.cell_common.working_tree_state()
        glob_sibling_index_entry = glob_git("--literal-pathspecs", "ls-files", "--stage", "--", "chapter1.md").stdout
        glob_git("--literal-pathspecs", "rm", "--cached", "--quiet", "--", "chapter[1].md")
        (glob_repository / "chapter[1].md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        glob_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], glob_baseline, None, set())
    glob_commands = commands_in_line(glob_lines[0]) if glob_lines else []
    if len(glob_commands) == 1:
        subprocess.run(shlex.split(glob_commands[0]), capture_output=True, text=True)
    check("the undo given for a path with a glob character restores that path and keeps another file's edits "
          "and index entry",
          len(glob_commands) == 1 and glob_sibling_index_entry != ""
          and (glob_repository / "chapter[1].md").read_text(encoding="utf-8") == "Committed.\n"
          and (glob_repository / "chapter1.md").read_text(encoding="utf-8") == "The agent's own edit.\n"
          and glob_git("--literal-pathspecs", "ls-files", "--stage", "--", "chapter1.md").stdout
          == glob_sibling_index_entry,
          repr(glob_lines))

    # The fallback message's restore command, run as printed on a path with a glob character.
    fallback_repository, fallback_git = repository_with_committed_file("fallback-undo-of-a-glob-named-file")
    (fallback_repository / "chapter[1].md").write_text("Committed.\n", encoding="utf-8")
    (fallback_repository / "chapter1.md").write_text("Committed.\n", encoding="utf-8")
    fallback_git("add", "chapter[1].md", "chapter1.md")
    fallback_git("commit", "--quiet", "-m", "chapters")
    (fallback_repository / "chapter1.md").write_text("The agent's own edit.\n", encoding="utf-8")
    (fallback_repository / "chapter[1].md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
    fallback_restore = re.search(r"`(git [^`]*restore [^`]*<path>[^`]*)`", grid_module.STOPPED_CELL_WRITE_CHECK_LINE)
    if fallback_restore:
        subprocess.run(["bash", "-c", fallback_restore.group(1).replace("<path>", shlex.quote("chapter[1].md"))],
                       cwd=fallback_repository, capture_output=True, text=True)
    check("the fallback message's restore command undoes a glob-named path and keeps another file's edit",
          fallback_restore is not None
          and (fallback_repository / "chapter[1].md").read_text(encoding="utf-8") == "Committed.\n"
          and (fallback_repository / "chapter1.md").read_text(encoding="utf-8") == "The agent's own edit.\n",
          repr(fallback_restore and fallback_restore.group(1)))

    # The fallback message's two undo commands, filled in as it says, on a path holding single quotes and a space.
    quoted_repository, quoted_git = repository_with_committed_file("fallback-undo-of-a-quote-named-file")
    quoted_tracked, quoted_untracked = "don't won't.md", "can't shan't.md"
    for neighbor in ("dont", "wont.md", "cant", "shant.md", quoted_tracked):
        (quoted_repository / neighbor).write_text("Committed.\n", encoding="utf-8")
    quoted_git("add", "dont", "wont.md", "cant", "shant.md", "--", quoted_tracked)
    quoted_git("commit", "--quiet", "-m", "quote-named files")
    for neighbor in ("dont", "wont.md", "cant", "shant.md"):
        (quoted_repository / neighbor).write_text("The agent's own edit.\n", encoding="utf-8")
    (quoted_repository / quoted_tracked).write_text("A reviewer's rewrite.\n", encoding="utf-8")
    (quoted_repository / quoted_untracked).write_text("A reviewer's notes.\n", encoding="utf-8")
    fallback_commands = re.findall(r"`((?:rm|git) [^`]*<path>[^`]*)`", grid_module.STOPPED_CELL_WRITE_CHECK_LINE)
    for command in fallback_commands:
        quoted_path = quoted_untracked if command.startswith("rm ") else quoted_tracked
        subprocess.run(["bash", "-c", command.replace("<path>", shlex.quote(quoted_path))],
                       cwd=quoted_repository, capture_output=True, text=True)
    check("the fallback message's undo commands, given a shell-quoted path, act on that path and no other",
          len(fallback_commands) == 2
          and "as one shell-quoted argument" in grid_module.STOPPED_CELL_WRITE_CHECK_LINE
          and (quoted_repository / quoted_tracked).read_text(encoding="utf-8") == "Committed.\n"
          and not (quoted_repository / quoted_untracked).exists()
          and all((quoted_repository / neighbor).read_text(encoding="utf-8") == "The agent's own edit.\n"
                  for neighbor in ("dont", "wont.md", "cant", "shant.md")),
          repr(fallback_commands))
    # The restore command resets the whole file, so a file that also holds edits that are not a
    # reviewer's is edited by hand; the Monitor tool shows only the line after the finding.
    fallback_next_step = grid_module.STOPPED_CELL_WRITE_CHECK_LINE.split("\n")
    check("the fallback message gives a whole-file undo command only for a path whose every change is "
          "a reviewer's, says to edit out only the reviewer's writing otherwise, all on the one line "
          "after the finding",
          len(fallback_next_step) == 2
          and "whose every uncommitted change shows a reviewer wrote it" in fallback_next_step[1]
          and "delete only the reviewer's writing, by editing the file" in fallback_next_step[1]
          and "throws away every uncommitted change to the file" in fallback_next_step[1],
          grid_module.STOPPED_CELL_WRITE_CHECK_LINE)

    # A leading dash must reach both fallback commands as a path, not as an option.
    dash_repository, dash_git = repository_with_committed_file("fallback-undo-of-a-dash-named-file")
    (dash_repository / "-tracked.md").write_text("Committed.\n", encoding="utf-8")
    dash_git("add", "--", "-tracked.md")
    dash_git("commit", "--quiet", "-m", "dash-named file")
    (dash_repository / "-tracked.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
    (dash_repository / "-dash.md").write_text("A reviewer's notes.\n", encoding="utf-8")
    for command in fallback_commands:
        dash_path = "-dash.md" if command.startswith("rm ") else "-tracked.md"
        subprocess.run(["bash", "-c", command.replace("<path>", shlex.quote(dash_path))],
                       cwd=dash_repository, capture_output=True, text=True)
    check("the fallback message's undo commands act on a path that starts with a dash",
          len(fallback_commands) == 2 and not (dash_repository / "-dash.md").exists()
          and (dash_repository / "-tracked.md").read_text(encoding="utf-8") == "Committed.\n",
          repr(fallback_commands))

    # A conflict with a missing side: both diffs can print only `* Unmerged path`.
    for missing_side_code, written in (("DD", "A reviewer's write.\n"), ("DU", "Incoming.\n")):
        missing_repository, missing_git = repository_with_committed_file(
            f"checkout-stopped-cell-overwrites-a-{missing_side_code}-conflict")
        missing_git("checkout", "--quiet", "-b", "incoming")
        if missing_side_code == "DD":
            missing_git("mv", "tracked.md", "incoming-name.md")
        else:
            (missing_repository / "tracked.md").write_text("Incoming.\n", encoding="utf-8")
            missing_git("add", "tracked.md")
        missing_git("commit", "--quiet", "-m", "incoming")
        missing_git("checkout", "--quiet", "main")
        if missing_side_code == "DD":
            missing_git("mv", "tracked.md", "our-name.md")
        else:
            missing_git("rm", "--quiet", "tracked.md")
        missing_git("commit", "--quiet", "-m", "ours")
        missing_git("merge", "--no-ff", "incoming")
        missing_status = missing_git("status", "--porcelain", "--", "tracked.md").stdout
        (missing_repository / "tracked.md").write_text("The agent's draft.\n", encoding="utf-8")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", missing_repository):
            missing_baseline = grid_module.cell_common.working_tree_state()
            (missing_repository / "tracked.md").write_text(written, encoding="utf-8")
            missing_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], missing_baseline, None, set())
        missing_line = next((line for line in missing_lines if line.startswith("STRAY WRITE: tracked.md ")), "")
        check(f"a {missing_side_code} conflict path overwritten by a cell is given the copy on disk to read",
              missing_status.startswith(missing_side_code)
              and f"{missing_repository / 'tracked.md'}, the copy on disk" in missing_line,
              repr((missing_status, missing_lines)))
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", missing_repository):
            deleted_baseline = grid_module.cell_common.working_tree_state()
            (missing_repository / "tracked.md").unlink()
            deleted_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], deleted_baseline, None, set())
        deleted_line = next((line for line in deleted_lines if line.startswith("STRAY WRITE: tracked.md ")), "")
        check(f"a {missing_side_code} conflict path a cell deleted is reported as gone, with no copy on disk to read",
              "the file is now gone from disk" in deleted_line and "the copy on disk" not in deleted_line,
              repr(deleted_lines))

    # An already-conflicted file overwritten with either side: each side's diff shows the other's loss.
    conflict_repository, conflict_git = repository_with_committed_file("checkout-stopped-cell-overwrites-a-conflict")
    conflict_git("checkout", "--quiet", "-b", "incoming")
    (conflict_repository / "tracked.md").write_text("Incoming.\n", encoding="utf-8")
    conflict_git("commit", "--quiet", "-am", "incoming")
    conflict_git("checkout", "--quiet", "main")
    (conflict_repository / "tracked.md").write_text("Ours.\n", encoding="utf-8")
    conflict_git("commit", "--quiet", "-am", "ours")
    conflict_git("merge", "--no-ff", "incoming")
    conflict_markers = (conflict_repository / "tracked.md").read_text(encoding="utf-8")
    for written, other in (("Incoming.", "Ours."), ("Ours.", "Incoming.")):
        (conflict_repository / "tracked.md").write_text(conflict_markers, encoding="utf-8")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", conflict_repository):
            conflict_baseline = grid_module.cell_common.working_tree_state()
            (conflict_repository / "tracked.md").write_text(f"{written}\n", encoding="utf-8")
            conflict_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], conflict_baseline, None, set())
        conflict_commands = commands_in_line(conflict_lines[0]) if conflict_lines else []
        conflict_shown = "".join(subprocess.run(shlex.split(command), capture_output=True, text=True).stdout
                                 for command in conflict_commands)
        check(f"an unmerged path overwritten with the side {written} is given a diff against each side, "
              "which together show the overwrite",
              len(conflict_commands) == 2 and " diff --ours -- " in conflict_commands[0]
              and " diff --theirs -- " in conflict_commands[1]
              and f"-{other}" in conflict_shown and f"+{written}" in conflict_shown, repr(conflict_lines))
    check("once a file already changed before the run has changed again, no other path gets an undo command",
          len(other_lines) == 1 and "has changed or gone since: agent-draft.md." in other_lines[0]
          and "rm -r" not in other_lines[0] and "restore" not in other_lines[0],
          repr(edited_lines))
    # While an already-changed file has changed, a stopped cell that moves a clean committed file
    # leaves its old name gone and its new name present; each line must fit its own path.
    clean_move_repository = (scratch / "checkout-stopped-cell-moves-a-clean-file-beside-an-edit").resolve()
    clean_move_repository.mkdir()

    def clean_move_git(*arguments):
        return subprocess.run(["git", "-C", str(clean_move_repository), "-c", "user.name=grid test",
                               "-c", "user.email=grid-test@example.invalid", *arguments],
                              check=True, capture_output=True, text=True).stdout

    clean_move_git("init", "--quiet")
    (clean_move_repository / "agent-draft.md").write_text("Committed.\n", encoding="utf-8")
    (clean_move_repository / "clean.md").write_text("Clean.\n", encoding="utf-8")
    clean_move_git("add", "agent-draft.md", "clean.md")
    clean_move_git("commit", "--quiet", "-m", "seed")
    (clean_move_repository / "agent-draft.md").write_text("The agent's own edit.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", clean_move_repository):
        clean_move_baseline = grid_module.cell_common.working_tree_state()
        (clean_move_repository / "agent-draft.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        (clean_move_repository / "clean.md").rename(clean_move_repository / "moved-by-a-reviewer.md")
        clean_move_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], clean_move_baseline, None, set())
    gone_lines = [line for line in clean_move_lines if line.startswith("STRAY WRITE: clean.md ")]
    moved_to_lines = [line for line in clean_move_lines if line.startswith("STRAY WRITE: moved-by-a-reviewer.md ")]
    check("while an already-changed file has changed, a path that is gone is named as gone, with the "
          "diff that shows what it held, and is not to be read",
          len(gone_lines) == 1 and "has changed or gone since: agent-draft.md," in gone_lines[0]
          and "clean.md is gone; `git -C " in gone_lines[0] and "diff HEAD -- clean.md`" in gone_lines[0]
          and "Read clean.md" not in gone_lines[0]
          and "The index may still hold the moved changes under clean.md, and an undo would discard them; "
              "`git -C " in gone_lines[0]
          and "diff --cached -- clean.md` shows any copy the index holds. Ask the user before you restore "
              "clean.md," in gone_lines[0]
          and "rm -r" not in gone_lines[0] and "restore --staged" not in gone_lines[0],
          repr(clean_move_lines))
    check("while an already-changed file has changed, a path that exists is named as where the "
          "changes may have moved",
          len(moved_to_lines) == 1
          and "may have moved those changes into moved-by-a-reviewer.md" in moved_to_lines[0]
          and "Read moved-by-a-reviewer.md against" in moved_to_lines[0]
          and "rm -r" not in moved_to_lines[0] and "restore" not in moved_to_lines[0],
          repr(clean_move_lines))
    # A stopped cell that removes a path with `git mv` or `git rm` stages the removal, so a diff
    # of the working tree against the index shows nothing; the message's diff must still show it.
    # A cell can also stage the edited file's text under a path and then delete the path, which
    # leaves the moved changes only in the index, where an undo of the gone path would discard them.
    for case, remove in (("git mv", lambda: clean_move_git("mv", "clean.md", "staged-move-by-a-reviewer.md")),
                         ("git rm", lambda: clean_move_git("rm", "--quiet", "clean.md")),
                         ("staged copy of the edited file", lambda: (
                             (clean_move_repository / "clean.md").write_text("The agent's own edit.\n", encoding="utf-8"),
                             clean_move_git("add", "clean.md"), (clean_move_repository / "clean.md").unlink()))):
        clean_move_git("reset", "--quiet", "--hard")
        clean_move_git("clean", "--quiet", "-f")
        (clean_move_repository / "agent-draft.md").write_text("The agent's own edit.\n", encoding="utf-8")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", clean_move_repository):
            staged_baseline = grid_module.cell_common.working_tree_state()
            (clean_move_repository / "agent-draft.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
            remove()
            staged_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], staged_baseline, None, set())
        staged_gone_lines = [line for line in staged_lines if line.startswith("STRAY WRITE: clean.md ")]
        diff_commands = re.findall(r"`(git -C [^`]* diff [^`]*)`", staged_gone_lines[0]) if staged_gone_lines else []
        shown_by = [subprocess.run(shlex.split(command), check=True, capture_output=True, text=True).stdout
                    for command in diff_commands]
        shown = shown_by[0] if len(diff_commands) == 2 and " diff HEAD -- " in diff_commands[0] else ""
        index_copy_shown = shown_by[1] if len(diff_commands) == 2 and " diff --cached -- " in diff_commands[1] else ""
        check(f"{case}: a path a stopped cell removed with a staged change is named as gone, and the diff "
              "the line gives shows what it held",
              len(staged_gone_lines) == 1 and "-Clean." in shown
              and "an undo would discard them" in staged_gone_lines[0]
              and ("+The agent's own edit." in index_copy_shown) == (case == "staged copy of the edited file"),
              repr(staged_lines) + "\n" + shown + "\n" + index_copy_shown)
    # A stopped cell that stages a new file and then deletes it leaves a path that is not at HEAD,
    # where `diff HEAD` prints nothing; only the index copy shows what it held.
    clean_move_git("reset", "--quiet", "--hard")
    clean_move_git("clean", "--quiet", "-f")
    (clean_move_repository / "agent-draft.md").write_text("The agent's own edit.\n", encoding="utf-8")
    with mock.patch.object(grid_module.cell_common, "REPO_ROOT", clean_move_repository):
        added_baseline = grid_module.cell_common.working_tree_state()
        (clean_move_repository / "agent-draft.md").write_text("A reviewer's rewrite.\n", encoding="utf-8")
        (clean_move_repository / "staged-new-by-a-reviewer.md").write_text("Staged new.\n", encoding="utf-8")
        clean_move_git("add", "staged-new-by-a-reviewer.md")
        (clean_move_repository / "staged-new-by-a-reviewer.md").unlink()
        added_lines = grid_module.stopped_cells_write_check_lines(
            [scratch / "claude-hunt-deep.md"], added_baseline, None, set())
    added_gone_lines = [line for line in added_lines if line.startswith("STRAY WRITE: staged-new-by-a-reviewer.md ")]
    added_diff_commands = re.findall(r"`(git -C [^`]* diff [^`]*)`", added_gone_lines[0]) if added_gone_lines else []
    added_shown = [subprocess.run(shlex.split(command), check=True, capture_output=True, text=True).stdout
                   for command in added_diff_commands]
    check("a path a stopped cell staged as new and then deleted is named as never committed, and the one "
          "diff the line gives shows what it held",
          len(added_gone_lines) == 1 and "staged-new-by-a-reviewer.md is gone; it was never committed" in added_gone_lines[0]
          and len(added_diff_commands) == 1 and " diff --cached -- " in added_diff_commands[0]
          and "+Staged new." in added_shown[0],
          repr(added_lines) + "\n" + "\n".join(added_shown))
    # A tracked file the agent had already changed: the diffs the line gives must together show a
    # cell's edit that is staged, and a cell's write of the HEAD text over a staged-and-edited file,
    # which leaves the working tree equal to HEAD.
    for case, agent_staged_text, agent_unstaged_text, cell_write, shown_text in (
            ("a cell stages its edit to an edited file", None, "The agent's own edit.\n",
             "A reviewer's staged edit.\n", "+A reviewer's staged edit."),
            ("a cell writes the HEAD text over a staged-and-edited file", "The agent's staged edit.\n",
             "The agent's staged edit, then edited again.\n", "Committed.\n", "+Committed.")):
        already_changed_repository = (scratch / f"checkout-already-changed-{case.replace(' ', '-')}").resolve()
        already_changed_repository.mkdir()

        def already_changed_git(*arguments):
            return subprocess.run(["git", "-C", str(already_changed_repository), "-c", "user.name=grid test",
                                   "-c", "user.email=grid-test@example.invalid", *arguments],
                                  check=True, capture_output=True, text=True).stdout

        already_changed_git("init", "--quiet")
        (already_changed_repository / "agent-draft.md").write_text("Committed.\n", encoding="utf-8")
        already_changed_git("add", "agent-draft.md")
        already_changed_git("commit", "--quiet", "-m", "seed")
        if agent_staged_text is not None:
            (already_changed_repository / "agent-draft.md").write_text(agent_staged_text, encoding="utf-8")
            already_changed_git("add", "agent-draft.md")
        (already_changed_repository / "agent-draft.md").write_text(agent_unstaged_text, encoding="utf-8")
        with mock.patch.object(grid_module.cell_common, "REPO_ROOT", already_changed_repository):
            already_changed_baseline = grid_module.cell_common.working_tree_state()
            (already_changed_repository / "agent-draft.md").write_text(cell_write, encoding="utf-8")
            if agent_staged_text is None:
                already_changed_git("add", "agent-draft.md")
            already_changed_lines = grid_module.stopped_cells_write_check_lines(
                [scratch / "claude-hunt-deep.md"], already_changed_baseline, None, set())
        already_changed_commands = (re.findall(r"`(git -C [^`]* diff [^`]*)`", already_changed_lines[0])
                                    if len(already_changed_lines) == 1 else [])
        already_changed_shown = "".join(
            subprocess.run(shlex.split(command), check=True, capture_output=True, text=True).stdout
            for command in already_changed_commands)
        check(f"{case}: the diffs the line gives show it",
              len(already_changed_lines) == 1 and "so no undo command is given" in already_changed_lines[0]
              and shown_text in already_changed_shown,
              repr(already_changed_lines) + "\n" + already_changed_shown)
    attempt = grid_module.start_attempt(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        scratch / "report.md", 1, scratch / "cell.stderr.log")
    try:
        check("a cell launches in its own process group and session",
              attempt.process is not None
              and os.getpgid(attempt.process.pid) == attempt.process.pid
              and os.getsid(attempt.process.pid) == attempt.process.pid)
    finally:
        if attempt.process is not None:
            grid_module.cell_common.stop_process_tree(attempt.process, grace_seconds=0.1)
    check("stopping a cell reaps its launcher", attempt.process.returncode is not None)

    # The agy cell's default limit is the fast read's; only the grid's Gemini cell passes its own.
    launched_commands = {}
    with mock.patch.object(grid_module, "start_attempt",
                           lambda command, report_path, *rest: launched_commands.setdefault(
                               report_path.name, command)):
        grid_module.launch_cells(scratch / "target.md", scratch, scratch / "origin.md")
    agy_command = launched_commands.get("agy-hunt-gemini-4-neon-high.md", [])
    timeout_flag = "--per-model-run-timeout-seconds"
    check("the grid gives its Gemini defect-hunt cell 40 minutes per model run, "
          "and no other cell a per-model-run time limit",
          timeout_flag in agy_command
          and agy_command[agy_command.index(timeout_flag) + 1] == str(40 * 60)
          and not any(timeout_flag in command for name, command in launched_commands.items()
                      if name != "agy-hunt-gemini-4-neon-high.md"),
          repr(launched_commands))
    agy_cell_spec = importlib.util.spec_from_file_location(
        "cold_read_agy_cell_under_test", SYSTEM_DIRECTORY / "cold-read-agy-cell.py")
    agy_cell_module = importlib.util.module_from_spec(agy_cell_spec)
    agy_cell_spec.loader.exec_module(agy_cell_module)
    check("the Gemini defect-hunt cell's one model run, with the agy cell's kill margin, "
          "ends before the grid's cell-attempt time limit",
          grid_module.GEMINI_NEON_DEFECT_HUNT_CELL.model is not None
          and grid_module.GEMINI_NEON_DEFECT_HUNT_CELL_PER_MODEL_RUN_TIMEOUT_SECONDS
          + agy_cell_module.COLD_READ_AGY_CELL_KILL_MARGIN_PAST_AGY_PRINT_TIMEOUT_SECONDS
          < grid_module.CELL_ATTEMPT_TIMEOUT_DEFAULT_SECONDS)
    check("the timed-out cause names the grid's cell-attempt time limit, 2 hours",
          grid_module.TIMED_OUT_CAUSE_DETAIL == "timed out after 2 hours",
          repr(grid_module.TIMED_OUT_CAUSE_DETAIL))

    # An interrupted grid exits while its cells keep writing the record: each cell holds the record's
    # being-written lock too, so the record is not shipped until the last cell has exited.
    lock_record = scratch / "cell-holds-lock-record"
    lock_record.mkdir()
    grid_module.record_shipper.record_directory_being_written_lock_take(lock_record)
    attempt = grid_module.start_attempt(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        lock_record / "report.md", 1, lock_record / "cell.stderr.log")
    try:
        grid_module.record_shipper.record_directory_being_written_lock_release(lock_record)
        check("a cell still running holds its record's being-written lock after the grid releases it",
              attempt.process is not None
              and grid_module.record_shipper.record_directory_being_written_lock_is_held_by_any_process(lock_record))
    finally:
        if attempt.process is not None:
            grid_module.cell_common.stop_process_tree(attempt.process, grace_seconds=0.1)
    check("once the cell has exited, the record is no longer being written",
          not grid_module.record_shipper.record_directory_being_written_lock_is_held_by_any_process(lock_record))

    for result in (0, subprocess.TimeoutExpired("cell", 5.0)):
        with mock.patch.object(grid_module.cell_common.os, "killpg") as killed:
            process = mock.Mock(pid=12345)
            process.wait.side_effect = [result, 0]
            grid_module.cell_common.stop_process_tree(process)
            check("group termination escalates even when the launcher exits",
                  killed.call_args_list == [
                      mock.call(process.pid, grid_module.cell_common.signal.SIGTERM),
                      mock.call(process.pid, grid_module.cell_common.signal.SIGKILL)]
                  and process.wait.call_args_list == [mock.call(timeout=5.0), mock.call()])
    process.wait.side_effect = None
    process.wait.reset_mock()
    with mock.patch.object(grid_module.cell_common.os, "killpg", side_effect=ProcessLookupError):
        grid_module.cell_common.stop_process_tree(process)
        check("an already absent group still reaps its launcher", process.wait.called)
    process.wait.reset_mock()
    # macOS answers a group whose members have all exited with EPERM.
    with mock.patch.object(grid_module.cell_common.os, "killpg", side_effect=PermissionError):
        grid_module.cell_common.stop_process_tree(process)
        check("a group with no live member left still reaps its launcher", process.wait.called)

    # --- A stray-write line from a timed-out cell reaches a piped reader at once ----
    # The grid's stdout is a pipe, so a line not flushed waits in the buffer while the
    # other cells run on, for hours at the real timeout. The grid prints the line after
    # the sweep that stops the cell, so the other cell's next poll must find it in the pipe.
    flush_directory = scratch / "stray-write-line-flushed-while-a-cell-runs"
    flush_directory.mkdir()
    timed_out_report = flush_directory / "claude-hunt-deep.md"
    timed_out_stderr = flush_directory / "claude-hunt-deep.stderr.log"
    timed_out_stderr.write_text("", encoding="utf-8")

    class TimedOutCell:
        """A cell process that never exits by itself; the stubbed stop gives it a return code."""
        returncode = None

        def poll(self):
            return self.returncode

    def stop_timed_out_cell(process, **_):
        process.returncode = -15

    timed_out_attempt = grid_module.CellAttempt(
        timed_out_report, ["unused"], 1, TimedOutCell(), timed_out_stderr, "", time.monotonic() - 3600)
    stray_line_for_the_pipe = "STRAY WRITE: notes-a-reviewer-left.md changed while the grid waited"
    read_end, write_end = os.pipe()
    os.set_blocking(read_end, False)
    piped_stdout = io.TextIOWrapper(io.BufferedWriter(io.FileIO(write_end, "w")), encoding="utf-8")

    class CellThatReadsThePipeOnThePollAfterTheTimeOut:
        """A cell process polled once in the sweep that stops the other cell, and ended by its next poll."""
        returncode = None

        def __init__(self, report_path):
            self.report_path = report_path
            self.read_so_far = b""
            self.polls_made = 0
            self.line_seen_while_running = False

        def poll(self):
            self.polls_made += 1
            if self.polls_made == 1:
                return None
            try:
                self.read_so_far += os.read(read_end, 65536)
            except BlockingIOError:
                pass
            self.line_seen_while_running = stray_line_for_the_pipe.encode() in self.read_so_far
            self.report_path.write_text("STUB REVIEW\n", encoding="utf-8")
            self.returncode = 0
            return 0

    running_report = flush_directory / "codex-hunt-deep.md"
    running_stderr = flush_directory / "codex-hunt-deep.stderr.log"
    running_stderr.write_text("", encoding="utf-8")
    running_process = CellThatReadsThePipeOnThePollAfterTheTimeOut(running_report)
    running_attempt = grid_module.CellAttempt(
        running_report, ["unused"], 1, running_process, running_stderr, "", time.monotonic())
    try:
        with mock.patch.object(grid_module, "stopped_cells_write_check_lines",
                               return_value=[stray_line_for_the_pipe]), \
                mock.patch.object(grid_module.cell_common, "stop_process_tree", stop_timed_out_cell), \
                mock.patch.object(sys, "stdout", piped_stdout):
            grid_module.wait_for_cells(
                {timed_out_report: timed_out_attempt, running_report: running_attempt},
                lambda: None, cell_poll_interval_seconds=0.01,
                cell_attempt_timeout_seconds=60)
    finally:
        piped_stdout.close()
        os.close(read_end)
    check("a timed-out cell's stray-write line reaches the grid's piped stdout while another cell still runs",
          running_process.line_seen_while_running, repr(running_process.read_so_far))

    # --- A Codex cell whose report is valid, but a process Codex left survived the kill ----
    survivor_directory = scratch / "codex-cell-whose-leftover-process-survived"
    survivor_directory.mkdir()
    survivor_report = survivor_directory / "codex-hunt-deep.md"
    survivor_report.write_text("STUB REVIEW\n", encoding="utf-8")
    survivor_stderr = survivor_directory / "codex-hunt-deep.md.stderr.log"
    survivor_line = ("cold-read-codex-cell: process 4321, which Codex left running when it ended, could not "
                     "be killed: it still runs")
    survivor_stderr.write_text(f"cold-read-codex-cell: progress\n{survivor_line}\n", encoding="utf-8")

    class CellThatExitedWithTheLeftoverSurvivedStatus:
        returncode = grid_module.left_running_kill.CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS

        def poll(self):
            return self.returncode

    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        survivor_outcome = grid_module.wait_for_cells(
            {survivor_report: grid_module.CellAttempt(
                survivor_report, ["unused"], 1, CellThatExitedWithTheLeftoverSurvivedStatus(), survivor_stderr,
                "", time.monotonic())},
            lambda: None, cell_poll_interval_seconds=0.01)
    check("a Codex cell that exits with the leftover-survived status has its report saved, not retried, and "
          "the grid prints the cell's line about the process",
          survivor_outcome.landed == ["codex-hunt-deep"] and f"saved: {survivor_report}" in printed.getvalue()
          and f"codex-hunt-deep: the report is saved, but: {survivor_line}" in printed.getvalue()
          and "RETRYING" not in printed.getvalue() and "progress" not in printed.getvalue(),
          printed.getvalue())

    # --- A cell that ran its own write check before it was stopped is reported once ----
    # Its log already holds the lines its own check printed when the grid finds it still
    # running, past its time limit or once the target moved, so only the grid's line may
    # report it.
    own_check_directory = scratch / "stopped-cell-whose-own-write-check-already-ran"
    own_check_directory.mkdir()
    grid_stopped_without_snapshot_reason = "its snapshot of the working tree before the cells launched failed (test)"
    own_skipped_check_line = io.StringIO()
    with contextlib.redirect_stderr(own_skipped_check_line):
        grid_module.cell_common.report_stray_writes(
            "cold-read-claude-cell", grid_module.cell_common.WriteDetectorUnavailable("test"))
    own_check_lines = (
        own_skipped_check_line.getvalue()
        + f"cold-read-claude-cell: {grid_module.cell_common.STRAY_WRITE_PHRASE} — notes.md.\n"
        "cold-read-claude-cell: fell back to claude-opus-5-5 after claude-fable-5-2(exit1).\n")
    for case_label, timeout_seconds, target_move in (
            ("past its time limit", 60, lambda: None),
            ("once the target moved", 3600, lambda: ("target moved",))):
        own_check_report = own_check_directory / f"claude-hunt-deep-{timeout_seconds}.md"
        own_check_stderr = own_check_directory / f"claude-hunt-deep-{timeout_seconds}.md.stderr.log"
        own_check_stderr.write_text(own_check_lines, encoding="utf-8")
        own_check_attempt = grid_module.CellAttempt(
            own_check_report, ["unused"], 1, TimedOutCell(), own_check_stderr, "", time.monotonic() - 120)
        printed = io.StringIO()
        with mock.patch.object(grid_module.cell_common, "stop_process_tree", stop_timed_out_cell), \
                contextlib.redirect_stdout(printed):
            grid_module.wait_for_cells(
                {own_check_report: own_check_attempt}, target_move, cell_poll_interval_seconds=0.01,
                cell_attempt_timeout_seconds=timeout_seconds,
                working_tree_baseline=None,
                working_tree_baseline_failure_reason=grid_stopped_without_snapshot_reason)
        printed_lines = printed.getvalue().splitlines()
        unchecked_lines = [line for line in printed_lines if line.startswith("WRITE CHECK DID NOT RUN:")]
        check(f"a cell stopped {case_label} after its own write check ran gets one WRITE CHECK DID NOT RUN "
              "line, the grid's, and none of its own STRAY WRITE lines",
              len(unchecked_lines) == 1 and grid_stopped_without_snapshot_reason in unchecked_lines[0]
              and not any(line.startswith("STRAY WRITE:") for line in printed_lines),
              repr(printed_lines))
        check(f"a cell stopped {case_label} still has the FELL BACK line from its log printed",
              any(line.startswith(f"FELL BACK: {own_check_report.name} — cold-read-claude-cell: "
                                  f"{grid_module.cell_common.FELL_BACK_PHRASE}")
                  for line in printed_lines), repr(printed_lines))

    # --- The reference pre-pass: a web link is not a path, a bare name is looked up --
    reference_directory = scratch / "reference-pre-pass"
    reference_directory.mkdir()
    reference_target = reference_directory / "target.md"
    reference_target.write_text(
        "See [PR 661](https://github.com/nedsnodes/nedsnodes/pull/661) and"
        " defect-hunt-prompt.md, then no-such-prompt-anywhere.md and"
        " nn-systems/cold-read/no-such-file.py.\n", encoding="utf-8")
    grid_module.reference_integrity_pre_pass(reference_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: when git lists files, no skipped-lookup line",
          not any("not looked up" in line for line in reference_lines), repr(reference_lines))
    check("reference pre-pass: a web link is not listed as a path",
          not any("github.com" in line for line in reference_lines), repr(reference_lines))
    check("reference pre-pass: a bare file name that a tracked file has is ok",
          "- ok: `defect-hunt-prompt.md`" in reference_lines, repr(reference_lines))
    check("reference pre-pass: a bare file name no tracked file has is UNRESOLVED",
          "- UNRESOLVED: `no-such-prompt-anywhere.md`" in reference_lines, repr(reference_lines))
    check("reference pre-pass: a missing path is UNRESOLVED",
          "- UNRESOLVED: `nn-systems/cold-read/no-such-file.py`" in reference_lines,
          repr(reference_lines))
    link_followed_by_path_target = reference_directory / "link-then-path.md"
    link_followed_by_path_target.write_text(
        "[PR 661](https://github.com/nedsnodes/nedsnodes/pull/661)nn-systems/cold-read/"
        "no-such-file-after-link.py\n", encoding="utf-8")
    grid_module.reference_integrity_pre_pass(link_followed_by_path_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a path written straight after a link's closing parenthesis is listed",
          "- UNRESOLVED: `nn-systems/cold-read/no-such-file-after-link.py`" in reference_lines,
          repr(reference_lines))
    existing_file_link = reference_directory / "linked file.md"
    existing_file_link.write_text("linked\n", encoding="utf-8")
    file_link_target = reference_directory / "file-links.md"
    file_link_target.write_text(
        f"[ok](file://{str(existing_file_link).replace(' ', '%20')}) and"
        f" [broken](file://{reference_directory}/no-such-linked-file.md)\n",
        encoding="utf-8")
    grid_module.reference_integrity_pre_pass(file_link_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a file link to an existing file is ok",
          f"- ok: `{existing_file_link}`" in reference_lines, repr(reference_lines))
    check("reference pre-pass: a file link to a missing file is UNRESOLVED",
          f"- UNRESOLVED: `{reference_directory}/no-such-linked-file.md`" in reference_lines,
          repr(reference_lines))
    with mock.patch.object(grid_module, "NED_BOX_HOME", str(reference_directory) + "/"):
        mac_link_target = reference_directory / "mac-link.md"
        mac_link_target.write_text(
            "[mac](file:///Volumes/nedhome/linked%20file.md) and"
            " [broken mount](file:///Volumes/nedhome/no-such-directory-under-the-home/x.md) and"
            f" [missing home file](file://{reference_directory}/no-such-home-file.md)\n",
            encoding="utf-8")
        grid_module.reference_integrity_pre_pass(mac_link_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a /Volumes/nedhome file link read on ned-box resolves under the home",
          "- ok: `/Volumes/nedhome/linked file.md`" in reference_lines, repr(reference_lines))
    check("reference pre-pass: a broken /Volumes/nedhome file link read on ned-box is UNRESOLVED",
          "- UNRESOLVED: `/Volumes/nedhome/no-such-directory-under-the-home/x.md`"
          in reference_lines, repr(reference_lines))
    check("reference pre-pass: a missing file under a home this machine has is UNRESOLVED, not uncheckable",
          f"- UNRESOLVED: `{reference_directory}/no-such-home-file.md`" in reference_lines,
          repr(reference_lines))
    linked_file = reference_directory / "linked-for-cleanup.md"
    linked_file.write_text("x\n", encoding="utf-8")
    cleanup_target = reference_directory / "link-cleanup.md"
    cleanup_target.write_text(
        f"[part](file://{linked_file}#a-section) and see file://{linked_file}.\n"
        "[other machine](file:///no-such-top-directory-for-the-grid-test/el/x.md)\n"
        f"[missing here](file:///tmp/no-such-directory-for-the-grid-test-{os.getpid()}/x.md)"
        f" and [placeholder](file://{reference_directory}/...)\n"
        f"or see file://{reference_directory}/elided/..., then\n",
        encoding="utf-8")
    with mock.patch.object(grid_module, "MAC_HOME", "/no-such-top-directory-for-the-grid-test/el/"):
        grid_module.reference_integrity_pre_pass(cleanup_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a file link with a #fragment resolves to its file",
          f"- ok: `{linked_file}`" in reference_lines
          and not any("#a-section" in line for line in reference_lines), repr(reference_lines))
    check("reference pre-pass: a file link that ends a sentence loses the period",
          not any(f"`{linked_file}.`" in line for line in reference_lines), repr(reference_lines))
    check("reference pre-pass: a file link whose home is not on this machine is not checkable here",
          "- not checkable on this machine: `/no-such-top-directory-for-the-grid-test/el/x.md`"
          in reference_lines, repr(reference_lines))
    check("reference pre-pass: a missing file under a directory this machine has is UNRESOLVED, not uncheckable",
          f"- UNRESOLVED: `/tmp/no-such-directory-for-the-grid-test-{os.getpid()}/x.md`" in reference_lines,
          repr(reference_lines))
    check("reference pre-pass: a ... placeholder link keeps its dots and is not read as its directory",
          f"- UNRESOLVED: `{reference_directory}/...`" in reference_lines
          and f"- ok: `{reference_directory}/`" not in reference_lines, repr(reference_lines))
    check("reference pre-pass: a comma after a ... placeholder link is stripped like any sentence mark",
          f"- UNRESOLVED: `{reference_directory}/elided/...`" in reference_lines
          and not any("...," in line for line in reference_lines), repr(reference_lines))
    other_top_directory = scratch / "reference-pre-pass-other-machine-top"
    other_top_directory.mkdir()
    other_machine_target = reference_directory / "other-machine-links.md"
    other_machine_target.write_text(
        f"[sibling of a home](file://{other_top_directory}/no-such-user/x.md)\n", encoding="utf-8")
    with mock.patch.object(grid_module, "MAC_HOME", str(other_top_directory) + "/el/"):
        grid_module.reference_integrity_pre_pass(other_machine_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: only the named root of the other machine is not checkable, not its parent's other entries",
          f"- UNRESOLVED: `{other_top_directory}/no-such-user/x.md`" in reference_lines,
          repr(reference_lines))
    mac_mount = scratch / "reference-pre-pass-mac-mount"
    mac_mount.mkdir()
    (mac_mount / "on-the-mac.md").write_text("x\n", encoding="utf-8")
    (reference_directory / "notes#1.md").write_text("x\n", encoding="utf-8")
    mac_view_target = reference_directory / "mac-view.md"
    mac_view_target.write_text(
        f"[mounted](file://{mac_mount}/on-the-mac.md) and"
        f" [escaped](file://{reference_directory}/notes%231.md)\n", encoding="utf-8")
    with mock.patch.object(grid_module, "MAC_MOUNT_OF_NED_BOX_HOME", str(mac_mount) + "/"), \
            mock.patch.object(grid_module, "NED_BOX_HOME", str(scratch / "no-ned-box-home-on-the-mac") + "/"):
        grid_module.reference_integrity_pre_pass(mac_view_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a valid mount link read on the Mac is ok, checked as written",
          f"- ok: `{mac_mount}/on-the-mac.md`" in reference_lines, repr(reference_lines))
    check("reference pre-pass: an escaped # in a file link is part of the file name",
          f"- ok: `{reference_directory}/notes#1.md`" in reference_lines, repr(reference_lines))
    unmounted_target = reference_directory / "unmounted.md"
    unmounted_target.write_text(
        f"[unmounted](file://{scratch}/no-mount-here/x.md)\n", encoding="utf-8")
    with mock.patch.object(grid_module, "MAC_MOUNT_OF_NED_BOX_HOME", str(scratch / "no-mount-here") + "/"), \
            mock.patch.object(grid_module, "NED_BOX_HOME", str(scratch / "no-ned-box-home-here") + "/"):
        grid_module.reference_integrity_pre_pass(unmounted_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a mount link is not checkable where neither the mount nor ned-box's home is",
          f"- not checkable on this machine: `{scratch}/no-mount-here/x.md`" in reference_lines,
          repr(reference_lines))
    shared_name_target = reference_directory / "shared-name.md"
    shared_name_target.write_text("See SKILL.md.\n", encoding="utf-8")
    grid_module.reference_integrity_pre_pass(shared_name_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a bare name that several files share is UNRESOLVED, with the count",
          any(line.startswith("- UNRESOLVED: `SKILL.md` (") and line.endswith(" files have this name)")
              for line in reference_lines), repr(reference_lines))
    untracked_name = "reference-pre-pass-untracked-new-file-for-the-grid-test.md"
    untracked_repository = scratch / "reference-pre-pass-untracked-repository"
    (untracked_repository / "nn-systems").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(untracked_repository)], check=True,
                   env=grid_module.git_redirecting_removal.environment_without_git_redirecting_variables())
    (untracked_repository / "nn-systems" / untracked_name).write_text("new\n", encoding="utf-8")
    bare_untracked_target = reference_directory / "bare-untracked.md"
    bare_untracked_target.write_text(f"See {untracked_name}.\n", encoding="utf-8")
    with mock.patch.object(grid_module, "REPO_ROOT", untracked_repository):
        grid_module.reference_integrity_pre_pass(bare_untracked_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: a bare name of a new, not yet tracked file is ok",
          f"- ok: `{untracked_name}`" in reference_lines, repr(reference_lines))
    with mock.patch.dict(os.environ, {"GIT_DIR": str(scratch / "no-such-git-directory")}):
        grid_module.reference_integrity_pre_pass(reference_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: an inherited GIT_DIR does not stop the bare-name lookup",
          "- ok: `defect-hunt-prompt.md`" in reference_lines, repr(reference_lines))
    not_a_repository = scratch / "reference-pre-pass-not-a-repository"
    not_a_repository.mkdir()
    with mock.patch.object(grid_module, "REPO_ROOT", not_a_repository):
        grid_module.reference_integrity_pre_pass(reference_target, reference_directory)
    reference_lines = (reference_directory / "cold-read-reference-check.md").read_text(
        encoding="utf-8").splitlines()
    check("reference pre-pass: when git cannot list files, the check says the lookup was skipped",
          any(line.startswith("- bare file names were not looked up: git ls-files exited 128")
              for line in reference_lines), repr(reference_lines))
    check("reference pre-pass: when git cannot list files, the bare name is still listed",
          "- UNRESOLVED: `defect-hunt-prompt.md`" in reference_lines, repr(reference_lines))

    clock_at_1042 = datetime.datetime(2026, 9, 16, 10, 42)

    # Every run in this suite overrides the poll, so no run shows the default.
    cell_poll_parameter = inspect.signature(grid_module.wait_for_cells).parameters.get(
        "cell_poll_interval_seconds")
    check("grid: the cell poll interval's default, and wait_for_cells', is 5 seconds",
          grid_module.CELL_POLL_INTERVAL_DEFAULT_SECONDS == 5
          and cell_poll_parameter is not None and cell_poll_parameter.default == 5,
          f"default {grid_module.CELL_POLL_INTERVAL_DEFAULT_SECONDS!r}, "
          f"parameter {cell_poll_parameter!r}")

    def grid_record_name(path, clock=clock_at_1042):
        return grid_module.record_directory_name_for_target(Path(path), clock)

    check("grid: a SKILL.md record is SKILL, the skill's name, then the date",
          grid_record_name("/r/.claude/skills/cold-read/SKILL.md")
          == "SKILL-cold-read-2026-09-16",
          grid_record_name("/r/.claude/skills/cold-read/SKILL.md"))
    check("grid: an ordinary document is its stem, then the date, with no directory",
          grid_record_name("/r/docs/drafts/explain-skill-draft.md")
          == "explain-skill-draft-2026-09-16",
          grid_record_name("/r/docs/drafts/explain-skill-draft.md"))
    check("grid: a skill's prompt file is its stem alone, like any other document",
          grid_record_name("/r/.claude/skills/cold-read/prompts/terminology-prompt.md")
          == "terminology-prompt-2026-09-16",
          grid_record_name("/r/.claude/skills/cold-read/prompts/terminology-prompt.md"))
    check("grid: README and index get no special case",
          grid_record_name("/r/docs/nedsnodes-wiki/README.md") == "README-2026-09-16"
          and grid_record_name("/r/docs/index.md") == "index-2026-09-16")
    check("grid: a file whose parent has no name is still its stem and the date",
          grid_record_name("/CLAUDE.md") == "CLAUDE-2026-09-16",
          grid_record_name("/CLAUDE.md"))
    check("grid: the time of day is not part of the name",
          grid_record_name("/r/docs/drafts/a.md", datetime.datetime(2026, 9, 16, 9, 5))
          == "a-2026-09-16"
          and grid_record_name("/r/docs/drafts/a.md", datetime.datetime(2026, 9, 16, 21, 5))
          == "a-2026-09-16")

    # make_record_dir in process, with this checkout's records and the
    # log-store both pointed at scratch: another checkout's read of the
    # document that day, in the log-store alone, is passed over.
    real_grid_records = grid_module.RECORDS_DIR
    grid_module.RECORDS_DIR = scratch / "grid-in-process-records"
    grid_in_process_log_store = scratch / "grid-in-process-log-store"
    (grid_in_process_log_store / "a-2026-09-16").mkdir(parents=True)
    real_grid_destination = os.environ.get(RECORD_SHIP_DESTINATION_VARIABLE)
    os.environ[RECORD_SHIP_DESTINATION_VARIABLE] = str(grid_in_process_log_store)
    try:
        grid_record_beside_the_store = grid_module.make_record_dir(
            Path("/r/docs/drafts/a.md"), clock_at_1042)
        unlisted_grid_stderr = None
        if os.geteuid() != 0:
            grid_in_process_log_store.chmod(0)
            unlisted_grid_stderr = io.StringIO()
            try:
                with contextlib.redirect_stderr(unlisted_grid_stderr):
                    grid_record_unlisted = grid_module.make_record_dir(
                        Path("/r/docs/drafts/b.md"), clock_at_1042)
            finally:
                grid_in_process_log_store.chmod(0o755)
    finally:
        grid_module.RECORDS_DIR = real_grid_records
        if real_grid_destination is None:
            os.environ.pop(RECORD_SHIP_DESTINATION_VARIABLE, None)
        else:
            os.environ[RECORD_SHIP_DESTINATION_VARIABLE] = real_grid_destination
    check("grid: a record name the log-store holds is passed over, though this checkout "
          "lacks it, and the directory is made",
          grid_record_beside_the_store == scratch / "grid-in-process-records" / "a-2026-09-16-2"
          and grid_record_beside_the_store.is_dir(), str(grid_record_beside_the_store))
    if unlisted_grid_stderr is not None:
        check("grid: when the log-store cannot be listed, the name free in this checkout is "
              "made, and stderr says it was not checked against the log-store",
              grid_record_unlisted == scratch / "grid-in-process-records" / "b-2026-09-16"
              and grid_record_unlisted.is_dir()
              and unlisted_grid_stderr.getvalue().startswith(
                  "cold-read-grid: the record name b-2026-09-16 is free in this checkout")
              and str(grid_in_process_log_store) in unlisted_grid_stderr.getvalue(),
              unlisted_grid_stderr.getvalue())

    # Through the real grid: a skill read twice in one day, then once the
    # next day. The first run takes the plain name, the second -2, and the
    # third its own later name with no suffix.
    repository = build_scratch_repository(scratch, "checkout-skill-record-name")
    skill_relative_path = ".claude/skills/some-named-skill/SKILL.md"
    write_target(repository, skill_relative_path)
    first_result = run_grid(repository, stubs, target_relative_path=skill_relative_path)
    second_result = run_grid(repository, stubs, target_relative_path=skill_relative_path)
    records_after_one_day = sorted(
        p.name for p in (repository / "cold-read-records").glob("*"))
    check("a skill target's record is named SKILL, the skill's directory, and the date",
          first_result.returncode == 0
          and "SKILL-some-named-skill-2026-09-16" in records_after_one_day,
          f"exit {first_result.returncode}; records={records_after_one_day}; "
          f"stderr={first_result.stderr[-300:]!r}")
    check("a second run on the same day takes the -2 directory",
          second_result.returncode == 0
          and records_after_one_day == ["SKILL-some-named-skill-2026-09-16",
                                        "SKILL-some-named-skill-2026-09-16-2"],
          f"exit {second_result.returncode}; records={records_after_one_day}")
    third_result = run_grid(
        repository, stubs, {RECORD_CLOCK_OVERRIDE_VARIABLE: "2026-09-17T10:42"},
        target_relative_path=skill_relative_path)
    records_after_two_days = sorted(
        p.name for p in (repository / "cold-read-records").glob("*"))
    check("a run on a different day takes a distinct name with no suffix",
          third_result.returncode == 0
          and records_after_two_days == ["SKILL-some-named-skill-2026-09-16",
                                         "SKILL-some-named-skill-2026-09-16-2",
                                         "SKILL-some-named-skill-2026-09-17"],
          f"exit {third_result.returncode}; records={records_after_two_days}")
    suffixed_record = repository / "cold-read-records" / "SKILL-some-named-skill-2026-09-16-2"
    check("the files in a suffixed record are bare role names too",
          (suffixed_record / "claude-hunt-deep.md").is_file()
          and (suffixed_record / "cold-read-reference-check.md").is_file(),
          sorted(p.name for p in suffixed_record.iterdir()) if suffixed_record.is_dir() else "absent")


    # --- The target is frozen into the record, and the record is shipped ------
    # User-ruled 2026-09-07: the record carries the exact bytes reviewed at the
    # target's repository path, and goes to the log-store at the end of every
    # run. The plain run: the frozen copy equals the target, the `record:`
    # line says shipped, and the store holds the same files as the record.
    repository = build_scratch_repository(scratch, "checkout-frozen-and-shipped")
    result = run_grid(repository, stubs)
    record_directory = record_directory_of(repository)
    frozen = frozen_target_path_in_scratch_repository(repository, record_directory)
    check("the target's bytes are frozen under target/ at its repository path",
          frozen.is_file() and frozen.read_bytes() == (repository / TARGET_RELATIVE_PATH).read_bytes(),
          f"{frozen} present={frozen.exists()}")
    check("the frozen copy is read-only",
          frozen.is_file() and (frozen.stat().st_mode & 0o222) == 0,
          oct(frozen.stat().st_mode) if frozen.exists() else "absent")
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("the run prints one record: line, and it says shipped",
          len(record_lines) == 1 and record_lines[0].startswith("record: shipped:"),
          f"{record_lines!r}; stderr={result.stderr[-400:]!r}")
    store_copy = repository / SCRATCH_LOG_STORE_RELATIVE / record_directory.name
    check("the store holds every file the record holds, the frozen target included",
          store_copy.is_dir() and sorted(p.relative_to(store_copy) for p in store_copy.rglob("*") if p.is_file())
          == sorted(p.relative_to(record_directory) for p in record_directory.rglob("*") if p.is_file()),
          f"store={sorted(str(p) for p in store_copy.rglob('*'))}")
    check("the closing text names the ship command for after cold-read-triage.md",
          f"nn-systems/cold-read/cold-read-record-ship.py {record_directory.resolve()}" in result.stdout
          and "gitignored" in result.stdout and "user-ruled 2026-08-14" not in result.stdout,
          result.stdout[-900:])
    check("a settled run that shipped still exits 0",
          result.returncode == 0, f"exit {result.returncode}")

    # --- An incomplete set ships with its marker, so cold-read-triage.md can follow ----
    # The shipper is add-only and refuses a record whose stored file differs
    # from the local one, so the INCOMPLETE SET marker must be in the reports
    # BEFORE the run ships them: a marker written after the ship left the
    # store's reports without it, and the post-triage ship the closing text
    # asks for was refused, triage.md never reaching the store. Found by
    # the reviewer's review on PR "cold-read-grid: a failed cell is retried
    # once and reported with its cause, and every run closes with one
    # closing text":
    # https://github.com/nedsnodes/nedsnodes/pull/508#pullrequestreview-5252230189
    repository = build_scratch_repository(scratch, "checkout-incomplete-set-ships-marked")
    result = run_grid(repository, stubs, {"COLD_READ_GRID_TEST_STUB_FAILURE_PLAN": json.dumps(
        [{"fragment": "claude-terminology-deep.md", "attempts": 2}])})
    record_directory = record_directory_of(repository)
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("an incomplete set's run still says record: shipped:",
          len(record_lines) == 1 and record_lines[0].startswith("record: shipped:"),
          f"{record_lines!r}; stderr={result.stderr[-400:]!r}")
    store_copy = repository / SCRATCH_LOG_STORE_RELATIVE / record_directory.name

    def files_under(root):
        return {path.relative_to(root): path.read_bytes()
                for path in sorted(root.rglob("*")) if path.is_file()}

    def ship_again():
        environment = dict(os.environ)
        environment[RECORD_SHIP_DESTINATION_VARIABLE] = str(repository / SCRATCH_LOG_STORE_RELATIVE)
        return subprocess.run(
            [sys.executable, str(repository / "nn-systems" / "cold-read" / "cold-read-record-ship.py"),
             str(record_directory)],
            capture_output=True, text=True, check=False, env=environment)

    second_ship = ship_again()
    check("shipping the marked record again is accepted, not REFUSED",
          second_ship.returncode == 0 and second_ship.stdout.startswith("shipped:"),
          f"exit {second_ship.returncode}; stdout={second_ship.stdout!r}; "
          f"stderr={second_ship.stderr[-400:]!r}")
    check("the store's copy equals the record byte for byte, the marker included",
          store_copy.is_dir() and files_under(store_copy) == files_under(record_directory),
          f"store={sorted(str(p) for p in store_copy.rglob('*'))}")
    stored_report = store_copy / "claude-hunt-deep.md"
    check("the store's copy of a report carries the INCOMPLETE SET marker",
          stored_report.is_file()
          and "<!-- INCOMPLETE SET:" in stored_report.read_text(encoding="utf-8"),
          stored_report.read_text(encoding="utf-8")[:300] if stored_report.is_file() else "absent")
    (record_directory / "cold-read-triage.md").write_text("# Triage\n\nOne absent report.\n", encoding="utf-8")
    third_ship = ship_again()
    check("cold-read-triage.md written after the run lands in the store on the next ship",
          third_ship.returncode == 0 and third_ship.stdout.startswith("shipped:")
          and "1 file(s) added" in third_ship.stdout
          and (store_copy / "cold-read-triage.md").is_file(),
          f"exit {third_ship.returncode}; stdout={third_ship.stdout!r}")

    # --- A store that cannot be reached: the run finishes, exits 1 ------------
    repository = build_scratch_repository(scratch, "checkout-store-unreachable")
    result = run_grid(repository, stubs, {
        RECORD_SHIP_DESTINATION_VARIABLE: "nobody@no-such-host.invalid:/tmp/no-store"})
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("an unreachable store prints record: FAILED, the run finishes all seven, and exits 1",
          len(record_lines) == 1 and record_lines[0].startswith("record: FAILED:")
          and result.returncode == 1 and "All seven reports landed" in result.stdout,
          f"exit {result.returncode}; {record_lines!r}")
    record_directory = record_directory_of(repository)
    check("the record, frozen target included, stays on disk for a later ship",
          record_directory is not None
          and frozen_target_path_in_scratch_repository(repository, record_directory).is_file())

    # --- A store that refuses the record: the run finishes, exits 1 ----------
    # The store holds this record's name with other bytes, so the add-only
    # shipper refuses it, and the record did not reach the store. The grid
    # claims its record's name in the store before its cells run, so each
    # cell writes another read's report into that claimed directory first.
    repository = build_scratch_repository(scratch, "checkout-store-refuses")
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_ANOTHER_READ_STORE_RECORDS_DIRECTORY":
            str(repository / SCRATCH_LOG_STORE_RELATIVE)})
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("a store holding the record's name with other bytes prints record: REFUSED, "
          "the run finishes all seven, and exits 1",
          len(record_lines) == 1 and record_lines[0].startswith("record: REFUSED:")
          and result.returncode == 1 and "All seven reports landed" in result.stdout,
          f"exit {result.returncode}; {record_lines!r}; stderr={result.stderr[-400:]!r}")

    # --- A shipment made while the run is still writing its record ----------
    # The pre-remove hook ships a worktree's records whenever an
    # agent-seat runs `git worktree remove` on it. A shipment made mid-run holds
    # files the run then rewrites or deletes, such as a cell's .stderr.log,
    # so the run's own shipment, and every later one, was refused. The run
    # holds its record's being-written lock, so that shipment copies nothing.
    repository = build_scratch_repository(scratch, "checkout-shipped-mid-run")
    mid_run_ship_line_file = repository.parent / "checkout-shipped-mid-run-ship-line"
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_FAST_REPORT_NAME_FRAGMENT": "claude-hunt-deep.md",
        "COLD_READ_GRID_TEST_STUB_SHIP_RECORD_FIRST_LINE_FILE": str(mid_run_ship_line_file)})
    mid_run_ship_line = (mid_run_ship_line_file.read_text(encoding="utf-8")
                         if mid_run_ship_line_file.is_file() else "")
    record_directory = record_directory_of(repository)
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("a shipment made while the run writes its record is FAILED as still being written",
          mid_run_ship_line.startswith("FAILED:") and "still being written" in mid_run_ship_line,
          repr(mid_run_ship_line))
    check("the run's own shipment, after a shipment tried mid-run, says shipped and exits 0",
          len(record_lines) == 1 and record_lines[0].startswith("record: shipped:")
          and result.returncode == 0,
          f"exit {result.returncode}; {record_lines!r}; stderr={result.stderr[-400:]!r}")
    store_copy = repository / SCRATCH_LOG_STORE_RELATIVE / record_directory.name
    check("the store's copy of a record shipment was tried on mid-run is the finished record",
          store_copy.is_dir()
          and {path.relative_to(store_copy): path.read_bytes() for path in store_copy.rglob("*") if path.is_file()}
          == {path.relative_to(record_directory): path.read_bytes()
              for path in record_directory.rglob("*") if path.is_file()},
          f"store={sorted(str(p) for p in store_copy.rglob('*'))}")

    # --- A changed target is still shipped: it is evidence -------------------
    repository = build_scratch_repository(scratch, "checkout-changed-still-shipped")
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
        **END_OF_RUN_COMPARISON_ONLY})
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("a run whose frozen copy moved ships its marked record and exits 3",
          result.returncode == 3 and record_lines and record_lines[0].startswith("record: shipped:"),
          f"exit {result.returncode}; {record_lines!r}")

    repository = build_scratch_repository(scratch, "checkout-changed-store-unreachable")
    result = run_grid(repository, stubs, {
        "COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
        RECORD_SHIP_DESTINATION_VARIABLE: "nobody@no-such-host.invalid:/tmp/no-store",
        **END_OF_RUN_COMPARISON_ONLY})
    record_lines = [line for line in result.stdout.splitlines() if line.startswith("record: ")]
    check("a run whose frozen copy moved exits 3 though its record did not arrive either",
          result.returncode == 3 and record_lines and record_lines[0].startswith("record: FAILED:"),
          f"exit {result.returncode}; {record_lines!r}")
    check("a run whose frozen copy moved does not point the reader at the Question 4 answer",
          f"saved: {(record_directory_of(repository) / QUESTION_4_REPORT_NAME).resolve()}"
          in result.stdout.splitlines()
          and "Question 4, What should be code, is answered in" not in result.stdout,
          repr(result.stdout))

    # --- The cells read the frozen copy, never the live document -------------
    # USER-RULED 2026-08-28, "freeze sounds like the right solution", built
    # 2026-09-22. Before it, every cell opened the original, so an edit
    # part-way through a run left some reports describing the old text and
    # some the new. The whole guarantee is this: what the reviewers were
    # handed is a copy nothing outside the record can reach.
    repository = build_scratch_repository(scratch, "checkout-cells-read-the-copy")
    target_log = scratch / "cells-read-the-copy-targets.log"
    result = run_grid(repository, stubs,
                      {"COLD_READ_GRID_TEST_STUB_TARGET_LOG": str(target_log)})
    logged = target_log.read_text(encoding="utf-8").splitlines() if target_log.is_file() else []
    record_directory = record_directory_of(repository)
    frozen = frozen_target_path_in_scratch_repository(repository, record_directory)
    check("every cell was given a path, and there is one per cell, the Question 4 cell's included",
          len(logged) == 8, f"{len(logged)} logged: {logged!r}")
    # Resolved before comparing: on macOS the scratch tree lives under /tmp,
    # which is a symbolic link to /private/tmp, and the grid resolves the
    # cold-read-target before freezing it — so the same file is spelled two
    # ways and a string comparison fails on a run that is correct.
    logged_resolved = {Path(path).resolve() for path in logged}
    check("every cell was given the frozen copy inside the record",
          logged != [] and logged_resolved == {frozen.resolve()},
          f"expected {frozen.resolve()}, logged {sorted(logged_resolved)!r}")
    check("no cell was given the live document",
          (repository / TARGET_RELATIVE_PATH).resolve() not in logged_resolved,
          f"logged {sorted(logged_resolved)!r}")

    # --- A relative --target is the current directory's file ---------------
    # Run with the current directory in another checkout, the cells must be
    # handed that checkout's file, not the one at the same path in the grid's
    # own checkout.
    repository = build_scratch_repository(scratch, "checkout-grid-run-from-elsewhere")
    current_checkout = build_scratch_repository(scratch, "checkout-current-directory")
    current_checkout_text = "# Target\n\nThe current directory's checkout's own line.\n"
    (current_checkout / TARGET_RELATIVE_PATH).write_text(current_checkout_text, encoding="utf-8")
    target_log = scratch / "relative-target-from-elsewhere-targets.log"
    result = run_grid(repository, stubs,
                      {"COLD_READ_GRID_TEST_STUB_TARGET_LOG": str(target_log)},
                      current_directory=current_checkout)
    logged = target_log.read_text(encoding="utf-8").splitlines() if target_log.is_file() else []
    given_texts = {Path(path).read_text(encoding="utf-8") if Path(path).is_file() else None
                   for path in logged}
    check("a relative --target run from another checkout hands every cell that checkout's file, "
          "not the one at the same path in the grid's checkout",
          result.returncode == 0 and len(logged) == 8
          and given_texts == {current_checkout_text},
          f"exit {result.returncode}; {len(logged)} logged; texts {given_texts!r}; "
          f"stderr={result.stderr[-300:]!r}")

    # --- Relative references resolve from the original's directory ----------
    # Only the document is copied into the record, so a link it makes to a
    # sibling -- `../issues/x.md` -- reaches nothing beside the copy. Both
    # reviews of 2026-09-23 blocked on this: the cells lost the context the
    # author linked, while the reference pre-pass, which resolves against the
    # original, marked the same links ok. Each prompt must name the original
    # and its directory as the place relative references resolve from.
    repository = build_scratch_repository(scratch, "checkout-cells-told-the-origin")
    prompt_log = scratch / "cells-told-the-origin-prompts.log"
    result = run_grid(repository, stubs,
                      {"COLD_READ_GRID_TEST_STUB_PROMPT_LOG": str(prompt_log)})
    prompts = ([json.loads(line) for line in prompt_log.read_text(encoding="utf-8").splitlines()]
               if prompt_log.is_file() else [])
    original = (repository / TARGET_RELATIVE_PATH).resolve()
    record_directory = record_directory_of(repository)
    frozen = frozen_target_path_in_scratch_repository(repository, record_directory).resolve()

    def names_path(prompt, path):
        # Either spelling: the grid resolves the target, the scratch path may
        # be reached through a symbolic link.
        return any(str(candidate) in prompt
                   for candidate in {path, Path(os.path.realpath(path))})

    check("every cell's prompt names the original as what the copy was frozen from",
          len(prompts) == 8 and all(
              names_path(prompt, frozen) and names_path(prompt, original)
              and "is a frozen copy of" in prompt for prompt in prompts),
          f"{len(prompts)} prompts; first={prompts[:1]!r}")
    check("every cell's prompt says relative references resolve from the original's directory",
          len(prompts) == 8 and all(
              f"from {original.parent}, the original's directory" in prompt
              for prompt in prompts),
          f"expected directory {original.parent}; first={prompts[:1]!r}")
    root_phrase = f"from the repository root, {repository.resolve()},"
    check("every cell's prompt resolves a path from the repository root before the original's directory",
          len(prompts) == 8 and all(
              root_phrase in prompt
              and prompt.index(root_phrase)
              < prompt.index(f"from {original.parent}, the original's directory")
              for prompt in prompts),
          f"expected root {repository.resolve()}; first={prompts[:1]!r}")

    # --- An edit to the COPY is caught, which is where the risk moved --------
    # The records tree is gitignored, so the cell's own stray-write detector
    # cannot see an edit to the copy: `git status` never mentions it. That is
    # why the run fingerprints the copy as well as the original. The stub
    # forces the read-only mode off first — the mode bit stops an accident,
    # and this case is about the detector behind it.
    repository = build_scratch_repository(scratch, "checkout-copy-edited")
    result = run_grid(repository, stubs,
                      {"COLD_READ_GRID_TEST_STUB_EDIT_GIVEN_TARGET": "1",
                       **END_OF_RUN_COMPARISON_ONLY})
    record_directory = record_directory_of(repository)
    frozen = frozen_target_path_in_scratch_repository(repository, record_directory)
    check("an edit to the frozen copy is reported and the run exits 3",
          result.returncode == 3
          and result.stdout.count("#frozen_copy_changed_during_run") == 1,
          f"exit {result.returncode}; stdout={result.stdout!r}")
    # Resolved before comparing, as the two checks in the case above are: the
    # grid resolves the cold-read-target before freezing it, so on a machine
    # whose temporary directory is reached through a symbolic link the same
    # file is spelled two ways and a correct run fails this check. On a Mac
    # the unresolved spelling happens to be a substring of the resolved one
    # (/private/tmp/x contains /tmp/x), which is why this passed here and
    # failed on ned-box under a symbolic-link TMPDIR.
    check("the line names the copy that changed, not the untouched original",
          str(frozen.resolve()) in result.stdout
          and b"edit to the document it was given" in frozen.read_bytes(),
          repr([line for line in result.stdout.splitlines()
                if line.startswith("#frozen_copy_changed_during_run")]))
    check("the original is untouched while the copy is what moved",
          b"edit to the document it was given"
          not in (repository / TARGET_RELATIVE_PATH).read_bytes())
    # The copy is what the cells read, so a copy that moved leaves exactly the
    # unknown the marker was written for: the edit may have landed before a
    # given cell opened it or after. This is the one case that keeps that
    # sentence, and the case above is the one that must not have it.
    check("a moved copy does leave which text was reviewed unknown",
          "which version any one report reviews is unknown"
          in result.stdout, repr(result.stdout))

    # --- The original and the frozen copy both change ------------------------
    # The original-changed line must not vouch for a copy that moved too.
    both_directory = scratch / "original-and-copy-changed"
    both_directory.mkdir()
    original = both_directory / "document.md"
    original.write_text("launch-time text\n", encoding="utf-8")
    launch_sha256 = hashlib.sha256(original.read_bytes()).hexdigest()
    original.write_text("edited text\n", encoding="utf-8")
    copy = both_directory / "frozen-document.md"
    line = grid_module.original_changed_line(original, copy, launch_sha256, True, launch_sha256)
    check("an original changed beside a moved copy does not say the copy stood",
          line.startswith("#cold_read_target_changed_during_run")
          and "did not change" not in line and "the set stands" not in line
          and str(copy) in line and "#frozen_copy_changed_during_run" in line, repr(line))
    line = grid_module.original_changed_line(original, copy, launch_sha256, False, launch_sha256)
    check("an original changed beside a still copy says the set stands",
          "which did not change, so the set stands" in line, repr(line))
    # A copy whose links were rewritten for the reviewer has a hash of its own.
    copy_sha256 = hashlib.sha256(b"the reviewer's rewritten copy\n").hexdigest()
    line = grid_module.original_changed_line(original, copy, launch_sha256, False, copy_sha256)
    check("the still-copy line names the frozen copy's hash, not the original's",
          f"(sha256 {copy_sha256[:12]})" in line
          and f"(sha256 {launch_sha256[:12]})" not in line, repr(line))

    # --- A Mac link to ned-box's home is rewritten in the frozen copy only ----
    mount_override = grid_module.record_names.MAC_MOUNT_OF_NED_BOX_HOME_OVERRIDE_VARIABLE
    no_mount = {mount_override: str(scratch / "no-mac-mount-here")}
    link_directory = scratch / "mac-link-freeze"
    link_directory.mkdir()
    link_original = link_directory / "document.md"
    link_original.write_text("See [the log](file:///Volumes/nedhome/agents/x/log.md) now.\n", encoding="utf-8")
    link_record = link_directory / "record"
    link_record.mkdir()
    saved_mount_override = os.environ.get(mount_override)
    os.environ.update(no_mount)
    try:
        link_digest = grid_module.freeze_target(link_original, link_record)
    finally:
        if saved_mount_override is None:
            os.environ.pop(mount_override, None)
        else:
            os.environ[mount_override] = saved_mount_override
    link_frozen = grid_module.record_names.frozen_target_path(link_original, link_record)
    check("the frozen copy holds the link as a /home/nedlern/ path",
          link_frozen.is_file()
          and link_frozen.read_text(encoding="utf-8") == "See [the log](/home/nedlern/agents/x/log.md) now.\n",
          repr(link_frozen.read_bytes() if link_frozen.is_file() else None))
    check("the document keeps its link and the digest returned is the document's",
          "file:///Volumes/nedhome/" in link_original.read_text(encoding="utf-8")
          and link_digest == hashlib.sha256(link_original.read_bytes()).hexdigest())

    # A whole run on such a document: the copy differs from the original from
    # the start, and is still, so nothing may call it changed.
    link_repository = build_scratch_repository(scratch, "checkout-mac-link-in-target")
    link_text = "# Target\n\nSee [the log](file:///Volumes/nedhome/agents/x/log.md).\n"
    (link_repository / TARGET_RELATIVE_PATH).write_text(link_text, encoding="utf-8")
    link_result = run_grid(link_repository, stubs, no_mount)
    link_record_directory = record_directory_of(link_repository)
    link_frozen = (frozen_target_path_in_scratch_repository(link_repository, link_record_directory)
                   if link_record_directory is not None else None)
    check("a run on a document with a Mac link lands seven reviews and exits 0",
          link_result.returncode == 0 and len(reviews_saved_lines(link_result)) == 7,
          f"exit {link_result.returncode}; stdout={link_result.stdout!r}")
    check("a still frozen copy whose links were rewritten is not reported as changed",
          "#frozen_copy_changed_during_run" not in link_result.stdout
          and "#cold_read_target_changed_during_run" not in link_result.stdout, repr(link_result.stdout))
    check("the run's frozen copy holds the ned-box path and the document keeps its link",
          link_frozen is not None and link_frozen.is_file()
          and link_frozen.read_text(encoding="utf-8") == link_text.replace(
              "file:///Volumes/nedhome/", "/home/nedlern/")
          and (link_repository / TARGET_RELATIVE_PATH).read_text(encoding="utf-8") == link_text,
          repr(link_frozen.read_text(encoding="utf-8") if link_frozen is not None and link_frozen.is_file() else None))

    # Where the Mac mounts ned-box's home, the reviewer opens the link as written.
    link_repository = build_scratch_repository(scratch, "checkout-mac-link-on-the-mac")
    (link_repository / TARGET_RELATIVE_PATH).write_text(link_text, encoding="utf-8")
    link_result = run_grid(link_repository, stubs, {mount_override: str(scratch)})
    link_record_directory = record_directory_of(link_repository)
    link_frozen = (frozen_target_path_in_scratch_repository(link_repository, link_record_directory)
                   if link_record_directory is not None else None)
    check("where the Mac's mount is a directory, the frozen copy keeps the document's bytes",
          link_result.returncode == 0 and link_frozen is not None and link_frozen.is_file()
          and link_frozen.read_text(encoding="utf-8") == link_text,
          f"exit {link_result.returncode}; stdout={link_result.stdout!r}")

    # --- The third stop in a row ends the attempt ----------------------------
    # The marker detail is printed and written into every report on every stop,
    # so it must leave whether to start a new run to the stop-count line.
    detail_directory = scratch / "frozen-copy-detail"
    detail_directory.mkdir()
    (detail_directory / "report.md").write_text("report\n", encoding="utf-8")
    detail = grid_module.mark_reports_target_changed(
        detail_directory, detail_directory / "frozen-document.md", "a" * 64, "b" * 64)
    check("the frozen-copy detail leaves starting a new run to the stop-count line",
          "new cold-read run" not in detail.lower(), repr(detail))
    spaced = Path("/tmp/read me/record")
    instructions = grid_module.target_changed_instructions(
        spaced, spaced / "target" / "read me.md", Path("/tmp/read me.md"),
        grid_module.WINDOW_SEEN_AT_END)
    diff_command = instructions.split("as in `", 1)[1].split("`", 1)[0]
    check("the closing text's diff command keeps a path with a space as one operand",
          shlex.split(diff_command) == ["diff", "/tmp/read me.md", "/tmp/read me/record/target/read me.md"],
          repr(diff_command))
    line = grid_module.frozen_copy_stop_count_line(3)
    check("the third stop in a row says not to start a new run and to tell the user",
          "do not start a new cold-read run" in line and "Tell the user" in line
          and "Start a new cold-read run" not in line, repr(line))
    line = grid_module.frozen_copy_stop_count_line(2)
    check("the second stop in a row still asks for a new run",
          line.startswith("Start a new cold-read run once") and "stop 2 of 3" in line, repr(line))

    # --- Every file in the set is named for the run ------------------------
    # A report carried out of its directory, or read beside another run's,
    # still says which run wrote it. That prefix is also what lets a cell's
    # recovery search the whole records tree by exact name.
    record_directories = sorted(
        directory for directory in (repository / "cold-read-records").iterdir()
        if directory.is_dir())
    check("the accepted run left exactly one record directory",
          len(record_directories) == 1,
          [directory.name for directory in record_directories])
    record_directory = record_directories[0]
    # The frozen target lives under target/ at its own repository path: it
    # says where the reviewed file lived. Every file the run itself wrote is
    # a bare role name; none carries the record directory's name.
    written_names = sorted(path.name for path in record_directory.iterdir()
                           if path.name != "target")
    check("no file the run wrote carries the record directory's name",
          not any(record_directory.name in name for name in written_names),
          [name for name in written_names if record_directory.name in name])
    # This run's copy moved, so its record also holds the stop marker file.
    check("beside them, the record holds only the frozen target directory and the stop marker",
          sorted(path.name for path in record_directory.iterdir()
                 if not path.name.endswith(".md"))
          == ["frozen-copy-changed-during-run-stop-marker.txt", "target"])
    expected_names = sorted(
        ["cold-read-reference-check.md", "frozen-copy-changed-during-run-stop-marker.txt",
         QUESTION_4_REPORT_NAME]
        + [f"{runtime}-{pass_token}-{tier}.md"
           for runtime in ("claude", "codex")
           for pass_token, tier in (("hunt", "deep"), ("hunt", "second-strongest-model"),
                                    ("terminology", "deep"))]
        + ["agy-hunt-gemini-4-neon-high.md"])
    check("the set holds the seven cells, the Question 4 cell, the reference-integrity pre-pass and the stop marker",
          written_names == expected_names, written_names)

    # --- A path under a dot directory keeps its dot --------------------------
    # The pre-pass trimmed punctuation from both ends of every candidate, so
    # a path under a dot directory lost its leading dot and was reported
    # UNRESOLVED. Every instruction file in this project lives under
    # `.claude/`, so the check was least useful exactly where it mattered
    # most. Found by the 2026-09-11 cold read, which caught the grid calling
    # its own terminology prompt unresolved inside that run's own record.
    repository = build_scratch_repository(scratch, "dot-directory-reference")
    dotted = ".claude/skills/cold-read/prompts/terminology-prompt.md"
    (repository / TARGET_RELATIVE_PATH).write_text(
        f"# Target\n\nThe terminology prompt is `{dotted}`, and here it ends\n"
        f"a sentence: {dotted}.\n", encoding="utf-8")
    run_grid(repository, stubs / "dot-directory-reference")
    record_directory = record_directory_of(repository)
    reference_check = (
        record_directory / "cold-read-reference-check.md"
    ).read_text(encoding="utf-8")
    check("a path under a dot directory resolves with its dot intact",
          f"- ok: `{dotted}`" in reference_check, reference_check)
    check("and nothing in that target is left unresolved",
          "UNRESOLVED" not in reference_check, reference_check)

    # --- A bare file name with more than one dot keeps its whole name --------
    # The bare-name alternative matched only one word before the extension,
    # so `CLAUDE.local.md` was cut to `local.md` and reported UNRESOLVED.
    # User-approved 2026-09-17, backlog-recheck walk item 1, fix 4.
    repository = build_scratch_repository(scratch, "multi-dot-file-name-reference")
    (repository / "CLAUDE.local.md").write_text("# Local\n", encoding="utf-8")
    (repository / "notes.md").write_text("# Notes\n", encoding="utf-8")
    (repository / TARGET_RELATIVE_PATH).write_text(
        "# Target\n\nThe seat's rules are in `CLAUDE.local.md`, and a sentence\n"
        "can end on it: CLAUDE.local.md. A one-dot name still reads: notes.md.\n",
        encoding="utf-8")
    run_grid(repository, stubs / "multi-dot-file-name-reference")
    record_directory = record_directory_of(repository)
    reference_check = (
        record_directory / "cold-read-reference-check.md"
    ).read_text(encoding="utf-8")
    check("a bare file name with two dots resolves with its whole name",
          "- ok: `CLAUDE.local.md`" in reference_check, reference_check)
    check("a bare file name with one dot still resolves",
          "- ok: `notes.md`" in reference_check, reference_check)
    check("and no truncated name is listed",
          "`local.md`" not in reference_check
          and "UNRESOLVED" not in reference_check, reference_check)


    # --- At most three cold-read-full-runs of a document ---------------------
    # A design had six full runs, each drawing about as many findings as the
    # last; the user ruled that a document gets three, then he decides.
    repository = build_scratch_repository(scratch, "full-run-count-first")
    result = run_grid(repository, stubs / "full-run-count-first")
    check("a document's first full run is announced as 1 of 3",
          "cold-read-full-run 1 of 3 for cold-read-grid-test-target.md." in result.stdout
          and result.returncode == 0, f"exit {result.returncode}; stdout={result.stdout!r}")

    repository = build_scratch_repository(scratch, "full-run-count-refused")
    for day in ("2026-09-01", "2026-09-02"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md", "reference-check.md"])
    # A run whose shipping failed is only in the checkout, and counts.
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-03",
                          ["codex-hunt-deep.md"], tree=Path("cold-read-records"))
    # A fast read of the same document, and a full run of a document with the
    # same file name in another directory, do not count.
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-04", ["fast-read.md"])
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-05",
                          ["claude-hunt-deep.md"],
                          frozen_relative="docs/other/cold-read-grid-test-target.md")
    result = run_grid(repository, stubs / "full-run-count-refused")
    check("a fourth full run is refused with exit 2 and the three earlier records named",
          result.returncode == 2 and "refusing cold-read-full-run 4" in result.stderr
          and "cold-read-grid-test-target-2026-09-03" in result.stderr
          and "2026-09-04" not in result.stderr and "2026-09-05" not in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")
    check("the refusal tells the agent what to do on each of the user's answers",
          "--user-ruled-cold-read-full-run-count-restart" in result.stderr
          and "If the user rules to stop" in result.stderr, result.stderr)
    check("a refused run creates no record and launches no reviewer",
          sorted(p.name for p in (repository / "cold-read-records").iterdir())
          == ["cold-read-grid-test-target-2026-09-03"] and "saved:" not in result.stdout,
          f"records {sorted((repository / 'cold-read-records').iterdir())}; stdout={result.stdout!r}")

    flagged = run_grid(repository, stubs / "full-run-count-refused",
                       extra_arguments=["--user-ruled-cold-read-full-run-count-restart"])
    marked_record = record_directory_of(repository)
    check("the user's ruling runs a fourth as 1 of 3 and marks its record",
          flagged.returncode == 0
          and "cold-read-full-run 1 of 3 for" in flagged.stdout
          and marked_record is not None
          and (marked_record / "user-ruled-cold-read-full-run-count-restart-marker.txt").is_file(),
          f"exit {flagged.returncode}; stdout={flagged.stdout!r}; stderr={flagged.stderr!r}")
    result = run_grid(repository, stubs / "full-run-count-refused",
                      {RECORD_CLOCK_OVERRIDE_VARIABLE: "2026-09-17T10:42"})
    check("the marked record starts the count again: the next run is 2 of 3",
          result.returncode == 0 and "cold-read-full-run 2 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A run in which only the agy cell landed saved a report, and counts.
    repository = build_scratch_repository(scratch, "full-run-count-agy-report-only")
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["agy-hunt-gemini-4-neon-high.md", "reference-check.md"])
    result = run_grid(repository, stubs / "full-run-count-agy-report-only")
    check("runs whose only report is the agy cell's count toward the three",
          result.returncode == 2 and "refusing cold-read-full-run 4" in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    # A renamed document keeps the runs it had under its earlier file name.
    repository = build_scratch_repository(scratch, "full-run-count-renamed")
    earlier_relative = "docs/drafts/earlier-name-of-the-target.md"
    subprocess.run(["git", "-C", str(repository), "mv", TARGET_RELATIVE_PATH, earlier_relative],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repository), "commit", "-q", "-m", "rename to the earlier name"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repository), "mv", earlier_relative, TARGET_RELATIVE_PATH],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repository), "commit", "-q", "-m", "rename back"],
                   check=True, capture_output=True)
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"earlier-name-of-the-target-{day}",
                              ["codex-hunt-deep.md"], frozen_relative=earlier_relative)
    result = run_grid(repository, stubs / "full-run-count-renamed")
    check("runs under a document's earlier file name count toward its three",
          result.returncode == 2 and "earlier-name-of-the-target-2026-09-03" in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    # Runs of an earlier change, made before main last took the document, do
    # not count toward the change in hand.
    repository = build_scratch_repository(scratch, "full-run-count-earlier-change")
    subprocess.run(["git", "-C", str(repository), "update-ref", "refs/remotes/origin/main", "HEAD"],
                   check=True, capture_output=True)
    landed_at = int(subprocess.run(
        ["git", "-C", str(repository), "log", "-1", "--format=%ct"],
        check=True, capture_output=True, text=True).stdout)
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md"], written_at=landed_at - 3600)
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-04",
                          ["claude-hunt-deep.md"], written_at=landed_at + 3600)
    result = run_grid(repository, stubs / "full-run-count-earlier-change")
    check("only runs written after main last took the document count",
          result.returncode == 0 and "cold-read-full-run 2 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A fast read of a document whose stem starts claude- saves its
    # sentence-id copy as claude-...-with-sentence-ids.md, a name a grid
    # report also matches; that copy is not a report.
    repository = build_scratch_repository(scratch, "full-run-count-fast-read-claude-stem")
    claude_stem_relative = "docs/drafts/claude-notes.md"
    write_target(repository, claude_stem_relative)
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"claude-notes-{day}",
                              ["fast-read.md", "claude-notes-with-sentence-ids.md"],
                              frozen_relative=claude_stem_relative)
    result = run_grid(repository, stubs / "full-run-count-fast-read-claude-stem",
                      target_relative_path=claude_stem_relative)
    check("a fast read's sentence-id copy of a claude- document does not count as a full run",
          result.returncode == 0 and "cold-read-full-run 1 of 3 for claude-notes.md." in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # The Mac's find has no -printf; listing this checkout's records must not need it.
    repository = build_scratch_repository(scratch, "full-run-count-find-without-printf")
    find_stub_directory = stubs / "full-run-count-find-without-printf"
    find_stub_directory.mkdir(parents=True, exist_ok=True)
    real_find = shutil.which("find")
    (find_stub_directory / "find").write_text(
        "#!/bin/sh\nfor argument in \"$@\"; do\n"
        "  if [ \"$argument\" = -printf ]; then echo 'find: -printf: unknown primary or operator' >&2; exit 1; fi\n"
        f"done\nexec {real_find} \"$@\"\n", encoding="utf-8")
    (find_stub_directory / "find").chmod(0o755)
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md"], tree=Path("cold-read-records"))
    result = run_grid(repository, find_stub_directory)
    check("with a find that has no -printf, the records are still counted and a fourth run refused",
          result.returncode == 2 and "refusing cold-read-full-run 4" in result.stderr,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A git that fails on the document's checkout is not "outside any
    # repository" and not "no origin/main": the run goes ahead uncounted and
    # says why. A stand-in git fails one query run on the document's
    # directory and passes every other call to the real git.
    real_git = shutil.which("git")
    for failing_query, case_slug in (
            (["rev-parse", "--show-toplevel"], "full-run-count-toplevel-git-fails"),
            (["rev-parse", "--verify", "--quiet", "origin/main"],
             "full-run-count-origin-main-git-fails")):
        repository = build_scratch_repository(scratch, case_slug)
        for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
            seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                                  ["claude-hunt-deep.md"])
        git_stub_directory = stubs / case_slug
        git_stub_directory.mkdir(parents=True, exist_ok=True)
        # The program may pass the directory resolved: on the Mac the scratch
        # directory is under /var, a link to /private/var.
        failing_directory = os.path.realpath(repository / Path(TARGET_RELATIVE_PATH).parent)
        (git_stub_directory / "git").write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "arguments = sys.argv[1:]\n"
            "if (arguments[:1] == ['-C'] and len(arguments) > 1\n"
            f"        and os.path.realpath(arguments[1]) == {failing_directory!r}\n"
            f"        and arguments[2:] == {failing_query!r}):\n"
            "    sys.stderr.write('fatal: index file corrupt\\n')\n"
            "    sys.exit(128)\n"
            f"os.execv({real_git!r}, [{real_git!r}, *sys.argv[1:]])\n",
            encoding="utf-8")
        (git_stub_directory / "git").chmod(0o755)
        result = run_grid(repository, git_stub_directory)
        check(f"a failed `git {' '.join(failing_query)}` runs the review uncounted and names git's failure",
              "EARLIER COLD-READ-FULL-RUNS NOT COUNTED" in result.stdout
              and f"git {' '.join(failing_query)} in " in result.stdout
              and "index file corrupt" in result.stdout
              and "refusing cold-read-full-run" not in result.stderr,
              f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A change merged from an nn-topic-branch lands at the merge, not at the
    # topic's commit: runs between the two reviewed that change and do not count.
    repository = build_scratch_repository(scratch, "full-run-count-merged-topic")
    git_in = lambda *arguments, when=None: subprocess.run(
        ["git", "-C", str(repository), *arguments], check=True, capture_output=True,
        env={**os.environ, **({"GIT_COMMITTER_DATE": f"@{when} +0000",
                               "GIT_AUTHOR_DATE": f"@{when} +0000"} if when else {})})
    topic_committed_at = int(time.time()) - 20000
    git_in("checkout", "-q", "-b", "topic")
    (repository / TARGET_RELATIVE_PATH).write_text("# Target\n\nA topic change.\n", encoding="utf-8")
    git_in("commit", "-q", "-am", "topic change", when=topic_committed_at)
    git_in("checkout", "-q", "main")
    git_in("merge", "-q", "--no-ff", "-m", "merge topic", "topic", when=topic_committed_at + 10000)
    git_in("update-ref", "refs/remotes/origin/main", "HEAD")
    for offset, day in ((1000, "2026-09-01"), (2000, "2026-09-02"), (3000, "2026-09-03")):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md"], written_at=topic_committed_at + offset)
    result = run_grid(repository, stubs / "full-run-count-merged-topic")
    check("runs made before the merge that landed the change do not count",
          result.returncode == 0 and "cold-read-full-run 1 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A run on the user's ruling whose every cell failed leaves its marker and
    # no report; the ruling still starts the count again.
    repository = build_scratch_repository(scratch, "full-run-count-marker-without-report")
    now = int(time.time())
    for offset, day in ((7200, "2026-09-01"), (6000, "2026-09-02"), (4800, "2026-09-03")):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md"], written_at=now - offset)
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-04",
                          ["user-ruled-cold-read-full-run-count-restart-marker.txt"],
                          written_at=now - 3600)
    result = run_grid(repository, stubs / "full-run-count-marker-without-report")
    check("a marker in a record with no report still restarts the count",
          result.returncode == 0 and "cold-read-full-run 1 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # Inside design-to-main a writer's cold reads are bounded by the machine's
    # own two rounds: such a run is neither counted nor refused, and its record
    # never counts toward the three outside the machine.
    repository = build_scratch_repository(scratch, "full-run-count-skipped-inside-design-to-main")
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}", ["claude-hunt-deep.md"])
    skipped = run_grid(repository, stubs / "full-run-count-skipped-inside-design-to-main",
                       extra_arguments=["--cold-read-full-run-count-skipped-inside-design-to-main"])
    skipped_record = record_directory_of(repository)
    check("inside design-to-main a fourth run goes ahead and says its count was skipped",
          skipped.returncode == 0
          and "cold-read-full-run count skipped for cold-read-grid-test-target.md: "
              "this run is inside design-to-main." in skipped.stdout
          and "cold-read-full-run 4" not in skipped.stdout + skipped.stderr,
          f"exit {skipped.returncode}; stdout={skipped.stdout!r}; stderr={skipped.stderr!r}")
    check("and its record holds the skip marker",
          skipped_record is not None
          and (skipped_record / "cold-read-full-run-count-skipped-inside-design-to-main-marker.txt").is_file(),
          f"record {skipped_record}")
    result = run_grid(repository, stubs / "full-run-count-skipped-inside-design-to-main",
                      {RECORD_CLOCK_OVERRIDE_VARIABLE: "2026-09-17T10:42"})
    check("a later run outside design-to-main is still refused, naming only the three counted runs",
          result.returncode == 2 and "refusing cold-read-full-run 4" in result.stderr
          and skipped_record.name not in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    repository = build_scratch_repository(scratch, "full-run-count-skip-marker-not-counted")
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-01", ["claude-hunt-deep.md"])
    for day in ("2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md",
                               "cold-read-full-run-count-skipped-inside-design-to-main-marker.txt"])
    result = run_grid(repository, stubs / "full-run-count-skip-marker-not-counted")
    check("records holding the skip marker do not count: one counted run makes this 2 of 3",
          result.returncode == 0 and "cold-read-full-run 2 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A run stopped because its frozen copy moved does not count toward the
    # three, so the new run the stop asks for is never refused as a fourth;
    # three such stops in a row end the attempt instead.
    stop_marker = "frozen-copy-changed-during-run-stop-marker.txt"
    repository = build_scratch_repository(scratch, "full-run-count-stops-not-counted")
    for index, day in enumerate(("2026-09-01", "2026-09-02")):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md"], written_at=1_800_000_000 + index)
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-03",
                          ["claude-hunt-deep.md", stop_marker], written_at=1_800_000_010)
    result = run_grid(repository, stubs / "full-run-count-stops-not-counted")
    check("a record holding the stop marker does not count: two counted runs make this 3 of 3",
          result.returncode == 0 and "cold-read-full-run 3 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    repository = build_scratch_repository(scratch, "full-run-count-three-stops-in-a-row")
    seed_log_store_record(repository, "cold-read-grid-test-target-2026-09-01",
                          ["claude-hunt-deep.md"], written_at=1_800_000_000)
    for index, day in enumerate(("2026-09-02", "2026-09-03", "2026-09-04")):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md", stop_marker],
                              written_at=1_800_000_010 + index)
    result = run_grid(repository, stubs / "full-run-count-three-stops-in-a-row")
    check("after three stops in a row the next run is refused with exit 2 and told to tell the user",
          result.returncode == 2
          and "its last 3 cold-read-full-runs in a row stopped because the frozen copy changed"
          in result.stderr and "Tell the user" in result.stderr
          and "--user-ruled-cold-read-full-run-count-restart" in result.stderr
          and not (repository / "cold-read-records").exists(),
          f"exit {result.returncode}; stderr={result.stderr!r}")
    flagged = run_grid(repository, stubs / "full-run-count-three-stops-in-a-row",
                       extra_arguments=["--user-ruled-cold-read-full-run-count-restart"])
    check("the user's ruling lets a run go ahead after three stops in a row",
          flagged.returncode == 0 and "cold-read-full-run 1 of 3 for" in flagged.stdout,
          f"exit {flagged.returncode}; stdout={flagged.stdout!r}; stderr={flagged.stderr!r}")

    repository = build_scratch_repository(scratch, "full-run-count-stops-broken-by-a-counted-run")
    for index, (day, extra) in enumerate((("2026-09-01", [stop_marker]),
                                          ("2026-09-02", [stop_marker]),
                                          ("2026-09-03", []),
                                          ("2026-09-04", [stop_marker]))):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["claude-hunt-deep.md", *extra], written_at=1_800_000_000 + index)
    result = run_grid(repository, stubs / "full-run-count-stops-broken-by-a-counted-run")
    check("a counted run between stops breaks the row: three stops in all are not three in a row",
          result.returncode == 0 and "cold-read-full-run 2 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    repository = build_scratch_repository(scratch, "full-run-count-both-flags-refused")
    result = run_grid(repository, stubs / "full-run-count-both-flags-refused",
                      extra_arguments=["--cold-read-full-run-count-skipped-inside-design-to-main",
                                       "--user-ruled-cold-read-full-run-count-restart"])
    records_tree = repository / "cold-read-records"
    check("both flags together are refused with exit 2, naming both, and create no record",
          result.returncode == 2
          and "--cold-read-full-run-count-skipped-inside-design-to-main" in result.stderr
          and "--user-ruled-cold-read-full-run-count-restart" in result.stderr
          and (not records_tree.exists() or not any(records_tree.iterdir()))
          and "saved:" not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A document renamed on a branch main has not taken: main last took it
    # under its earlier name, and runs from before that do not count.
    repository = build_scratch_repository(scratch, "full-run-count-renamed-unmerged")
    later_relative = "docs/drafts/later-name-of-the-target.md"
    git_in = lambda *arguments: subprocess.run(
        ["git", "-C", str(repository), *arguments], check=True, capture_output=True)
    git_in("update-ref", "refs/remotes/origin/main", "HEAD")
    landed_at = int(subprocess.run(["git", "-C", str(repository), "log", "-1", "--format=%ct"],
                                   check=True, capture_output=True, text=True).stdout)
    git_in("mv", TARGET_RELATIVE_PATH, later_relative)
    git_in("commit", "-q", "-m", "renamed on the branch")
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}",
                              ["codex-hunt-deep.md"], written_at=landed_at - 3600)
    result = run_grid(repository, stubs / "full-run-count-renamed-unmerged",
                      target_relative_path=later_relative)
    check("runs under the earlier name from before main took it do not count after a rename main lacks",
          result.returncode == 0 and "cold-read-full-run 1 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # An interrupted shipment's staging copy beside its record is not a second run.
    repository = build_scratch_repository(scratch, "full-run-count-staging-copy")
    for name in ("cold-read-grid-test-target-2026-09-01", "cold-read-grid-test-target-2026-09-02",
                 ".ship-staging-cold-read-grid-test-target-2026-09-02-a1b2c3d4e5f6"):
        seed_log_store_record(repository, name, ["claude-hunt-deep.md"])
    result = run_grid(repository, stubs / "full-run-count-staging-copy")
    check("a shipment's staging copy does not count as a run",
          result.returncode == 0 and "cold-read-full-run 3 of 3 for" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # A record directory that cannot be read is reported, not skipped: skipping
    # it would count fewer runs and lift the limit without saying so.
    repository = build_scratch_repository(scratch, "full-run-count-record-unreadable")
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}", ["claude-hunt-deep.md"])
    unreadable_record = repository / SCRATCH_LOG_STORE_RELATIVE / "cold-read-grid-test-target-2026-09-03"
    unreadable_record.chmod(0o000)
    try:
        result = run_grid(repository, stubs / "full-run-count-record-unreadable")
    finally:
        unreadable_record.chmod(0o755)
    check("an unreadable record directory is reported as EARLIER COLD-READ-FULL-RUNS NOT COUNTED",
          result.returncode == 0 and "EARLIER COLD-READ-FULL-RUNS NOT COUNTED:" in result.stdout
          and " of 3 for " not in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # Only the records whose name contains the document's file stem are
    # opened: a record of another document is never read, so even one that
    # cannot be read leaves the count intact.
    repository = build_scratch_repository(scratch, "full-run-count-other-document-record-unread")
    for day in ("2026-09-01", "2026-09-02", "2026-09-03"):
        seed_log_store_record(repository, f"cold-read-grid-test-target-{day}", ["claude-hunt-deep.md"])
    seed_log_store_record(repository, "some-other-document-2026-09-01", ["claude-hunt-deep.md"],
                          frozen_relative="docs/some-other-document.md")
    other_record = repository / SCRATCH_LOG_STORE_RELATIVE / "some-other-document-2026-09-01"
    other_record.chmod(0o000)
    try:
        result = run_grid(repository, stubs / "full-run-count-other-document-record-unread")
    finally:
        other_record.chmod(0o755)
    check("another document's record is not opened when counting, so a fourth run is still refused",
          result.returncode == 2 and "refusing cold-read-full-run 4" in result.stderr,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # The log-store on ned-box is listed over ssh with one find that prunes
    # the other documents' records. A stand-in ssh runs that find here; where
    # this machine's find has no -printf, the stand-in prints each path instead.
    remote_store = scratch / "full-run-count-remote-store"
    for name, frozen in (("cold-read-grid-test-target-2026-09-01", TARGET_RELATIVE_PATH),
                         ("some-other-document-2026-09-01", "docs/some-other-document.md")):
        (remote_store / name / "target" / Path(frozen).parent).mkdir(parents=True, exist_ok=True)
        (remote_store / name / "target" / frozen).write_text("earlier run\n", encoding="utf-8")
        (remote_store / name / "claude-hunt-deep.md").write_text("earlier run\n", encoding="utf-8")
    (remote_store / "some-other-document-2026-09-01").chmod(0o000)
    find_has_printf = subprocess.run(["find", str(remote_store / "cold-read-grid-test-target-2026-09-01"),
                                      "-printf", ""], capture_output=True).returncode == 0
    ssh_stub = stubs / "full-run-count-remote-listing-ssh"
    ssh_stub.write_text(
        "#!/usr/bin/env python3\nimport shlex, subprocess, sys\n"
        "command = shlex.split(sys.argv[-1])\n"
        f"if not {find_has_printf}:\n"
        "    at = command.index('-printf')\n"
        "    command[at:at + 2] = ['-print']\n"
        "sys.exit(subprocess.run(command).returncode)\n", encoding="utf-8")
    ssh_stub.chmod(0o755)
    remote_listing_grid_spec = importlib.util.spec_from_file_location(
        "cold_read_grid_remote_listing", SYSTEM_DIRECTORY / "cold-read-grid.py")
    remote_listing_grid = importlib.util.module_from_spec(remote_listing_grid_spec)
    remote_listing_grid_spec.loader.exec_module(remote_listing_grid)
    remote_listing_grid.record_shipper.SSH_COMMAND = [str(ssh_stub)]
    try:
        remote_lines = remote_listing_grid.record_file_listing(
            "ned-box-stand-in", str(remote_store),
            remote_listing_grid.record_directory_name_parts({TARGET_RELATIVE_PATH}))
    finally:
        (remote_store / "some-other-document-2026-09-01").chmod(0o755)
    listed = sorted(line.split("\t")[0].removeprefix(f"{remote_store}/") for line in remote_lines)
    check("the remote listing holds the document's records and prunes another document's unread",
          listed == ["cold-read-grid-test-target-2026-09-01/claude-hunt-deep.md",
                     f"cold-read-grid-test-target-2026-09-01/target/{TARGET_RELATIVE_PATH}"]
          and (not find_has_printf or all("\t" in line for line in remote_lines)),
          repr(remote_lines))

    # A log-store that cannot be listed does not stop the read, as with
    # shipping, and the run says it went uncounted rather than counting zero.
    repository = build_scratch_repository(scratch, "full-run-count-store-unreadable")
    result = run_grid(repository, stubs / "full-run-count-store-unreadable",
                      {RECORD_SHIP_DESTINATION_VARIABLE: str(scratch / "no-such-log-store")})
    check("an unlistable log-store is reported as EARLIER COLD-READ-FULL-RUNS NOT COUNTED and the read goes ahead",
          result.returncode == 0 and "EARLIER COLD-READ-FULL-RUNS NOT COUNTED:" in result.stdout
          and "no-such-log-store" in result.stdout and " of 3 for " not in result.stdout
          and len(reviews_saved_lines(result)) == 7,
          f"exit {result.returncode}; stdout={result.stdout!r}")

    # A git history that cannot be read is reported the same way: a
    # repository with no commit has a top level but no log.
    repository = build_scratch_repository(scratch, "full-run-count-history-unreadable")
    empty_repository = scratch / "repository-without-commits"
    subprocess.run(["git", "init", "-q", str(empty_repository)], check=True)
    uncommitted_target = empty_repository / "uncommitted-target.md"
    uncommitted_target.write_text("# Target\n", encoding="utf-8")
    result = run_grid(repository, stubs / "full-run-count-history-unreadable",
                      target_relative_path=str(uncommitted_target))
    check("an unreadable git history is reported as EARLIER COLD-READ-FULL-RUNS NOT COUNTED",
          "EARLIER COLD-READ-FULL-RUNS NOT COUNTED:" in result.stdout and "git log --follow" in result.stdout,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    left_running_at_end = processes_running_programs_under(scratch)
    check("no stub, launcher or grid the suite started is still running when it ends",
          left_running_at_end == [], left_running_at_end)
finally:
    # Also on SIGTERM: reviewers started in their own sessions outlive the suite unless stopped here.
    kill_processes_running_programs_under(SCRATCH_ROOT)
    shutil.rmtree(SCRATCH_ROOT, ignore_errors=True)


# The docstring is a reader's map of the run: its cell count must match the
# grid's cells plus the Question 4 cell, and it must name the Question 4 file.
_docstring_grid_spec = importlib.util.spec_from_file_location(
    "cold_read_grid_docstring_under_test", SYSTEM_DIRECTORY / "cold-read-grid.py")
_docstring_grid = importlib.util.module_from_spec(_docstring_grid_spec)
_docstring_grid_spec.loader.exec_module(_docstring_grid)
_number_words = {7: "seven", 8: "eight", 9: "nine"}
_expected_count_word = _number_words.get(len(_docstring_grid.GRID_CELLS) + 1, "")
_expected_pass_count_word = _number_words.get(len(_docstring_grid.GRID_CELLS), "")
_docstring_words = " ".join(_docstring_grid.__doc__.split())
check("the module docstring counts the grid's cells and the Question 4 cell together, and names the Question 4 report file",
      f"One invocation = one review: {_expected_count_word} cold-read-cells launched in parallel"
      in _docstring_words
      and _docstring_grid.COLD_READ_FULL_RUN_WHAT_SHOULD_BE_CODE_QUESTION_ANSWER_REPORT_FILE_NAME
      in _docstring_grid.__doc__,
      f"expected count word {_expected_count_word!r}")
check("the module docstring counts the pass cells the same way where it sets the Question 4 cell apart and in the exit codes",
      f"it is not one of the {_expected_pass_count_word}:" in _docstring_words
      and f"Exit codes: 0 all {_expected_pass_count_word} cold-read-cells of the two passes ran" in _docstring_words
      and f"of their {_expected_pass_count_word} reports are absent" in _docstring_words,
      f"expected pass count word {_expected_pass_count_word!r}")

print()
if failures:
    print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("all cases passed")
