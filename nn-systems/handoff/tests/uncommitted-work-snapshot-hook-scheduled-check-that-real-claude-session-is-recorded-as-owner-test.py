#!/usr/bin/env python3
"""Tests for nn-systems/handoff/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner.py.

Each case runs the check with --claude-program naming a fake claude, a Python
script that does what one outcome of a real session would do, and with
--record-directory in a scratch directory, so no case starts a real claude or
writes to the log-store. In the passing case the fake writes the file and runs
the hook command the scratch clone's settings register, as claude does after a
Bash call; to be the claude process the hook looks for, the fake first replaces
itself with a copy of this Python interpreter named claude. In the failing
cases the fake writes the work-snapshot itself, through the scratch clone's
copy of the module, with whatever owner, file or transcript the case needs.

Run: python3 nn-systems/handoff/tests/uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-test.py
"""

import _thread
import contextlib
import importlib.util
import io
import json
import os
import signal
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SYSTEM_DIRECTORY = Path(__file__).resolve().parent.parent
REPOSITORY_ROOT = SYSTEM_DIRECTORY.parent.parent
CHECK = SYSTEM_DIRECTORY / "uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner.py"

_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    REPOSITORY_ROOT / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_fixture = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(_fixture)
_fixture.remove_git_redirecting_environment_variables_from_this_process()

SCRATCH = Path(tempfile.mkdtemp(prefix="scheduled-check-that-real-claude-session-is-recorded-as-owner-test-"))
GLOBAL_CONFIG = SCRATCH / "gitconfig"
GLOBAL_CONFIG.write_text("[init]\n\tdefaultBranch = main\n")
os.environ.update(GIT_CONFIG_GLOBAL=str(GLOBAL_CONFIG), GIT_CONFIG_NOSYSTEM="1")

FAKE_CLAUDE = SCRATCH / "fake-claude.py"
FAKE_CLAUDE.write_text(r'''#!/usr/bin/env python3
import importlib.util, json, os, subprocess, sys, time
from pathlib import Path
def write_whole(path, text):
    # A reader that sees the file must also see its text.
    Path(path + ".partial").write_text(text)
    os.replace(path + ".partial", path)
mode = os.environ["FAKE_CLAUDE_MODE"]
session = "11111111-2222-3333-4444-555555555555"
if mode == "hook" and "FAKE_CLAUDE_RUNNING_AS_CLAUDE" not in os.environ:
    os.environ["FAKE_CLAUDE_RUNNING_AS_CLAUDE"] = "1"
    named_claude = os.environ["FAKE_CLAUDE_PYTHON_NAMED_CLAUDE"]
    os.execv(named_claude, [named_claude, __file__, *sys.argv[1:]])
if mode == "login-lapsed":
    print("Invalid API key · Please run /login", file=sys.stderr)
    sys.exit(1)
if mode == "hang":
    time.sleep(float(os.environ.get("FAKE_CLAUDE_START_DELAY_SECONDS", "0")))
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    write_whole(os.environ["FAKE_CLAUDE_CHILD_PROCESS_ID_FILE"], str(child.pid))
    write_whole(os.environ["FAKE_CLAUDE_PROCESS_ID_FILE"], str(os.getpid()))
    time.sleep(600)
if mode == "error-result":
    print(json.dumps({"is_error": True, "result": "API Error: Connection error.",
                      "session_id": session}))
    sys.exit(0)
if mode == "no-json":
    print("not json")
    sys.exit(0)
clone = Path.cwd()
settings = json.loads(sys.argv[sys.argv.index("--settings") + 1])
Path(os.environ["FAKE_CLAUDE_ARGUMENTS_FILE"]).write_text(json.dumps({
    "arguments": sys.argv[1:], "settings": settings, "clone": str(clone)}))
if mode == "breaks-clone":
    import shutil
    shutil.rmtree(clone / ".git")
    print(json.dumps({"is_error": False, "result": "done", "session_id": session}))
    sys.exit(0)
if mode == "hook":
    (clone / "uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-marker-file-created-by-real-claude-session.txt").write_text("live\n")
    hook = subprocess.run(
        settings["hooks"]["PostToolUse"][0]["hooks"][0]["command"], shell=True, text=True,
        capture_output=True, input=json.dumps({
            "session_id": session, "transcript_path": f"/transcripts/{session}.jsonl",
            "cwd": str(clone), "hook_event_name": "PostToolUse", "tool_name": "Bash",
            "tool_input": {"command": "echo live > uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-marker-file-created-by-real-claude-session.txt"}}))
    print(f"hook exited {hook.returncode}: {hook.stdout}{hook.stderr}", file=sys.stderr)
    print(json.dumps({"is_error": False, "result": "done", "session_id": session}))
    sys.exit(0)
spec = importlib.util.spec_from_file_location(
    "m", clone / "nn-systems" / "handoff" / "uncommitted-work-snapshots.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
(clone / ("other.txt" if mode == "no-file" else "uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-marker-file-created-by-real-claude-session.txt")).write_text("live\n")
owner = os.getppid() if mode == "other-owner" else os.getpid()
transcript_session = "99999999-0000-0000-0000-000000000000" if mode == "wrong-session" else session
if mode != "no-snapshot":
    module.refresh_work_snapshot(clone, module.owner_key_of_process(owner), "seat",
                                 f"/transcripts/{transcript_session}.jsonl")
print(json.dumps({"is_error": False, "result": "done", "session_id": session}))
''')
FAKE_CLAUDE.chmod(0o755)
FAKE_CLAUDE_PROCESS_ID_FILE = SCRATCH / "fake-claude-process-id"
FAKE_CLAUDE_CHILD_PROCESS_ID_FILE = SCRATCH / "fake-claude-child-process-id"
FAKE_CLAUDE_ARGUMENTS_FILE = SCRATCH / "fake-claude-arguments.json"


_running_python_executable_fixture_spec = importlib.util.spec_from_file_location(
    "running_python_executable_file_path_for_copy_named_claude_test_fixture",
    REPOSITORY_ROOT / "scripts" / "running-python-executable-file-path-for-copy-named-claude-test-fixture.py")
_running_python_executable_fixture = importlib.util.module_from_spec(_running_python_executable_fixture_spec)
_running_python_executable_fixture_spec.loader.exec_module(_running_python_executable_fixture)

PYTHON_NAMED_CLAUDE = SCRATCH / "python-named-claude" / "claude"
PYTHON_NAMED_CLAUDE.parent.mkdir()
shutil.copy2(_running_python_executable_fixture.running_python_executable_file_path(), PYTHON_NAMED_CLAUDE)
os.environ.update(FAKE_CLAUDE_PROCESS_ID_FILE=str(FAKE_CLAUDE_PROCESS_ID_FILE),
                  FAKE_CLAUDE_CHILD_PROCESS_ID_FILE=str(FAKE_CLAUDE_CHILD_PROCESS_ID_FILE),
                  FAKE_CLAUDE_ARGUMENTS_FILE=str(FAKE_CLAUDE_ARGUMENTS_FILE),
                  FAKE_CLAUDE_PYTHON_NAMED_CLAUDE=str(PYTHON_NAMED_CLAUDE))

_check_spec = importlib.util.spec_from_file_location("owner_check", CHECK)
owner_check = importlib.util.module_from_spec(_check_spec)
_check_spec.loader.exec_module(owner_check)

failures = []


def check(condition, name, detail=""):
    if condition:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))
        failures.append(name)


run_count = [0]


def run_check(mode, *extra, claude_program=None, timeout=120, environment=None):
    run_count[0] += 1
    records = SCRATCH / f"records-{run_count[0]}"
    if "--timeout-seconds" not in extra:
        # Under the check's own 300 s default, a fake claude that hangs would meet this
        # function's timeout first and show as a bare TimeoutExpired, not the check's report.
        extra = (*extra, "--timeout-seconds", str(timeout / 2))
    completed = subprocess.run(
        [sys.executable, str(CHECK), "--claude-program", str(claude_program or FAKE_CLAUDE),
         "--record-directory", str(records), *extra],
        capture_output=True, text=True,
        env=dict(os.environ, FAKE_CLAUDE_MODE=mode, **(environment or {})), timeout=timeout)
    written = list(records.glob("*.txt")) if records.is_dir() else []
    record = written[0].read_text() if written else ""
    return completed, record


def test_a_session_that_finds_itself_passes():
    completed, record = run_check("hook")
    check(completed.returncode == 0 and "VERDICT: PASSED" in record
          and "FAIL" not in record
          and sum(line.startswith("PASS ") for line in record.splitlines()) == 5,
          "a session that runs the scratch clone's hook, and whose hook wrote its own "
          "work-snapshot, passes, and the record says so",
          completed.stdout + completed.stderr)
    check("record: " in completed.stdout, "the run prints the record's citation", completed.stdout)
    seen = json.loads(FAKE_CLAUDE_ARGUMENTS_FILE.read_text())
    arguments = seen["arguments"]
    check(arguments[:4] == ["-p", "--strict-mcp-config", "--permission-mode", "dontAsk"]
          and arguments[6] == owner_check.LIVE_CHECK_PROMPT
          and arguments[arguments.index("--model") + 1] == "haiku"
          and arguments[arguments.index("--allowedTools") + 1] == "Bash"
          and "--no-session-persistence" in arguments,
          "claude runs print mode on Haiku, with no claude.ai connectors, in dontAsk mode, with Bash "
          "allowed and no saved session", arguments)
    check(arguments.count("--settings") == 1 and seen["settings"].get("advisorModel") == "",
          "claude's one --settings turns the advisor off", arguments)
    entries = seen["settings"]["hooks"]["PostToolUse"]
    # The fake claude's cwd is resolved; on macOS the check's temporary path is not (/var is a
    # symlink to /private/var), so compare both resolved.
    hook_path = Path(shlex.split(entries[0]["hooks"][0]["command"])[-1])
    check(len(entries) == 1 and entries[0]["matcher"] == "Bash"
          and hook_path.resolve()
          == Path(seen["clone"]).resolve() / owner_check.HOOK_RELATIVE,
          "the settings register the scratch clone's hook after each Bash call", entries)


def test_failures_are_recorded():
    cases = [
        ("login-lapsed", "claude exited 1: Invalid API key · Please run /login",
         "a lapsed login fails the check with claude's own words"),
        ("error-result", "claude's result is an error: API Error: Connection error.",
         "an error result, as when the network is down, fails the check"),
        ("no-json", "claude printed no JSON result: not json",
         "output that is not JSON fails the check"),
        ("no-snapshot", "the hook wrote 0 work-snapshots, not 1",
         "a session whose hook wrote no work-snapshot fails the check"),
        ("no-file", "FAIL the work-snapshot holds uncommitted-work-snapshot-hook-scheduled-check-that-real-claude-session-is-recorded-as-owner-marker-file-created-by-real-claude-session.txt",
         "a work-snapshot without the file the session wrote fails the check"),
        ("other-owner", "FAIL its owner key names process",
         "a work-snapshot owned by another process than the session fails the check"),
        ("wrong-session", "FAIL its transcript trailer",
         "a work-snapshot naming another session's transcript fails the check"),
    ]
    for mode, expected, name in cases:
        completed, record = run_check(mode)
        check(completed.returncode == 1 and expected in record and "VERDICT: FAILED" in record,
              name, f"exit {completed.returncode}: {record or completed.stderr}")


def process_is_running(process_id, wait_seconds=5):
    """False once the process is gone or a zombie; an orphan's reaping can take a moment."""
    deadline = time.monotonic() + wait_seconds
    while True:
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(process_id)],
                               capture_output=True, text=True)
        if state.returncode != 0 or state.stdout.strip().startswith("Z"):
            return False
        if time.monotonic() > deadline:
            return True
        time.sleep(0.1)


FAKE_CLAUDE_START_SECONDS = 60
CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED = 30
TIMEOUT_CASE_CLEANUP_SECONDS = 30
TIMEOUT_CASE_CHECK_END_SECONDS = 10


class InterruptionRaisedByThisSuite(KeyboardInterrupt):
    """Its own class, so that a case which catches it lets a real Ctrl-C through."""


def fake_claude_process_ids_once_both_are_written(process, deadline=None):
    """The fake claude's and its child's process ids, or None if process exits first or the
    fake has not written both by deadline, a time.monotonic() value, or within
    FAKE_CLAUDE_START_SECONDS."""
    if deadline is None:
        deadline = time.monotonic() + FAKE_CLAUDE_START_SECONDS
    while not (FAKE_CLAUDE_PROCESS_ID_FILE.exists() and FAKE_CLAUDE_CHILD_PROCESS_ID_FILE.exists()):
        if process.poll() is not None or time.monotonic() > deadline:
            return None
        time.sleep(0.1)
    return (int(FAKE_CLAUDE_PROCESS_ID_FILE.read_text()),
            int(FAKE_CLAUDE_CHILD_PROCESS_ID_FILE.read_text()))


class OsWhoseKillpgKillsOnlyTheGroupLeader:
    """The os module, but killpg kills only the leader: the regression the timeout case must catch."""

    killpg_was_called = False

    def __getattr__(self, name):
        return getattr(os, name)

    @classmethod
    def killpg(cls, process_group_id, signal_number):
        cls.killpg_was_called = True
        os.kill(process_group_id, signal_number)


def print_only_what_goes_to_standard_error(*arguments, **options):
    """The check's print with its standard output dropped, so the suite's output stays its own
    while the check's errors, such as a record it could not write, still show."""
    if options.get("file") is sys.stderr:
        print(*arguments, **options)


def claude_that_does_not_finish_case_failure(check_seconds_after_fake_claude_started,
                                             claude_program=FAKE_CLAUDE,
                                             interrupt_once_fake_has_started=False,
                                             interrupt_once_the_check_has_begun=False,
                                             cleanup_has_begun=None,
                                             fake_claude_start_delay_seconds=2):
    """None when the check kills a hanging fake claude and its child and fails; otherwise why not.

    interrupt_once_fake_has_started and interrupt_once_the_check_has_begun raise an interruption
    in the suite's thread, as a Ctrl-C of the suite would, once the fake claude has written both
    process ids or once the check's thread has begun. cleanup_has_begun, a threading.Event, is
    set when the cleanup begins, so a test can launch a fake claude during it."""
    # The check's deadline starts only once the fake claude has written both process ids, so a
    # loaded machine that starts the fake slowly cannot kill it before the test can find them;
    # the fake's start delay, longer than the deadline, makes every run such a slow start.
    for stale in (FAKE_CLAUDE_PROCESS_ID_FILE, FAKE_CLAUDE_CHILD_PROCESS_ID_FILE):
        stale.unlink(missing_ok=True)
    started = []
    launched = []
    fake_claude_has_started = threading.Event()
    real_start_claude = owner_check.start_claude
    real_wait_for_claude = owner_check.wait_for_claude

    def start_claude_and_keep_its_handle(claude_program, clone):
        process = real_start_claude(claude_program, clone)
        launched.append(process)
        return process

    def wait_for_claude_once_it_has_started(process, timeout_seconds):
        started.append(fake_claude_process_ids_once_both_are_written(process))
        fake_claude_has_started.set()
        return real_wait_for_claude(process, timeout_seconds)

    records = SCRATCH / f"records-claude-that-does-not-finish-{time.monotonic_ns()}"
    outcome = {}
    # A Ctrl-C inside the_check.start() can come after the thread is launched but before it
    # counts as alive; the lock makes the cleanup either see the check begun or stop it running.
    entry_lock = threading.Lock()
    cancelled = threading.Event()
    the_check_has_begun = threading.Event()

    def run_the_check():
        try:
            with entry_lock:
                if cancelled.is_set():
                    return
                the_check_has_begun.set()
            outcome["exit_code"] = owner_check.main(
                ["--claude-program", str(claude_program), "--record-directory", str(records),
                 "--timeout-seconds", "1"])
        except BaseException as error:
            outcome["error"] = repr(error)
        finally:
            fake_claude_has_started.set()

    real_environment = dict(os.environ)
    the_check = threading.Thread(target=run_the_check, daemon=True,
                                 name="owner-check-of-the-timeout-case")
    returned_in_time = False
    cleanup_failure = ""
    try:
        os.environ.update(FAKE_CLAUDE_MODE="hang",
                          FAKE_CLAUDE_START_DELAY_SECONDS=str(fake_claude_start_delay_seconds))
        owner_check.start_claude = start_claude_and_keep_its_handle
        owner_check.wait_for_claude = wait_for_claude_once_it_has_started
        # Not redirect_stdout, which swaps sys.stdout for every thread: a check still running
        # when this helper returns would keep the suite's own output.
        owner_check.print = print_only_what_goes_to_standard_error
        the_check.start()
        if interrupt_once_the_check_has_begun:
            the_check_has_begun.wait(FAKE_CLAUDE_START_SECONDS)
            raise InterruptionRaisedByThisSuite
        fake_claude_has_started.wait(FAKE_CLAUDE_START_SECONDS + 10)
        if interrupt_once_fake_has_started:
            raise InterruptionRaisedByThisSuite
        the_check.join(check_seconds_after_fake_claude_started)
        returned_in_time = not the_check.is_alive()
    finally:
        try:
            with entry_lock:
                cancelled.set()
            if cleanup_has_begun is not None:
                cleanup_has_begun.set()
            if not returned_in_time:
                # The fake runs in a session of its own, so neither a Ctrl-C of the suite nor the
                # check's end stops it. Killing its group by the group id, which can be reused
                # only once the whole group has ended, closes the pipes the check is still
                # reading. The check can launch the fake while this waits for it, so each turn
                # kills what is launched by then, once it has written its process ids or at the
                # deadline, whichever comes first.
                deadline = time.monotonic() + TIMEOUT_CASE_CLEANUP_SECONDS
                while True:
                    check_is_running = the_check.is_alive()
                    while launched:
                        process = launched.pop()
                        try:
                            fake_claude_process_ids_once_both_are_written(process, deadline)
                        finally:
                            with contextlib.suppress(ProcessLookupError):
                                os.killpg(process.pid, signal.SIGKILL)
                    if not check_is_running or time.monotonic() > deadline:
                        break
                    the_check.join(0.5)
                # Its fake is killed, so the check ends soon; until it does, its print stays
                # patched, or its record would reach the suite's output as a failed case.
                if the_check.is_alive():
                    the_check.join(TIMEOUT_CASE_CHECK_END_SECONDS)
                if the_check.is_alive():
                    cleanup_failure = (f"; cleanup failure: the check still ran "
                                       f"{TIMEOUT_CASE_CHECK_END_SECONDS} s after its fake was killed")
        finally:
            # A finally of its own, so a Ctrl-C during the cleanup still restores these.
            owner_check.start_claude = real_start_claude
            owner_check.wait_for_claude = real_wait_for_claude
            vars(owner_check).pop("print", None)
            os.environ.clear()
            os.environ.update(real_environment)
    if not returned_in_time:
        return (f"the check did not return within {check_seconds_after_fake_claude_started} s "
                f"of the fake claude starting{cleanup_failure}")
    written = list(records.glob("*.txt")) if records.is_dir() else []
    record = written[0].read_text() if written else ""
    if not (started and started[0]):
        return f"the fake claude never wrote both process ids; {outcome}; {record}"
    still_running = [process_id for process_id in started[0] if process_is_running(process_id)]
    for process_id in still_running:
        os.kill(process_id, signal.SIGKILL)
    if outcome.get("exit_code") == 1 and "did not finish within 1.0 s" in record and not still_running:
        return None
    return f"{outcome}; still running: {still_running}; {record}"


def test_claude_that_cannot_start_or_finish_fails():
    completed, record = run_check("pass", claude_program=SCRATCH / "no-such-claude")
    check(completed.returncode == 1 and "could not be started" in record,
          "a claude program that cannot be started fails the check", record or completed.stderr)
    failure = claude_that_does_not_finish_case_failure(CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED)
    check(failure is None,
          "a claude that does not finish in time is killed with its child process "
          "and fails the check", failure)


def test_the_timeout_case_fails_in_bounded_time_when_the_check_kills_only_claude():
    real_os = owner_check.os
    OsWhoseKillpgKillsOnlyTheGroupLeader.killpg_was_called = False
    owner_check.os = OsWhoseKillpgKillsOnlyTheGroupLeader()
    began = time.monotonic()
    try:
        failure = claude_that_does_not_finish_case_failure(3)
    finally:
        owner_check.os = real_os
    took = time.monotonic() - began
    check(OsWhoseKillpgKillsOnlyTheGroupLeader.killpg_was_called
          and failure is not None and "did not return within" in failure
          and took < FAKE_CLAUDE_START_SECONDS + 60,
          "the timeout case fails, and does not hang, when the check kills claude but not its child",
          f"leader-only killpg ran: {OsWhoseKillpgKillsOnlyTheGroupLeader.killpg_was_called}; "
          f"failure: {failure}; took {took:.1f} s")


def test_the_timeout_case_returns_at_once_when_the_check_never_starts_claude():
    began = time.monotonic()
    failure = claude_that_does_not_finish_case_failure(
        CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED, claude_program=SCRATCH / "no-such-claude")
    took = time.monotonic() - began
    check(failure is not None and "never wrote both process ids" in failure and took < 20,
          "the timeout case returns at once when the check exits before starting claude",
          f"failure: {failure}; took {took:.1f} s")


def fake_claude_processes_found_and_still_running():
    """The process ids the fake claude wrote, and those still running, which this then kills."""
    process_ids = [int(path.read_text())
                   for path in (FAKE_CLAUDE_PROCESS_ID_FILE, FAKE_CLAUDE_CHILD_PROCESS_ID_FILE)
                   if path.exists()]
    still_running = [process_id for process_id in process_ids if process_is_running(process_id)]
    for process_id in still_running:
        os.kill(process_id, signal.SIGKILL)
    return process_ids, still_running


def test_an_interrupted_timeout_case_kills_the_fake_claude_and_its_child():
    # With the check killing only the fake itself, the fake's child outlives the check unless the
    # timeout case kills the fake's group on its way out. The leader-only os stays until the
    # processes have been looked at, or a check still running would kill the group itself.
    interrupted = False
    real_os = owner_check.os
    owner_check.os = OsWhoseKillpgKillsOnlyTheGroupLeader()
    try:
        try:
            claude_that_does_not_finish_case_failure(
                CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED, interrupt_once_fake_has_started=True)
        except InterruptionRaisedByThisSuite:
            interrupted = True
        process_ids, still_running = fake_claude_processes_found_and_still_running()
    finally:
        owner_check.os = real_os
    check(interrupted and len(process_ids) == 2 and not still_running,
          "an interrupted timeout case kills the fake claude and its child",
          f"interrupted: {interrupted}; process ids: {process_ids}; still running: {still_running}")


def test_an_interrupted_timeout_case_kills_a_fake_claude_launched_after_the_interruption():
    real_start_claude, real_os = owner_check.start_claude, owner_check.os
    cleanup_has_begun = threading.Event()

    def start_claude_once_the_cleanup_has_begun(claude_program, clone):
        cleanup_has_begun.wait(FAKE_CLAUDE_START_SECONDS)
        return real_start_claude(claude_program, clone)

    interrupted = False
    owner_check.start_claude = start_claude_once_the_cleanup_has_begun
    owner_check.os = OsWhoseKillpgKillsOnlyTheGroupLeader()
    try:
        try:
            claude_that_does_not_finish_case_failure(
                CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED, interrupt_once_the_check_has_begun=True,
                cleanup_has_begun=cleanup_has_begun)
        except InterruptionRaisedByThisSuite:
            interrupted = True
        process_ids, still_running = fake_claude_processes_found_and_still_running()
    finally:
        owner_check.start_claude, owner_check.os = real_start_claude, real_os
    check(interrupted and len(process_ids) == 2 and not still_running,
          "an interrupted timeout case kills a fake claude launched after the interruption, and "
          "its child",
          f"interrupted: {interrupted}; process ids: {process_ids}; still running: {still_running}")


def test_an_interrupted_timeout_case_kills_a_late_fake_claude_slow_to_write_its_process_ids():
    # The fake writes its process ids only after the cleanup's deadline, so the cleanup must
    # already hold its handle then.
    global TIMEOUT_CASE_CLEANUP_SECONDS
    real_start_claude, real_cleanup_seconds = owner_check.start_claude, TIMEOUT_CASE_CLEANUP_SECONDS
    cleanup_has_begun = threading.Event()
    seen = []

    def start_claude_once_the_cleanup_has_begun(claude_program, clone):
        cleanup_has_begun.wait(FAKE_CLAUDE_START_SECONDS)
        process = real_start_claude(claude_program, clone)
        seen.append(process)
        return process

    owner_check.start_claude = start_claude_once_the_cleanup_has_begun
    TIMEOUT_CASE_CLEANUP_SECONDS = 3
    interrupted = False
    try:
        try:
            claude_that_does_not_finish_case_failure(
                CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED, interrupt_once_the_check_has_begun=True,
                cleanup_has_begun=cleanup_has_begun, fake_claude_start_delay_seconds=8)
        except InterruptionRaisedByThisSuite:
            interrupted = True
    finally:
        owner_check.start_claude = real_start_claude
        TIMEOUT_CASE_CLEANUP_SECONDS = real_cleanup_seconds
    ended = []
    for process in seen:
        try:
            process.wait(timeout=5)
            ended.append(True)
        except subprocess.TimeoutExpired:
            ended.append(False)
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
    fake_claude_processes_found_and_still_running()
    check(interrupted and ended == [True],
          "an interrupted timeout case kills a late fake claude that has not written its process "
          "ids by the cleanup's deadline",
          f"interrupted: {interrupted}; launched fakes ended: {ended}")


def test_a_ctrl_c_during_the_timeout_cases_cleanup_propagates_and_restores_what_it_patched():
    real_start_claude = owner_check.start_claude
    suite_thread = threading.main_thread().ident
    cleanup_has_begun, release = threading.Event(), threading.Event()
    # Tells this case's Ctrl-C from a real one pressed before the cleanup began.
    pressed = []

    def press_ctrl_c_during_the_cleanup(claude_program, clone):
        if not cleanup_has_begun.wait(FAKE_CLAUDE_START_SECONDS):
            raise FileNotFoundError(str(claude_program))
        pressed.append(True)
        signal.pthread_kill(suite_thread, signal.SIGINT)
        release.wait(FAKE_CLAUDE_START_SECONDS)
        raise FileNotFoundError(str(claude_program))

    def patched():
        return (owner_check.start_claude, owner_check.wait_for_claude, dict(os.environ))

    # A suite started with SIGINT ignored, as by a shell's background job, would not raise it.
    real_handler = signal.signal(signal.SIGINT, signal.default_int_handler)
    owner_check.start_claude = press_ctrl_c_during_the_cleanup
    before = patched()
    raised = None
    restored = False
    try:
        try:
            claude_that_does_not_finish_case_failure(
                CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED, interrupt_once_the_check_has_begun=True,
                cleanup_has_begun=cleanup_has_begun)
        except KeyboardInterrupt as error:
            raised = error
        restored = patched() == before and "print" not in vars(owner_check)
    finally:
        signal.signal(signal.SIGINT, real_handler)
        # The check, left running by the Ctrl-C, ends once released; its record is not this
        # suite's output.
        owner_check.print = lambda *arguments, **options: None
        release.set()
        for thread in threading.enumerate():
            if thread.name == "owner-check-of-the-timeout-case":
                thread.join(30)
        vars(owner_check).pop("print", None)
        owner_check.start_claude = real_start_claude
    check(type(raised) is KeyboardInterrupt and pressed and restored,
          "a Ctrl-C during the timeout case's cleanup propagates and restores what it patched",
          f"raised: {raised!r}; pressed during the cleanup: {bool(pressed)}; restored: {restored}")


def test_a_timeout_case_interrupted_while_its_check_thread_starts_never_runs_the_check():
    # As a Ctrl-C inside Thread.start() after the thread is launched but before it counts as
    # alive: the cleanup finds no thread alive, so the check must not run after it.
    real_start, real_main = threading.Thread.start, owner_check.main
    calls = []
    late_thread_has_ended = threading.Event()

    def start_late_and_wait_for_it(thread):
        try:
            time.sleep(1)
            real_start(thread)
            thread.join(30)
        finally:
            late_thread_has_ended.set()

    def start_late_then_interrupt(thread):
        _thread.start_new_thread(start_late_and_wait_for_it, (thread,))
        raise InterruptionRaisedByThisSuite

    owner_check.main = lambda *arguments, **options: calls.append(arguments) or 0
    interrupted = False
    try:
        threading.Thread.start = start_late_then_interrupt
        try:
            claude_that_does_not_finish_case_failure(CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED)
        except InterruptionRaisedByThisSuite:
            interrupted = True
        finally:
            threading.Thread.start = real_start
        # The stub stays until the late thread has run, so a run of the check is seen.
        late_thread_has_ended.wait(35)
    finally:
        owner_check.main = real_main
    check(interrupted and late_thread_has_ended.is_set() and not calls,
          "a timeout case interrupted while its check's thread starts never runs the check",
          f"interrupted: {interrupted}; late thread ended: {late_thread_has_ended.is_set()}; "
          f"check runs: {len(calls)}")


def test_the_timeout_case_drops_only_the_checks_standard_output():
    errors, output = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(output):
        print_only_what_goes_to_standard_error("the record", end="")
        print_only_what_goes_to_standard_error("the record was not written", file=sys.stderr)
    check(output.getvalue() == "" and errors.getvalue() == "the record was not written\n",
          "the timeout case drops the check's standard output and keeps its errors",
          repr((output.getvalue(), errors.getvalue())))


def test_a_timeout_case_interrupted_before_its_check_starts_restores_what_it_patched():
    def start_interrupted(thread):
        raise InterruptionRaisedByThisSuite

    def patched():
        return (owner_check.start_claude, owner_check.wait_for_claude, dict(os.environ))

    before = patched()
    real_start = threading.Thread.start
    threading.Thread.start = start_interrupted
    raised = None
    try:
        claude_that_does_not_finish_case_failure(CHECK_SECONDS_AFTER_FAKE_CLAUDE_STARTED)
    except (InterruptionRaisedByThisSuite, Exception) as error:
        raised = error
    finally:
        threading.Thread.start = real_start
    restored = patched() == before and "print" not in vars(owner_check)
    check(isinstance(raised, InterruptionRaisedByThisSuite) and restored,
          "a timeout case interrupted before its check starts ends with the interruption and "
          "restores what it patched", f"raised: {raised!r}; restored: {restored}")


def test_an_interrupted_check_kills_claude_and_removes_its_scratch_clone():
    # Ctrl-C at a terminal sends SIGINT to the foreground process group, which holds the check
    # but not claude, because claude runs in a session of its own.
    for stale in (FAKE_CLAUDE_PROCESS_ID_FILE, FAKE_CLAUDE_CHILD_PROCESS_ID_FILE):
        stale.unlink(missing_ok=True)
    temporary = SCRATCH / "temporary-directory-of-the-interrupted-check"
    temporary.mkdir()
    check_process = subprocess.Popen(
        [sys.executable, str(CHECK), "--claude-program", str(FAKE_CLAUDE),
         "--record-directory", str(SCRATCH / "records-interrupted"), "--timeout-seconds", "60"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env=dict(os.environ, FAKE_CLAUDE_MODE="hang", TMPDIR=str(temporary)),
        # A Python started with SIGINT ignored keeps ignoring it, and this suite may be started
        # that way, as by a shell's background job.
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    process_ids = fake_claude_process_ids_once_both_are_written(check_process)
    if process_ids is None:
        # SIGINT makes the check kill whatever fake claude it started before it exits.
        with contextlib.suppress(ProcessLookupError):
            os.kill(check_process.pid, signal.SIGINT)
        try:
            _, stderr = check_process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            check_process.kill()
            _, stderr = check_process.communicate()
        check(False, "an interrupted check kills claude and its child process",
              f"the fake claude did not write both process ids within {FAKE_CLAUDE_START_SECONDS} s: "
              + stderr)
        return
    os.kill(check_process.pid, signal.SIGINT)
    try:
        _, stderr = check_process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        check_process.kill()
        _, stderr = check_process.communicate()
    still_running = [process_id for process_id in process_ids if process_is_running(process_id)]
    for process_id in still_running:
        os.kill(process_id, signal.SIGKILL)
    check(not still_running and "KeyboardInterrupt" in stderr,
          "an interrupted check kills claude and its child process",
          f"still running: {still_running}; exit {check_process.returncode}: {stderr}")
    check(list(temporary.iterdir()) == [],
          "an interrupted check removes its scratch clone", list(temporary.iterdir()))


def test_an_interruption_after_claude_was_reaped_still_propagates():
    # Popen.communicate() catches KeyboardInterrupt, reaps a child that exits within 0.25 s,
    # and re-raises; by then claude's process group can be empty.
    class ReapedThenInterrupted(subprocess.Popen):
        def communicate(self, input=None, timeout=None):
            self.wait()
            raise KeyboardInterrupt

    def start_a_claude_that_exits_at_once(program, clone):
        return ReapedThenInterrupted([sys.executable, "-c", "pass"], start_new_session=True)

    real = owner_check.start_claude
    records = SCRATCH / "records-interrupted-after-reaping"
    propagated = False
    try:
        owner_check.start_claude = start_a_claude_that_exits_at_once
        with contextlib.redirect_stdout(io.StringIO()):
            owner_check.main(
                ["--claude-program", "claude", "--record-directory", str(records)])
    except KeyboardInterrupt:
        propagated = True
    finally:
        owner_check.start_claude = real
    written = list(records.glob("*.txt")) if records.is_dir() else []
    check(propagated and not written,
          "an interruption that arrives after claude and its group are gone still ends the "
          "check with the interruption, and writes no record",
          f"propagated: {propagated}; records: {[path.read_text() for path in written]}")


def test_the_record_goes_to_the_log_store_by_default():
    mark = owner_check.mark
    real = mark.this_machine_is_ned_box, mark.run_on_ned_box_or_here
    now = datetime(2026, 10, 12, 18, 0, tzinfo=timezone.utc)
    store = f"/home/nedlern/nedsnodes-logs/{owner_check.RECORDS_KIND_DIRECTORY_NAME}"
    try:
        for on_ned_box, machine, ssh_target in ((True, "ned-box", None),
                                                (False, "mac", "nedlern@ned-box")):
            calls = []
            mark.this_machine_is_ned_box = lambda on_ned_box=on_ned_box: on_ned_box
            mark.run_on_ned_box_or_here = (
                lambda command, target, timeout, stdin_text=None:
                calls.append((command, target, stdin_text)))
            citation = owner_check.write_record("the record\n", None, now)
            path = f"{store}/{machine}/2026-10-12.txt"
            check(citation == f"nedlern@ned-box:{path}" and len(calls) == 1
                  and calls[0][1] == ssh_target and calls[0][2] == "the record\n"
                  and calls[0][0].endswith(f"cat > {path}"),
                  f"on {machine} the record goes to the log-store's {machine} directory"
                  + (" over ssh" if ssh_target else " on this machine"), f"{citation} {calls}")
    finally:
        mark.this_machine_is_ned_box, mark.run_on_ned_box_or_here = real


def test_the_records_directory_is_the_kind_the_log_store_readme_names():
    # The test above builds its path from the constant, so it cannot catch the constant
    # drifting from the kind name the log-store README lists.
    readme_source = (REPOSITORY_ROOT / "nn-systems" / "cold-read"
                     / "cold-read-record-ship.py").read_text(encoding="utf-8")
    kind_line = f"- `{owner_check.RECORDS_KIND_DIRECTORY_NAME}/` -- "
    check(kind_line in readme_source,
          "the records directory is a kind the log-store README in cold-read-record-ship.py "
          "lists", kind_line)


def test_a_scratch_clone_that_cannot_be_made_fails():
    broken = SCRATCH / "broken-gitconfig"
    broken.write_text("[unclosed\n")
    no_git = SCRATCH / "a-path-without-git"
    no_git.mkdir()
    for program in ("mkdir", "cat"):  # the record is still written through these
        (no_git / program).symlink_to(shutil.which(program))
    cases = [
        ({"GIT_CONFIG_GLOBAL": str(broken)}, "RuntimeError: git",
         "a scratch clone git cannot make fails the check, naming git's error"),
        ({"PATH": str(no_git)}, "FileNotFoundError",
         "a scratch clone that cannot be made because git cannot be started fails the "
         "check as a scratch clone failure, not as claude failing to start"),
    ]
    for environment, error, name in cases:
        completed, record = run_check("pass", environment=environment)
        check(completed.returncode == 1
              and f"FAIL the scratch clone could not be made: {error}" in record,
              name, record or completed.stderr)


def test_the_scratch_clone_makes_only_the_files_the_hook_loads_inputs_of_this_suite():
    # The test runner selects this suite for a change to any file its run reads, so a clone
    # copying every tracked file would select it for nearly every change.
    recorder = SCRATCH / "input-recorder"
    recorder.mkdir()
    (recorder / "sitecustomize.py").write_text(owner_check.runner.PYTHON_INPUT_RECORDER_SOURCE)
    (recorder / owner_check.runner.PYTHON_INPUT_RECORDER_MARKER_FILE_NAME).write_text("")
    log = SCRATCH / "input-recorder-log"
    log.write_text("")
    clone = SCRATCH / "scratch-clone-recorded"
    subprocess.run(
        [sys.executable, "-c",
         "import importlib.util, sys; from pathlib import Path; "
         "spec = importlib.util.spec_from_file_location('owner_check', sys.argv[1]); "
         "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); "
         "module.make_scratch_clone(Path(sys.argv[2]))", str(CHECK), str(clone)],
        capture_output=True, text=True, check=True, cwd=REPOSITORY_ROOT,
        env=dict(os.environ, PYTHONPATH=str(recorder),
                 **{owner_check.runner.RECORDED_INPUTS_LOG_VARIABLE: str(log),
                    owner_check.runner.RECORDED_INPUTS_CHECKOUT_VARIABLE: str(REPOSITORY_ROOT)}))
    lines = log.read_text().splitlines()
    reads = {Path(line.split("\t", 1)[1]).relative_to(REPOSITORY_ROOT).as_posix()
             for line in lines if line.startswith("read\t")}
    git_calls = [line for line in lines if line.startswith("git\t")]
    in_clone = set(subprocess.run(
        ["git", "-C", str(clone), "ls-files"], capture_output=True, text=True,
        check=True).stdout.splitlines()) - {".gitignore"}
    needed = {"scripts/uncommitted-work-snapshot-hook.py",
              "nn-systems/handoff/uncommitted-work-snapshots.py"}
    check(needed <= in_clone and in_clone <= reads and "scripts/merge-gate.sh" not in reads
          and not git_calls,
          "the scratch clone holds the hook and the modules it loads, and the suite's recorded "
          "inputs hold no unrelated file such as scripts/merge-gate.sh and no git listing of "
          "the checkout",
          f"missing {sorted(needed - in_clone)}, copied but not recorded "
          f"{sorted(in_clone - reads)}, {len(reads)} reads, git calls {git_calls[:2]}")


def repository_whose_modules_load(module_text):
    """A working tree whose hook and hook module load scripts/module.py, beside an unrelated file."""
    repository = SCRATCH / f"repository-{len(list(SCRATCH.glob('repository-*')))}"
    loader = ("import importlib.util; from pathlib import Path; "
              "spec = importlib.util.spec_from_file_location('m', "
              "Path(__file__).resolve().parents[{depth}] / 'scripts' / 'module.py'); "
              "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n")
    for relative in (owner_check.MODULE_RELATIVE, owner_check.HOOK_RELATIVE):
        (repository / relative).parent.mkdir(parents=True, exist_ok=True)
        (repository / relative).write_text(loader.format(depth=len(relative.parts) - 1))
    (repository / "scripts" / "module.py").write_text(module_text)
    (repository / "scripts" / "unrelated.py").write_text("unrelated = True\n")
    return repository


def scratch_clone_of(repository, clone):
    real = owner_check.REPOSITORY_ROOT
    try:
        owner_check.REPOSITORY_ROOT = repository
        owner_check.make_scratch_clone(clone)
    finally:
        owner_check.REPOSITORY_ROOT = real


def test_the_scratch_clone_holds_uncommitted_edits_of_the_files_the_hook_loads():
    # The mutation runner and an agent testing an edit both run this suite on uncommitted code.
    repository = repository_whose_modules_load("committed = True\n")
    for arguments in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "modules"]):
        subprocess.run(["git", "-C", str(repository), "-c", "user.name=test",
                        "-c", "user.email=test@nedschorus.invalid", *arguments],
                       capture_output=True, check=True)
    (repository / "scripts" / "module.py").write_text("committed = False\n")
    clone = SCRATCH / "scratch-clone-of-uncommitted-edit"
    scratch_clone_of(repository, clone)
    copied = (clone / "scripts" / "module.py").read_text() if (clone / "scripts" / "module.py").exists() else None
    check(copied == "committed = False\n" and not (clone / "scripts" / "unrelated.py").exists(),
          "the scratch clone holds a loaded file's uncommitted edit, so the suite tests the code "
          "under test, and leaves out a file the hook does not load", repr(copied))


def test_a_deleted_file_the_hook_does_not_load_leaves_the_scratch_clone_whole():
    repository = repository_whose_modules_load("loaded = True\n")
    subprocess.run(["git", "-C", str(repository), "init", "-q"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repository), "add", "-A"], capture_output=True, check=True)
    (repository / "scripts" / "unrelated.py").unlink()
    clone = SCRATCH / "scratch-clone-after-unrelated-deletion"
    scratch_clone_of(repository, clone)
    check((clone / "scripts" / "module.py").exists(),
          "a tracked file deleted from the working tree but not from the index, which the hook "
          "does not load, does not stop the scratch clone")


def test_a_deleted_file_the_hook_loads_fails_the_check_naming_it():
    repository = repository_whose_modules_load("loaded = True\n")
    (repository / "scripts" / "module.py").unlink()
    scratch = SCRATCH / "scratch-of-deleted-loaded-file"
    scratch.mkdir()
    real = owner_check.REPOSITORY_ROOT
    try:
        owner_check.REPOSITORY_ROOT = repository
        lines = owner_check.owner_check_result_lines(
            type("Arguments", (), {"claude_program": str(FAKE_CLAUDE), "timeout_seconds": 60}),
            scratch)
    finally:
        owner_check.REPOSITORY_ROOT = real
    check(len(lines) == 1 and lines[0].startswith("FAIL the scratch clone could not be made: ")
          and "module.py" in lines[0],
          "a file the hook loads that is deleted from the working tree fails the check, naming "
          "the file", lines)


def test_a_check_that_cannot_run_fails():
    completed, record = run_check("breaks-clone")
    check(completed.returncode == 1 and "FAIL the check could not run: " in record,
          "a scratch clone broken while claude runs fails the check, naming the error",
          record or completed.stderr)


def test_an_error_after_claude_started_is_not_reported_as_a_failed_start():
    def raise_process_lookup_error(process, timeout_seconds):
        raise ProcessLookupError("no such process group")
    real = owner_check.start_claude, owner_check.wait_for_claude
    records = SCRATCH / "records-error-after-start"
    try:
        owner_check.start_claude = lambda program, clone: object()
        owner_check.wait_for_claude = raise_process_lookup_error
        with contextlib.redirect_stdout(io.StringIO()):
            exit_code = owner_check.main(
                ["--claude-program", "claude", "--record-directory", str(records)])
    finally:
        owner_check.start_claude, owner_check.wait_for_claude = real
    written = list(records.glob("*.txt"))
    record = written[0].read_text() if written else ""
    check(exit_code == 1
          and "FAIL the check could not run: ProcessLookupError" in record
          and "could not be started" not in record,
          "an error while waiting for a started claude fails the check as "
          "\"could not run\", not as claude failing to start", record)


def test_a_record_that_cannot_be_written_is_reported():
    blocker = SCRATCH / "a-file-not-a-directory"
    blocker.write_text("")
    completed = subprocess.run(
        [sys.executable, str(CHECK), "--claude-program", str(FAKE_CLAUDE),
         "--record-directory", str(blocker / "records")],
        capture_output=True, text=True, env=dict(os.environ, FAKE_CLAUDE_MODE="pass"),
        timeout=120)
    check(completed.returncode == 2 and "the record was not written" in completed.stderr
          and "VERDICT: PASSED" in completed.stdout,
          "a record that cannot be written exits 2, says so, and still prints the record",
          completed.stdout + completed.stderr)


def main():
    try:
        for case in (test_a_session_that_finds_itself_passes, test_failures_are_recorded,
                     test_claude_that_cannot_start_or_finish_fails,
                     test_the_timeout_case_fails_in_bounded_time_when_the_check_kills_only_claude,
                     test_the_timeout_case_returns_at_once_when_the_check_never_starts_claude,
                     test_an_interrupted_timeout_case_kills_the_fake_claude_and_its_child,
                     test_an_interrupted_timeout_case_kills_a_fake_claude_launched_after_the_interruption,
                     test_an_interrupted_timeout_case_kills_a_late_fake_claude_slow_to_write_its_process_ids,
                     test_a_ctrl_c_during_the_timeout_cases_cleanup_propagates_and_restores_what_it_patched,
                     test_a_timeout_case_interrupted_while_its_check_thread_starts_never_runs_the_check,
                     test_the_timeout_case_drops_only_the_checks_standard_output,
                     test_a_timeout_case_interrupted_before_its_check_starts_restores_what_it_patched,
                     test_an_interrupted_check_kills_claude_and_removes_its_scratch_clone,
                     test_an_interruption_after_claude_was_reaped_still_propagates,
                     test_the_record_goes_to_the_log_store_by_default,
                     test_the_records_directory_is_the_kind_the_log_store_readme_names,
                     test_a_scratch_clone_that_cannot_be_made_fails,
                     test_the_scratch_clone_makes_only_the_files_the_hook_loads_inputs_of_this_suite,
                     test_the_scratch_clone_holds_uncommitted_edits_of_the_files_the_hook_loads,
                     test_a_deleted_file_the_hook_does_not_load_leaves_the_scratch_clone_whole,
                     test_a_deleted_file_the_hook_loads_fails_the_check_naming_it,
                     test_a_check_that_cannot_run_fails,
                     test_an_error_after_claude_started_is_not_reported_as_a_failed_start,
                     test_a_record_that_cannot_be_written_is_reported):
            try:
                case()
            except Exception as error:
                check(False, f"{case.__name__} raised", f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    if failures:
        print(f"{len(failures)} case(s) failed")
        return 1
    print("all cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
