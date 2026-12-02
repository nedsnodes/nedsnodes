#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/codex_run_processes_left_running_kill_by_environment_marker__common.py.

The fake `codex` starts a command in a session of its own, as Codex does, and then exits or runs past
the time limit. The module's own cases run it through the module, and one case per program runs each
of the five programs that start `codex exec` with the fake first on PATH.

Run: python3 nn-systems/general-tools/tests/codex_run_processes_left_running_kill_by_environment_marker__common__test.py
Prints one line per case and exits non-zero if any case fails. Every case needs /proc, so on macOS
the suite prints SKIP.
"""

import contextlib
import errno
import importlib.util
import io
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from unittest.mock import patch

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[3]
MODULE_PATH = (REPOSITORY_ROOT / "nn-systems" / "general-tools"
               / "codex_run_processes_left_running_kill_by_environment_marker__common.py")

# Before anything runs git: the suite's scratch repository must be made where it says, not in one
# that a variable such as GIT_DIR names.
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    REPOSITORY_ROOT / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

if not sys.platform.startswith("linux"):
    print("SKIP  every case: the module kills nothing where there is no /proc")
    sys.exit(0)

FAKE_CODEX = r'''#!/usr/bin/env python3
import os, subprocess, sys, time
arguments = sys.argv[1:]
child = subprocess.Popen(["sleep", "600"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not (open(f"/proc/{child.pid}/comm").read().strip() == "sleep"
           and open(f"/proc/{child.pid}/environ", "rb").read()):
    time.sleep(0.01)
# Written whole under another name and renamed, so that a reader never finds the file empty.
with open(os.environ["FAKE_CODEX_LEFT_PID_FILE"] + ".partial", "w") as record:
    record.write(str(child.pid))
os.replace(os.environ["FAKE_CODEX_LEFT_PID_FILE"] + ".partial", os.environ["FAKE_CODEX_LEFT_PID_FILE"])
for option in ("-o", "--output-last-message"):
    if option in arguments:
        with open(arguments[arguments.index(option) + 1], "w") as message:
            message.write("finished")
if os.environ.get("FAKE_CODEX_RUNS_ON"):
    time.sleep(600)
while os.environ.get("FAKE_CODEX_EXITS_WHEN_FILE_EXISTS") and not os.path.exists(os.environ["FAKE_CODEX_EXITS_WHEN_FILE_EXISTS"]):
    time.sleep(0.01)
sys.exit(int(os.environ.get("FAKE_CODEX_EXIT", "0")))
'''

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def running(pid):
    try:
        with open(f"/proc/{pid}/stat") as stat:
            return stat.read().rpartition(")")[2].split()[0] != "Z"
    # The second when the process ends between the open and the read.
    except (FileNotFoundError, ProcessLookupError):
        return False


def ended(pid):
    """Whether `pid` ends within KILLED_PROCESS_END_WAIT_SECONDS: a killed process stops holding its
    environment before it is a zombie, so the module is done with it a moment before it has ended."""
    deadline = time.monotonic() + module.KILLED_PROCESS_END_WAIT_SECONDS
    while running(pid) and time.monotonic() < deadline:
        time.sleep(0.01)
    return not running(pid)


def kill_if_running(pid):
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)


class ControlledClock:
    """Stands in for the module's `time`: sleep() moves monotonic() on by exactly what it was given,
    so a case's polls fall where it expects however loaded the machine is."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def ended_process_read(pid):
    raise FileNotFoundError(errno.ENOENT, "No such file or directory")


def wait_until_environment_readable(pid, seconds=30):
    """Until exec, /proc shows the environment of this test; during exec, comm already names the
    new program while /proc/<pid>/environ still reads empty, so a sweep then finds nothing.
    Return "" once readable, or why it never became so: the process ended, or `seconds` passed."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            if (pathlib.Path(f"/proc/{pid}/comm").read_text().strip() == "sleep"
                    and pathlib.Path(f"/proc/{pid}/environ").read_bytes()):
                return ""
        except (FileNotFoundError, ProcessLookupError):
            return f"process {pid} ended before its environment could be read"
        if not running(pid):
            return f"process {pid} ended before its environment could be read"
        if time.monotonic() >= deadline:
            return f"process {pid}'s environment was not readable as sleep's after {seconds} s"
        time.sleep(0.01)


def readiness_wait_result_within(seconds, *arguments):
    """wait_until_environment_readable's result, or "" when it has not returned after `seconds`. A
    daemon thread runs it, so a wait that never ends fails the case instead of hanging the suite."""
    result = []
    waiter = threading.Thread(
        target=lambda: result.append(wait_until_environment_readable(*arguments)), daemon=True)
    waiter.start()
    waiter.join(seconds)
    return result[0] if result else ""


@contextlib.contextmanager
def sleeping_process(environment):
    process = subprocess.Popen(["sleep", "600"], env=environment, start_new_session=True)
    try:
        if not_ready := wait_until_environment_readable(process.pid):
            raise RuntimeError(not_ready)
        yield process
    finally:
        process.kill()
        process.wait()


module = load(MODULE_PATH, "left_running_kill_under_test")
# Unique to this run of the suite, so that another run at the same time, as another lane's, finds none of its processes.
OTHER, SURVIVOR, ENDS_ON_LAST_KILL = (f"{name}_{uuid.uuid4().hex}" for name in ("OTHER", "SURVIVOR", "ENDS_ON_LAST_KILL"))
run_environment = module.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit

with tempfile.TemporaryDirectory(prefix="codex-left-running-test-") as scratch_text:
    scratch = pathlib.Path(scratch_text).resolve()
    bin_directory = scratch / "bin"
    bin_directory.mkdir()
    (bin_directory / "codex").write_text(FAKE_CODEX)
    (bin_directory / "codex").chmod(0o755)
    home = scratch / "home"
    home.mkdir()
    left_pid_file = scratch / "left.pid"
    environment_with_fake_codex = {
        **os.environ, "PATH": f"{bin_directory}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home), "FAKE_CODEX_LEFT_PID_FILE": str(left_pid_file)}

    def left_pid_file_written(seconds=60):
        deadline = time.monotonic() + seconds
        while not left_pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        return left_pid_file.exists()

    def left_pid_after_run():
        pid = int(left_pid_file.read_text())
        left_pid_file.unlink()
        return pid

    # The suite's readiness wait, which the watcher cases rely on, ends with a reason, never spins.
    # Left unreaped until the check, so its /proc entry stays, as a zombie's.
    gone = subprocess.Popen(["true"])
    zombie_deadline = time.monotonic() + 30
    while running(gone.pid) and time.monotonic() < zombie_deadline:
        time.sleep(0.01)
    not_sleep = subprocess.Popen(["cat"], stdin=subprocess.PIPE)
    try:
        check("the readiness wait ends with a reason when the process has ended and is not yet reaped",
              os.path.exists(f"/proc/{gone.pid}")
              and "ended before its environment could be read" in readiness_wait_result_within(10, gone.pid))
        check("the readiness wait ends with a reason when its deadline passes",
              "was not readable as sleep's after 0.2 s" in readiness_wait_result_within(10, not_sleep.pid, 0.2))
    finally:
        gone.wait()
        not_sleep.kill()
        not_sleep.wait()

    # --- The module ---
    stderr = io.StringIO()
    go = scratch / "go"
    with contextlib.redirect_stderr(stderr):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            codex = subprocess.Popen([str(bin_directory / "codex")],
                                     env={**environment, "FAKE_CODEX_EXITS_WHEN_FILE_EXISTS": str(go)})
            if not left_pid_file_written():
                codex.kill()
                sys.exit(f"FAIL  the fake codex wrote no pid to {left_pid_file} in 60 s")
            pid = left_pid_after_run()
            ran_while_codex_ran = running(pid)
            go.touch()
            codex.wait()
            killed_before_the_end = ended(pid)
    check("a command Codex started is left running while Codex runs", ran_while_codex_ran)
    check("a command Codex left running in a session of its own is killed when Codex ends, before the block ends",
          killed_before_the_end, pid)
    check("the killed command's pid and command line go to stderr",
          f"a-program: Codex ended and left process {pid} running, so it was killed" in stderr.getvalue()
          and "The killed process's command line: sleep 600\n" in stderr.getvalue(), stderr.getvalue())
    check("a run whose killed commands ended keeps its exit code 0",
          module.exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status(0) == 0)

    with contextlib.redirect_stderr(io.StringIO()):
        try:
            with run_environment("a-program", environment_with_fake_codex) as environment:
                subprocess.run([str(bin_directory / "codex")], timeout=15,
                               env={**environment, "FAKE_CODEX_RUNS_ON": "1"})
        except subprocess.TimeoutExpired:
            raised = True
        else:
            raised = False
    pid = left_pid_after_run()
    check("a run past its time limit raises as before, and leaves no command",
          raised and ended(pid), (raised, pid))

    # Run inside a Codex task, os.environ already holds the outer run's marker.
    with run_environment("a-program") as environment:
        own_names = set(os.environ)
        new_names = set(environment) - own_names
        check("the marker is in Codex's environment alone, beside this process's own variables",
              len(new_names) == 1 and new_names.pop().startswith(module.CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX)
              and set(os.environ) == own_names, set(environment) - own_names)
    with run_environment("a-program", {"ONLY": "this"}) as environment:
        check("the environment given is the one Codex gets, with the marker added",
              len(environment) == 2 and environment["ONLY"] == "this", environment)

    with contextlib.redirect_stderr(io.StringIO()):
        with run_environment("outer") as outer:
            with sleeping_process(outer) as of_outer:
                with run_environment("inner", outer) as inner:
                    inner_process = sleeping_process(inner)
                    of_inner = inner_process.__enter__()
                check("a nested run kills its own process and not the outer run's",
                      ended(of_inner.pid) and running(of_outer.pid))
                inner_process.__exit__(None, None, None)
                check("two runs have markers of their own", len(set(inner) - set(outer)) == 1)
    with contextlib.redirect_stderr(io.StringIO()):
        with run_environment("outer") as outer:
            with sleeping_process({**outer, module.CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX + "0": "1"}) as of_nested:
                module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("outer", f"{(set(outer) - set(os.environ)).pop()}=1".encode())
                check("the outer run kills what a nested run left", ended(of_nested.pid))

    with sleeping_process({**os.environ, OTHER: "1"}) as bystander:
        check("a pid that no longer holds the marker is not killed",
              module.kill_process_whose_environment_holds_codex_run_marker(bystander.pid, b"MARKER=1") is False
              and running(bystander.pid))
        check("a pid whose process ended is not a failure",
              module.kill_process_whose_environment_holds_codex_run_marker(2**22 + 1, b"MARKER=1") is False)
        with patch.object(module.signal, "pidfd_send_signal", side_effect=ProcessLookupError):
            check("a process that ends just before the signal is not a failure",
                  module.kill_process_whose_environment_holds_codex_run_marker(bystander.pid, f"{OTHER}=1".encode()) is False)
        real_listdir = os.listdir
        with patch.object(module.os, "listdir", lambda path: [*real_listdir(path), "999999999"]):
            found = module.command_lines_of_processes_whose_environment_holds_codex_run_marker(f"{OTHER}=1".encode())
        check("an entry that ended after the listing, or that cannot be read, is passed over",
              bystander.pid in found and 1 not in found, found)

    with sleeping_process({**os.environ, SURVIVOR: "1"}) as survivor:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0.2), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", lambda pid, marker: True):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", f"{SURVIVOR}=1".encode())
        check("a process still running after the kill is printed as such, with its pid and command line",
              f"process {survivor.pid}, which Codex left running when it ended, could not be killed" in stderr.getvalue()
              and "The process's command line: sleep 600\n" in stderr.getvalue().split("could not be killed")[1], stderr.getvalue())
        check("a killed process is printed once, however often it is signalled",
              stderr.getvalue().count("so it was killed") == 1, stderr.getvalue())
        check("the survivor's line holds the phrase the callers look for",
              module.CODEX_LEFTOVER_PROCESS_SURVIVED_KILL_LINE_PHRASE in stderr.getvalue(), stderr.getvalue())

    # The kill is slower than the time left, as under load: the process it killed ended, and is no survivor.
    with sleeping_process({**os.environ, ENDS_ON_LAST_KILL: "1"}) as ends_on_last_kill:
        real_kill = module.kill_process_whose_environment_holds_codex_run_marker

        def slow_kill(pid, marker):
            time.sleep(0.3)
            return real_kill(pid, marker)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0.2), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", slow_kill):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors(
                "a-program", f"{ENDS_ON_LAST_KILL}=1".encode())
        check("a process that ends on the last SIGKILL before the deadline is not reported as a survivor",
              ended(ends_on_last_kill.pid) and "could not be killed" not in stderr.getvalue()
              # The one entry is the survivor of the case above.
              and len(module.killed_processes_still_running) == 1, stderr.getvalue())
    # A process first found by the listing that crosses the deadline, as one still in exec at the
    # listing before. The pids are made up: the listing and the kill are both replaced.
    listings, signalled = iter([{101: "first"}, {101: "first", 102: "found late"}]), []
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr), \
            patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0), \
            patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                         lambda marker: next(listings, {101: "first", 102: "found late"})), \
            patch.object(module, "kill_process_whose_environment_holds_codex_run_marker",
                         lambda pid, marker: signalled.append(pid) or True):
        module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
    check("a process first found after the deadline is sent SIGKILL before it is reported as a survivor",
          102 in signalled and "process 102, which Codex left running" in stderr.getvalue(), (signalled, stderr.getvalue()))

    # A pid the listing that ends the second wait finds first is sent SIGKILL, and then only the pids
    # found are read again, with no new listing: 104, which only that read could have found, is neither
    # signalled nor reported, and 103, still holding the marker after its SIGKILL, is reported as having
    # survived it. Each state is the processes holding the marker after that many listings.
    for last_look, reported in (({104: "d"}, ""), ({103: "c", 104: "d"}, "process 103")):
        states, listing_count, signalled = [{101: "a"}, {102: "b"}, {103: "c"}, last_look], [0], []

        def next_listing(marker):
            listing_count[0] += 1
            return states[min(listing_count[0], len(states)) - 1]
        stderr = io.StringIO()
        before = len(module.killed_processes_still_running)
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0), \
                patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                             next_listing), \
                patch.object(module, "environment_of_process",
                             lambda pid: b"M=1" if pid in states[min(listing_count[0], len(states) - 1)] else b"OTHER=1"), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker",
                             lambda pid, marker: signalled.append(pid) or True):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
        survivors = [pid for _, pid in module.killed_processes_still_running[before:]]
        del module.killed_processes_still_running[before:]
        check(f"a pid first found as the second wait ends is sent SIGKILL before the last look ({last_look})",
              signalled == [101, 102, 103] and "SIGKILL could not be sent" not in stderr.getvalue()
              and survivors == ([103] if reported else [])
              and (not reported or f"{reported}, which Codex left running" in stderr.getvalue()),
              (signalled, survivors, stderr.getvalue()))

    # A found pid's environment cannot be read for a reason other than its end, as EMFILE, and the
    # listing, which passes over unreadable processes, no longer lists it: it is reported as not known
    # to have ended, not taken as gone. When a later read shows it ended, it is not reported.
    def emfile(pid):
        raise OSError(errno.EMFILE, "Too many open files")
    def stat_emfile(pid):
        raise OSError(errno.EMFILE, "Too many open files")
    def stat_raising(error_class, number):
        def stat(pid):
            raise error_class(number, os.strerror(number))
        return stat
    for reads, stat, case_name, expected_survivors in (
            ([emfile], lambda pid: ("S", 1),
             "a found pid whose environment can no longer be read is reported, not taken as ended", [101]),
            ([emfile], stat_emfile,
             "a found pid whose environment and stat can no longer be read is reported, not taken as ended", [101]),
            ([emfile], lambda pid: ("Z", 1),
             "a found pid whose environment is refused once it is a zombie is taken as ended", []),
            ([emfile, ended_process_read], lambda pid: ("S", 1),
             "a found pid whose unreadable environment then shows its end is not reported", []),
            ([emfile], stat_raising(FileNotFoundError, errno.ENOENT),
             "a found pid that ends between its environment read and its stat read is taken as ended", []),
            ([emfile], stat_raising(ProcessLookupError, errno.ESRCH),
             "a found pid whose stat read gives ESRCH after its environment read failed is taken as ended", []),
            ([lambda pid: b""], lambda pid: ("R", 1),
             "a found pid whose environment reads empty, as during exec, to the end is reported, not taken as gone",
             [101]),
            ([lambda pid: b""], lambda pid: ("Z", 1),
             "a found pid whose environment reads empty because it is a zombie is taken as ended", []),
            ([lambda pid: b"", ended_process_read], lambda pid: ("R", 1),
             "a found pid whose environment reads empty and then shows its end is not reported", [])):
        listings, read_count = iter([{101: "a"}]), [0]

        def read_environment(pid):
            read_count[0] += 1
            return reads[min(read_count[0], len(reads)) - 1](pid)
        stderr = io.StringIO()
        before = len(module.killed_processes_still_running)
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "time", ControlledClock()), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0.2), \
                patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                             lambda marker: next(listings, {})), \
                patch.object(module, "environment_of_process", read_environment), \
                patch.object(module, "state_and_parent_pid", stat), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", lambda pid, marker: True):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
        survivors = [pid for _, pid in module.killed_processes_still_running[before:]]
        del module.killed_processes_still_running[before:]
        check(case_name, survivors == expected_survivors and (
                  not expected_survivors
                  or "could not be read to see whether it has ended" in stderr.getvalue()
                  or module.ENVIRONMENT_READ_EMPTY in stderr.getvalue()),
              (survivors, stderr.getvalue()))

    # Every listing after the deadline finds a pid not seen before: the loop must still end.
    listing_count = [0]

    def fresh_pid_each_listing(marker):
        listing_count[0] += 1
        if listing_count[0] > 50:
            raise RuntimeError("the last kill listed /proc 50 times")
        return {1000 + listing_count[0]: "fresh"}
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0), \
                patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                             fresh_pid_each_listing), \
                patch.object(module, "environment_of_process", ended_process_read), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", lambda pid, marker: True):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
        loop_ended = True
    except RuntimeError:
        loop_ended = False
    check("pids first found after the deadline get one more wait, and the last kill ends",
          loop_ended and listing_count[0] <= 4, listing_count[0])

    # SIGKILL cannot be sent to a pid first found after the deadline: it is tried again at each kill
    # until it is sent, and, when it never is, reported as not signalled rather than as having survived SIGKILL.
    for kill_results, tries, case_name, expected in (
            ([False, True], 2, "a pid whose kill could not be sent is tried again before it is reported",
             "it still runs after"),
            ([False, False], 3, "a pid whose kill could never be sent is reported as such, not as having survived SIGKILL",
             "SIGKILL could not be sent to it")):
        attempts = []
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
                patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0), \
                patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                             lambda marker: {103: "late"}), \
                patch.object(module, "environment_of_process", lambda pid: b"M=1"), \
                patch.object(module, "kill_process_whose_environment_holds_codex_run_marker",
                             lambda pid, marker: attempts.append(pid) or kill_results[min(len(attempts), 2) - 1]):
            module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
        check(case_name, len(attempts) == tries and expected in stderr.getvalue(), (attempts, stderr.getvalue()))
    # A pid whose command line changed between listings, as a wrapper's that exec'd its worker, and
    # that survives: the report names the command line it was last listed with.
    listings = iter([{101: "wrapper"}])
    stderr = io.StringIO()
    before = len(module.killed_processes_still_running)
    with contextlib.redirect_stderr(stderr), \
            patch.object(module, "time", ControlledClock()), \
            patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0.2), \
            patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                         lambda marker: next(listings, {101: "worker"})), \
            patch.object(module, "environment_of_process", lambda pid: b"M=1"), \
            patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", lambda pid, marker: False):
        module.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors("a-program", b"M=1")
    del module.killed_processes_still_running[before:]
    check("a survivor is reported with the command line of its latest listing",
          "The process's command line: worker\n" in stderr.getvalue() and "wrapper" not in stderr.getvalue(),
          stderr.getvalue())

    # The watcher finds a process its kill fails on, and the process's environment is then refused, so
    # no listing at the block's end finds it: the last kill looks at it again, and reports it.
    watcher_looked = threading.Event()

    def listing_seen_by_watcher_only(marker, children_left_alone=False):
        if not children_left_alone:
            return {}
        watcher_looked.set()
        return {101: "found by the watcher"}
    stderr = io.StringIO()
    before = len(module.killed_processes_still_running)
    with contextlib.redirect_stderr(stderr), \
            patch.object(module, "time", ControlledClock()), \
            patch.object(module, "KILLED_PROCESS_END_WAIT_SECONDS", 0.2), \
            patch.object(module, "running_child_of_this_process_that_may_be_codex", lambda marker: None), \
            patch.object(module, "command_lines_of_processes_whose_environment_holds_codex_run_marker",
                         listing_seen_by_watcher_only), \
            patch.object(module, "environment_of_process",
                         lambda pid: (_ for _ in ()).throw(PermissionError(errno.EACCES, "Permission denied"))), \
            patch.object(module, "state_and_parent_pid", lambda pid: ("S", 1)), \
            patch.object(module, "kill_process_whose_environment_holds_codex_run_marker", lambda pid, marker: False):
        with run_environment("a-program"):
            watcher_seen = watcher_looked.wait(timeout=30)
    survivors = [pid for _, pid in module.killed_processes_still_running[before:]]
    del module.killed_processes_still_running[before:]
    check("a process the watcher found but could not kill, unreadable by the block's end, is looked at again and reported",
          watcher_seen and survivors == [101] and "found by the watcher" in stderr.getvalue(),
          (watcher_seen, survivors, stderr.getvalue()))

    # The first entry is the real survivor, which the exit code checks below rely on.
    del module.killed_processes_still_running[1:]
    exit_code = module.exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status
    check("with a process still running, exit code 0 becomes the leftover-survived status",
          exit_code(0) == module.CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS == 75)
    check("with a process still running, a nonzero exit code stays", exit_code(3) == 3)
    module.killed_processes_still_running.clear()

    with patch.object(module.sys, "platform", "darwin"):
        with run_environment("a-program") as environment:
            process = sleeping_process(environment)
            left = process.__enter__()
        check("on macOS nothing is killed", running(left.pid))
        process.__exit__(None, None, None)

    cut = module.command_line_on_one_line_with_middle_cut
    check("a short command line is printed whole, on one line", cut(["sh", "-c", "a\nb"]) == "sh -c a b")
    check("a long command line keeps its start and its end",
          cut(["sandbox", "x" * 5000, "the-end"]).startswith("sandbox xxx")
          and cut(["sandbox", "x" * 5000, "the-end"]).endswith("xxx the-end")
          and len(cut(["sandbox", "x" * 5000, "the-end"])) < 500)

    # --- Each program that starts `codex exec` ---
    checkout = scratch / "checkout"
    checkout.mkdir()
    document = checkout / "document.md"
    document.write_text("text\n")

    def check_program_leaves_no_command(name, command, extra_environment=None, exit_code_expected=0):
        completed = subprocess.run(command, env={**environment_with_fake_codex, **(extra_environment or {})},
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        if not left_pid_file.exists():
            check(f"{name}: starts codex", False, (completed.returncode, completed.stderr[-1500:]))
            return completed
        pid = left_pid_after_run()
        check(f"{name}: leaves no command", ended(pid), completed.stderr[-1500:])
        check(f"{name}: says on stderr what it killed", f"left process {pid} running" in completed.stderr,
              completed.stderr[-1500:])
        check(f"{name}: keeps its exit code", completed.returncode == exit_code_expected,
              (completed.returncode, completed.stderr[-1500:]))
        kill_if_running(pid)
        return completed

    brief = scratch / "brief.md"
    brief.write_text("Do it.\n")
    report = scratch / "report.md"
    task_runner = REPOSITORY_ROOT / "scripts" / "run-codex-task-from-brief.py"
    task_arguments = ["-C", str(checkout), "--brief", str(brief), "-o", str(report)]
    check_program_leaves_no_command("the task runner", [sys.executable, str(task_runner), *task_arguments])
    check("the task runner: the report of a run Codex finished is kept", report.read_text() == "finished")
    check_program_leaves_no_command(
        "the task runner past its deadline",
        [sys.executable, str(task_runner), *task_arguments, "--deadline-minutes", "0.1"],
        {"FAKE_CODEX_RUNS_ON": "1"}, exit_code_expected=1)

    # Codex exits while what it left holds Codex's stderr open, so subprocess.run would wait for it.
    with contextlib.redirect_stderr(io.StringIO()):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            started = time.monotonic()
            try:
                subprocess.run([sys.executable, "-c",
                                "import subprocess, time; subprocess.Popen(['sleep', '600'], start_new_session=True); "
                                "time.sleep(1)"],
                               env=environment, capture_output=True, timeout=30)
                waited = time.monotonic() - started
            except subprocess.TimeoutExpired:
                waited = "the 30 s timeout"
    check("a process Codex left holding Codex's output pipes is killed when Codex exits, not at the timeout",
          waited != "the 30 s timeout" and waited < 10, waited)

    with contextlib.redirect_stderr(io.StringIO()):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            subprocess.run([sys.executable, "-c", "import time; time.sleep(1)"], env=environment)
            with sleeping_process(environment) as next_codex:
                # The watcher looks every CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS; it has seen the first exit by now.
                time.sleep(4 * module.CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS)
                check("while the block runs, a child of this process, the next Codex, is not killed",
                      running(next_codex.pid))

    # Codex exits before the watcher's first look, so it is never seen running: the look waits until
    # the shell has exited, which waitid with WNOWAIT sees without reaping it.
    fast_exiting_codex = ["sh", "-c", 'setsid sleep 600 & echo $! > "$FAKE_CODEX_LEFT_PID_FILE.partial" '
                          '&& mv "$FAKE_CODEX_LEFT_PID_FILE.partial" "$FAKE_CODEX_LEFT_PID_FILE"']
    codex_exited = threading.Event()
    real_child_check = module.running_child_of_this_process_that_may_be_codex

    def child_check_after_codex_exited(marker):
        codex_exited.wait(30)
        return real_child_check(marker)
    with contextlib.redirect_stderr(io.StringIO()), \
            patch.object(module, "running_child_of_this_process_that_may_be_codex", child_check_after_codex_exited):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            started = time.monotonic()
            codex = subprocess.Popen(fast_exiting_codex, env=environment,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            os.waitid(os.P_PID, codex.pid, os.WEXITED | os.WNOWAIT)
            codex_exited.set()
            try:
                codex.communicate(timeout=30)
                waited = time.monotonic() - started
            except subprocess.TimeoutExpired:
                # The shell has exited, so killing it closes nothing; what it left holds the pipes.
                codex.stdout.close()
                codex.stderr.close()
                codex.wait()
                waited = "the 30 s timeout"
    pid = left_pid_after_run()
    check("what a Codex that exits at once left holding its output pipes is killed, not waited for until the timeout",
          waited != "the 30 s timeout" and waited < 10 and ended(pid), waited)
    kill_if_running(pid)

    # pidfd_open fails once, as with too many open files: the next look kills what Codex left.
    real_pidfd_open = os.pidfd_open
    refusals = []

    def pidfd_open_refused_once(pid, *flags):
        if not refusals:
            refusals.append(pid)
            raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
        return real_pidfd_open(pid, *flags)
    with contextlib.redirect_stderr(io.StringIO()), patch.object(module.os, "pidfd_open", pidfd_open_refused_once):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            started = time.monotonic()
            try:
                subprocess.run(fast_exiting_codex, env=environment, capture_output=True, timeout=30)
                waited = time.monotonic() - started
            except subprocess.TimeoutExpired:
                waited = "the 30 s timeout"
    pid = left_pid_after_run()
    check("a kill refused once is tried again at the next look, so Codex's output pipes close before the timeout",
          refusals and waited != "the 30 s timeout" and waited < 10 and ended(pid), (refusals, waited))
    kill_if_running(pid)

    # Listing /proc fails once in the watcher before Codex starts, as with too many open files.
    real_listdir = os.listdir
    listing_refusals = []

    def proc_listing_refused_once_in_watcher(path="."):
        if path == "/proc" and threading.current_thread() is not threading.main_thread() and not listing_refusals:
            listing_refusals.append(path)
            raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
        return real_listdir(path)
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr), patch.object(module.os, "listdir", proc_listing_refused_once_in_watcher):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            deadline = time.monotonic() + 30
            while not listing_refusals and time.monotonic() < deadline:
                time.sleep(0.01)
            started = time.monotonic()
            try:
                subprocess.run(fast_exiting_codex, env=environment, capture_output=True, timeout=30)
                waited = time.monotonic() - started
            except subprocess.TimeoutExpired:
                waited = "the 30 s timeout"
    pid = left_pid_after_run()
    check("a /proc listing that fails in the watcher is printed and made again, so what Codex left is killed before the timeout",
          listing_refusals and waited != "the 30 s timeout" and waited < 10 and ended(pid)
          and "looking in /proc for processes Codex left running failed" in stderr.getvalue(),
          (listing_refusals, waited, stderr.getvalue()))
    kill_if_running(pid)

    # A child of this process whose environment cannot be read, as one made non-dumpable, may be a
    # Codex that still runs, so what holds the marker is not killed while it runs.
    unreadable, unreadable_raised_in_watcher = [], []
    real_environment_of_process = module.environment_of_process

    def environment_unreadable_for_child(pid):
        if int(pid) in unreadable:
            if threading.current_thread() is not threading.main_thread():
                unreadable_raised_in_watcher.append(pid)
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
        return real_environment_of_process(pid)

    def watcher_raised_again(raised, before, seconds=30):
        """Under load the watcher may make no look for a while: wait for four raises. One look raises
        at most three times, in its two child checks and its listing, so the fourth is in a later
        look, and the first look, kill included, has finished."""
        deadline = time.monotonic() + seconds
        while len(raised) < before + 4 and time.monotonic() < deadline:
            time.sleep(0.01)
        return len(raised) >= before + 4
    with contextlib.redirect_stderr(io.StringIO()), \
            patch.object(module, "environment_of_process", environment_unreadable_for_child):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            unreadable_codex = subprocess.Popen(["sleep", "600"], env=environment)
            unreadable.append(unreadable_codex.pid)
            subprocess.run(fast_exiting_codex, env=environment, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
            pid = left_pid_after_run()
            not_ready = wait_until_environment_readable(pid)
            left_alone_while_unreadable_child_ran = not not_ready and (
                watcher_raised_again(unreadable_raised_in_watcher, len(unreadable_raised_in_watcher))
                and running(pid))
            unreadable_codex.kill()
            unreadable_codex.wait()
            killed_once_it_ended = ended(pid)
    check("while a child whose environment cannot be read runs, what holds the marker is left alone, and killed once it ends",
          left_alone_while_unreadable_child_ran and killed_once_it_ended,
          (not_ready, left_alone_while_unreadable_child_ran, killed_once_it_ended))
    kill_if_running(pid)

    # A live child's stat read fails with too many open files, while the marker listing succeeds.
    stat_unreadable, stat_raised_in_watcher = [], []
    real_state_and_parent_pid = module.state_and_parent_pid

    def stat_unreadable_for_child(pid):
        if int(pid) in stat_unreadable and threading.current_thread() is not threading.main_thread():
            stat_raised_in_watcher.append(pid)
            raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
        return real_state_and_parent_pid(pid)
    with contextlib.redirect_stderr(io.StringIO()), \
            patch.object(module, "state_and_parent_pid", stat_unreadable_for_child):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            stat_unreadable_codex = subprocess.Popen(["sleep", "600"], env=environment)
            stat_unreadable.append(stat_unreadable_codex.pid)
            subprocess.run(fast_exiting_codex, env=environment, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
            pid = left_pid_after_run()
            not_ready = wait_until_environment_readable(pid)
            left_alone_while_stat_unreadable = not not_ready and (
                watcher_raised_again(stat_raised_in_watcher, len(stat_raised_in_watcher)) and running(pid))
            stat_unreadable_codex.kill()
            stat_unreadable_codex.wait()
    check("a child whose stat cannot be read, but that has not ended, may be Codex, so what holds the marker is left alone",
          left_alone_while_stat_unreadable and ended(pid), (not_ready, left_alone_while_stat_unreadable))
    kill_if_running(pid)

    # /proc cannot be listed at any look: the watcher stops after its limit, and the last kill still runs.
    def proc_listing_refused_in_watcher(path="."):
        if path == "/proc" and threading.current_thread() is not threading.main_thread():
            raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
        return real_listdir(path)
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr), patch.object(module.os, "listdir", proc_listing_refused_in_watcher), \
            patch.object(module, "CODEX_LEFTOVER_PROCESS_KILL_WATCHER_THREAD_CONSECUTIVE_FAILED_PROC_FILESYSTEM_READS_BEFORE_IT_STOPS", 3):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            left_in_block = subprocess.Popen(["sleep", "600"], env=environment, start_new_session=True)
            if not_ready := wait_until_environment_readable(left_in_block.pid):
                left_in_block.kill()
                left_in_block.wait()
                raise RuntimeError(not_ready)
            deadline = time.monotonic() + 30
            while "times in a row" not in stderr.getvalue() and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(4 * module.CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS)
            failed_look_lines = stderr.getvalue().count("looking in /proc for processes Codex left running failed")
    left_in_block.wait(timeout=30)
    check("a /proc listing that fails at every look is retried up to the limit, then the watcher stops and says so",
          failed_look_lines == 3 and "failed 3 times in a row" in stderr.getvalue()
          and "no more looks are made while this run lasts" in stderr.getvalue(),
          (failed_look_lines, stderr.getvalue()))
    check("after the watcher stops, the last kill still runs when the block ends",
          f"left process {left_in_block.pid} running, so it was killed" in stderr.getvalue(), stderr.getvalue())

    # SIGTERM reaches the program while its last kill runs, as the cold-read grid may send it then.
    stopped_in_last_kill = subprocess.run(
        [sys.executable, "-c",
         "import importlib.util, os, signal, subprocess, sys, time\n"
         "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
         "m = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(m)\n"
         "last_kill = m.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors\n"
         "def stopped_first(*arguments, **options):\n"
         "    os.kill(os.getpid(), signal.SIGTERM)\n"
         "    last_kill(*arguments, **options)\n"
         "m.kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors = stopped_first\n"
         "with m.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit('a-program') as environment:\n"
         "    left = subprocess.Popen(['sleep', '600'], env=environment, start_new_session=True,\n"
         "                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
         "    print(left.pid, flush=True)\n"
         "    while not (open(f'/proc/{left.pid}/comm').read().strip() == 'sleep'\n"
        "               and open(f'/proc/{left.pid}/environ', 'rb').read()):\n"
         "        time.sleep(0.01)\n",
         str(MODULE_PATH)],
        capture_output=True, text=True, timeout=60)
    pid = int(stopped_in_last_kill.stdout.split()[0])
    check("a program stopped by SIGTERM during its last kill finishes the kill, then exits as SIGTERM's SystemExit",
          stopped_in_last_kill.returncode == 128 + signal.SIGTERM and ended(pid),
          (stopped_in_last_kill.returncode, stopped_in_last_kill.stderr[-1500:]))
    kill_if_running(pid)

    # SIGTERM arrives at the first line of the block's cleanup, before anything there has run.
    module_lines = MODULE_PATH.read_text().splitlines()
    first_cleanup_line = next(number + 2 for number, line in enumerate(module_lines, 1)
                              if line.strip() == "yield started_environment" and module_lines[number].strip() == "finally:")
    stopped_at_cleanup_start = subprocess.run(
        [sys.executable, "-c",
         "import importlib.util, os, signal, subprocess, sys, time\n"
         "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
         "m = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(m)\n"
         "first_cleanup_line, sent = int(sys.argv[2]), []\n"
         "def on_line(frame, event, argument):\n"
         "    if event == 'line' and frame.f_lineno == first_cleanup_line and not sent:\n"
         "        sent.append(1)\n"
         "        os.kill(os.getpid(), signal.SIGTERM)\n"
         "    return on_line\n"
         "def on_call(frame, event, argument):\n"
         "    return on_line if frame.f_code.co_filename == sys.argv[1] else None\n"
         "with m.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit('a-program') as environment:\n"
         "    left = subprocess.Popen(['sleep', '600'], env=environment, start_new_session=True,\n"
         "                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
         "    print(left.pid, flush=True)\n"
         "    while not (open(f'/proc/{left.pid}/comm').read().strip() == 'sleep'\n"
         "               and open(f'/proc/{left.pid}/environ', 'rb').read()):\n"
         "        time.sleep(0.01)\n"
         "    sys.settrace(on_call)\n",
         str(MODULE_PATH), str(first_cleanup_line)],
        capture_output=True, text=True, timeout=60)
    pid = int(stopped_at_cleanup_start.stdout.split()[0])
    check("a program stopped by SIGTERM at the first line of the block's cleanup still runs the last kill, then exits as SIGTERM's SystemExit",
          stopped_at_cleanup_start.returncode == 128 + signal.SIGTERM and ended(pid),
          (stopped_at_cleanup_start.returncode, stopped_at_cleanup_start.stderr[-1500:]))
    kill_if_running(pid)

    # SIGTERM arrives after the stop handlers are installed and before the yield.
    flag_line = next(number for number, line in enumerate(module_lines, 1)
                     if line.strip() == "cleanup_holds_stop_signals = True")
    stopped_before_body = subprocess.run(
        [sys.executable, "-c",
         "import importlib.util, os, signal, sys\n"
         "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
         "m = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(m)\n"
         "flag_line, sent = int(sys.argv[2]), []\n"
         "def on_line(frame, event, argument):\n"
         "    if event == 'line' and frame.f_lineno == flag_line and not sent:\n"
         "        sent.append(1)\n"
         "        os.kill(os.getpid(), signal.SIGTERM)\n"
         "    return on_line\n"
         "def on_call(frame, event, argument):\n"
         "    return on_line if frame.f_code.co_filename == sys.argv[1] else None\n"
         "sys.settrace(on_call)\n"
         "with m.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit('a-program') as environment:\n"
         "    sys.settrace(None)\n"
         "    print('body ran', flush=True)\n",
         str(MODULE_PATH), str(flag_line)],
        capture_output=True, text=True, timeout=60)
    check("a program stopped by SIGTERM before the block's body starts exits at once, without running the body",
          stopped_before_body.returncode == 128 + signal.SIGTERM and "body ran" not in stopped_before_body.stdout,
          (stopped_before_body.returncode, stopped_before_body.stdout, stopped_before_body.stderr[-1500:]))

    # SIGTERM is handled in contextlib's __exit__, before the generator resumes: it is raised there,
    # and the generator's cleanup runs when contextlib's object, and so the generator, is closed.
    stopped_in_contextlib_exit = subprocess.run(
        [sys.executable, "-c",
         "import contextlib, importlib.util, os, signal, subprocess, sys, time\n"
         "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
         "m = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(m)\n"
         "exit_code, sent = contextlib._GeneratorContextManager.__exit__.__code__, []\n"
         "def on_call(frame, event, argument):\n"
         "    if frame.f_code is exit_code and not sent:\n"
         "        sent.append(1)\n"
         "        os.kill(os.getpid(), signal.SIGTERM)\n"
         "    return None\n"
         "with m.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit('a-program') as environment:\n"
         "    left = subprocess.Popen(['sleep', '600'], env=environment, start_new_session=True,\n"
         "                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
         "    print(left.pid, flush=True)\n"
         "    while not (open(f'/proc/{left.pid}/comm').read().strip() == 'sleep'\n"
         "               and open(f'/proc/{left.pid}/environ', 'rb').read()):\n"
         "        time.sleep(0.01)\n"
         "    sys.settrace(on_call)\n",
         str(MODULE_PATH)],
        capture_output=True, text=True, timeout=60)
    pid = int(stopped_in_contextlib_exit.stdout.split()[0])
    check("a program stopped by SIGTERM in contextlib's __exit__, before the generator resumes, still runs the last kill",
          stopped_in_contextlib_exit.returncode == 128 + signal.SIGTERM and ended(pid),
          (stopped_in_contextlib_exit.returncode, stopped_in_contextlib_exit.stderr[-1500:]))
    kill_if_running(pid)

    # The cold-read grid stops a cell by SIGTERM to the launcher's process group.
    cold_read_cell = subprocess.Popen(
        [sys.executable, str(REPOSITORY_ROOT / "nn-systems" / "cold-read" / "cold-read-codex-cell.py"),
         "--cell", "defect-hunt", "--tier", "deep", "--target", str(document),
         "--report", str(scratch / "stopped-cold-read-report.md")],
        env={**environment_with_fake_codex, "FAKE_CODEX_RUNS_ON": "1"}, start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 60
    while not left_pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.5)
    os.killpg(cold_read_cell.pid, signal.SIGTERM)
    try:
        cold_read_cell.wait(timeout=15)
    except subprocess.TimeoutExpired:
        cold_read_cell.kill()
        cold_read_cell.wait()
    pid = left_pid_after_run()
    check("the cold-read cell stopped by SIGTERM to its process group, as the grid stops it, leaves no command",
          ended(pid) and f"left process {pid} running" in cold_read_cell.stderr.read(), pid)
    kill_if_running(pid)

    # pidfd_open fails in the program itself, so that nothing it finds can be killed.
    completed = subprocess.run(
        [sys.executable, "-c",
         "import os, runpy, sys\n"
         "def refuse(pid): raise OSError('refused')\n"
         "os.pidfd_open = refuse\n"
         "sys.argv = sys.argv[1:]\n"
         "runpy.run_path(sys.argv[0], run_name='__main__')", str(task_runner), *task_arguments],
        env=environment_with_fake_codex, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    pid = left_pid_after_run()
    check("the task runner: a process that cannot be killed makes it exit nonzero, its report kept",
          completed.returncode == module.CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS and running(pid) and report.read_text() == "finished"
          and f"process {pid}, which Codex left running when it ended, could not be killed" in completed.stderr
          and "Codex's result is kept and usable, but this program exits 75" in completed.stderr
          and "do not run the task again" in completed.stderr,
          (completed.returncode, completed.stderr))
    kill_if_running(pid)
    report.unlink()
    completed = subprocess.run(
        [sys.executable, "-c",
         "import os, runpy, sys\n"
         "def refuse(pid): raise OSError('refused')\n"
         "os.pidfd_open = refuse\n"
         "sys.argv = sys.argv[1:]\n"
         "runpy.run_path(sys.argv[0], run_name='__main__')", str(task_runner), *task_arguments],
        env={**environment_with_fake_codex, "FAKE_CODEX_EXIT": "3"}, capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=120)
    pid = left_pid_after_run()
    check("the task runner: a survivor on a failed run keeps the failure's exit and says nothing of a usable result",
          completed.returncode == 1 and f"process {pid}, which Codex left running when it ended, could not be killed" in completed.stderr
          and "kept and usable" not in completed.stderr and "do not run the task again" not in completed.stderr
          and "Codex exited 3" in completed.stderr,
          (completed.returncode, completed.stderr))
    kill_if_running(pid)

    git_checkout = scratch / "git-checkout"
    git_checkout.mkdir()
    for words in (["init", "-q", "-b", "main"], ["config", "user.email", "t@test.invalid"],
                  ["config", "user.name", "t"], ["commit", "-q", "--allow-empty", "-m", "one"]):
        subprocess.run(["git", *words], cwd=git_checkout, check=True, env=environment_with_fake_codex)
    review_report = scratch / "review.md"
    check_program_leaves_no_command(
        "the review cell",
        [sys.executable, str(REPOSITORY_ROOT / "scripts" / "code-review-codex-cell.py"),
         "--commit", "HEAD", "--repo", str(git_checkout), "--output", str(review_report)])

    check_program_leaves_no_command(
        "the cold-read cell",
        [sys.executable, str(REPOSITORY_ROOT / "nn-systems" / "cold-read" / "cold-read-codex-cell.py"),
         "--cell", "defect-hunt", "--tier", "deep", "--target", str(document),
         "--report", str(scratch / "cold-read-report.md")],
        {"FAKE_CODEX_EXIT": "3"}, exit_code_expected=1)

    run_function_of_program = (
        "import importlib.util, sys\n"
        "sys.path.insert(0, sys.argv[1].rpartition('/')[0])\n"
        "spec = importlib.util.spec_from_file_location('program', sys.argv[1])\n"
        "program = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(program)\n")
    sanity_check = REPOSITORY_ROOT / "scripts" / "sanity-check-adversarial-prompts.py"
    check_program_leaves_no_command(
        "the sanity check's run_codex",
        [sys.executable, "-c", run_function_of_program
         + "import pathlib\n"
         + "result = program.run_codex('prompt', pathlib.Path(sys.argv[2]))\n"
         + "sys.exit(0 if result[:2] == (0, 'finished') else 9)", str(sanity_check), str(checkout)])
    new_name = (REPOSITORY_ROOT / "scripts"
                / "new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py")
    check_program_leaves_no_command(
        "the new-name check's run_reader",
        [sys.executable, "-c", run_function_of_program
         + "result = program.run_reader('codex', 'model', 'low', 'a-name')\n"
         + "sys.exit(0 if result['account'] == 'finished' else 9)", str(new_name)])

    for program in (task_runner, REPOSITORY_ROOT / "scripts" / "code-review-codex-cell.py",
                    REPOSITORY_ROOT / "nn-systems" / "cold-read" / "cold-read-codex-cell.py",
                    sanity_check, new_name):
        check(f"{program.name}: passes its exit code through the module's check",
              "sys.exit(left_running_kill.exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status(main()))"
              in program.read_text())

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
