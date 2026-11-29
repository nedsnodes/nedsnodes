"""Kill what a `codex exec` run leaves running when it ends, found by a marker in its environment.

On ned-box a command that a Codex model started outlives Codex, in a session of its own with pid 1
as its parent, so it is reached neither through Codex's process group nor through the tree of
processes. Each run's environment therefore holds a variable whose name is unique to the run, which
Codex passes to its commands, and the processes that hold it are read from /proc/<pid>/environ:

    with codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit(PROGRAM) as environment:
        subprocess.run(codex_command, env=environment, ...)

When the block ends, however it ends, each process that still holds the run's variable is sent
SIGKILL, and its pid and command line go to stderr. One that still runs
KILLED_PROCESS_END_WAIT_SECONDS later is printed as such, and
exit_code_returned_unchanged_or_as_one_when_a_codex_process_left_running_survived_kill(), which the program passes its exit code
through, then makes that code nonzero; the run's result is kept. The variable's name, not its value,
is unique, so a Codex run started by a command of another Codex run holds the outer run's variable
too: the inner run kills only its own processes, the outer run kills both.

What it does not handle:
- The launching program killed outright, as by SIGKILL or a signal it does not turn into an
  exception: nothing then looks for the run's processes.
- A command that Codex recorded as ended, as by a Ctrl-C the model sent it, and that ran on: it runs
  until Codex ends.
- A command that cleared its environment and runs outside Codex's sandbox. One inside the sandbox
  ends with the sandbox's process 1, which holds the variable.
- macOS, which has no /proc: nothing is killed, and the programs do what they do without this.
"""

import contextlib
import os
import signal
import socket
import sys
import time
import uuid

CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX = "NEDSNODES_CODEX_RUN_"
KILLED_PROCESS_END_WAIT_SECONDS = 5.0
KILLED_PROCESS_END_POLL_SECONDS = 0.05
# Codex starts its sandbox with a command line of tens of kilobytes; the command is at its end.
PRINTED_COMMAND_LINE_END_CHARACTERS = 200

killed_processes_still_running = []


def process_holds_marker(pid, marker):
    with open(f"/proc/{pid}/environ", "rb") as environ:
        return marker in environ.read().split(b"\0")


def command_line_on_one_line_with_middle_cut(words):
    text = " ".join(" ".join(words).split())
    if len(text) <= 2 * PRINTED_COMMAND_LINE_END_CHARACTERS:
        return text
    return (f"{text[:PRINTED_COMMAND_LINE_END_CHARACTERS]} ... "
            f"{text[-PRINTED_COMMAND_LINE_END_CHARACTERS:]}")


def command_lines_of_processes_whose_environment_holds_codex_run_marker(marker):
    """{pid: command line} of every process whose environment holds `marker`."""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        # A process that ended, or that this user may not read, is not the run's to kill.
        with contextlib.suppress(OSError):
            if process_holds_marker(pid, marker):
                with open(f"/proc/{pid}/cmdline", "rb") as cmdline:
                    words = cmdline.read().decode(errors="replace").rstrip("\0").split("\0")
                found[int(pid)] = command_line_on_one_line_with_middle_cut(words)
    return found


def kill_process_whose_environment_holds_codex_run_marker(pid, marker):
    """SIGKILL `pid` if it still holds `marker`; return whether the signal was sent."""
    try:
        process = os.pidfd_open(pid)
    except OSError:
        return False
    # The descriptor names one process, so a pid reused after the check is not hit.
    try:
        if not process_holds_marker(pid, marker):
            return False
        signal.pidfd_send_signal(process, signal.SIGKILL)
        return True
    except OSError:
        return False
    finally:
        os.close(process)


def kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors(program, marker):
    deadline = time.monotonic() + KILLED_PROCESS_END_WAIT_SECONDS
    printed = set()
    while found := command_lines_of_processes_whose_environment_holds_codex_run_marker(marker):
        for pid, command_line in found.items():
            if kill_process_whose_environment_holds_codex_run_marker(pid, marker) and pid not in printed:
                printed.add(pid)
                print(f"{program}: Codex ended and left process {pid} running, so it was killed, "
                      f"because nothing else would end it; no action is needed. Codex's result is "
                      f"kept. The killed process's command line: {command_line}", file=sys.stderr)
        if time.monotonic() >= deadline:
            break
        time.sleep(KILLED_PROCESS_END_POLL_SECONDS)
    for pid, command_line in found.items():
        killed_processes_still_running.append(pid)
        print(f"{program}: process {pid}, which Codex left running when it ended, could not be "
              f"killed: it still runs after {KILLED_PROCESS_END_WAIT_SECONDS:g} s of trying, and uses "
              f"{socket.gethostname()} until it ends. Codex's result is kept and usable, but this "
              f"program will exit nonzero. The process's command line: {command_line}\n"
              f"Use Codex's result as this program's output gives it, and do not run the task again: "
              f"the nonzero exit is for this process alone. Leave the process alone, since SIGKILL "
              f"has already failed on it, and copy the whole line beginning \"{program}: process "
              f"{pid}\" into your report of this task, to the user or, if you are a subagent, to the "
              f"agent that dispatched you.", file=sys.stderr)


@contextlib.contextmanager
def codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit(program, environment=None):
    """Yield the environment to start Codex with: `environment`, or this process's, and the marker."""
    name = CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX + uuid.uuid4().hex
    try:
        yield {**(os.environ if environment is None else environment), name: "1"}
    finally:
        if sys.platform.startswith("linux"):
            kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors(program, f"{name}=1".encode())


def exit_code_returned_unchanged_or_as_one_when_a_codex_process_left_running_survived_kill(exit_code):
    return exit_code or (1 if killed_processes_still_running else 0)
