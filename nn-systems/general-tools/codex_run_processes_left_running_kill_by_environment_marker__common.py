"""Kill what a `codex exec` run leaves running when it ends, found by a marker in its environment.

On ned-box a command that a Codex model started outlives Codex, in a session of its own with pid 1
as its parent, so it is reached neither through Codex's process group nor through the tree of
processes. Each run's environment therefore holds a variable whose name is unique to the run, which
Codex passes to its commands, and the processes that hold it are read from /proc/<pid>/environ:

    with codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit(PROGRAM) as environment:
        subprocess.run(codex_command, env=environment, ...)

Each process that holds the run's variable is sent SIGKILL, and its pid and command line go to
stderr, at two times:
- while the block runs, at each look, every CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS,
  that finds processes holding the variable and no running child of this process that may be Codex:
  one whose environment holds the variable, reads empty, as during exec, or cannot be read. Codex
  has ended, or not started, so what holds the variable was left behind. A process Codex left can
  hold Codex's output pipes open, and subprocess.run waits for them to close until its timeout; this
  kill closes them. A child of this process is left alone, since it may be the next Codex run of the
  same block. An ended Codex that subprocess.run has not yet reaped holds nothing, so however soon
  Codex exits, what it left is killed at the next look. A look that cannot read /proc is printed on
  stderr and made again at the next, up to CODEX_LEFTOVER_PROCESS_KILL_WATCHER_THREAD_CONSECUTIVE_FAILED_PROC_FILESYSTEM_READS_BEFORE_IT_STOPS failed looks
  in a row, after which the watcher stops and says so. A child of this process whose stat cannot be
  read for any reason but its end makes the look fail.
- when the block ends, however it ends; in the main thread, SIGTERM and SIGHUP are turned into
  SystemExit while the block runs, so that a program stopped by either, as cold-read-grid.py stops a
  cell, still gets here, and one that arrives once the block's own code runs again, from the first
  line of its cleanup, is held until the last kill is done, then raised. One that arrives before the
  body starts is raised at once, and the cleanup runs. One handled in contextlib's __exit__ before
  the generator resumes is raised there, and the cleanup runs when the generator is closed.
A process still found KILLED_PROCESS_END_WAIT_SECONDS after the block ends is printed as such,
saying whether SIGKILL was sent to it or could not be; a process first found, or not yet signalled,
once that time has passed gets one more such wait. A process once found, by a look while the block
ran or by a listing after it, stays found until a read of its own environment shows it ended or no
longer holds the variable; one whose environment cannot be read for another reason, or reads empty,
as during exec, while its stat does not show it ended, is printed as not known to have ended. When
the waits end, each process found that SIGKILL was not yet sent to is sent it once, and then only
the processes found are looked at again, with no new listing of /proc, so a kill was tried on each
process printed. Each is printed on a line holding CODEX_LEFTOVER_PROCESS_SURVIVED_KILL_LINE_PHRASE, and
exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status(), which the program
passes its exit code through, turns exit 0 into
CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS and only then says that Codex's
result is kept and the task is not to be run again: Codex's result is valid, and a program that reads
this one's exit keeps the result and prints that line. A nonzero exit code stays, and the survivor's
line says nothing of the result.

The variable's name, not its value, is unique, so a Codex run started by a command of another Codex
run holds the outer run's variable too: the inner run kills only its own processes, the outer run
kills both.

What it does not handle:
- The launching program killed outright, as by SIGKILL, or by a signal it does not turn into an
  exception, such as SIGTERM to a block run outside the main thread: nothing then looks for the
  run's processes.
- A command that Codex recorded as ended, as by a Ctrl-C the model sent it, and that ran on: it runs
  until Codex ends.
- A command that cleared its environment and runs outside Codex's sandbox. One inside the sandbox
  ends with the sandbox's process 1, which holds the variable.
- A process that holds the variable, forks and exits between the listing of /proc and the reading
  of its environment, when the listing finds no other: its child is not found.
- A process Codex left that holds Codex's output pipes open and survives SIGKILL, as one stuck in
  the kernel: subprocess.run waits for it until its timeout, and the program's timeout path follows.
- A pid found while the block ran whose process ended and whose number another user's process took
  before the block ended: that process's environment cannot be read, so it is printed as not known
  to have ended.
- A process that starts after the last listing of /proc that the waits make, as one a killed process
  started just before it ended: it is neither killed nor printed, so that the last kill ends.
- /proc mounted with hidepid, where another user's process is listed but its stat cannot be read:
  every look fails, the watcher stops, and what Codex left is killed only when the block ends. Such a
  process cannot be told from a child of this process that made itself non-dumpable, as Codex does,
  without the stat that hidepid hides.
- A stop signal that a line tracer, such as a debugger, lets a handler take on the yield line: it is
  held, so the body runs, and it is raised when the block ends.
- macOS, which has no /proc: nothing is killed, and the programs do what they do without this.
"""

import contextlib
import importlib.util
import os
import pathlib
import signal
import socket
import sys
import threading
import time
import uuid

_stop_signals_spec = importlib.util.spec_from_file_location(
    "stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common",
    pathlib.Path(__file__).with_name("stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py"))
stop_signals = importlib.util.module_from_spec(_stop_signals_spec)
_stop_signals_spec.loader.exec_module(stop_signals)

CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX = "NEDSNODES_CODEX_RUN_"
# Not an exit status of codex exec, nor of any of the programs that start it.
CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS = 75
CODEX_LEFTOVER_PROCESS_SURVIVED_KILL_LINE_PHRASE = "which Codex left running when it ended, could not be killed"
KILLED_PROCESS_END_WAIT_SECONDS = 5.0
KILLED_PROCESS_END_POLL_SECONDS = 0.05
CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS = 0.2
# 10 s of failed looks in a row is no passing fault.
CODEX_LEFTOVER_PROCESS_KILL_WATCHER_THREAD_CONSECUTIVE_FAILED_PROC_FILESYSTEM_READS_BEFORE_IT_STOPS = 50
# Codex starts its sandbox with a command line of tens of kilobytes; the command is at its end.
PRINTED_COMMAND_LINE_END_CHARACTERS = 200

killed_processes_still_running = []


def environment_of_process(pid):
    with open(f"/proc/{pid}/environ", "rb") as environ:
        return environ.read()


def process_holds_marker(pid, marker):
    return marker in environment_of_process(pid).split(b"\0")


def state_and_parent_pid(pid):
    with open(f"/proc/{pid}/stat", "rb") as stat:
        state, parent = stat.read().rpartition(b")")[2].split()[:2]
    return state.decode(), int(parent)


def command_line_on_one_line_with_middle_cut(words):
    text = " ".join(" ".join(words).split())
    if len(text) <= 2 * PRINTED_COMMAND_LINE_END_CHARACTERS:
        return text
    return (f"{text[:PRINTED_COMMAND_LINE_END_CHARACTERS]} ... "
            f"{text[-PRINTED_COMMAND_LINE_END_CHARACTERS:]}")


def command_lines_of_processes_whose_environment_holds_codex_run_marker(marker, children_left_alone=False):
    """{pid: command line} of every process whose environment holds `marker`, without this
    process's children when `children_left_alone`."""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        # A process that ended, or that this user may not read, is not the run's to kill.
        with contextlib.suppress(OSError):
            if process_holds_marker(pid, marker) and not (
                    children_left_alone and state_and_parent_pid(pid)[1] == os.getpid()):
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


def kill_and_print_processes_found(program, marker, found, printed):
    """Return the pids that SIGKILL was sent to."""
    signalled = set()
    for pid, command_line in found.items():
        if kill_process_whose_environment_holds_codex_run_marker(pid, marker):
            signalled.add(pid)
            if pid not in printed:
                printed.add(pid)
                print(f"{program}: Codex ended and left process {pid} running, so it was killed, "
                      f"because nothing else would end it; no action is needed. "
                      f"The killed process's command line: {command_line}", file=sys.stderr)
    return signalled


ENVIRONMENT_READ_EMPTY = "its environment reads empty, as a process's does while it calls exec"


def processes_not_shown_ended_with_read_error(pids, marker):
    """{pid: None, or why its environment showed nothing} for each of `pids` not shown to have ended
    or dropped `marker`: one that still holds it, or whose environment cannot be read, or reads
    empty, while its stat does not show it ended."""
    left = {}
    for pid in pids:
        try:
            environment = environment_of_process(pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError as error:
            unread = error
        else:
            if environment:
                if marker in environment.split(b"\0"):
                    left[pid] = None
                continue
            unread = ENVIRONMENT_READ_EMPTY
        # A killed process's environment is refused, with EACCES, or reads empty once it is a zombie.
        try:
            if state_and_parent_pid(pid)[0] not in ("Z", "X"):
                left[pid] = unread
        except (FileNotFoundError, ProcessLookupError):
            pass
        except OSError:
            left[pid] = unread
    return left


def kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors(
        program, marker, printed=None, found_while_block_ran=None):
    """`found_while_block_ran`, {pid: command line} of what the watcher found, is looked at again too,
    since a process it could not kill may no longer be listed."""
    printed = set() if printed is None else printed
    deadline = time.monotonic() + KILLED_PROCESS_END_WAIT_SECONDS
    listed = command_lines_of_processes_whose_environment_holds_codex_run_marker(marker)
    command_lines = {**(found_while_block_ran or {}), **listed}
    # The listing passes over a process it cannot read, as another user's, or one in exec, so a pid
    # once found is dropped only when a read of its own shows it ended or dropped the marker.
    found = {**processes_not_shown_ended_with_read_error(command_lines.keys() - listed.keys(), marker),
             **dict.fromkeys(listed)}
    signalled, waited_again = set(), False
    # A process first found, or not yet signalled, once the deadline has passed, as one still in exec
    # at the listing before, gets one more wait of its own, and no more, so the loop always ends.
    while found:
        signalled |= kill_and_print_processes_found(
            program, marker, {pid: command_lines[pid] for pid in found}, printed)
        time.sleep(KILLED_PROCESS_END_POLL_SECONDS)
        listed = command_lines_of_processes_whose_environment_holds_codex_run_marker(marker)
        command_lines = {**command_lines, **listed}
        found = {**processes_not_shown_ended_with_read_error(found.keys() - listed.keys(), marker),
                 **dict.fromkeys(listed)}
        if time.monotonic() >= deadline:
            if waited_again or signalled.issuperset(found):
                break
            waited_again = True
            deadline = time.monotonic() + KILLED_PROCESS_END_WAIT_SECONDS
    not_signalled = found.keys() - signalled
    if not_signalled:
        signalled |= kill_and_print_processes_found(
            program, marker, {pid: command_lines[pid] for pid in not_signalled}, printed)
        time.sleep(KILLED_PROCESS_END_POLL_SECONDS)
        found = processes_not_shown_ended_with_read_error(found.keys(), marker)
    for pid, unread in found.items():
        command_line = command_lines[pid]
        killed_processes_still_running.append((program, pid))
        if unread is not None:
            what_failed = (f"it could not be seen whether it has ended, since {unread}"
                           if unread is ENVIRONMENT_READ_EMPTY else
                           f"its environment could not be read to see whether it has ended ({unread})",
                           "this program could not see whether it ended")
        elif pid in signalled:
            what_failed = (f"it still runs after {KILLED_PROCESS_END_WAIT_SECONDS:g} s of trying",
                           "SIGKILL has already failed on it")
        else:
            what_failed = ("SIGKILL could not be sent to it", "this program could not signal it")
        # Whether Codex's result is usable is said only once the exit is known, by the exit code function.
        print(f"{program}: process {pid}, {CODEX_LEFTOVER_PROCESS_SURVIVED_KILL_LINE_PHRASE}: "
              f"{what_failed[0]}, and it uses "
              f"{socket.gethostname()} until it ends. The process's command line: {command_line}\n"
              f"Leave the process alone, since {what_failed[1]}, and copy the whole "
              f"line beginning \"{program}: process {pid}\" into your report of this task, to the "
              f"user or, if you are a subagent, to the agent that dispatched you.", file=sys.stderr)


def running_child_of_this_process_that_may_be_codex(marker):
    """A child of this process, not a zombie, whose environment holds `marker`, reads empty or cannot be
    read, or None. /proc is listed, not /proc/<pid>/task/*/children, which may omit a live child while
    another child exits."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        # Only a process that has ended is passed over; any other error makes the look fail, since
        # the process may be a Codex that still runs.
        try:
            state, parent = state_and_parent_pid(pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
        if parent != os.getpid() or state == "Z":
            continue
        try:
            environment = environment_of_process(pid)
        except OSError:
            return int(pid)
        if not environment or marker in environment.split(b"\0"):
            return int(pid)
    return None


def kill_what_codex_leaves_while_no_child_of_this_process_holds_marker(
        program, marker, block_ended, printed, found_while_block_ran):
    """Add each process it finds to `found_while_block_ran`, which the last kill looks at again."""
    failed_looks = 0
    while not block_ended.wait(CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS):
        try:
            if running_child_of_this_process_that_may_be_codex(marker) is not None:
                failed_looks = 0
                continue
            found = command_lines_of_processes_whose_environment_holds_codex_run_marker(marker, children_left_alone=True)
            # A Codex started while /proc was listed has not yet started commands of its own.
            if found and running_child_of_this_process_that_may_be_codex(marker) is None:
                kill_and_print_processes_found(program, marker, found, printed)
            found_while_block_ran.update(found)
            failed_looks = 0
        except OSError as error:
            failed_looks += 1
            if failed_looks >= CODEX_LEFTOVER_PROCESS_KILL_WATCHER_THREAD_CONSECUTIVE_FAILED_PROC_FILESYSTEM_READS_BEFORE_IT_STOPS:
                print(f"{program}: looking in /proc for processes Codex left running failed "
                      f"{failed_looks} times in a row ({error}), so no more looks are made while this "
                      f"run lasts; what Codex left is still killed when the run ends, at the latest at "
                      f"its time limit, and no action is needed.", file=sys.stderr)
                return
            print(f"{program}: looking in /proc for processes Codex left running failed ({error}), so "
                  f"the look is made again in {CODEX_CHILD_PROCESS_START_AND_EXIT_WATCH_POLL_SECONDS:g} s; "
                  f"no action is needed.", file=sys.stderr)


@contextlib.contextmanager
def codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit(program, environment=None):
    """Yield the environment to start Codex with: `environment`, or this process's, and the marker."""
    name = CODEX_RUN_MARKER_ENVIRONMENT_VARIABLE_NAME_PREFIX + uuid.uuid4().hex
    started_environment = {**(os.environ if environment is None else environment), name: "1"}
    if not sys.platform.startswith("linux"):
        yield started_environment
        return
    marker = f"{name}=1".encode()
    printed, found_while_block_ran, block_ended = set(), {}, threading.Event()
    watcher = threading.Thread(target=kill_what_codex_leaves_while_no_child_of_this_process_holds_marker,
                               args=(program, marker, block_ended, printed, found_while_block_ran), daemon=True)
    watcher.start()
    held_stop_signals = []
    this_frame = sys._getframe()
    cleanup_holds_stop_signals = False

    # While the block's body runs, this generator is suspended at its yield, so its frame is not among
    # those running; from the first line of the cleanup on, it is, and a raise there would skip the
    # last kill. Before the yield it is running too, but nothing has started yet, so a stop is raised.
    def raise_or_hold_stop_signal(signal_number, frame):
        while frame is not None:
            if frame is this_frame and cleanup_holds_stop_signals:
                held_stop_signals.append(signal_number)
                return
            frame = frame.f_back
        raise SystemExit(128 + signal_number)
    previous_handlers = {}
    if threading.current_thread() is threading.main_thread():
        previous_handlers = {number: signal.getsignal(number) for number in stop_signals.STOP_SIGNALS
                             if signal.getsignal(number) != signal.SIG_IGN}
    try:
        for number in previous_handlers:
            signal.signal(number, raise_or_hold_stop_signal)
        # Without a line tracer, nothing between this assignment and the yield lets a signal handler run.
        cleanup_holds_stop_signals = True
        yield started_environment
    finally:
        try:
            block_ended.set()
            watcher.join()
            kill_processes_whose_environment_holds_codex_run_marker_and_report_survivors(
                program, marker, printed, found_while_block_ran)
        finally:
            for number, handler in previous_handlers.items():
                signal.signal(number, handler)
        if held_stop_signals:
            raise SystemExit(128 + held_stop_signals[0])


def exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status(exit_code):
    if exit_code == 0 and killed_processes_still_running:
        program, pid = killed_processes_still_running[0]
        print(f"{program}: Codex's result is kept and usable, but this program exits "
              f"{CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS}, because a process "
              f"Codex left running could not be killed, as the line beginning \"{program}: process "
              f"{pid}\" says.\nUse Codex's result as this program's output gives it, and do not run "
              f"the task again: the exit status is for that process alone.", file=sys.stderr)
        return CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS
    return exit_code
