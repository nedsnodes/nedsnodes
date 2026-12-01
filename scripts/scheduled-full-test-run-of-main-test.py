#!/usr/bin/env python3
"""Tests for scheduled-full-test-run-of-main.py.

Run: python3 scripts/scheduled-full-test-run-of-main-test.py

No case reaches anything real. The clone is a fixture clone of a bare
repository in the same scratch directory, so `git fetch origin` fetches a
local path; the log-store's root and the temporary directory are scratch
directories, passed on every call; the runner is a stand-in, committed to the
fixture's main as scripts/run-all-test-suites.py so the program's own default
finds it in the worktree it makes, which prints lines in the real runner's
shapes and exits as the case tells it; ned-box is played by an ssh first on
PATH that records its arguments and runs the command it was handed here; the
machine's name is set per case; and the moment and the clock are passed in,
so no case run inside this process sleeps. The runner waits for the machine's
lock itself, so the stand-in plays a wait by what it prints and exits with. A
case is failed by whatever leaves the program's main, except a real Ctrl-C, which
stops the suite.

Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import errno
import fcntl
import functools
import importlib.util
import io
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().with_name("scheduled-full-test-run-of-main.py")
REPOSITORY_ROOT = SCRIPT_PATH.parent.parent

_spec = importlib.util.spec_from_file_location("scheduled_full_test_run_of_main", SCRIPT_PATH)
program = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(program)

_shipper_spec = importlib.util.spec_from_file_location(
    "cold_read_record_ship",
    REPOSITORY_ROOT / "nn-systems" / "cold-read" / "cold-read-record-ship.py")
record_shipper = importlib.util.module_from_spec(_shipper_spec)
_shipper_spec.loader.exec_module(record_shipper)

failures = []

# 20:30 on 2026-09-30 in America/Los_Angeles (PDT, UTC-7), which is already
# 2026-10-01 in UTC and 12:30 on 2026-10-01 in Tokyo.
PACIFIC_EVENING_THAT_IS_TOMORROW_IN_UTC = datetime(2026, 10, 1, 3, 30, tzinfo=timezone.utc)

SSH_THAT_RUNS_THE_COMMAND_HERE = 'exec /bin/sh -c "$1"'
SSH_THAT_CANNOT_REACH_NED_BOX = (
    "echo 'ssh: connect to host ned-box port 22: No route to host' >&2\n"
    "echo 'a second line' >&2\nexit 255")

STAND_IN_RUNNER_BEHAVIOUR_FILE_VARIABLE = "SCHEDULED_FULL_TEST_RUN_STAND_IN_RUNNER_BEHAVIOUR_FILE"

# Played for scripts/run-all-test-suites.py. It writes down how it was called
# and what the checkout it was run from is, then prints what the real runner
# prints, in the real runner's shapes: its first line, the line saying how
# inputs are recorded, then the case's lines, and exits as the case says.
# Exit 3 and exit 2 print the real runner's refusals on stderr and nothing on
# stdout. A negative exit is the signal the stand-in kills itself with.
#
# Every call also writes down whether the scheduled run's lock was free, tried
# with a descriptor of the stand-in's own. Two more behaviours, each asked
# for by a key of the behaviour file:
#   leaves_a_directory_its_owner_may_not_write_to: leaves in the checkout a
#     directory at mode 555 holding one file.
#   removes_the_git_file_of_the_checkout: removes the checkout's .git file, so
#     that `git worktree remove` refuses before it drops the registration.
STAND_IN_RUNNER_SOURCE = r'''
import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path

behaviour = json.loads(Path(os.environ["SCHEDULED_FULL_TEST_RUN_STAND_IN_RUNNER_BEHAVIOUR_FILE"]).read_text())
calls_file = Path(behaviour["calls_file"])
calls = json.loads(calls_file.read_text()) if calls_file.exists() else []
arguments = sys.argv[1:]
log_dir = Path(arguments[arguments.index("--log-dir") + 1])
checkout = Path.cwd()


def scheduled_run_lock_is_free():
    with open(log_dir.parent / "scheduled-full-test-run-of-main.lock", "a") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True


def git(*git_arguments):
    return subprocess.run(["git", "-C", str(checkout), *git_arguments],
                          capture_output=True, text=True, check=False)


commit = git("rev-parse", "HEAD").stdout.strip()
exit_code = behaviour["exits"][min(len(calls), len(behaviour["exits"]) - 1)]
calls.append({
    "argv": sys.argv,
    "executable": sys.executable,
    "checkout": str(checkout),
    "checkout_top": git("rev-parse", "--show-toplevel").stdout.strip(),
    "commit": commit,
    "head_is_detached": git("symbolic-ref", "-q", "HEAD").returncode != 0,
    "later_file_is_there": (checkout / "a-later-file.txt").is_file(),
    "log_dir_held": sorted(path.name for path in log_dir.iterdir()) if log_dir.is_dir() else None,
    "scheduled_run_lock_was_free": scheduled_run_lock_is_free(),
    "scheduled_run_lock_was_inherited": any(
        path.exists() and path.samefile(log_dir.parent / "scheduled-full-test-run-of-main.lock")
        for path in Path("/dev/fd").iterdir()),
})
calls_file.write_text(json.dumps(calls))
if behaviour.get("leaves_a_directory_its_owner_may_not_write_to"):
    left = checkout / "a-directory-its-owner-may-not-write-to"
    left.mkdir()
    (left / "a-file.txt").write_text("left\n")
    left.chmod(0o555)
if behaviour.get("removes_the_git_file_of_the_checkout"):
    (checkout / ".git").unlink()
if exit_code == 3:
    print("scripts/run-all-test-suites.py: waiting up to 3600 s for /a/lock", file=sys.stderr)
    print("scripts/run-all-test-suites.py: not run — waited 3600 s for /a/lock, the lock that keeps "
          "test runs on one machine apart, and it was still held by pid 1, checkout "
          "/a/checkout, started 2026-10-01T03:29:00Z.", file=sys.stderr)
    sys.exit(3)
if exit_code == 2:
    print("scripts/run-all-test-suites.py: not run — git lists no *-test.py file in " + str(checkout)
          + ".\nPass --checkout a checkout that has its suites committed or added.",
          file=sys.stderr)
    sys.exit(2)
if exit_code < 0:
    os.kill(os.getpid(), -exit_code)
log_dir.mkdir(parents=True, exist_ok=True)
(log_dir / ("log-of-call-%d.log" % len(calls))).write_text("a suite's output\n")
print("scripts/run-all-test-suites.py: %s at %s (tracked files match that commit); 3 suites listed by "
      "git; Python 3.14.4 (%s); -j 4; logs in %s" % (checkout, commit, sys.executable, log_dir))
print("inputs recorded by python-audit-hook, kept in /a/recordings/directory")
for line in behaviour["lines"]:
    print(line)
sys.exit(exit_code)
'''

SKIPPED_CASE_LINE = ("scripts/b-test.py: SKIP the end-to-end case: tmux is not installed")
PASSING_SUMMARY_LINE = ("SUMMARY: 3 passed, 0 failed, 3 total; 1 cases skipped in 1 suites; "
                        "worktree-of-main at 0123456789ab; Python 3.14.4")
PASSING_RUNNER_LINES = [
    "PASS scripts/a-test.py (0.1s)",
    "PASS scripts/b-test.py (0.2s, 1 skipped)",
    "PASS scripts/c-test.py (0.3s)",
    "",
    "skipped cases:",
    SKIPPED_CASE_LINE,
    PASSING_SUMMARY_LINE,
]
FAIL_LINES = [
    "FAIL scripts/b-test.py exit 1 (0.2s, 1 skipped)",
    "FAIL scripts/c-test.py killed by SIGKILL (0.3s)",
    "FAIL scripts/b-test.py exit 1 — log /a/log/directory/scripts__b-test.py.log",
    "FAIL scripts/c-test.py killed by SIGKILL — log /a/log/directory/scripts__c-test.py.log",
]
FAILING_SUMMARY_LINE = ("SUMMARY: 1 passed, 2 failed, 3 total; 1 cases skipped in 1 suites; "
                        "worktree-of-main at 0123456789ab; Python 3.14.4")
FAILING_RUNNER_LINES = [
    "PASS scripts/a-test.py (0.1s)",
    FAIL_LINES[0],
    FAIL_LINES[1],
    "",
    "2 failed:",
    FAIL_LINES[2],
    FAIL_LINES[3],
    "",
    "skipped cases:",
    SKIPPED_CASE_LINE,
    FAILING_SUMMARY_LINE,
]


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


@contextlib.contextmanager
def local_time_zone(name: str):
    saved = os.environ.get("TZ")
    os.environ["TZ"] = name
    time.tzset()
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = saved
        time.tzset()


def fixture_git(directory: Path, *arguments) -> str:
    """One git command in a fixture directory, with the variables that send
    git into another repository dropped; its stdout. A command that fails
    stops the suite, so no case runs against a repository that was not made."""
    completed = subprocess.run(
        ["git", "-C", str(directory), "-c", "user.name=scheduled-full-test-run-fixture",
         "-c", "user.email=scheduled-full-test-run-fixture@example.invalid",
         "-c", "commit.gpgsign=false", *arguments],
        env=program.run_all_test_suites.environment_without_git_redirecting_variables(),
        stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"fixture: git {' '.join(arguments)} failed in {directory}: "
                         f"{completed.stderr}")
    return completed.stdout.strip()


class StandInRunnerStepRaised(Exception):
    """Raised in place of running the runner, when a case says so."""


class InjectedInterrupt(KeyboardInterrupt):
    """The interrupt a case raises inside the program, which the fixture keeps as the result;
    a real Ctrl-C is a plain KeyboardInterrupt and still stops the suite."""


class RunResult:
    def __init__(self, code, stdout, stderr, ssh_calls, runner_calls, raised=None):
        # None when main did not return, and `raised` is what left it.
        self.code = code
        self.raised = raised
        self.stdout = stdout
        self.stderr = stderr
        self.ssh_calls = ssh_calls
        self.runner_calls = runner_calls

    def __repr__(self):
        return (f"exit {self.code}\nraised: {self.raised!r}\n"
                f"stdout: {self.stdout}\nstderr: {self.stderr}\n"
                f"ssh calls: {self.ssh_calls!r}\n"
                f"runner calls: {json.dumps(self.runner_calls, indent=1)}")


class Fixture:
    """A bare repository playing origin, a clone of it that is one commit
    behind origin's main, a scratch log-store root and a scratch temporary
    directory."""

    def __init__(self, root: Path):
        self.root = root
        root.mkdir()
        self.origin = root / "origin.git"
        fixture_git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        if not (self.origin / "HEAD").is_file():
            raise SystemExit(f"fixture: no bare repository was made at {self.origin}")
        seed = root / "seed"
        fixture_git(root, "init", "-q", "-b", "main", str(seed))
        if not (seed / ".git").is_dir():
            raise SystemExit(f"fixture: no repository was made at {seed}")
        (seed / "scripts").mkdir()
        (seed / "scripts" / "run-all-test-suites.py").write_text(
            STAND_IN_RUNNER_SOURCE, encoding="utf-8")
        fixture_git(seed, "add", "-A")
        fixture_git(seed, "commit", "-q", "-m", "the stand-in runner")
        fixture_git(seed, "push", "-q", str(self.origin), "main")
        self.clone = root / "clone"
        fixture_git(root, "clone", "-q", str(self.origin), str(self.clone))
        if not (self.clone / ".git").is_dir():
            raise SystemExit(f"fixture: no clone was made at {self.clone}")
        self.commit_the_clone_was_made_at = fixture_git(self.clone, "rev-parse", "HEAD")
        # main moves on after the clone was made, so only a fetch finds it.
        (seed / "a-later-file.txt").write_text("added after the clone was made\n",
                                               encoding="utf-8")
        fixture_git(seed, "add", "-A")
        fixture_git(seed, "commit", "-q", "-m", "main moves on")
        fixture_git(seed, "push", "-q", str(self.origin), "main")
        self.commit_of_main = fixture_git(seed, "rev-parse", "HEAD")
        self.log_store = root / "log-store"
        self.temporary = root / "temporary"
        self.temporary.mkdir()
        # Spelled out, not read from the program, so a change to the directory name fails here.
        self.directory = self.temporary / "nedschorus-scheduled-full-test-run-of-main"
        self.worktree = self.directory / program.SCHEDULED_FULL_TEST_RUN_WORKTREE_DIRECTORY_NAME
        self.logs = self.directory / program.SCHEDULED_FULL_TEST_RUN_LOGS_DIRECTORY_NAME
        self.lock_file = self.directory / program.SCHEDULED_FULL_TEST_RUN_LOCK_FILE_NAME
        self.run_count = 0

    def local_copy(self, date: str = "2026-09-30") -> Path:
        return self.directory / f"scheduled-full-test-run-record-{date}.txt"

    def scratch_for_next_run(self):
        self.run_count += 1
        scratch = self.root / f"run-{self.run_count}"
        scratch.mkdir()
        return scratch

    def fake_ssh_directory(self, scratch: Path, ssh_body: str) -> Path:
        directory = scratch / "fake-ssh"
        directory.mkdir()
        fake_ssh = directory / "ssh"
        fake_ssh.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$*" >> "' + str(scratch / "ssh-calls") + '"\n'
            'while [ "$1" = "-o" ]; do shift 2; done\nshift\n' + ssh_body + "\n",
            encoding="utf-8")
        fake_ssh.chmod(0o755)
        return directory

    def arguments(self, clone=None, temporary_directory_given=True):
        return ["--clone", str(clone or self.clone), "--log-store-root", str(self.log_store),
                *(["--temporary-directory", str(self.temporary)] if temporary_directory_given
                  else [])]

    def run(self, exits=(0,), lines=PASSING_RUNNER_LINES, hostname="ned-box",
            now=PACIFIC_EVENING_THAT_IS_TOMORROW_IN_UTC,
            ssh_body=SSH_THAT_RUNS_THE_COMMAND_HERE, extra_arguments=(), clone=None,
            lock_wait_bound_seconds=None, runner_step_raises=False,
            stand_in_runner_behaviour=None, chmod_is_refused=False,
            temporary_directory_given=True) -> RunResult:
        """main's exit code and output, with the fake ssh's calls, the stand-in
        runner's calls. The clock stands still, so a case takes no time. With
        `runner_step_raises`, running the runner raises. Whatever leaves main, except a
        KeyboardInterrupt that is no InjectedInterrupt, is kept as the result's
        `raised`, with no exit code, so it fails the case's check and the suite goes
        on. With `chmod_is_refused`, every os.chmod made
        in this process while main runs raises PermissionError, which stands
        for a directory whose mode the program may not change."""
        scratch = self.scratch_for_next_run()
        behaviour_file = scratch / "stand-in-runner-behaviour.json"
        calls_file = scratch / "stand-in-runner-calls.json"
        behaviour_file.write_text(json.dumps(
            {"exits": list(exits), "lines": list(lines), "calls_file": str(calls_file),
             **(stand_in_runner_behaviour or {})}),
            encoding="utf-8")
        fake_ssh = self.fake_ssh_directory(scratch, ssh_body)
        clock = [0.0]

        def runner_step_that_raises(*_arguments):
            raise StandInRunnerStepRaised("the case told the runner step to raise")

        saved_bound = program.SCHEDULED_FULL_TEST_RUN_LOCK_WAIT_BOUND_SECONDS
        if lock_wait_bound_seconds is not None:
            program.SCHEDULED_FULL_TEST_RUN_LOCK_WAIT_BOUND_SECONDS = lock_wait_bound_seconds
        saved_chmod = os.chmod
        saved_runner_step = program.run_test_suite_runner_waiting_for_the_machine_lock
        if runner_step_raises:
            program.run_test_suite_runner_waiting_for_the_machine_lock = runner_step_that_raises

        def refused_chmod(path, *_arguments, **_keywords):
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))

        saved_gethostname = socket.gethostname
        socket.gethostname = lambda: hostname
        original_path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{fake_ssh}{os.pathsep}{original_path}"
        os.environ[STAND_IN_RUNNER_BEHAVIOUR_FILE_VARIABLE] = str(behaviour_file)
        stdout, stderr = io.StringIO(), io.StringIO()
        code, raised = None, None
        try:
            if chmod_is_refused:
                os.chmod = refused_chmod
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = program.main([*self.arguments(clone, temporary_directory_given),
                                     *extra_arguments], now=now,
                                    monotonic=lambda: clock[0])
        except BaseException as error:  # every one but a real Ctrl-C fails the case that reads the result unless it expects it
            if isinstance(error, KeyboardInterrupt) and not isinstance(error, InjectedInterrupt):
                raise
            raised = error
        finally:
            os.environ["PATH"] = original_path
            os.environ.pop(STAND_IN_RUNNER_BEHAVIOUR_FILE_VARIABLE, None)
            socket.gethostname = saved_gethostname
            program.SCHEDULED_FULL_TEST_RUN_LOCK_WAIT_BOUND_SECONDS = saved_bound
            os.chmod = saved_chmod
            program.run_test_suite_runner_waiting_for_the_machine_lock = saved_runner_step
        ssh_calls_file = scratch / "ssh-calls"
        ssh_calls = (ssh_calls_file.read_text(encoding="utf-8").splitlines()
                     if ssh_calls_file.exists() else [])
        runner_calls = json.loads(calls_file.read_text()) if calls_file.exists() else []
        return RunResult(code, stdout.getvalue(), stderr.getvalue(), ssh_calls, runner_calls,
                         raised)

    def environment_of_a_run_as_a_program(self, behaviour: dict):
        """(the environment the program is started in as its own process, the
        file the stand-in runner writes its calls to). ned-box is the fake ssh
        on either machine."""
        scratch = self.scratch_for_next_run()
        calls_file = scratch / "stand-in-runner-calls.json"
        behaviour_file = scratch / "stand-in-runner-behaviour.json"
        behaviour_file.write_text(json.dumps({**behaviour, "calls_file": str(calls_file)}),
                                  encoding="utf-8")
        fake_ssh = self.fake_ssh_directory(scratch, SSH_THAT_RUNS_THE_COMMAND_HERE)
        environment = (
            program.run_all_test_suites.environment_without_git_redirecting_variables())
        environment["PATH"] = f"{fake_ssh}{os.pathsep}{environment.get('PATH', '')}"
        environment[STAND_IN_RUNNER_BEHAVIOUR_FILE_VARIABLE] = str(behaviour_file)
        return environment, calls_file

    def worktree_is_registered(self) -> bool:
        return f"worktree {self.worktree}" in fixture_git(
            self.clone, "worktree", "list", "--porcelain").splitlines()

    def record_files(self):
        """Every file under the log-store root, relative to it."""
        return sorted(str(path.relative_to(self.log_store))
                      for path in self.log_store.rglob("*") if path.is_file())

    def record(self, machine: str, date: str = "2026-09-30"):
        path = (self.log_store / program.SCHEDULED_FULL_TEST_RUNS_KIND_DIRECTORY_NAME / machine
                / f"{date}.txt")
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def worktree_is_gone(self, clone=None) -> bool:
        """The worktree's directory is gone, the clone has no worktree but
        itself registered, and no branch but main was made."""
        clone = clone or self.clone
        registered = [line for line in fixture_git(
            clone, "worktree", "list", "--porcelain").splitlines()
            if line.startswith("worktree ")]
        branches = fixture_git(clone, "for-each-ref", "--format=%(refname:short)",
                               "refs/heads").split()
        return not self.worktree.exists() and len(registered) == 1 and branches == ["main"]


def command_printed_on_stderr_after(stderr: str, opening: str) -> str:
    """The command a line of stderr gives after `opening`, as printed; empty
    when no line has it, which no shell runs as anything."""
    for line in stderr.splitlines():
        if opening in line:
            return line.split(opening, 1)[1]
    return ""


def make_directory_writable_and_remove_it(directory: Path):
    """Remove what a case left at the worktree's path, so that a program that
    did not remove it fails that case alone."""
    if directory.is_dir():
        subprocess.run(["chmod", "-R", "u+rwx", str(directory)], check=False)
        subprocess.run(["rm", "-rf", str(directory)], check=False)


def run_cases_on_ned_box(workspace: Path):
    fixture = Fixture(workspace / "on-ned-box")

    # --- A passing run ------------------------------------------------------
    result = fixture.run()
    record = fixture.record("ned-box")
    call = result.runner_calls[0] if result.runner_calls else {}
    check("a passing run exits 0", result.code == 0, repr(result))
    check("on ned-box the record is written locally, with no ssh, as "
          "scheduled-full-test-runs-of-main/ned-box/<date>.txt",
          fixture.record_files() == ["scheduled-full-test-runs-of-main/ned-box/2026-09-30.txt"]
          and result.ssh_calls == [], f"{fixture.record_files()} {result!r}")
    check("a passing run's record holds the SUMMARY line",
          record is not None and PASSING_SUMMARY_LINE in record.splitlines(), repr(record))
    first_line = (f"scripts/run-all-test-suites.py: {fixture.worktree} at {fixture.commit_of_main} "
                  f"(tracked files match that commit); 3 suites listed by git; Python 3.14.4 "
                  f"({sys.executable}); -j 4; logs in {fixture.logs}")
    check("the whole record: this program's line, origin/main's commit, the runner's first "
          "line, the skipped case, the SUMMARY line, the exit code, both counts of seconds "
          "and the logs' directory",
          record == "\n".join([
              "scheduled-full-test-run-of-main: ned-box, 2026-09-30 in America/Los_Angeles, "
              "started 2026-10-01T03:30:00Z",
              f"origin/main: {fixture.commit_of_main}",
              first_line,
              SKIPPED_CASE_LINE,
              PASSING_SUMMARY_LINE,
              "runner exit code: 0",
              "seconds waiting for the machine's lock: 0",
              "wall-clock seconds: 0",
              f"logs: {fixture.logs} on ned-box",
          ]) + "\n", repr(record))
    check("stdout is the record's citation in the scp form",
          result.stdout == "scheduled-full-test-run-of-main: record written to nedlern@ned-box:"
          f"{fixture.log_store}/scheduled-full-test-runs-of-main/ned-box/2026-09-30.txt\n", result.stdout)
    check("the runner is run once, by the Python running this program, as the worktree's "
          "scripts/run-all-test-suites.py --log-dir <logs> --record-inputs-with-strace "
          "--wait-for-lock-seconds 3600, with no selection option, no -j and no "
          "--recorded-inputs-directory",
          len(result.runner_calls) == 1
          and call.get("argv") == [str(fixture.worktree / "scripts" / "run-all-test-suites.py"),
                                   "--log-dir", str(fixture.logs),
                                   "--record-inputs-with-strace",
                                   "--wait-for-lock-seconds", "3600"]
          and os.path.realpath(call.get("executable", "")) == os.path.realpath(sys.executable),
          repr(result))
    check("the fetch found main's newer commit, and the worktree was a detached worktree at "
          "that commit, not the clone's own checkout",
          fixture.commit_of_main != fixture.commit_the_clone_was_made_at
          and call.get("commit") == fixture.commit_of_main
          and call.get("later_file_is_there") is True
          and call.get("head_is_detached") is True
          and call.get("checkout_top") == str(fixture.worktree)
          and not (fixture.clone / "a-later-file.txt").exists(), repr(result))
    check("the worktree is removed after a passing run, and no branch was made",
          fixture.worktree_is_gone(), fixture_git(fixture.clone, "worktree", "list"))
    check("the record's local copy beside the logs, named by the record's date, is the "
          "record",
          fixture.local_copy("2026-09-30").is_file()
          and fixture.local_copy("2026-09-30").read_text(encoding="utf-8") == record,
          repr(sorted(path.name for path in fixture.directory.iterdir())))
    check("this program's lock is held while the runner runs: a second lock on the lock "
          "file, tried from inside the runner, is refused",
          call.get("scheduled_run_lock_was_free") is False, repr(result))
    check("the runner inherits no descriptor for the scheduled run's lock",
          call.get("scheduled_run_lock_was_inherited") is False, repr(result))

    # --- A failing run, the same day -----------------------------------------
    result = fixture.run(exits=(1,), lines=FAILING_RUNNER_LINES)
    record = fixture.record("ned-box")
    record_lines = record.splitlines() if record else []
    check("a failing run exits with the runner's exit code", result.code == 1, repr(result))
    check("a failing run's record holds every FAIL line the runner printed, both the line "
          "printed as a suite finished and the line naming its log",
          [line for line in record_lines if line.startswith("FAIL ")] == FAIL_LINES,
          repr(record))
    check("a failing run's record holds the skipped case, the SUMMARY line and exit code 1",
          SKIPPED_CASE_LINE in record_lines and FAILING_SUMMARY_LINE in record_lines
          and "runner exit code: 1" in record_lines, repr(record))
    check("a PASS line is not kept in the record",
          not any(line.startswith("PASS ") for line in record_lines), repr(record))
    check("the worktree is removed after a failing run", fixture.worktree_is_gone(),
          fixture_git(fixture.clone, "worktree", "list"))
    check("a second run the same day replaces the record: one file, holding the second "
          "run alone",
          fixture.record_files() == ["scheduled-full-test-runs-of-main/ned-box/2026-09-30.txt"]
          and PASSING_SUMMARY_LINE not in record_lines, f"{fixture.record_files()} {record!r}")
    check("each run replaces the logs: the second run's runner found none of the first's, "
          "and the directory holds the second run's alone",
          len(result.runner_calls) == 1 and result.runner_calls[0]["log_dir_held"] is None
          and sorted(path.name for path in fixture.logs.iterdir()) == ["log-of-call-1.log"],
          repr(result))

    # --- The runner waits for the machine's lock -----------------------------
    result = fixture.run(lines=[*PASSING_RUNNER_LINES[:-1],
                                "seconds waiting for the machine's lock: 4",
                                PASSING_RUNNER_LINES[-1]])
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("the runner is run once and waits for the lock itself: the record gives the "
          "seconds the runner says it waited",
          result.code == 0 and len(result.runner_calls) == 1
          and PASSING_SUMMARY_LINE in record_lines and "runner exit code: 0" in record_lines
          and "seconds waiting for the machine's lock: 4" in record_lines,
          f"{result!r}\n{record_lines!r}")

    # --- The runner's suites waited for admission ----------------------------
    admission_line = "seconds suites waited for admission: 12 in all, the longest 6"
    result = fixture.run(lines=[*PASSING_RUNNER_LINES[:-1], admission_line,
                                PASSING_RUNNER_LINES[-1]])
    record_lines = (fixture.record("ned-box") or "").splitlines()
    lock_line = next((index for index, line in enumerate(record_lines)
                      if line.startswith("seconds waiting for the machine's lock: ")), None)
    check("the record gives the runner's line on how long its suites waited for "
          "admission, after the lock's line",
          result.code == 0 and lock_line is not None
          and record_lines[lock_line + 1:lock_line + 2] == [admission_line],
          f"{result!r}\n{record_lines!r}")

    result = fixture.run(exits=(3,), lock_wait_bound_seconds=6)
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a runner that waited out its bound is run once and passed the bound, and the "
          "program exits 4",
          result.code == 4 and len(result.runner_calls) == 1
          and result.runner_calls[0]["argv"][-2:] == ["--wait-for-lock-seconds", "6"],
          repr(result))
    check("the record says the lock was not released within the bound, with the runner's "
          "refusal",
          any(line.startswith("not run — the machine's lock was not released within 6 s: "
                              "scripts/run-all-test-suites.py waited 0 s for it and exited 3; its "
                              "refusal: scripts/run-all-test-suites.py: not run — waited 3600 s for "
                              "/a/lock")
              for line in record_lines)
          and "runner exit code: 3" in record_lines
          and not any(line.startswith("SUMMARY:") for line in record_lines),
          repr(record_lines))
    check("stderr says the lock was not released and what to do",
          "not run — the machine's lock was not released within 6 s" in result.stderr
          and result.stderr.endswith(
              "\nRun this again after the run holding that lock has finished.\n"),
          result.stderr)
    check("the bound is an hour", program.SCHEDULED_FULL_TEST_RUN_LOCK_WAIT_BOUND_SECONDS == 3600)
    check("the worktree is removed after the lock was not released",
          fixture.worktree_is_gone(), fixture_git(fixture.clone, "worktree", "list"))

    # --- The runner step raises ------------------------------------------------------
    result = fixture.run(runner_step_raises=True)
    check("when the runner step raises, what it raised leaves main and the worktree and "
          "its registration are removed all the same",
          isinstance(result.raised, StandInRunnerStepRaised) and result.code is None
          and fixture.worktree_is_gone(),
          f"{result!r}\n{fixture_git(fixture.clone, 'worktree', 'list')}")

    # --- A runner that could not start, and one that gave no verdict -----------
    result = fixture.run(exits=(2,))
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a runner that exits 2 is recorded with its stderr in the SUMMARY line's place, "
          "and the program exits 2",
          result.code == 2 and "runner exit code: 2" in record_lines
          and "the runner printed no SUMMARY: line; its stderr:" in record_lines
          and any(line.startswith("  scripts/run-all-test-suites.py: not run — git lists no")
                  for line in record_lines), f"{result!r}\n{record_lines!r}")
    result = fixture.run(exits=(0,), lines=["PASS scripts/a-test.py (0.1s)"])
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a runner that exits 0 with no SUMMARY line gave no verdict: the record says so "
          "and the program exits 4",
          result.code == 4 and "runner exit code: 0" in record_lines
          and "scripts/run-all-test-suites.py exited 0 and printed no SUMMARY: line, which is no "
              "verdict" in record_lines, f"{result!r}\n{record_lines!r}")

    result = fixture.run(exits=(-9,))
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a runner killed by a signal gave no verdict either: the record names the "
          "signal and the program exits 4",
          result.code == 4 and "runner exit code: -9" in record_lines
          and "scripts/run-all-test-suites.py was killed by SIGKILL" in record_lines
          and fixture.worktree_is_gone(), f"{result!r}\n{record_lines!r}")

    # --- The seams -------------------------------------------------------------
    recorded_inputs = workspace / "a-recorded-inputs-directory"
    result = fixture.run(extra_arguments=["--recorded-inputs-directory", str(recorded_inputs)])
    check("--recorded-inputs-directory is passed through to the runner, as its "
          "--recorded-inputs-directory and its --suite-files-only-strace-saw-lists-directory",
          result.code == 0 and result.runner_calls[0]["argv"][-6:-2]
          == ["--recorded-inputs-directory", str(recorded_inputs),
              "--suite-files-only-strace-saw-lists-directory", str(recorded_inputs)]
          and not recorded_inputs.exists(), repr(result))
    stand_in_elsewhere = workspace / "a-stand-in-runner-outside-the-worktree.py"
    stand_in_elsewhere.write_text(STAND_IN_RUNNER_SOURCE, encoding="utf-8")
    result = fixture.run(
        extra_arguments=["--test-suite-runner-program", str(stand_in_elsewhere)])
    check("--test-suite-runner-program is run in place of the worktree's runner, from the "
          "worktree, with the same arguments",
          result.code == 0 and result.runner_calls[0]["argv"]
          == [str(stand_in_elsewhere), "--log-dir", str(fixture.logs),
              "--record-inputs-with-strace", "--wait-for-lock-seconds", "3600"]
          and result.runner_calls[0]["checkout"] == str(fixture.worktree), repr(result))

    # --- What a killed run left -------------------------------------------------
    # Guarded, so that a program that leaves its own worktree behind fails the
    # cases above and below instead of stopping the suite here.
    if not fixture.worktree.exists():
        fixture_git(fixture.clone, "worktree", "add", "-q", "--detach", str(fixture.worktree),
                    fixture.commit_the_clone_was_made_at)
    (fixture.worktree / "left-by-the-killed-run.txt").write_text("left\n", encoding="utf-8")
    result = fixture.run()
    check("a worktree a killed run left at the path is replaced by one at main's commit",
          result.code == 0 and result.runner_calls[0]["commit"] == fixture.commit_of_main
          and fixture.worktree_is_gone(), repr(result))
    fixture.worktree.mkdir(exist_ok=True)
    (fixture.worktree / "not-a-worktree.txt").write_text("left\n", encoding="utf-8")
    result = fixture.run()
    check("a plain directory left at the worktree's path is replaced too",
          result.code == 0 and result.runner_calls[0]["commit"] == fixture.commit_of_main
          and fixture.worktree_is_gone(), repr(result))

    # --- What git could not delete -----------------------------------------------------
    result = fixture.run(
        stand_in_runner_behaviour={"leaves_a_directory_its_owner_may_not_write_to": True})
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a worktree the run left a directory in that its owner may not write to is "
          "removed by this program, registration and all, and the run's verdict stands",
          result.code == 0 and fixture.worktree_is_gone() and result.stderr == ""
          and PASSING_SUMMARY_LINE in record_lines
          and not any("was not removed" in line for line in record_lines),
          f"{result!r}\n{record_lines!r}")
    make_directory_writable_and_remove_it(fixture.worktree)

    # The program's own os.chmod is refused, which stands for a directory
    # whose mode it may not change, so the refusal is printed in the state the
    # remedy has to work in: once with the registration already dropped by
    # git, once with git still holding it.
    for registration, behaviour in (
            ("after git dropped the registration",
             {"leaves_a_directory_its_owner_may_not_write_to": True}),
            ("while git still has the registration",
             {"leaves_a_directory_its_owner_may_not_write_to": True,
              "removes_the_git_file_of_the_checkout": True})):
        result = fixture.run(stand_in_runner_behaviour=behaviour, chmod_is_refused=True)
        record_lines = (fixture.record("ned-box") or "").splitlines()
        remedy = (f"chmod -R u+rwx {fixture.worktree} && rm -rf {fixture.worktree} && "
                  f"env -u GIT_DIR -u GIT_WORK_TREE git -C {fixture.clone} worktree prune")
        registered = fixture.worktree_is_registered()
        check(f"a worktree that was not removed, {registration}: the program exits 4, the "
              "record says the worktree was not removed, and stderr is what failed and the "
              "command that removes it",
              result.code == 4 and fixture.worktree.is_dir()
              and registered == (registration == "while git still has the registration")
              and any(line.startswith(f"the worktree {fixture.worktree} was not removed: ")
                      for line in record_lines)
              and PASSING_SUMMARY_LINE in record_lines
              and result.stderr.startswith("scheduled-full-test-run-of-main: the worktree "
                                           f"{fixture.worktree} was not removed: ")
              and result.stderr.endswith(f"\nRemove it with: {remedy}\n")
              and result.stderr.count("\n") == 2,
              f"registered: {registered}\n{result!r}\n{record_lines!r}")
        removed_by_hand = subprocess.run(
            ["/bin/sh", "-c", command_printed_on_stderr_after(result.stderr, "Remove it with: ")],
            env=program.run_all_test_suites.environment_without_git_redirecting_variables(),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
        check(f"the command stderr gives, run as written {registration}, removes the "
              "worktree's directory and leaves no registration",
              removed_by_hand.returncode == 0 and fixture.worktree_is_gone(),
              f"{removed_by_hand.returncode} {removed_by_hand.stderr}\n"
              f"{fixture_git(fixture.clone, 'worktree', 'list')}")
        make_directory_writable_and_remove_it(fixture.worktree)
        fixture_git(fixture.clone, "worktree", "prune")
        result = fixture.run()
        check(f"the next run goes ahead once that command has been run {registration}",
              result.code == 0 and fixture.worktree_is_gone(), repr(result))

    # --- git worktree add fails ----------------------------------------------------------
    fixture.worktree.write_text("a regular file where the worktree goes\n", encoding="utf-8")
    result = fixture.run()
    fixture.worktree.unlink()
    record_lines = (fixture.record("ned-box") or "").splitlines()
    what_failed = (f"not run — git worktree add --detach {fixture.worktree} "
                   f"{fixture.commit_of_main} failed in {fixture.clone}: fatal: "
                   f"'{fixture.worktree}' already exists")
    check("when git worktree add fails the record holds git's error line, not the progress "
          "line git writes before it, and the runner is not run",
          result.code == 4 and result.runner_calls == [] and what_failed in record_lines
          and not any("Preparing worktree" in line for line in record_lines),
          f"{result!r}\n{record_lines!r}")
    check("when git worktree add fails stderr is what failed, with git's error line, and "
          "what to do",
          result.stderr == f"scheduled-full-test-run-of-main: {what_failed}\n"
          "Fix what git reports, then run this again.\n", result.stderr)

    # --- One scheduled run at a time -------------------------------------------------
    files_before = {name: fixture.record(name) for name in ("ned-box", "mac")}
    with open(fixture.directory / program.SCHEDULED_FULL_TEST_RUN_LOCK_FILE_NAME, "a") as holder:
        fcntl.flock(holder.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = fixture.run()
    check("while another scheduled run holds this program's lock, a run exits 6 having run "
          "nothing and written nothing",
          result.code == 6 and result.runner_calls == [] and result.stdout == ""
          and {name: fixture.record(name) for name in ("ned-box", "mac")} == files_before
          and result.stderr == "scheduled-full-test-run-of-main: not run — another scheduled full "
          f"test run holds {fixture.directory}/scheduled-full-test-run-of-main.lock.\n"
          "Run this again after that run has finished.\n", repr(result))
    result = fixture.run()
    check("once that run's lock is released, a run goes ahead", result.code == 0,
          repr(result))

    # --- The record's local copy cannot be written --------------------------------
    record_before = fixture.record("ned-box")
    fixture.local_copy("2026-09-30").unlink(missing_ok=True)
    fixture.local_copy("2026-09-30").mkdir()
    result = fixture.run(exits=(1,), lines=FAILING_RUNNER_LINES)
    fixture.local_copy("2026-09-30").rmdir()
    check("when the record's local copy cannot be written the program exits 5, leaves the "
          "log-store's record as it was, and says what failed and what to do",
          result.code == 5 and result.stdout == "" and fixture.record("ned-box") == record_before
          and result.stderr.startswith(
              "scheduled-full-test-run-of-main: the record was not written: its local copy "
              f"{fixture.local_copy('2026-09-30')} could not be written "
              "(IsADirectoryError: ")
          and result.stderr.endswith(
              "\nTell the user what the line above says.\n"
              "Fix what the error names, then run this again.\n")
          and fixture.worktree_is_gone(), repr(result))

    # --- A failed fetch -----------------------------------------------------------
    cut_off = workspace / "a-clone-whose-origin-is-gone"
    fixture_git(workspace, "clone", "-q", str(fixture.origin), str(cut_off))
    fixture_git(cut_off, "remote", "set-url", "origin", str(workspace / "no-such-origin.git"))
    result = fixture.run(clone=cut_off)
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a failed fetch stops the run: the runner is not run and the program exits 4",
          result.code == 4 and result.runner_calls == [], repr(result))
    check("a failed fetch is written to the record",
          any(line.startswith(f"not run — git fetch origin failed in {cut_off}: ")
              for line in record_lines)
          and "origin/main: not resolved" in record_lines
          and "runner exit code: none, the runner was not run" in record_lines,
          repr(record_lines))
    check("a failed fetch prints what failed and what to do on stderr, and still cites the "
          "record",
          result.stderr.startswith("scheduled-full-test-run-of-main: not run — git fetch origin "
                                   f"failed in {cut_off}: ")
          and result.stderr.endswith("\nFix what git reports, then run this again.\n")
          and result.stdout.startswith("scheduled-full-test-run-of-main: record written to "),
          repr(result))
    check("a failed fetch leaves no worktree", fixture.worktree_is_gone(cut_off),
          fixture_git(cut_off, "worktree", "list"))

    # --- Another job's fetch in the same clone holds refs/remotes/origin/main ----------
    # git's own lock file stands for that fetch; a fetch that updates origin/main fails on it.
    racing = workspace / "a-clone-another-fetch-is-updating"
    fixture_git(workspace, "clone", "-q", str(fixture.origin), str(racing))
    # Behind origin, so a fetch that updates origin/main must take its lock.
    fixture_git(racing, "update-ref", "refs/remotes/origin/main",
                fixture.commit_the_clone_was_made_at)
    origin_main_before = fixture.commit_the_clone_was_made_at
    held = racing / ".git" / "refs" / "remotes" / "origin" / "main.lock"
    held.parent.mkdir(parents=True, exist_ok=True)
    held.write_text("", encoding="utf-8")
    try:
        result = fixture.run(clone=racing)
    finally:
        held.unlink()
    call = result.runner_calls[0] if result.runner_calls else {}
    check("while another fetch holds refs/remotes/origin/main, the run fetches main into its "
          "own ref, runs the runner at main's newest commit, and leaves origin/main as it was",
          result.code == 0 and call.get("commit") == fixture.commit_of_main
          and fixture_git(racing, "rev-parse", "refs/remotes/origin/main") == origin_main_before
          and not (racing / ".git" / "FETCH_HEAD").exists(), repr(result))
    check("the run deletes the ref it fetched main into when it ends",
          subprocess.run(["git", "-C", str(racing), "for-each-ref",
                          "refs/scheduled-full-test-run-of-main/"],
                         capture_output=True, text=True).stdout == "", repr(result))

    real_git_for_fetch_arguments = program.git
    fetch_calls = []

    def git_recording_fetches(clone, *arguments):
        if arguments[:1] == ("fetch",):
            fetch_calls.append(arguments)
        return real_git_for_fetch_arguments(clone, *arguments)

    program.git = git_recording_fetches
    try:
        result = fixture.run()
    finally:
        program.git = real_git_for_fetch_arguments
    check("the fetch passes --no-tags, so it takes no tag's lock another fetch may hold",
          result.code == 0 and len(fetch_calls) == 1 and "--no-tags" in fetch_calls[0],
          repr(fetch_calls))

    # --- A hand run with another --temporary-directory overlaps this run --------------
    # It holds another lock, so nothing stops its fetch landing between this run's fetch and
    # its rev-parse; it is played by writing the clone's older commit into the ref it would use.
    # The other run's ref is read from the fetch that run really makes, so the case still
    # fails if both runs come to share one ref.
    other_temporary = workspace / "another-temporary-directory"
    other_temporary.mkdir()
    real_git_for_overlap = program.git
    other_run_fetches = []

    def git_recording_the_other_runs_fetch(clone, *arguments):
        if arguments[:1] == ("fetch",):
            other_run_fetches.append(arguments)
        return real_git_for_overlap(clone, *arguments)

    program.git = git_recording_the_other_runs_fetch
    try:
        other_result = fixture.run(extra_arguments=("--temporary-directory", str(other_temporary)))
    finally:
        program.git = real_git_for_overlap
    refspecs_of_other_run = [argument for argument in (other_run_fetches or [()])[0]
                             if argument.removeprefix("+").startswith("refs/heads/main:")]
    ref_of_other_run = (refspecs_of_other_run[0].split(":", 1)[1]
                        if other_result.code == 0 and len(refspecs_of_other_run) == 1 else None)
    check("a run with another --temporary-directory fetches main into one ref of its own",
          ref_of_other_run is not None, (repr(other_result), other_run_fetches))

    def another_run_fetches_after_this_ones_fetch(clone, *arguments):
        completed = real_git_for_overlap(clone, *arguments)
        if arguments[:1] == ("fetch",) and ref_of_other_run is not None:
            fixture_git(clone, "update-ref", ref_of_other_run,
                        fixture.commit_the_clone_was_made_at)
        return completed

    program.git = another_run_fetches_after_this_ones_fetch
    try:
        result = fixture.run()
    finally:
        program.git = real_git_for_overlap
    call = result.runner_calls[0] if result.runner_calls else {}
    check("a run with another --temporary-directory that fetches between this run's fetch and "
          "its rev-parse does not change the commit this run tests",
          ref_of_other_run is not None and result.code == 0
          and call.get("commit") == fixture.commit_of_main, repr(result))

    real_git = program.git

    def fetch_fails_after_its_from_line(clone, *arguments):
        if arguments[:1] == ("fetch",):
            return subprocess.CompletedProcess(
                ["git", "-C", str(clone), *arguments], 1, "",
                "From https://github.com/nedsnodes/nedsnodes\n"
                "error: cannot lock ref 'refs/remotes/origin/main': is at 1 but expected 2\n"
                "error: some local refs could not be updated\n")
        return real_git(clone, *arguments)

    program.git = fetch_fails_after_its_from_line
    try:
        result = fixture.run()
    finally:
        program.git = real_git
    record_lines = (fixture.record("ned-box") or "").splitlines()
    check("a fetch that fails after its From line is recorded and printed with git's error: "
          "line, not the From line",
          result.code == 4 and result.runner_calls == []
          and any(line.startswith("not run — git fetch origin failed in ")
                  and line.endswith(": error: cannot lock ref 'refs/remotes/origin/main': "
                                    "is at 1 but expected 2")
                  for line in record_lines)
          and "error: cannot lock ref" in result.stderr and "From https" not in result.stderr,
          (repr(result), record_lines))

    def ref_delete_fails(clone, *arguments):
        if arguments[:2] == ("update-ref", "-d"):
            return subprocess.CompletedProcess(
                ["git", "-C", str(clone), *arguments], 1, "",
                f"error: cannot lock ref '{arguments[2]}': Permission denied\n")
        return real_git(clone, *arguments)

    program.git = ref_delete_fails
    try:
        result = fixture.run()
    finally:
        program.git = real_git
    record_lines = (fixture.record("ned-box") or "").splitlines()
    ref = program.scheduled_full_test_run_main_fetch_destination_git_ref_name_for_temporary_directory(
        fixture.temporary / program.SCHEDULED_FULL_TEST_RUN_DIRECTORY_NAME)
    check("a failed delete of the ref main was fetched into is recorded, printed once with the "
          "command that deletes it, and makes the run exit 4 although the suites ran",
          result.code == 4 and len(result.runner_calls) == 1
          and result.stderr.count(f"git update-ref -d {ref} failed in {fixture.clone}") == 1
          and f"git update-ref -d {ref} failed in {fixture.clone}: error: cannot lock ref "
              f"'{ref}': Permission denied" in record_lines
          and f"delete the ref with: env -u GIT_DIR -u GIT_WORK_TREE git -C {fixture.clone} "
              f"update-ref -d {ref}\n" in result.stderr,
          (repr(result), record_lines))

    # The printed command is run as a reader would, from a shell whose GIT_DIR names
    # another repository, which git would otherwise use in place of -C.
    other_repository = workspace / "a-repository-the-readers-git-dir-names"
    other_repository.mkdir()
    fixture_git(other_repository, "init", "--quiet")
    remedy = result.stderr.split("delete the ref with: ", 1)[-1].split("\n", 1)[0]
    shell_with_a_git_dir = {**os.environ, "GIT_DIR": str(other_repository / ".git")}
    ran = subprocess.run(["/bin/sh", "-c", remedy], env=shell_with_a_git_dir,
                         capture_output=True, text=True, check=False)
    check("the printed delete command deletes the ref in the clone from a shell whose "
          "GIT_DIR names another repository",
          ran.returncode == 0 and fixture_git(fixture.clone, "for-each-ref", ref) == "",
          (remedy, ran))

    git_calls = []

    def git_recording_each_call(clone, *arguments):
        git_calls.append(arguments[:2])
        return real_git(clone, *arguments)

    program.git = git_recording_each_call
    try:
        result = fixture.run()
    finally:
        program.git = real_git
    check("the ref main was fetched into is deleted only after the worktree of its commit "
          "is added, so a gc between the two cannot prune the commit",
          result.code == 0 and ("worktree", "add") in git_calls
          and ("update-ref", "-d") in git_calls
          and git_calls.index(("worktree", "add")) < git_calls.index(("update-ref", "-d"))
          and fixture_git(fixture.clone, "for-each-ref", ref) == "",
          (repr(result), git_calls))

    def run_with_git(stand_in_git):
        program.git = stand_in_git
        try:
            return fixture.run()
        finally:
            program.git = real_git

    def interrupted_at_rev_parse(clone, *arguments):
        if arguments[:1] == ("rev-parse",):
            raise InjectedInterrupt
        return real_git(clone, *arguments)

    result = run_with_git(interrupted_at_rev_parse)
    check("an interrupt after the fetch still deletes the ref main was fetched into",
          isinstance(result.raised, InjectedInterrupt)
          and fixture_git(fixture.clone, "for-each-ref", ref) == "",
          repr(result))

    def interrupted_after_the_fetch_wrote_the_ref(clone, *arguments):
        fetched = real_git(clone, *arguments)
        if arguments[:1] == ("fetch",):
            raise InjectedInterrupt
        return fetched

    result = run_with_git(interrupted_after_the_fetch_wrote_the_ref)
    check("an interrupt that lands after git fetch wrote the ref, before the fetch returns, "
          "still deletes the ref",
          isinstance(result.raised, InjectedInterrupt)
          and fixture_git(fixture.clone, "for-each-ref", ref) == "",
          repr(result))

    def interrupted_at_rev_parse_and_ref_delete_fails(clone, *arguments):
        if arguments[:1] == ("rev-parse",):
            raise InjectedInterrupt
        return ref_delete_fails(clone, *arguments)

    result = run_with_git(interrupted_at_rev_parse_and_ref_delete_fails)
    check("a failed ref delete while an interrupt unwinds is printed with the command that "
          "deletes the ref, since the interrupt writes no record",
          isinstance(result.raised, InjectedInterrupt)
          and f"git update-ref -d {ref} failed in {fixture.clone}" in result.stderr
          and f"delete the ref with: env -u GIT_DIR -u GIT_WORK_TREE git -C {fixture.clone} "
              f"update-ref -d {ref}\n" in result.stderr,
          repr(result))
    fixture_git(fixture.clone, "update-ref", "-d", ref)

    def interrupted_runner_step(*_arguments):
        raise InjectedInterrupt

    real_runner_step = program.run_test_suite_runner_waiting_for_the_machine_lock
    program.run_test_suite_runner_waiting_for_the_machine_lock = interrupted_runner_step
    try:
        result = run_with_git(ref_delete_fails)
    finally:
        program.run_test_suite_runner_waiting_for_the_machine_lock = real_runner_step
    check("a failed ref delete is printed once, with the command that deletes the ref, when an "
          "interrupt lands later, in the runner step",
          isinstance(result.raised, InjectedInterrupt)
          and result.stderr.count(f"git update-ref -d {ref} failed in {fixture.clone}") == 1
          and result.stderr.count(f"update-ref -d {ref}\n") == 1,
          repr(result))
    fixture_git(fixture.clone, "update-ref", "-d", ref)

    def interrupted_at_the_ref_delete(clone, *arguments):
        if arguments[:2] == ("update-ref", "-d"):
            raise InjectedInterrupt
        return real_git(clone, *arguments)

    interrupt_that_is_not_injected = KeyboardInterrupt()

    def really_interrupted_at_rev_parse(clone, *arguments):
        if arguments[:1] == ("rev-parse",):
            raise interrupt_that_is_not_injected
        return real_git(clone, *arguments)

    try:
        run_with_git(really_interrupted_at_rev_parse)
        real_interrupt_left_the_fixture = False
    except KeyboardInterrupt as error:
        if error is not interrupt_that_is_not_injected:
            raise
        real_interrupt_left_the_fixture = True
    check("a real Ctrl-C inside the program is not kept as the case's result, so it stops "
          "the suite",
          real_interrupt_left_the_fixture)

    result = run_with_git(interrupted_at_the_ref_delete)
    check("an interrupt during the ref delete, after the worktree was added, still removes "
          "the worktree",
          isinstance(result.raised, InjectedInterrupt) and not fixture.worktree.exists()
          and str(fixture.worktree) not in fixture_git(fixture.clone, "worktree", "list"),
          (repr(result), fixture_git(fixture.clone, "worktree", "list")))
    fixture_git(fixture.clone, "update-ref", "-d", ref)


def run_cases_on_the_mac(workspace: Path):
    fixture = Fixture(workspace / "on-the-mac")

    # Under Tokyo's zone the machine's own date is 2026-10-01; the record is
    # dated by the Pacific one.
    with local_time_zone("Asia/Tokyo"):
        result = fixture.run(hostname="a-mac-that-is-not-ned-box")
    record = fixture.record("mac")
    check("off ned-box the record is written over ssh to nedlern@ned-box, with the options "
          "the log-store's other writers pass, as scheduled-full-test-runs-of-main/mac/<date>.txt",
          result.code == 0 and record is not None and PASSING_SUMMARY_LINE in record
          and result.ssh_calls == [
              "-o BatchMode=yes -o ConnectTimeout=10 nedlern@ned-box mkdir -p "
              f"{fixture.log_store}/scheduled-full-test-runs-of-main/mac && cat > "
              f"{fixture.log_store}/scheduled-full-test-runs-of-main/mac/2026-09-30.txt"],
          f"{result!r}\n{record!r}")
    check("the record is dated by the Pacific date when the machine's zone is another day",
          fixture.record_files() == ["scheduled-full-test-runs-of-main/mac/2026-09-30.txt"]
          and record.startswith("scheduled-full-test-run-of-main: mac, 2026-09-30 in "
                                "America/Los_Angeles, started 2026-10-01T03:30:00Z\n"),
          f"{fixture.record_files()} {record!r}")
    check("the citation names ned-box and the mac's directory",
          result.stdout == "scheduled-full-test-run-of-main: record written to nedlern@ned-box:"
          f"{fixture.log_store}/scheduled-full-test-runs-of-main/mac/2026-09-30.txt\n", result.stdout)

    # --- ned-box cannot be reached ------------------------------------------------
    unreachable = Fixture(workspace / "on-the-mac-with-ned-box-unreachable")
    result = unreachable.run(hostname="a-mac-that-is-not-ned-box",
                             ssh_body=SSH_THAT_CANNOT_REACH_NED_BOX)
    target = f"{unreachable.log_store}/scheduled-full-test-runs-of-main/mac/2026-09-30.txt"
    remedy = ("ssh -o BatchMode=yes -o ConnectTimeout=10 nedlern@ned-box "
              f"'mkdir -p {unreachable.log_store}/scheduled-full-test-runs-of-main/mac && cat > "
              f"{target}' < {unreachable.local_copy('2026-09-30')}")
    check("when ned-box cannot be reached the program exits 5, cites nothing and writes "
          "nothing into the log-store",
          result.code == 5 and result.stdout == "" and unreachable.record_files() == []
          and len(result.runner_calls) == 1, repr(result))
    check("when ned-box cannot be reached stderr is what failed, then one instruction a "
          "line: tell the user, and the command that writes the record",
          result.stderr == "scheduled-full-test-run-of-main: the record was not written to "
          f"nedlern@ned-box:{target} (ssh nedlern@ned-box exited 255: ssh: connect to host "
          "ned-box port 22: No route to host).\n"
          "Tell the user what the line above says, and the remedy in the line below.\n"
          "When ned-box answers ssh again, write the record by running on this machine: "
          f"{remedy}\n", result.stderr)
    check("the worktree is removed after a failed record write",
          unreachable.worktree_is_gone(), fixture_git(unreachable.clone, "worktree", "list"))
    local_copy = (unreachable.local_copy("2026-09-30").read_text(encoding="utf-8")
                  if unreachable.local_copy("2026-09-30").is_file() else None)
    check("the record that could not be written is kept beside the logs",
          local_copy is not None and PASSING_SUMMARY_LINE in local_copy.splitlines(),
          repr(local_copy))

    # The next day's run cannot reach ned-box either, and fails two suites.
    # Both days' commands are run only after it, each as stderr gave it.
    remedy_of_the_first_day = command_printed_on_stderr_after(
        result.stderr, "write the record by running on this machine: ")
    result = unreachable.run(hostname="a-mac-that-is-not-ned-box", exits=(1,),
                             lines=FAILING_RUNNER_LINES,
                             now=PACIFIC_EVENING_THAT_IS_TOMORROW_IN_UTC + timedelta(days=1),
                             ssh_body=SSH_THAT_CANNOT_REACH_NED_BOX)
    remedy_of_the_next_day = command_printed_on_stderr_after(
        result.stderr, "write the record by running on this machine: ")
    next_day_local_copy = (
        unreachable.local_copy("2026-10-01").read_text(encoding="utf-8")
        if unreachable.local_copy("2026-10-01").is_file() else None)
    check("the next day's run that cannot reach ned-box either exits 5, keeps its own "
          "record beside the logs and leaves the first day's as it was",
          result.code == 5 and unreachable.record_files() == []
          and next_day_local_copy is not None
          and FAILING_SUMMARY_LINE in next_day_local_copy.splitlines()
          and next_day_local_copy.startswith(
              "scheduled-full-test-run-of-main: mac, 2026-10-01 in America/Los_Angeles, ")
          and unreachable.local_copy("2026-09-30").is_file()
          and unreachable.local_copy("2026-09-30").read_text(encoding="utf-8") == local_copy,
          f"{result!r}\n{next_day_local_copy!r}")
    scratch = unreachable.scratch_for_next_run()
    reachable_again = unreachable.fake_ssh_directory(scratch, SSH_THAT_RUNS_THE_COMMAND_HERE)
    environment = program.run_all_test_suites.environment_without_git_redirecting_variables()
    environment["PATH"] = f"{reachable_again}{os.pathsep}{environment.get('PATH', '')}"
    written_by_hand = subprocess.run(["/bin/sh", "-c", remedy_of_the_first_day],
                                     env=environment, capture_output=True, text=True,
                                     check=False)
    check("the command the first day's stderr gave, run after the next day's run, writes "
          "the first day's record under the first day's name, and nothing else",
          remedy_of_the_first_day == remedy and written_by_hand.returncode == 0
          and local_copy is not None and unreachable.record("mac", "2026-09-30") == local_copy
          and local_copy.startswith(
              "scheduled-full-test-run-of-main: mac, 2026-09-30 in America/Los_Angeles, ")
          and unreachable.record_files() == ["scheduled-full-test-runs-of-main/mac/2026-09-30.txt"],
          f"{remedy_of_the_first_day!r}\n{written_by_hand.returncode} "
          f"{written_by_hand.stderr}\n{unreachable.record('mac', '2026-09-30')!r}")
    written_by_hand = subprocess.run(["/bin/sh", "-c", remedy_of_the_next_day],
                                     env=environment, capture_output=True, text=True,
                                     check=False)
    check("the command the next day's stderr gave writes the next day's record under the "
          "next day's name, and leaves the first day's as it was",
          written_by_hand.returncode == 0 and next_day_local_copy is not None
          and unreachable.record("mac", "2026-10-01") == next_day_local_copy
          and unreachable.record("mac", "2026-09-30") == local_copy
          and unreachable.record_files() == ["scheduled-full-test-runs-of-main/mac/2026-09-30.txt",
                                             "scheduled-full-test-runs-of-main/mac/2026-10-01.txt"],
          f"{remedy_of_the_next_day!r}\n{written_by_hand.returncode} "
          f"{written_by_hand.stderr}\n{unreachable.record('mac', '2026-10-01')!r}")


def run_cases_as_a_program(workspace: Path):
    """The program run as cron runs it: its own process, its real clock and
    wait, the moment taken from the machine. ned-box is the fake ssh on either
    machine, so the case holds on both."""
    fixture = Fixture(workspace / "as-a-program")
    environment, _ = fixture.environment_of_a_run_as_a_program(
        {"exits": [0], "lines": PASSING_RUNNER_LINES})
    completed = subprocess.run([sys.executable, str(SCRIPT_PATH), *fixture.arguments()],
                               env=environment, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, check=False)
    written = fixture.record_files()
    record = ((fixture.log_store / written[0]).read_text(encoding="utf-8")
              if len(written) == 1 else "")
    check("run as a program it exits 0, writes one record dated today and cites it",
          completed.returncode == 0 and len(written) == 1
          and re.fullmatch(r"scheduled-full-test-runs-of-main/(ned-box|mac)/\d{4}-\d{2}-\d{2}\.txt",
                           written[0]) is not None
          and completed.stdout == "scheduled-full-test-run-of-main: record written to "
          f"nedlern@ned-box:{fixture.log_store}/{written[0]}\n",
          f"{completed.returncode} {written!r}\n{completed.stdout}\n{completed.stderr}")
    check("that record holds the SUMMARY line and both counts of seconds as whole numbers",
          PASSING_SUMMARY_LINE in record.splitlines()
          and re.search(r"^seconds waiting for the machine's lock: 0$", record, re.M)
          and re.search(r"^wall-clock seconds: \d+$", record, re.M), record)
    check("run as a program it leaves no worktree", fixture.worktree_is_gone(),
          fixture_git(fixture.clone, "worktree", "list"))
    invalid = subprocess.run([sys.executable, str(SCRIPT_PATH), "--no-such-option"],
                             env=environment, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, check=False)
    check("an option it does not have is a bad invocation, exit 2, and nothing is run",
          invalid.returncode == 2 and fixture.record_files() == written,
          f"{invalid.returncode} {invalid.stderr}")


def run_log_store_readme_cases():
    readme = record_shipper.STORE_README
    kind = program.SCHEDULED_FULL_TEST_RUNS_KIND_DIRECTORY_NAME
    check("the log-store's README lists scheduled-full-test-runs-of-main/ once, naming this program as "
          "its owner",
          kind == "scheduled-full-test-runs-of-main" and readme.count(f"`{kind}/`") == 1
          and f"- `{kind}/` -- " in readme
          and "`scripts/scheduled-full-test-run-of-main.py`" in readme, readme)


def run_line_copying_cases(workspace: Path):
    """A line the runner prints reaches stream_to while the runner still runs."""
    go_on = workspace / "line-copying" / "go-on"
    go_on.parent.mkdir(parents=True)
    child = ("import pathlib, sys, time\n"
             "print('first on stdout', flush=True)\n"
             "print('first on stderr', file=sys.stderr, flush=True)\n"
             f"go_on = pathlib.Path({str(go_on)!r})\n"
             "deadline = time.monotonic() + 20\n"
             "while not go_on.exists() and time.monotonic() < deadline:\n"
             "    time.sleep(0.05)\n"
             "print('after' if go_on.exists() else 'never copied while running')\n"
             "sys.exit(0 if go_on.exists() else 9)\n")

    class StreamThatLetsTheChildGoOn:
        def __init__(self):
            self.lines = []

        def write(self, text):
            self.lines.append(text)
            if {"first on stdout\n", "first on stderr\n"} <= set(self.lines):
                go_on.touch()

        def flush(self):
            pass

    stream = StreamThatLetsTheChildGoOn()
    completed = program.subprocess_run_copying_each_output_line_as_it_arrives(
        [sys.executable, "-c", child], workspace, os.environ.copy(), stream)
    check("each line the runner prints, on stdout and on stderr, is copied while the "
          "runner still runs, so a run stopped early has shown how far it got",
          completed.returncode == 0
          and sorted(stream.lines) == ["after\n", "first on stderr\n", "first on stdout\n"],
          f"{completed!r} {stream.lines!r}")
    check("the copied lines are also kept, stdout and stderr apart, as subprocess.run "
          "would keep them",
          completed.stdout == "first on stdout\nafter\n"
          and completed.stderr == "first on stderr\n", repr(completed))

    class StreamThatCannotBeWritten:
        def write(self, text):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            pass

    def run_bounded(child, stream):
        """Return what the call raised or returned, or a note that it was still running."""
        outcomes = []

        def call():
            try:
                outcomes.append(program.subprocess_run_copying_each_output_line_as_it_arrives(
                    [sys.executable, "-c", child], workspace, os.environ.copy(), stream))
            except program.RunnerOutputCopyFailed as failure:
                outcomes.append(failure)

        # In a thread with a bound, so a runner blocked on a pipe nobody reads fails
        # the case instead of hanging the suite.
        caller = threading.Thread(target=call, daemon=True)
        caller.start()
        caller.join(30)
        return outcomes[0] if outcomes else "still running after 30 s"

    ten_lines_and_a_summary = ("for number in range(10):\n"
                               "    print(f'line {number}', flush=True)\n"
                               "print('SUMMARY: done', flush=True)\n")
    outcome = run_bounded(ten_lines_and_a_summary, StreamThatCannotBeWritten())
    check("when a write to stream_to fails, the failure is passed up as "
          "RunnerOutputCopyFailed naming the error, and the runner's 11 lines, SUMMARY "
          "line included, and its exit code 0 are all kept",
          isinstance(outcome, program.RunnerOutputCopyFailed)
          and "Broken pipe" in outcome.reason and outcome.completed.returncode == 0
          and len(outcome.completed.stdout.splitlines()) == 11
          and outcome.completed.stdout.endswith("SUMMARY: done\n"), repr(outcome))

    two_thousand_and_one_lines = ("import sys\n"
                                  "for number in range(2001):\n"
                                  "    print('x' * 200, flush=True)\n"
                                  "    print('y' * 200, file=sys.stderr, flush=True)\n")
    outcome = run_bounded(two_thousand_and_one_lines, StreamThatCannotBeWritten())
    check("after a failed write the pipes are still read, so a runner printing far more "
          "than a pipe holds runs to its end instead of blocking",
          isinstance(outcome, program.RunnerOutputCopyFailed)
          and outcome.completed.returncode == 0
          and len(outcome.completed.stdout.splitlines()) == 2001
          and len(outcome.completed.stderr.splitlines()) == 2001,
          outcome if isinstance(outcome, str) else repr(outcome.completed.returncode))

    interrupt_sent = threading.Event()

    class StreamThatInterruptsThisProgram:
        def __init__(self):
            self.sent = False

        def write(self, text):
            if not self.sent:
                self.sent = True
                os.kill(os.getpid(), signal.SIGINT)
                interrupt_sent.set()

        def flush(self):
            pass

    def interrupted_runner_outcome_and_pid_file(pid_file_name):
        # A runner that would print for a minute, so only an interrupt ends it early.
        pid_file = workspace / "line-copying" / pid_file_name
        noisy_child = ("import os, pathlib, sys, time\n"
                       f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
                       "deadline = time.monotonic() + 60\n"
                       "while time.monotonic() < deadline:\n"
                       "    print('x' * 200, flush=True)\n")
        interrupt_sent.clear()
        try:
            program.subprocess_run_copying_each_output_line_as_it_arrives(
                [sys.executable, "-c", noisy_child], workspace, os.environ.copy(),
                StreamThatInterruptsThisProgram())
            outcome = "returned"
        except KeyboardInterrupt:
            outcome = "interrupted"
        return outcome, pid_file

    def check_runner_stopped(case_name, outcome, pid_file):
        check(case_name,
              outcome == "interrupted" and pid_file.is_file()
              and not pid_is_running(int(pid_file.read_text())),
              f"{outcome} {pid_file.read_text() if pid_file.is_file() else 'no pid file'}")

    outcome, pid_file = interrupted_runner_outcome_and_pid_file("runner-pid")
    check_runner_stopped("an interrupt while waiting for the runner is passed on, and the "
                         "runner is stopped and reaped, not left running with nothing "
                         "reading its output", outcome, pid_file)

    # The first copier's start returns only once its line has raised the interrupt, so
    # the interrupt always lands while the copiers are being started, however loaded
    # the machine is.
    class CopierWhoseStartWaitsForTheInterrupt(threading.Thread):
        def start(self):
            super().start()
            interrupt_sent.wait(60)

    real_thread = program.threading.Thread
    program.threading.Thread = CopierWhoseStartWaitsForTheInterrupt
    try:
        outcome, pid_file = interrupted_runner_outcome_and_pid_file("runner-pid-2")
    finally:
        program.threading.Thread = real_thread
    check_runner_stopped("an interrupt that arrives while the copiers are being started "
                         "is passed on, and the runner is stopped and reaped",
                         outcome, pid_file)


def run_not_run_suite_record_cases():
    runner = program.run_all_test_suites
    not_run = {"suite": "scripts/b-test.py", "exit": 1, "seconds": 0.1, "skips": [],
               "test sandbox did not start": True}
    not_run_lines = [runner.suite_line(not_run),
                     f"{runner.NOT_RUN_SUITE_LINE_PREFIX}{not_run['suite']} "
                     f"{runner.why_suite_failed(not_run)} — log /a/log/directory/scripts__b-test.py.log"]
    summary = "SUMMARY: 1 passed, 0 failed, 1 not run, 2 total"
    printed = ["scripts/run-all-test-suites.py: /a/checkout at 0123456789ab", "PASS scripts/a-test.py (0.1s)",
               not_run_lines[0], "", "1 not run, because bwrap could not build the "
               "nn-test-sandbox; each log says why and what to do:", not_run_lines[1], summary]
    kept = program.runner_output_lines_for_the_record(
        types.SimpleNamespace(stdout="\n".join(printed) + "\n", stderr=""))
    check("a run with a suite whose nn-test-sandbox did not start keeps both of the runner's "
          "NOT RUN lines for it in the record, as the runner's own code prints them",
          [line for line in kept if line in not_run_lines] == not_run_lines
          and summary in kept, repr(kept))


def pid_is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def run_cases_without_a_temporary_directory_argument(workspace: Path):
    runner = program.run_all_test_suites
    real_parent_function = runner.temporary_log_directories_parent_from_tmpdir_or_home_cache
    # Each case names its platform, since the runner picks the parent by platform.
    for platform, where in (("linux", "the parent the runner makes its own log directories in, "
                                      "on disk, not the tmpfs /tmp"),
                            ("darwin", "the system temp directory, which the OS clears")):
        root = workspace / f"without-a-temporary-directory-argument-on-{platform}"
        fixture = Fixture(root)
        home_cache = root / "home-cache-run-all-test-suites-temporary-log-directories"
        # Stands in for /tmp, so a program that still used it would not touch the machine's
        # real scheduled run's directory there.
        system_temporary = root / "system-temporary-directory"
        system_temporary.mkdir()
        expected, other = ((home_cache, system_temporary) if platform == "linux"
                           else (system_temporary, home_cache))
        saved_parent = runner.TEMPORARY_LOG_DIRECTORIES_PARENT_WHEN_TMPDIR_IS_UNSET
        saved_tmpdir, saved_tempfile_tempdir = os.environ.pop("TMPDIR", None), tempfile.tempdir
        runner.TEMPORARY_LOG_DIRECTORIES_PARENT_WHEN_TMPDIR_IS_UNSET = home_cache
        runner.temporary_log_directories_parent_from_tmpdir_or_home_cache = functools.partial(
            real_parent_function, platform)
        tempfile.tempdir = str(system_temporary)
        try:
            result = fixture.run(temporary_directory_given=False)
        finally:
            runner.TEMPORARY_LOG_DIRECTORIES_PARENT_WHEN_TMPDIR_IS_UNSET = saved_parent
            runner.temporary_log_directories_parent_from_tmpdir_or_home_cache = real_parent_function
            tempfile.tempdir = saved_tempfile_tempdir
            if saved_tmpdir is not None:
                os.environ["TMPDIR"] = saved_tmpdir
        logs = expected / "nedschorus-scheduled-full-test-run-of-main" / "logs"
        check(f"on {platform}, with no --temporary-directory and TMPDIR unset, as under cron, "
              f"the run's directory is in {where}",
              result.code == 0 and f"logs: {logs} on ned-box" in (fixture.record("ned-box") or "")
              and not (other.exists() and any(other.iterdir())),
              f"{result!r}\nrecord: {fixture.record('ned-box')}")

with tempfile.TemporaryDirectory() as temporary_directory:
    # Resolved, because the program resolves the paths it is given and the
    # Mac's temporary directory is reached through a symbolic link.
    workspace_root = Path(temporary_directory).resolve()
    run_cases_on_ned_box(workspace_root)
    run_cases_on_the_mac(workspace_root)
    run_cases_without_a_temporary_directory_argument(workspace_root)
    run_cases_as_a_program(workspace_root)
    run_log_store_readme_cases()
    run_line_copying_cases(workspace_root)
    run_not_run_suite_record_cases()

if failures:
    print(f"\n{len(failures)} case(s) failed")
    sys.exit(1)
print("\nall cases passed")
