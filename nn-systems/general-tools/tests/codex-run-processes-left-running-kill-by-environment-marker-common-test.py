#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/codex-run-processes-left-running-kill-by-environment-marker-common.py.

The fake `codex` starts a command in a session of its own, as Codex does, and then exits or runs past
the time limit. The module's own cases run it through the module, and one case per program runs each
of the five programs that start `codex exec` with the fake first on PATH.

Run: python3 nn-systems/general-tools/tests/codex-run-processes-left-running-kill-by-environment-marker-common-test.py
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
import time
import uuid
from unittest.mock import patch

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[3]
MODULE_PATH = (REPOSITORY_ROOT / "nn-systems" / "general-tools"
               / "codex-run-processes-left-running-kill-by-environment-marker-common.py")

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
with open(os.environ["FAKE_CODEX_LEFT_PID_FILE"], "w") as record:
    record.write(str(child.pid))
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


def wait_until_environment_readable(pid):
    """Until exec, /proc shows the environment of this test; during exec, comm already names the
    new program while /proc/<pid>/environ still reads empty, so a sweep then finds nothing."""
    while not (pathlib.Path(f"/proc/{pid}/comm").read_text().strip() == "sleep"
               and pathlib.Path(f"/proc/{pid}/environ").read_bytes()):
        time.sleep(0.01)


@contextlib.contextmanager
def sleeping_process(environment):
    process = subprocess.Popen(["sleep", "600"], env=environment, start_new_session=True)
    wait_until_environment_readable(process.pid)
    try:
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

    def left_pid_after_run():
        pid = int(left_pid_file.read_text())
        left_pid_file.unlink()
        return pid

    # --- The module ---
    stderr = io.StringIO()
    go = scratch / "go"
    with contextlib.redirect_stderr(stderr):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            codex = subprocess.Popen([str(bin_directory / "codex")],
                                     env={**environment, "FAKE_CODEX_EXITS_WHEN_FILE_EXISTS": str(go)})
            while not left_pid_file.exists():
                time.sleep(0.01)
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

    # Codex exits before the watcher's first look, so it is never seen running.
    # A shell, not Python, so that it is done in a millisecond or two.
    fast_exiting_codex = ["sh", "-c", 'setsid sleep 600 & echo $! > "$FAKE_CODEX_LEFT_PID_FILE"']
    with contextlib.redirect_stderr(io.StringIO()):
        with run_environment("a-program", environment_with_fake_codex) as environment:
            started = time.monotonic()
            try:
                subprocess.run(fast_exiting_codex, env=environment, capture_output=True, timeout=30)
                waited = time.monotonic() - started
            except subprocess.TimeoutExpired:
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
