#!/usr/bin/env python3
"""Ask ruling-guide, the guide-agent that keeps the user's user-rulings and his words, or send it a write.

Usage:
  scripts/ruling-guide-ask.py '<what was approved, and the GHI, pull request, task or approval-walk item it concerns>'
  scripts/ruling-guide-ask.py --walk-closed <approval-walk name>
  scripts/ruling-guide-ask.py --approved-note-file <path, or - for stdin>
  ... [--timeout SECONDS] [--log-store DIR] [--agents-directory DIR] [--repository-checkout DIR]
      [--task-list-directory DIR]

This is ruling-guide's code half, from the design docs/issues/2118-ruling-agent-keeps-user-rulings-checks-approval-
walk.md, part 2 of its build order. It is the only program besides the index program that writes to the standing
user-rulings store. On any machine but ned-box it runs ned-box's copy, NED_BOX_PROGRAM_PATH, over
`ssh nedlern@ned-box` with the same arguments, since the store, the transcripts and ruling-guide's session are there.

THE THREE FORMS.
- A question: finds the user's words that give or refuse an approval or a user-ruling. Code runs the index program
  first, so the store holds every message mirrored so far; takes the question's tags by the index program's own
  patterns; asks ruling-guide's prompt for its key phrases (judgment J1); runs the lookup; asks the prompt which of the
  entries found answer the question (judgment J2), FOUND or NOT_FOUND; and prints each entry it names, his words taken
  from the store, never from the prompt's reply.
- --walk-closed <name>: nn-systems/skills/walk-me-through/walk-files-ship.py's send, once a walk's files are in the
  log-store. Code runs the index program, which stores the user-rulings of the shipped walk-minutes,
  <log-store>/walk/<name>-minutes.md, as it stores every walk-minutes file's; finds them by the index program's own
  patterns and keys; and, for each that is standing, has no finished search and is in no unreviewed pair, runs the
  search for stale sentences that section "Agent-instructions a new user-ruling makes stale" of the design gives:
  1. judgment J3: the prompt writes the key phrases a sentence going against the user-ruling would contain, from its
     words and the text of the approval-walk item it answered, read from the shipped walk-document;
  2. code reads the agent-instructions (AGENT_INSTRUCTION_BASENAMES, AGENT_INSTRUCTION_SUFFIXES and the Markdown under
     AGENT_INSTRUCTION_DIRECTORIES on origin/main; each machine's seat-briefs and ~/.claude/CLAUDE.md from the
     transcript mirror's copies), splits each into paragraphs at blank lines, list items, table rows and headings,
     joining a hard-wrapped paragraph's lines, and keeps each paragraph that holds a key phrase, ignoring letter case,
     or lies in a file the user-ruling's tags anchor;
  3. judgment J4: the prompt judges the kept paragraphs, PARAGRAPHS_PER_JUDGING_TURN at a time: STALE with the sentence
     copied word for word, or NOT_STALE;
  4. code drops a sentence that is not, word for word, in its joined paragraph, saying so on stderr; drops one already
     delivered for this user-ruling; writes each one left as a new pending task on agent-instructions-editor's task list
     on ned-box, naming the file by its live path on its machine, the line, the sentence, and the user-ruling's words,
     date and source; and records it delivered, then the search finished.
- --approved-note-file: stores a note he approved as an approval-walk item. The file holds one JSON object:
  {"text": ..., "tags": [...], "triggers": [...], "walk_minutes_path": ..., "walk_minutes_line": N,
   "approved_at_utc": "YYYY-MM-DDTHH:MMZ", "agent_seat": ...}; each trigger is one of NOTE_TRIGGERS. The note is
  stored as a standing approved-note entry with no review date, then the index program runs, so the index file
  holds it.

JUDGMENT. Each judgment is a turn of one resumed `claude -p` session, run by scripts/ghi-guide-ask.py's run_claude on
RULING_GUIDE_MODEL at RULING_GUIDE_EFFORT, whose answer `--json-schema` holds and this program checks again. The
session's id is kept in <log-store>/user-rulings/ruling-guide-session/, which is also the session's working directory.
A session is started afresh when none is stored, or its transcript or the share of its context in use passes
ghi-guide's thresholds; an ask that finds another holding the session's lock runs a session of its own and stores
nothing of it. An answer that is missing, has a state not listed, names an entry or paragraph it was not shown, or
leaves a paragraph unjudged, fails the run.

OUTPUT AND EXIT. A question: exit 0 with a FOUND line and each entry's date, link and words; exit 3 with a NOT_FOUND
line when no entry answers it. --walk-closed: a `delivered:` line per request written to the task list, then one
summary line opening `ruling-guide:`; exit 0. --approved-note-file: a `stored:` line naming the entry; exit 0. Exit 1
when the run failed: a line opening FAILED on stderr says what failed, followed by what to do; for --walk-closed, the
requests delivered before the failure are still printed and recorded, and a rerun searches only the user-rulings with
no finished search. Exit 2 for input this program refuses: a bad argument, or a note that is not as above.
"""

import argparse
import contextlib
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOSITORY_ROOT = HERE.parent


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


index_program = rulings = ghi_guide_ask = task_write = walk_items = git_environment = None


def ned_box_modules_load():
    """Load the modules only ned-box's run uses. The Mac's python3 is older than some of them need, so on the Mac this
    program hops to ned-box before loading them."""
    global index_program, rulings, ghi_guide_ask, task_write, walk_items, git_environment
    if index_program is not None:
        return
    index_program = load_module(
        "standing_user_rulings_index_program",
        HERE / "standing-user-rulings-store-add-from-transcripts-and-walk-minutes-then-index-file-and-anchor-list-for-"
               "hooks-write.py")
    rulings = load_module("standing_user_rulings_edit_and_approval_walk_item_check",
                          HERE / "standing-user-rulings-edit-and-approval-walk-item-check.py")
    ghi_guide_ask = load_module("ghi_guide_ask", HERE / "ghi-guide-ask.py")
    task_write = load_module(
        "agent_seat_task_list_new_pending_task_write__common",
        REPOSITORY_ROOT / "nn-systems" / "general-tools" / "agent_seat_task_list_new_pending_task_write__common.py")
    walk_items = load_module(
        "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common",
        REPOSITORY_ROOT / "nn-systems" / "skills" / "walk-me-through"
        / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py")
    git_environment = load_module(
        "git_redirecting_environment_variables_removal__common",
        REPOSITORY_ROOT / "nn-systems" / "general-tools" / "git_redirecting_environment_variables_removal__common.py")


NED_BOX_HOSTNAME = "ned-box"
NED_BOX_SSH_TARGET = "nedlern@ned-box"
NED_BOX_PROGRAM_PATH = "/home/nedlern/Projects/nedsnodes/scripts/ruling-guide-ask.py"
SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE = "RULING_GUIDE_ASK_SCRIPT_SSH_PROGRAM_PATH_OVERRIDE"
SSH_OPTIONS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=15")
SSH_EXIT_CONNECTION_FAILED = 255
SSH_EXTRA_SECONDS = 120
DEFAULT_LOG_STORE = Path("/home/nedlern/nedsnodes-logs")
DEFAULT_AGENTS_DIRECTORY = Path("/home/nedlern/agents")

RULING_GUIDE_MODEL = os.environ.get("RULING_GUIDE_MODEL", "claude-sonnet-5-5")
RULING_GUIDE_EFFORT = os.environ.get("RULING_GUIDE_EFFORT", "medium")
SESSION_DIRECTORY_NAME = "ruling-guide-session"
SESSION_STATE_FILE_NAME = "ruling-guide-session-state.json"
SESSION_LOCK_FILE_NAME = "ruling-guide-session-state.lock"
SESSION_ID_STATE_KEY = "ruling_guide_session_id"
THIS_PROGRAM = "scripts/ruling-guide-ask.py"

QUESTION_TIMEOUT_SECONDS = 300
WALK_CLOSED_TIMEOUT_SECONDS = 1500
APPROVED_NOTE_TIMEOUT_SECONDS = 300
INDEX_PROGRAM_LOCK_ATTEMPTS = 12
INDEX_PROGRAM_LOCK_WAIT_SECONDS = 10
LOOKUP_ENTRIES_SHOWN_AT_MOST = 40
AGENT_MESSAGE_ANSWERED_SHOWN_CHARACTERS = 1500
KEY_PHRASES_AT_MOST = 8
PARAGRAPHS_PER_JUDGING_TURN = 20

AGENT_INSTRUCTIONS_EDITOR_TASK_LIST = Path.home() / ".claude" / "tasks" / "nedsnodes-agent-instructions-editor-tasks"
# The instruction-file guard protects these basenames and suffixes too; a test keeps the two lists in step.
AGENT_INSTRUCTION_BASENAMES = ("CLAUDE.md", "AGENTS.md")
AGENT_INSTRUCTION_SUFFIXES = ("-prompt.md", "-instructions.md")
AGENT_INSTRUCTION_DIRECTORIES = (".claude/skills/", "nn-systems/skills/")
MIRROR_MACHINES = ("ned-box", "mac")
NOTE_TRIGGERS = ("read", "edit", "approval-walk-item-written")
UTC_MINUTE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\dZ")
ITEM_NUMBER = re.compile(r"\bitems? (\d+(?:\.\d+)*)", re.IGNORECASE)

STATE_FOUND, STATE_NOT_FOUND = "FOUND", "NOT_FOUND"
STATE_STALE, STATE_NOT_STALE = "STALE", "NOT_STALE"
EXIT_OK, EXIT_FAILED, EXIT_REFUSED_INPUT, EXIT_NOT_FOUND = 0, 1, 2, 3

COLD_START_PREAMBLE = (
    "You are ruling-guide, the guide-agent that keeps the user's user-rulings and his own words. A program sends you "
    "one request at a time. Each request holds everything you need, and asks for one JSON answer, whose form the "
    "schema gives. Answer from the request alone. You change nothing: the program does every write and every check.")

KEY_PHRASES_FOR_QUESTION_PROMPT = (
    "An agent asks for the user's words on this:\n\n{question}\n\n"
    "Write from 1 to {at_most} key phrases, each of 1 to 4 words, that his words, or the agent message he was "
    "answering, would contain if they bear on it, such as the name of what was approved. The program looks each one "
    "up as a phrase, ignoring letter case, so a phrase that is too long or too rare finds nothing.")
ENTRIES_ANSWERING_QUESTION_PROMPT = (
    "An agent asks for the user's words on this:\n\n{question}\n\n"
    "These are the user's standing entries the lookup found, newest first. Each gives its id, its date, his words, "
    "and the end of the agent message he was answering, when there was one.\n\n{entries}\n\n"
    "Answer FOUND, with in `entries` the ids of the entries whose words give, refuse or limit what the agent asks "
    "about, newest first; or NOT_FOUND, with `entries` empty, when none does. Read each entry's words together with "
    "the agent message he answered: \"y\" approves what that message asked.")
KEY_PHRASES_FOR_USER_RULING_PROMPT = (
    "A user-ruling of the user's, recorded on {said_at}:\n\n{ruling}\n\n"
    "The approval-walk item it answered:\n\n{item}\n\n"
    "A program will search agent-instructions, such as CLAUDE.md, seat-briefs, skills and -instructions.md and "
    "-prompt.md files, for sentences this user-ruling makes stale: a sentence that tells an agent to do what it rules "
    "out, or leaves out what it requires. Write from 1 to {at_most} key phrases, each of 1 to 4 words, that such a "
    "sentence would contain. The program keeps every paragraph that holds one, ignoring letter case.")
PARAGRAPHS_JUDGE_PROMPT = (
    "A user-ruling of the user's, recorded on {said_at}:\n\n{ruling}\n\n"
    "The approval-walk item it answered:\n\n{item}\n\n"
    "Below are paragraphs of agent-instructions, each with its id and file. For each paragraph, judge whether a "
    "sentence in it tells an agent to do what the user-ruling rules out, or leaves out what it requires. Give one "
    "verdict per paragraph, by its id: STALE, with that sentence copied word for word into `sentence`; or NOT_STALE, "
    "with `sentence` empty. A paragraph that only mentions the subject, or already says what the user-ruling says, "
    "is NOT_STALE.\n\n{paragraphs}")
ITEM_NOT_KNOWN = "(not known: the user-ruling's line names no approval-walk item found in the walk-document)"

KEY_PHRASES_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["phrases"],
    "properties": {"phrases": {"type": "array", "minItems": 1, "maxItems": KEY_PHRASES_AT_MOST,
                               "items": {"type": "string"},
                               "description": "Key phrases, each of 1 to 4 words."}}}
ENTRIES_ANSWERING_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["state", "entries"],
    "properties": {
        "state": {"enum": [STATE_FOUND, STATE_NOT_FOUND],
                  "description": "FOUND when an entry answers the question, else NOT_FOUND."},
        "entries": {"type": "array", "items": {"type": "string"},
                    "description": "For FOUND, the ids, such as entry-12, of the entries that answer it, newest "
                                   "first; for NOT_FOUND, empty."}}}
PARAGRAPH_VERDICTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["verdicts"],
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["paragraph", "state", "sentence"],
        "properties": {
            "paragraph": {"type": "string", "description": "The paragraph's id, such as p3."},
            "state": {"enum": [STATE_STALE, STATE_NOT_STALE],
                      "description": "STALE when a sentence in it goes against the user-ruling, else NOT_STALE."},
            "sentence": {"type": "string",
                         "description": "For STALE, that sentence copied word for word; for NOT_STALE, empty."}}}}}}

FAILED_INSTRUCTIONS = (
    "If the FAILED line says claude is logged out, tell the user it, with its remedy; nothing else here can fix it.\n"
    "If it says ned-box could not be reached, check that ned-box is on and on the LAN.\n"
    "Otherwise run the same command once more; if it fails the same way again, send fleet-restart-at-login, the "
    "agent-seat that owns this program, the FAILED line with SendMessage.")
QUESTION_FAILED_INSTRUCTIONS = (
    "Do not record that the user approved anything because of this ask. Search yourself, as step 7 of the /find-info "
    "skill says, and report this FAILED line as its step 9 says.")
WALK_CLOSED_FAILED_INSTRUCTIONS = (
    "Each request printed above was delivered to agent-instructions-editor and is recorded. Once the cause is fixed, "
    "run this command again: it searches only the user-rulings whose search did not finish.")


class RulingGuideFailed(Exception):
    """A step failed; the message says which and why, in one sentence."""


class RefusedInput(Exception):
    """Input this program refuses; the message says what is wrong."""


def utc_now_text():
    return index_program.utc_now_text()


def running_on_ned_box():
    return socket.gethostname().split(".")[0] == NED_BOX_HOSTNAME


def store_path(log_store):
    return Path(log_store) / index_program.STORE_DIRECTORY_NAME / index_program.STORE_FILE_NAME


# The index program, run first, so a check that can wait sees the store current to the last transcript mirror pass.

def index_program_run(log_store, agents_directory, repository_checkout, sleep=time.sleep):
    """Run the index program, waiting for a run that holds its lock to end, at most INDEX_PROGRAM_LOCK_ATTEMPTS
    times. A run that fails to read some file is reported on stderr by the index program and is no failure here: what
    it could read is stored."""
    for attempt in range(INDEX_PROGRAM_LOCK_ATTEMPTS):
        status = index_program.run(Path(log_store), Path(agents_directory), Path(repository_checkout),
                                   failures_only=True)
        if status != index_program.EXIT_LOCK_HELD:
            break
        if attempt + 1 < INDEX_PROGRAM_LOCK_ATTEMPTS:
            sleep(INDEX_PROGRAM_LOCK_WAIT_SECONDS)
    if status == index_program.EXIT_LOCK_HELD:
        raise RulingGuideFailed(
            f"the index program's lock stayed held for {INDEX_PROGRAM_LOCK_ATTEMPTS} attempts "
            f"{INDEX_PROGRAM_LOCK_WAIT_SECONDS}s apart, so the store could not be brought up to date")
    if status == index_program.EXIT_COULD_NOT_RUN:
        raise RulingGuideFailed("the index program could not run; its FAILED line above says why")


def open_store_for_writing(log_store):
    try:
        store_path(log_store).parent.mkdir(parents=True, exist_ok=True)
        connection = index_program.open_store(store_path(log_store))
    except OSError as error:
        raise RulingGuideFailed(f"the store's directory {store_path(log_store).parent} cannot be made: {error}") \
            from error
    except index_program.CouldNotRun as error:
        raise RulingGuideFailed(error.reason) from error
    connection.execute("PRAGMA busy_timeout = 60000")
    return connection


# ruling-guide's session: the judgment half.

class RulingGuideSession:
    """ruling-guide's resumed `claude -p` session, used for the turns of one run, within one deadline."""

    def __init__(self, log_store, timeout_seconds, model=None, effort=None, projects_root=None,
                 run_claude=None):
        self.directory = Path(log_store) / index_program.STORE_DIRECTORY_NAME / SESSION_DIRECTORY_NAME
        self.deadline = time.monotonic() + timeout_seconds
        self.timeout_seconds = timeout_seconds
        self.model = model or RULING_GUIDE_MODEL
        self.effort = effort or RULING_GUIDE_EFFORT
        self.projects_root = projects_root or Path.home() / ".claude" / "projects"
        self.run_claude = run_claude or ghi_guide_ask.run_claude
        self.session_id = None
        self.locked = False
        self._stack = contextlib.ExitStack()

    def __enter__(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.locked = self._stack.enter_context(
                ghi_guide_ask.state_lock(self.directory / SESSION_LOCK_FILE_NAME))
        except (OSError, ghi_guide_ask.SeatDirectoryUnusable) as error:
            raise RulingGuideFailed(f"ruling-guide's session directory {self.directory} is not usable: {error}") \
                from error
        if self.locked:
            self.session_id = self._stored_session_id()
            if self.session_id and self._too_large(self.session_id):
                self.session_id = None
        return self

    def __exit__(self, *exception):
        self._stack.close()
        return False

    def _state_path(self):
        return self.directory / SESSION_STATE_FILE_NAME

    def _stored_session_id(self):
        try:
            return json.loads(self._state_path().read_text(encoding="utf-8")).get(SESSION_ID_STATE_KEY)
        except (OSError, ValueError, AttributeError):
            return None

    def _too_large(self, session_id):
        size = ghi_guide_ask.transcript_size_bytes(self.directory, session_id, self.projects_root)
        if size is not None and size >= ghi_guide_ask.TRANSCRIPT_SIZE_THRESHOLD_BYTES:
            return True
        path = ghi_guide_ask.transcript_path_for(self.directory, session_id, self.projects_root)
        used = ghi_guide_ask.threshold_hook.context_used_percentage_from_transcript(str(path)) if path else None
        return used is not None and used >= ghi_guide_ask.CONTEXT_USED_PERCENTAGE_THRESHOLD

    def turn(self, prompt, schema):
        """Run one turn; return its structured output, a dict, or raise RulingGuideFailed."""
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise RulingGuideFailed(f"the run's {self.timeout_seconds}s were spent before ruling-guide's next turn")
        if self.session_id is None:
            prompt = COLD_START_PREAMBLE + "\n\n" + prompt
        result, error = self.run_claude(prompt, self.session_id, self.directory, remaining, schema,
                                        model=self.model, effort=self.effort, reincarnation_owner=THIS_PROGRAM)
        if error:
            raise RulingGuideFailed(f"ruling-guide's turn failed: {error}")
        output = result.get("structured_output")
        if not isinstance(output, dict):
            raise RulingGuideFailed("ruling-guide's turn gave no answer in the form its schema holds")
        if result.get("session_id"):
            self.session_id = result["session_id"]
            if self.locked:
                self._save_state()
        return output

    def _save_state(self):
        try:
            partial = self._state_path().with_name(SESSION_STATE_FILE_NAME + ".partial")
            partial.write_text(json.dumps({SESSION_ID_STATE_KEY: self.session_id}) + "\n", encoding="utf-8")
            os.replace(partial, self._state_path())
        except OSError as error:
            raise RulingGuideFailed(f"ruling-guide's session state {self._state_path()} could not be written: "
                                    f"{error}") from error


def key_phrases_checked(output):
    phrases = output.get("phrases")
    if (not isinstance(phrases, list) or not 1 <= len(phrases) <= KEY_PHRASES_AT_MOST
            or not all(isinstance(phrase, str) and phrase.strip() for phrase in phrases)):
        raise RulingGuideFailed(f"ruling-guide's key phrases are not 1 to {KEY_PHRASES_AT_MOST} non-empty texts: "
                                f"{json.dumps(output, ensure_ascii=False)[:300]}")
    return list(dict.fromkeys(phrase.strip() for phrase in phrases))


# A question.

def entry_shown_to_prompt(entry):
    answered = (entry.get("agent_message_answered") or "")[-AGENT_MESSAGE_ANSWERED_SHOWN_CHARACTERS:]
    lines = [f"[{entry['id']}] {entry['said_at_utc']}", f"His words: {entry['text']}"]
    if answered:
        lines.append(f"The agent message he answered ended: {answered}")
    return "\n".join(lines)


def entries_answering_checked(output, offered_ids):
    state, ids = output.get("state"), output.get("entries")
    if state not in (STATE_FOUND, STATE_NOT_FOUND) or not isinstance(ids, list):
        raise RulingGuideFailed(f"ruling-guide's answer has no state FOUND or NOT_FOUND with a list of entries: "
                                f"{json.dumps(output, ensure_ascii=False)[:300]}")
    unknown = [entry_id for entry_id in ids if entry_id not in offered_ids]
    if unknown:
        raise RulingGuideFailed(f"ruling-guide named entries it was not shown: {', '.join(map(str, unknown))}")
    if (state == STATE_FOUND) != bool(ids):
        raise RulingGuideFailed(f"ruling-guide answered {state} with {len(ids)} entries")
    return state, list(dict.fromkeys(ids))


def question_ask(question, log_store, agents_directory, repository_checkout, session):
    """Return (exit code, stdout text) for a question."""
    index_program_run(log_store, agents_directory, repository_checkout)
    try:
        repository = index_program.Repository(repository_checkout)
    except index_program.CouldNotRun as error:
        raise RulingGuideFailed(error.reason) from error
    known_seats = index_program.known_agent_seats(
        Path(agents_directory), Path(log_store) / index_program.MIRROR_DIRECTORY_NAME)
    tags = sorted(index_program.tags_named_in(question, repository, None, known_seats, files_are_tags=True))
    with session:
        phrases = key_phrases_checked(session.turn(
            KEY_PHRASES_FOR_QUESTION_PROMPT.format(question=question, at_most=KEY_PHRASES_AT_MOST),
            KEY_PHRASES_SCHEMA))
        try:
            connection = rulings.open_store_read_only(store_path(log_store), log_store)
            try:
                found = rulings.lookup(connection, tags, phrases, repository.path_now)
            finally:
                connection.close()
        except rulings.CouldNotRun as error:
            raise RulingGuideFailed(error.reason) from error
        except index_program.sqlite3.Error as error:
            raise RulingGuideFailed(f"the store {store_path(log_store)} cannot be read: {error}") from error
        matched, entries = len(found), found[:LOOKUP_ENTRIES_SHOWN_AT_MOST]
        looked_up = f"tags looked up: {', '.join(tags) or 'none'}; key phrases: {', '.join(phrases)}"
        if not entries:
            return EXIT_NOT_FOUND, f"NOT_FOUND: no standing entry of the store matched ({looked_up})."
        by_id = {entry["id"]: entry for entry in entries}
        state, ids = entries_answering_checked(session.turn(
            ENTRIES_ANSWERING_QUESTION_PROMPT.format(
                question=question, entries="\n\n".join(entry_shown_to_prompt(entry) for entry in entries)),
            ENTRIES_ANSWERING_SCHEMA), set(by_id))
    if state == STATE_NOT_FOUND:
        return EXIT_NOT_FOUND, (f"NOT_FOUND: ruling-guide judged that none of the {len(entries)} newest of the "
                                f"{matched} entries the lookup found answers it ({looked_up}).")
    lines = [f"FOUND: {len(ids)} of the {len(entries)} newest of the {matched} entries the lookup found answer it "
             f"({looked_up}). Quote his words as printed here, "
             "with their date and link."]
    for entry_id in ids:
        entry = by_id[entry_id]
        lines += ["", f"{entry_id}, {entry['said_at_utc']}, {entry['link']}", f"  his words: {entry['text']}"]
    return EXIT_OK, "\n".join(lines)


# The search for stale sentences.

def is_agent_instruction_path(path):
    name = path.rsplit("/", 1)[-1]
    return (name in AGENT_INSTRUCTION_BASENAMES or name.endswith(AGENT_INSTRUCTION_SUFFIXES)
            or (name.endswith(".md") and path.startswith(AGENT_INSTRUCTION_DIRECTORIES)))


def git_output(checkout, arguments, stdin=None):
    completed = subprocess.run(["git", "-C", str(checkout), *arguments], input=stdin, capture_output=True,
                               check=False, env=git_environment.environment_without_git_redirecting_variables())
    if completed.returncode:
        raise RulingGuideFailed(f"git {' '.join(arguments)} in {checkout} failed: "
                                f"{completed.stderr.decode(errors='replace').strip()}")
    return completed.stdout


def agent_instruction_files(repository_checkout, mirror_directory):
    """Return [(machine, live path, repository path or None, text)]: the agent-instructions on origin/main, then
    each machine's seat-briefs and ~/.claude/CLAUDE.md from the transcript mirror's copies."""
    paths = [path for path in git_output(repository_checkout, ["ls-tree", "-r", "--name-only", "origin/main"])
             .decode().splitlines() if is_agent_instruction_path(path)]
    files = []
    if paths:
        batch = git_output(repository_checkout, ["cat-file", "--batch"],
                           stdin="".join(f"origin/main:{path}\n" for path in paths).encode())
        position = 0
        for path in paths:
            header_end = batch.index(b"\n", position)
            size = int(batch[position:header_end].split()[2])
            files.append(("origin/main", path, path,
                          batch[header_end + 1:header_end + 1 + size].decode("utf-8", errors="replace")))
            position = header_end + 1 + size + 1
    for machine in MIRROR_MACHINES:
        machine_directory = Path(mirror_directory) / machine
        for seat_brief in sorted(machine_directory.glob("seat-briefs/*/CLAUDE.local.md")):
            files.append((machine, f"~/agents/{seat_brief.parent.name}/CLAUDE.local.md", None,
                          seat_brief.read_text(encoding="utf-8", errors="replace")))
        user_instructions = machine_directory / "CLAUDE.md"
        if user_instructions.is_file():
            files.append((machine, "~/.claude/CLAUDE.md", None,
                          user_instructions.read_text(encoding="utf-8", errors="replace")))
    return files


PARAGRAPH_OPENING_LINE = re.compile(r"\s*(?:[-*+]|\d+[.)])\s|\s*\||\s*#|\s*```")
SINGLE_LINE_PARAGRAPH = re.compile(r"\s*\||\s*#|\s*```")


def paragraphs_of(text):
    """Return [(first line number, [(line number, stripped line), ...])]: one per paragraph, a list item, a table
    row or a heading starting a new one, so a hard-wrapped paragraph's lines stay together."""
    paragraphs, current = [], []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append(current)
            current = []
            continue
        if PARAGRAPH_OPENING_LINE.match(line):
            if current:
                paragraphs.append(current)
            current = [(number, stripped)]
            if SINGLE_LINE_PARAGRAPH.match(line):
                paragraphs.append(current)
                current = []
            continue
        current.append((number, stripped))
    if current:
        paragraphs.append(current)
    return paragraphs


def joined(paragraph_lines):
    return " ".join(stripped for _, stripped in paragraph_lines)


def words_only(text):
    return " ".join(text.split())


def line_of_sentence(paragraph_lines, sentence):
    """The line the sentence starts on, or the paragraph's first line when it cannot be placed."""
    text, starts = "", []
    for number, stripped in paragraph_lines:
        starts.append((len(text), number))
        text += stripped + " "
    position = words_only(text).find(words_only(sentence))
    found = paragraph_lines[0][0]
    for start, number in starts:
        if start <= position:
            found = number
    return found


def kept_paragraphs(files, phrases, anchors):
    """Return [(machine, live path, paragraph lines)] for each paragraph holding a key phrase, ignoring letter case,
    or lying in a repository file an anchor names."""
    lowered = [phrase.lower() for phrase in phrases]
    kept = []
    for machine, live_path, repository_path, text in files:
        anchored = repository_path is not None and any(anchor in "/" + repository_path for anchor in anchors)
        for paragraph_lines in paragraphs_of(text):
            joined_lower = joined(paragraph_lines).lower()
            if anchored or any(phrase in joined_lower for phrase in lowered):
                kept.append((machine, live_path, paragraph_lines))
    return kept


def paragraph_verdicts_checked(output, offered_ids):
    verdicts = output.get("verdicts")
    if not isinstance(verdicts, list):
        raise RulingGuideFailed(f"ruling-guide's verdicts are not a list: "
                                f"{json.dumps(output, ensure_ascii=False)[:300]}")
    by_id = {}
    for verdict in verdicts:
        if not isinstance(verdict, dict) or verdict.get("state") not in (STATE_STALE, STATE_NOT_STALE):
            raise RulingGuideFailed(f"ruling-guide gave a verdict whose state is neither STALE nor NOT_STALE: "
                                    f"{json.dumps(verdict, ensure_ascii=False)[:300]}")
        paragraph = verdict.get("paragraph")
        if paragraph not in offered_ids:
            raise RulingGuideFailed(f"ruling-guide judged a paragraph it was not shown: {paragraph}")
        if paragraph in by_id:
            raise RulingGuideFailed(f"ruling-guide judged paragraph {paragraph} twice")
        if verdict["state"] == STATE_STALE and not str(verdict.get("sentence") or "").strip():
            raise RulingGuideFailed(f"ruling-guide judged paragraph {paragraph} STALE without copying its sentence")
        by_id[paragraph] = verdict
    unjudged = [paragraph for paragraph in offered_ids if paragraph not in by_id]
    if unjudged:
        raise RulingGuideFailed(f"ruling-guide left paragraphs unjudged: {', '.join(unjudged)}")
    return by_id


def request_task_subject_and_description(request, entry, walk_name, walk_seat):
    where = ("in the repository, as it is on origin/main" if request["machine"] == "origin/main"
             else f"on {request['machine']}")
    subject = f"Stale sentence from ruling-guide: {request['live_path']} line {request['line']}"
    description = "\n".join([
        "ruling-guide's search for stale sentences found a sentence of agent-instructions that may go against a "
        f"user-ruling, at the close of approval-walk {walk_name}"
        + (f", run by agent-seat {walk_seat}." if walk_seat else "."),
        "",
        f"File: {request['live_path']}, {where}",
        f"Line: {request['line']}",
        f"Sentence: {request['sentence']}",
        f"User-ruling, {entry['said_at_utc']}: {entry['text']}",
        f"Its source: {entry['link']}",
        f"The paragraph's sha256 when found, its lines joined by single spaces: {request['paragraph_sha256']}",
        "",
        "Handle it as section \"Agent-instructions a new user-ruling makes stale\" of "
        "docs/issues/2118-ruling-agent-keeps-user-rulings-checks-approval-walk.md says"
        + (f", and tell {walk_seat} the outcome with SendMessage." if walk_seat else "."),
    ])
    return subject, description


def stale_agent_instructions_sentence_search_for_one_user_ruling(connection, session, entry, item_text, files, anchors, deliver):
    """Run the search for one standing user-ruling; return the number of requests delivered. deliver(request)
    writes one request and returns where it went, as (task list, task id)."""
    said_at, ruling = entry["said_at_utc"], entry["text"]
    phrases = key_phrases_checked(session.turn(KEY_PHRASES_FOR_USER_RULING_PROMPT.format(
        said_at=said_at, ruling=ruling, item=item_text or ITEM_NOT_KNOWN, at_most=KEY_PHRASES_AT_MOST),
        KEY_PHRASES_SCHEMA))
    kept = kept_paragraphs(files, phrases, anchors)
    delivered = 0
    for start in range(0, len(kept), PARAGRAPHS_PER_JUDGING_TURN):
        chunk = {f"p{start + offset + 1}": paragraph for offset, paragraph
                 in enumerate(kept[start:start + PARAGRAPHS_PER_JUDGING_TURN])}
        shown = "\n\n".join(f"[{paragraph_id}] {live_path} ({machine})\n{joined(lines)}"
                            for paragraph_id, (machine, live_path, lines) in chunk.items())
        verdicts = paragraph_verdicts_checked(session.turn(PARAGRAPHS_JUDGE_PROMPT.format(
            said_at=said_at, ruling=ruling, item=item_text or ITEM_NOT_KNOWN, paragraphs=shown),
            PARAGRAPH_VERDICTS_SCHEMA), list(chunk))
        for paragraph_id, verdict in verdicts.items():
            if verdict["state"] != STATE_STALE:
                continue
            machine, live_path, lines = chunk[paragraph_id]
            sentence = verdict["sentence"].strip()
            if words_only(sentence) not in words_only(joined(lines)):
                print(f"ruling-guide: dropped a sentence ruling-guide judged stale for entry-{entry['entry_id']}, "
                      f"because it is not word for word in its paragraph of {live_path} ({machine}): {sentence}",
                      file=sys.stderr)
                continue
            if rulings.stale_agent_instructions_sentence_edit_request_task_already_written_check(connection, entry["entry_id"], machine, live_path,
                                                                sentence):
                continue
            request = {"entry_id": entry["entry_id"], "machine": machine, "live_path": live_path,
                       "line": line_of_sentence(lines, sentence), "sentence": sentence,
                       "paragraph_sha256": hashlib.sha256(joined(lines).encode()).hexdigest()}
            with connection:
                task_list, task_id = deliver(request)
                rulings.stale_agent_instructions_sentence_edit_request_task_written_row_write(connection, request, task_list, task_id)
            print(f"delivered: task #{task_id} on agent-instructions-editor's task list, {request['live_path']} "
                  f"({machine}) line {request['line']}, for entry-{entry['entry_id']}", flush=True)
            delivered += 1
    with connection:
        rulings.stale_agent_instructions_sentence_search_finished_row_write(connection, entry["entry_id"], phrases, len(kept), delivered,
                                                      session.model)
    return delivered


def latest_shipped_walk_document(walk_directory, name):
    revised = []
    for path in walk_directory.glob(f"{name}-revised-*.md"):
        number = path.name[len(name) + len("-revised-"):-len(".md")]
        if number.isdigit() and not number.startswith("0"):
            revised.append((int(number), path))
    return max(revised)[1] if revised else walk_directory / f"{name}.md"


def item_text_from_walk_document(document, line):
    """The text of the approval-walk item an answer line names, as the user was shown it, or None."""
    match = index_program.ANSWER_LINE_WITH_TIME.match(line)
    number_match = ITEM_NUMBER.match(match.group("item")) if match else None
    if not number_match:
        return None
    parser = walk_items.markdown_parser()
    text, units = walk_items.walk_document_text_and_item_units_read(document, parser)
    if text is None:
        return None
    number = number_match.group(1)
    for unit in units:
        if number in [str(each) for each in unit[0]]:
            return walk_items.approval_walk_item_text_as_shown_to_user(text, parser, units, unit, unit[0][
                [str(each) for each in unit[0]].index(number)])
    return None


def deliver_to_task_list(task_list, entry_by_id, walk_name, walk_seat):
    def deliver(request):
        subject, description = request_task_subject_and_description(
            request, entry_by_id[request["entry_id"]], walk_name, walk_seat)
        try:
            task_id = task_write.agent_seat_task_list_new_pending_task_write(
                task_list, subject, description,
                metadata={"ruling_guide_stale_sentence_request": {
                    "entry_id": request["entry_id"], "machine": request["machine"],
                    "live_path": request["live_path"], "line": request["line"], "approval_walk": walk_name}})
        except OSError as error:
            raise RulingGuideFailed(f"the request could not be written to agent-instructions-editor's task list "
                                    f"{task_list}: {error}") from error
        return task_list, task_id
    return deliver


def walk_closed(name, log_store, agents_directory, repository_checkout, task_list, session):
    """Store an approval-walk's user-rulings and run the search for each; return (exit code, summary line)."""
    walk_directory = Path(log_store) / index_program.SHIPPED_WALK_DIRECTORY_NAME
    minutes = walk_directory / f"{name}-minutes.md"
    if not minutes.is_file():
        raise RulingGuideFailed(f"the approval-walk's walk-minutes {minutes} are not in the log-store; ship them "
                                f"with nn-systems/skills/walk-me-through/walk-files-ship.py first")
    index_program_run(log_store, agents_directory, repository_checkout)
    try:
        repository = index_program.Repository(repository_checkout)
    except index_program.CouldNotRun as error:
        raise RulingGuideFailed(error.reason) from error
    connection = open_store_for_writing(log_store)
    try:
        lines = [line.strip() for line in minutes.read_text(encoding="utf-8", errors="replace").splitlines()]
        keyed = [(index_program.duplicate_key(index_program.KIND_WALK_MINUTES_USER_RULING, minutes.name, line), line)
                 for line in lines if index_program.walk_minutes_said_at(line) is not None]
        entry_by_id, line_by_id, missing = {}, {}, []
        for key, line in keyed:
            row = connection.execute(
                "SELECT entry_id, state, said_at_utc, text, source_path, source_line FROM entries "
                "WHERE duplicate_key = ?", (key,)).fetchone()
            if row is None:
                missing.append(line)
                continue
            entry_id, state, said_at, text, source_path, source_line = row
            entry_by_id[entry_id] = {"entry_id": entry_id, "state": state, "said_at_utc": said_at, "text": text,
                                     "link": index_program.link_to(source_path, source_line)}
            line_by_id[entry_id] = line
        if missing:
            raise RulingGuideFailed(f"{len(missing)} user-ruling lines of {minutes} are not in the store after the "
                                    f"index program ran, the first: {missing[0]}")
        standing = [entry_id for entry_id, entry in entry_by_id.items()
                    if entry["state"] == index_program.STATE_STANDING]
        skipped = (rulings.entry_ids_with_finished_search_for_stale_agent_instructions_sentences(connection, standing)
                   | rulings.entry_ids_in_an_unreviewed_pair(connection, standing)) if standing else set()
        to_search = [entry_id for entry_id in standing if entry_id not in skipped]
        delivered = 0
        if to_search:
            known_seats = index_program.known_agent_seats(
                Path(agents_directory), Path(log_store) / index_program.MIRROR_DIRECTORY_NAME)
            walk_seat = index_program.walk_minutes_seat(minutes, known_seats)
            files = agent_instruction_files(repository_checkout,
                                            Path(log_store) / index_program.MIRROR_DIRECTORY_NAME)
            document = latest_shipped_walk_document(walk_directory, name)
            deliver = deliver_to_task_list(task_list, entry_by_id, name, walk_seat)
            with session:
                for entry_id in to_search:
                    tags = {repository.path_now(tag) for (tag,) in connection.execute(
                        "SELECT tag FROM entry_tags WHERE entry_id = ?", (entry_id,))}
                    delivered += stale_agent_instructions_sentence_search_for_one_user_ruling(
                        connection, session, entry_by_id[entry_id],
                        item_text_from_walk_document(document, line_by_id[entry_id]), files,
                        index_program.anchors_of(tags, repository), deliver)
    except index_program.sqlite3.Error as error:
        raise RulingGuideFailed(f"the store {store_path(log_store)} could not be read or written: {error}") from error
    except OSError as error:
        raise RulingGuideFailed(f"a file could not be read: {error}") from error
    finally:
        connection.close()
    return EXIT_OK, (f"ruling-guide: approval-walk {name} has {len(entry_by_id)} user-rulings in the store, "
                     f"{len(standing)} standing; searched {len(to_search)} for stale sentences, the others' "
                     f"searches having finished before or waiting on a pair he has not ruled on; delivered "
                     f"{delivered} requests to agent-instructions-editor's task list")


# A note he approved.

def approved_note_checked(text):
    try:
        note = json.loads(text)
    except ValueError as error:
        raise RefusedInput(f"the note is not JSON: {error}") from error
    expected = {"text": str, "tags": list, "triggers": list, "walk_minutes_path": str, "walk_minutes_line": int,
                "approved_at_utc": str, "agent_seat": str}
    if not isinstance(note, dict) or set(note) != set(expected):
        raise RefusedInput(f"the note must be one JSON object with exactly the fields {', '.join(expected)}")
    wrong = [field for field, kind in expected.items()
             if not isinstance(note[field], kind) or isinstance(note[field], bool)]
    if wrong:
        raise RefusedInput(f"these fields of the note have the wrong type: {', '.join(wrong)}")
    if not note["text"].strip() or not note["agent_seat"].strip():
        raise RefusedInput("the note's text and agent_seat must not be empty")
    if not note["tags"] or not all(isinstance(tag, str) and tag.strip() for tag in note["tags"]):
        raise RefusedInput("the note's tags must be a non-empty list of non-empty texts")
    if not note["triggers"] or not set(note["triggers"]) <= set(NOTE_TRIGGERS) or not all(
            isinstance(trigger, str) for trigger in note["triggers"]):
        raise RefusedInput(f"the note's triggers must be a non-empty list of {', '.join(NOTE_TRIGGERS)}")
    if note["walk_minutes_line"] < 1 or not UTC_MINUTE.fullmatch(note["approved_at_utc"]):
        raise RefusedInput("walk_minutes_line must be 1 or more, and approved_at_utc a UTC time such as "
                           "2026-12-02T05:39Z")
    return note


def approved_note_store(note, log_store, agents_directory, repository_checkout):
    connection = open_store_for_writing(log_store)
    try:
        with connection:
            entry_id = rulings.approved_note_add_to_standing_user_rulings_store(connection, note)
    except index_program.sqlite3.Error as error:
        raise RulingGuideFailed(f"the note could not be written to the store {store_path(log_store)}: {error}") \
            from error
    finally:
        connection.close()
    index_program_run(log_store, agents_directory, repository_checkout)
    return EXIT_OK, f"stored: entry-{entry_id}, a standing approved-note, in {store_path(log_store)}"


# Running on ned-box.

def run_on_ned_box_over_ssh(argv, stdin_text, timeout_seconds):
    ssh = os.environ.get(SSH_PROGRAM_OVERRIDE_ENVIRONMENT_VARIABLE) or "ssh"
    remote = " ".join(shlex.quote(part) for part in ["python3", NED_BOX_PROGRAM_PATH, *argv])
    try:
        completed = subprocess.run([ssh, *SSH_OPTIONS, NED_BOX_SSH_TARGET, remote], input=stdin_text or "",
                                   capture_output=True, text=True, check=False,
                                   timeout=timeout_seconds + SSH_EXTRA_SECONDS)
    except subprocess.TimeoutExpired:
        raise RulingGuideFailed(f"the ssh call to {NED_BOX_SSH_TARGET} did not finish within "
                                f"{timeout_seconds + SSH_EXTRA_SECONDS}s and was stopped") from None
    except OSError as error:
        raise RulingGuideFailed(f"ssh could not be started: {error}") from error
    if completed.returncode == SSH_EXIT_CONNECTION_FAILED:
        raise RulingGuideFailed(f"ned-box could not be reached (ssh exited {SSH_EXIT_CONNECTION_FAILED}): "
                                f"{completed.stderr.strip() or 'ssh said nothing'}")
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    return completed.returncode


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--walk-closed", metavar="NAME")
    parser.add_argument("--approved-note-file", metavar="PATH")
    parser.add_argument("--timeout", type=int, default=None)
    parser.add_argument("--log-store", type=Path, default=DEFAULT_LOG_STORE)
    parser.add_argument("--agents-directory", type=Path, default=DEFAULT_AGENTS_DIRECTORY)
    parser.add_argument("--repository-checkout", type=Path, default=REPOSITORY_ROOT)
    parser.add_argument("--task-list-directory", type=Path, default=AGENT_INSTRUCTIONS_EDITOR_TASK_LIST)
    arguments = parser.parse_args(argv)
    forms = [form for form in (arguments.question, arguments.walk_closed, arguments.approved_note_file)
             if form is not None]
    if len(forms) != 1:
        parser.error("give exactly one of: a question, --walk-closed NAME, --approved-note-file PATH")
    if arguments.question is not None and not arguments.question.strip():
        parser.error("the question is empty")
    if arguments.walk_closed is not None and (not arguments.walk_closed or "/" in arguments.walk_closed):
        parser.error("--walk-closed takes an approval-walk's name, not a path")
    timeout = arguments.timeout or (WALK_CLOSED_TIMEOUT_SECONDS if arguments.walk_closed
                                    else APPROVED_NOTE_TIMEOUT_SECONDS if arguments.approved_note_file
                                    else QUESTION_TIMEOUT_SECONDS)
    failed_instructions = (WALK_CLOSED_FAILED_INSTRUCTIONS if arguments.walk_closed
                           else QUESTION_FAILED_INSTRUCTIONS if arguments.question is not None else "")
    try:
        note_text = None
        if arguments.approved_note_file is not None:
            try:
                note_text = (sys.stdin.read() if arguments.approved_note_file == "-"
                             else Path(arguments.approved_note_file).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError) as error:
                raise RefusedInput(f"the note file could not be read: {error}") from error
            note = approved_note_checked(note_text)
        if not running_on_ned_box():
            if note_text is not None:
                argv = [part for part in argv if part != arguments.approved_note_file]
                argv[argv.index("--approved-note-file") + 1:argv.index("--approved-note-file") + 1] = ["-"]
            return run_on_ned_box_over_ssh(argv, note_text, timeout)
        ned_box_modules_load()
        session = RulingGuideSession(arguments.log_store, timeout)
        if arguments.question is not None:
            status, text = question_ask(arguments.question, arguments.log_store, arguments.agents_directory,
                                        arguments.repository_checkout, session)
        elif arguments.walk_closed is not None:
            status, text = walk_closed(arguments.walk_closed, arguments.log_store, arguments.agents_directory,
                                       arguments.repository_checkout, arguments.task_list_directory, session)
        else:
            status, text = approved_note_store(note, arguments.log_store, arguments.agents_directory,
                                               arguments.repository_checkout)
        print(text)
        return status
    except RefusedInput as error:
        print(f"REFUSED: ruling-guide-ask stored nothing: {error}. Correct it and run the command again.",
              file=sys.stderr)
        return EXIT_REFUSED_INPUT
    except RulingGuideFailed as error:
        print(f"FAILED: ruling-guide-ask: {error}", file=sys.stderr)
        print("\n".join(line for line in (failed_instructions, FAILED_INSTRUCTIONS) if line), file=sys.stderr)
        return EXIT_FAILED


if running_on_ned_box():
    ned_box_modules_load()

if __name__ == "__main__":
    sys.exit(main())
