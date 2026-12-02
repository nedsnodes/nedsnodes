#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common.py.

scripts/branch-conflict-check-test.py, scripts/clean-worktrees-test.py and
nn-systems/cold-read/tests/cold-read-fast-read-test.py pin each program's use of the module. These
cases pin the module itself: the repeatable option keeps every value in order; with one input either
runner only calls the function for one input, so its output has no header and its exception is not
caught; with several, each input runs under its header on both streams, an input that raises, cannot
start or is killed by a signal counts as exit_code_when_input_did_not_finish while the rest still run,
and the exit code is the highest any input gave; child processes run at the same time up to the cap,
and no further, and their output is printed grouped in input order; and a parent stopped by SIGTERM
stops its children, prints the results already in hand and what the stopped children printed, and names
the inputs that did not finish or never started. The concurrency cases wait on files the children write, not on sleeps, and a child
that waits CHILD_WAIT_SECONDS for a file that never comes gives up with its own exit code, so a broken
case fails rather than hangs.

Run: python3 nn-systems/general-tools/tests/repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common__test.py
Prints one line per case and exits non-zero if any case fails.
"""

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

MODULE_PATH = (Path(__file__).resolve().parents[1]
               / "repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common.py")
_spec = importlib.util.spec_from_file_location(
    "repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common", MODULE_PATH)
many_inputs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(many_inputs)

CHILD_WAIT_SECONDS = 20
CHILD_GAVE_UP_EXIT_CODE = 9

failures = 0


def check(name, condition, detail=None):
    global failures
    if condition:
        print(f"PASS  {name}")
    else:
        failures += 1
        print(f"FAIL  {name}: {detail!r}")


def captured(call):
    """(return value or the exception raised, stdout text, stderr text) of call()."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            result = call()
        except Exception as error:
            result = error
    return result, stdout.getvalue(), stderr.getvalue()


def header(value, option="--item"):
    return many_inputs.input_name_header_line_above_its_output_build(option, value)


# --- The repeatable option ---

parser = argparse.ArgumentParser()
many_inputs.repeatable_command_line_option_add(parser, "--item", type=int)
check("the option not given parses to an empty list", parser.parse_args([]).item == [])
check("the option given twice parses to both values, in the order given",
      parser.parse_args(["--item", "5309", "--item", "5238"]).item == [5309, 5238])
check("a second parse does not see the first parse's values",
      parser.parse_args(["--item", "1"]).item == [1] and parser.parse_args([]).item == [])
check("the header names the option and the value as head and tail do",
      header("a.md", "--target") == "==> --target a.md <==")


# --- In turn ---

def run_one_printing(value):
    print(f"out {value}")
    print(f"err {value}", file=sys.stderr)
    if value == "raises":
        raise RuntimeError("the input's own failure")
    return {"zero": 0, "three": 3, "one": 1}[value]


result, out, err = captured(lambda: many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
    "--item", ["three"], run_one_printing))
check("in turn, one input prints exactly what its function prints, with no header, and gives its exit code",
      result == 3 and out == "out three\n" and err == "err three\n", (result, out, err))

result, out, err = captured(lambda: many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
    "--item", ["raises"], run_one_printing))
check("in turn, one input's unhandled exception is not caught, as before the option could be repeated",
      isinstance(result, RuntimeError) and header("raises") not in out, (result, out, err))

result, out, err = captured(lambda: many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
    "--item", ["raises", "zero", "one"], run_one_printing, exit_code_when_input_did_not_finish=2))
check("in turn, after an input raises the others still run, each under its header on stdout",
      out == (f"{header('raises')}\nout raises\n{header('zero')}\nout zero\n{header('one')}\nout one\n"), out)
check("in turn, stderr has each header too, and the raised input's traceback and its did-not-finish line",
      err.startswith(f"{header('raises')}\nerr raises\nTraceback")
      and "RuntimeError: the input's own failure" in err
      and "--item raises: did not finish, because of the unhandled error above, so it counts as exit 2" in err
      and "To retry it alone, run the same command again with --item raises as the only --item." in err
      and err.endswith(f"{header('zero')}\nerr zero\n{header('one')}\nerr one\n"), err)
check("in turn, the exit code is the highest any input gave, the raised one's included", result == 2, result)

result, _, _ = captured(lambda: many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
    "--item", ["zero", "three", "one"], run_one_printing))
check("in turn, with no input failing to finish, the exit code is the highest returned", result == 3, result)

result, _, _ = captured(lambda: many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
    "--item", [], run_one_printing))
check("in turn, no input at all is a caller's error", isinstance(result, ValueError), result)


def run_one_stopped(value):
    raise SystemExit(143)


stopped_out = io.StringIO()
try:
    with contextlib.redirect_stdout(stopped_out), contextlib.redirect_stderr(io.StringIO()):
        many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
            "--item", ["a", "b"], run_one_stopped)
    stopped = False
except SystemExit:
    stopped = True
check("in turn, a SystemExit, as a stop signal raises, stops every input rather than counting as one's failure",
      stopped and header("b") not in stopped_out.getvalue(), stopped_out.getvalue())


# --- At once, as child processes ---

# Prints its line, then, when given a file to wait for, waits for it; writes its own file, prints its
# second line, and exits with the code given.
CHILD = r'''
import os, sys, time
name, exit_code, own_file, wait_for, wait_seconds = sys.argv[1:6]
print(f"{name} first", flush=True)
print(f"{name} err", file=sys.stderr, flush=True)
if own_file:
    open(own_file, "w").close()
if wait_for:
    deadline = time.monotonic() + float(wait_seconds)
    while not os.path.exists(wait_for):
        if time.monotonic() > deadline:
            print(f"{name} gave up", flush=True)
            sys.exit(int(os.environ["CHILD_GAVE_UP_EXIT_CODE"]))
        time.sleep(0.05)
if exit_code == "killed":
    os.kill(os.getpid(), 9)
print(f"{name} second", flush=True)
sys.exit(int(exit_code))
'''

# Runs the at-once runner from argv's JSON plan, so its stdout and stderr are real file descriptors.
PARENT = r'''
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("many_inputs", sys.argv[1])
many_inputs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(many_inputs)
plan = json.loads(sys.argv[2])
commands = plan["commands"]
sys.exit(many_inputs.each_input_run_at_once_as_own_process_output_under_input_name_header_and_highest_exit_code(
    "--item", list(commands), lambda value: print(f"in process {value}") or 4,
    lambda value: commands[value], plan["at_most_at_once"],
    child_cleanup_seconds_after_sigterm=plan.get("cleanup_seconds", 10), exit_code_when_input_did_not_finish=7))
'''

with tempfile.TemporaryDirectory() as scratch_name:
    scratch = Path(scratch_name)
    child_program = scratch / "child.py"
    child_program.write_text(CHILD, encoding="utf-8")
    parent_program = scratch / "parent.py"
    parent_program.write_text(PARENT, encoding="utf-8")
    environment = dict(os.environ, CHILD_GAVE_UP_EXIT_CODE=str(CHILD_GAVE_UP_EXIT_CODE))

    def child(name, exit_code, own_file="", wait_for="", wait_seconds=CHILD_WAIT_SECONDS):
        return [sys.executable, str(child_program), name, str(exit_code), str(own_file), str(wait_for),
                str(wait_seconds)]

    def run_parent(commands, at_most_at_once):
        return subprocess.run([sys.executable, str(parent_program), str(MODULE_PATH),
                               json.dumps({"commands": commands, "at_most_at_once": at_most_at_once})],
                              capture_output=True, text=True, env=environment, timeout=120)

    one = run_parent({"only": child("only", 0)}, 2)
    check("at once, one input runs the function for one input in this process, with no header and no child",
          one.returncode == 4 and one.stdout == "in process only\n" and one.stderr == "", one)

    # a waits for the file b writes, so a finishes last; it can finish at all only if both run at once.
    b_started = scratch / "b-started"
    both = run_parent({"a": child("a", 0, wait_for=b_started), "b": child("b", 3, own_file=b_started)}, 2)
    check("at once, two inputs run at the same time, and each one's stdout is printed whole under its header, "
          "in input order though the first finished last",
          both.stdout == f"{header('a')}\na first\na second\n{header('b')}\nb first\nb second\n", both.stdout)
    check("at once, each input's stderr is printed under its header too",
          both.stderr == f"{header('a')}\na err\n{header('b')}\nb err\n", both.stderr)
    check("at once, the exit code is the highest any input gave", both.returncode == 3, both.returncode)

    b_started.unlink()
    capped = run_parent({"a": child("a", 0, wait_for=b_started, wait_seconds=1),
                         "b": child("b", 0, own_file=b_started)}, 1)
    check("at once, no more children run at the same time than at_most_at_once: with one, a waits in vain "
          "for b, which starts only after a has ended",
          capped.returncode == CHILD_GAVE_UP_EXIT_CODE and "a gave up" in capped.stdout
          and capped.stdout.endswith(f"{header('b')}\nb first\nb second\n"), capped)

    failing = run_parent({"killed": child("killed", "killed"),
                          "missing": [str(scratch / "no-such-program")],
                          "fine": child("fine", 0)}, 3)
    check("at once, a child killed by a signal counts as exit_code_when_input_did_not_finish, says so on "
          "stderr under its header, and the others still run",
          failing.returncode == 7 and f"{header('killed')}\nkilled err\n--item killed: did not finish, because "
          f"signal 9 killed its process, so it counts as exit 7" in failing.stderr
          and f"{header('fine')}\nfine first\nfine second\n" in failing.stdout, failing)
    check("at once, a child that cannot start counts as exit_code_when_input_did_not_finish, with the cause "
          "on stderr under its header",
          f"{header('missing')}\n--item missing: did not finish, because its process could not be started "
          f"or read (FileNotFoundError" in failing.stderr and f"{header('missing')}\n{header('fine')}" in failing.stdout,
          failing)

    # a's read raises while a still runs, and a never ends by itself.
    read_fails_program = scratch / "read-fails-parent.py"
    read_fails_program.write_text(PARENT.replace("plan = json.loads", """
real_communicate = many_inputs.subprocess.Popen.communicate
def communicate(self, *arguments, **keywords):
    if "a" in self.args:
        raise OSError("the read failed")
    return real_communicate(self, *arguments, **keywords)
many_inputs.subprocess.Popen.communicate = communicate
plan = json.loads""", 1), encoding="utf-8")
    try:
        read_failed = subprocess.run(
            [sys.executable, str(read_fails_program), str(MODULE_PATH), json.dumps({"commands": {
                "a": child("a", 0, wait_for=scratch / "never"), "b": child("b", 0)}, "at_most_at_once": 2})],
            capture_output=True, text=True, env=environment, timeout=CHILD_WAIT_SECONDS)
    except subprocess.TimeoutExpired as error:
        read_failed = error
    check("at once, a child whose output cannot be read counts as exit_code_when_input_did_not_finish, with the "
          "cause on stderr under its header, and the run ends rather than waiting for it",
          getattr(read_failed, "returncode", None) == 7
          and f"{header('a')}\n--item a: did not finish, because its process could not be started or read "
              f"(OSError: the read failed)" in read_failed.stderr
          and f"{header('b')}\nb first\nb second\n" in read_failed.stdout, read_failed)

    try:
        many_inputs.each_input_run_at_once_as_own_process_output_under_input_name_header_and_highest_exit_code(
            "--item", [], None, None, 1, child_cleanup_seconds_after_sigterm=10)
        empty_refused = False
    except ValueError:
        empty_refused = True
    check("at once, no input at all is a caller's error", empty_refused)

    # Each child writes its pid as it starts, then waits to be stopped.
    sleeper = ("import os, sys, time\nopen(sys.argv[1] + '.tmp', 'w').write(str(os.getpid()))\n"
               "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\ntime.sleep(120)\n")

    def alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def stopped_while_children_run(pid_files, at_most_at_once, started):
        """Start the parent on one sleeper per pid file, send it SIGTERM once `started` of them have
        written their pids, and return (its exit code, the pids written, the pids still alive)."""
        parent = subprocess.Popen(
            [sys.executable, str(parent_program), str(MODULE_PATH), json.dumps({
                "commands": {str(path): [sys.executable, "-c", sleeper, str(path)] for path in pid_files},
                "at_most_at_once": at_most_at_once})],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment)
        deadline = time.monotonic() + CHILD_WAIT_SECONDS
        while sum(path.exists() for path in pid_files) < started and time.monotonic() < deadline:
            time.sleep(0.05)
        parent.send_signal(signal.SIGTERM)
        try:
            parent.communicate(timeout=CHILD_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            parent.kill()
            parent.communicate()
        child_pids = [int(path.read_text()) for path in pid_files if path.exists()]
        deadline = time.monotonic() + CHILD_WAIT_SECONDS
        while any(alive(pid) for pid in child_pids) and time.monotonic() < deadline:
            time.sleep(0.05)
        still_alive = [pid for pid in child_pids if alive(pid)]
        for pid in still_alive:
            os.kill(pid, signal.SIGKILL)
        return parent.returncode, child_pids, still_alive

    exit_code, child_pids, still_alive = stopped_while_children_run(
        [scratch / "first.pid", scratch / "second.pid"], 2, 2)
    check("at once, a parent stopped by SIGTERM ends with 128 plus the signal and stops its children",
          len(child_pids) == 2 and exit_code == 128 + signal.SIGTERM and not still_alive,
          (child_pids, exit_code, still_alive))

    waiting_pid_file = scratch / "waiting.pid"
    exit_code, child_pids, still_alive = stopped_while_children_run(
        [scratch / "running.pid", waiting_pid_file], 1, 1)
    check("at once, a parent stopped by SIGTERM starts none of the inputs still waiting for a free slot",
          len(child_pids) == 1 and not waiting_pid_file.exists() and exit_code == 128 + signal.SIGTERM
          and not still_alive, (child_pids, exit_code, still_alive))

    # a runs until it is stopped, b ends while a runs, c takes b's slot and runs until it is stopped, d waits.
    stops_with_a_word = ("import signal, sys, time\n"
                         "def stop(*_):\n    print('a abandoned', flush=True)\n    sys.exit(143)\n"
                         "signal.signal(signal.SIGTERM, stop)\nprint('a running', flush=True)\n"
                         "open(sys.argv[1], 'w').close()\ntime.sleep(120)\n")
    a_running, c_started = scratch / "a-running", scratch / "c.pid"
    parent = subprocess.Popen(
        [sys.executable, str(parent_program), str(MODULE_PATH), json.dumps({"commands": {
            "a": [sys.executable, "-c", stops_with_a_word, str(a_running)],
            "b": child("b", 3),
            "c": [sys.executable, "-c", sleeper, str(c_started)],
            "d": child("d", 0)}, "at_most_at_once": 2})],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
    deadline = time.monotonic() + CHILD_WAIT_SECONDS
    while not (a_running.exists() and c_started.exists()) and time.monotonic() < deadline:
        time.sleep(0.05)
    parent.send_signal(signal.SIGTERM)
    try:
        out, err = parent.communicate(timeout=CHILD_WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        parent.kill()
        out, err = parent.communicate()
    check("at once, a parent stopped by SIGTERM prints the result already in hand first, then what each "
          "stopped child printed, each under its header",
          parent.returncode == 128 + signal.SIGTERM
          and out == f"{header('b')}\nb first\nb second\n{header('a')}\na running\na abandoned\n{header('c')}\n",
          (parent.returncode, out, err))
    check("at once, a stopped parent's stderr names the inputs that did not finish and those never started, "
          "and says of none that the others are not affected",
          err.startswith(f"{header('b')}\nb err\n{header('a')}\n{header('c')}\nThis run was stopped (SystemExit: 143)")
          and "Did not finish: --item a, --item c. " in err and "Never started: --item d.\n" in err
          and "--item b" not in err.split("This run was stopped", 1)[1] and "are not affected" not in err, err)

    # early has ended by the code a child gives a stop signal, and its result is printed, before the group
    # gets SIGTERM, as when the signal reaches a child well before this process.
    late_started, early_err = scratch / "late.pid", scratch / "early-stderr"
    with open(early_err, "w", encoding="utf-8") as early_err_file:
        parent = subprocess.Popen(
            [sys.executable, str(parent_program), str(MODULE_PATH), json.dumps({"commands": {
                "early": child("early", 128 + signal.SIGTERM),
                "late": [sys.executable, "-c", sleeper, str(late_started)]}, "at_most_at_once": 2})],
            stdout=subprocess.PIPE, stderr=early_err_file, text=True, env=environment, start_new_session=True)
        try:
            early_lines = []
            reader = threading.Thread(target=lambda: early_lines.extend(
                parent.stdout.readline() for _ in range(3)), daemon=True)
            reader.start()
            reader.join(CHILD_WAIT_SECONDS)
            # Only the lines read before the stop show that early had ended before the signal reached it.
            early_lines_before_stop = list(early_lines)
            deadline = time.monotonic() + CHILD_WAIT_SECONDS
            while not late_started.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            os.killpg(parent.pid, signal.SIGTERM)
            try:
                parent.wait(timeout=CHILD_WAIT_SECONDS)
            except subprocess.TimeoutExpired:
                pass
        finally:
            # The parent has a session of its own, so killing this suite's group would leave it running.
            if parent.poll() is None:
                os.killpg(parent.pid, signal.SIGKILL)
                parent.wait()
        parent.stdout.close()
    err = early_err.read_text(encoding="utf-8")
    check("at once, a stopped parent's stderr names as not finished an input whose child had already ended with "
          "128 plus the stop signal, when the signal goes to the whole process group",
          parent.returncode == 128 + signal.SIGTERM
          and early_lines_before_stop == [f"{header('early')}\n", "early first\n", "early second\n"]
          and "Did not finish: --item early, --item late. " in err, (parent.returncode, early_lines_before_stop, err))

    # The stop comes just after a worker thread was started and its input a has begun, before the runner
    # has recorded the thread: a ran, so what it printed is shown, and only b, never begun, is named as
    # never started. a either ignores SIGTERM and ends by itself once the runner has begun to stop, when
    # the first threading.Event is set after the stop signal, or is still running and is stopped.
    def stopped_just_after_thread_start(name, a_command, a_started, released_once_stopping=""):
        program = scratch / f"stopped-after-thread-start-{name}-parent.py"
        program.write_text(PARENT.replace("plan = json.loads", f"""
import os, signal, time
real_start = many_inputs.threading.Thread.start
def start(self):
    real_start(self)
    deadline = time.monotonic() + {CHILD_WAIT_SECONDS}
    while not os.path.exists({str(a_started)!r}) and time.monotonic() < deadline:
        time.sleep(0.05)
    global stop_sent
    stop_sent = True
    os.kill(os.getpid(), signal.SIGTERM)
    time.sleep({CHILD_WAIT_SECONDS})
many_inputs.threading.Thread.start = start
stop_sent = False
real_set = many_inputs.threading.Event.set
def event_set(self):
    real_set(self)
    if stop_sent and {str(released_once_stopping)!r}:
        open({str(released_once_stopping)!r}, "a").close()
many_inputs.threading.Event.set = event_set
plan = json.loads""", 1), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(program), str(MODULE_PATH), json.dumps({"commands": {
                "a": a_command, "b": child("b", 0)}, "at_most_at_once": 1})],
            capture_output=True, text=True, env=environment, timeout=120)

    a_ended_started, a_released = scratch / "a-ended-started", scratch / "a-released"
    ends_by_itself = stopped_just_after_thread_start("ended", [sys.executable, "-c", (
        "import os, signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nprint('a first', flush=True)\n"
        f"open(sys.argv[1], 'w').close()\ndeadline = time.monotonic() + {CHILD_WAIT_SECONDS}\n"
        "while not os.path.exists(sys.argv[2]) and time.monotonic() < deadline:\n    time.sleep(0.05)\n"
        "print('a second')\n"), str(a_ended_started), str(a_released)],
        a_ended_started, a_released)
    check("at once, a stop that comes just after a worker thread started, with its input ended, still prints "
          "that input's result, and names as never started only the input not yet begun",
          ends_by_itself.returncode == 128 + signal.SIGTERM
          and ends_by_itself.stdout == f"{header('a')}\na first\na second\n"
          and "Never started: --item b.\n" in ends_by_itself.stderr
          and "--item a" not in ends_by_itself.stderr.split("This run was stopped", 1)[1], ends_by_itself)

    a_running_started = scratch / "a-running-started"
    still_running = stopped_just_after_thread_start(
        "running", child("a", 0, own_file=a_running_started, wait_for=scratch / "never"), a_running_started)
    check("at once, a stop that comes just after a worker thread started, with its input's child still running, "
          "waits for that child, prints what it printed, and names it as not finished",
          still_running.returncode == 128 + signal.SIGTERM
          and still_running.stdout == f"{header('a')}\na first\n"
          and "Did not finish: --item a. " in still_running.stderr
          and "Never started: --item b.\n" in still_running.stderr, still_running)

    # a's read fails once a has started a process in a session of its own, which a stops on SIGTERM.
    grandchild_pid_file = scratch / "grandchild.pid"
    starts_a_grandchild = (
        "import os, signal, subprocess, sys, time\n"
        "grandchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], start_new_session=True)\n"
        "def stop(*_):\n    grandchild.kill()\n    grandchild.wait()\n    sys.exit(143)\n"
        "signal.signal(signal.SIGTERM, stop)\n"
        "open(sys.argv[1] + '.tmp', 'w').write(str(grandchild.pid))\n"
        "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\ntime.sleep(120)\n")
    read_fails_after_grandchild_program = scratch / "read-fails-after-grandchild-parent.py"
    read_fails_after_grandchild_program.write_text(PARENT.replace("plan = json.loads", f"""
import os, time
real_communicate = many_inputs.subprocess.Popen.communicate
def communicate(self, *arguments, **keywords):
    if {str(grandchild_pid_file)!r} in self.args:
        deadline = time.monotonic() + {CHILD_WAIT_SECONDS}
        while not os.path.exists({str(grandchild_pid_file)!r}) and time.monotonic() < deadline:
            time.sleep(0.05)
        raise OSError("the read failed")
    return real_communicate(self, *arguments, **keywords)
many_inputs.subprocess.Popen.communicate = communicate
plan = json.loads""", 1), encoding="utf-8")
    read_failed = subprocess.run(
        [sys.executable, str(read_fails_after_grandchild_program), str(MODULE_PATH), json.dumps({"commands": {
            "a": [sys.executable, "-c", starts_a_grandchild, str(grandchild_pid_file)], "b": child("b", 0)},
            "at_most_at_once": 2})],
        capture_output=True, text=True, env=environment, timeout=120)
    grandchild_pid = int(grandchild_pid_file.read_text()) if grandchild_pid_file.exists() else None
    grandchild_left_running = grandchild_pid is not None and alive(grandchild_pid)
    if grandchild_left_running:
        os.kill(grandchild_pid, signal.SIGKILL)
    check("at once, a child whose output cannot be read is sent SIGTERM first, so it stops what it started in a "
          "session of its own",
          read_failed.returncode == 7 and grandchild_pid is not None and not grandchild_left_running,
          (read_failed.returncode, grandchild_pid, grandchild_left_running, read_failed.stderr))

    # a's read fails once a ignores SIGTERM, so only SIGKILL ends it; the cleanup wait is made one second.
    ignoring_pid_file = scratch / "ignores-and-unreadable.pid"
    ignores_stop_then_unreadable_program = scratch / "ignores-stop-then-unreadable-parent.py"
    ignores_stop_then_unreadable_program.write_text(PARENT.replace("plan = json.loads", f"""
import os, time
real_communicate = many_inputs.subprocess.Popen.communicate
def communicate(self, *arguments, **keywords):
    if {str(ignoring_pid_file)!r} in self.args:
        deadline = time.monotonic() + {CHILD_WAIT_SECONDS}
        while not os.path.exists({str(ignoring_pid_file)!r}) and time.monotonic() < deadline:
            time.sleep(0.05)
        raise OSError("the read failed")
    return real_communicate(self, *arguments, **keywords)
many_inputs.subprocess.Popen.communicate = communicate
plan = json.loads""", 1), encoding="utf-8")
    ignores_then_unreadable = subprocess.run(
        [sys.executable, str(ignores_stop_then_unreadable_program), str(MODULE_PATH), json.dumps({"commands": {
            "a": [sys.executable, "-c", ("import os, signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                                         "open(sys.argv[1] + '.tmp', 'w').write(str(os.getpid()))\n"
                                         "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\ntime.sleep(120)\n"),
                  str(ignoring_pid_file)], "b": child("b", 0)}, "at_most_at_once": 2, "cleanup_seconds": 1})],
        capture_output=True, text=True, env=environment, timeout=120)
    ignoring_pid = int(ignoring_pid_file.read_text()) if ignoring_pid_file.exists() else None
    ignoring_left_running = ignoring_pid is not None and alive(ignoring_pid)
    if ignoring_left_running:
        os.kill(ignoring_pid, signal.SIGKILL)
    check("at once, a child whose output cannot be read and that ignores SIGTERM is killed with SIGKILL after the "
          "cleanup wait and reaped, and its line gives the read error and says it was killed",
          ignores_then_unreadable.returncode == 7 and ignoring_pid is not None and not ignoring_left_running
          and "(OSError: the read failed), and it did not end within 1 seconds of SIGTERM, so it was killed with "
              "SIGKILL" in ignores_then_unreadable.stderr
          and f"{header('b')}\nb first\nb second\n" in ignores_then_unreadable.stdout,
          (ignores_then_unreadable.returncode, ignoring_pid, ignoring_left_running, ignores_then_unreadable.stderr))
    # Both children ignore SIGTERM; the parent is sent SIGTERM, then again while it waits for them.
    ignores_stop = ("import os, signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                    "open(sys.argv[1] + '.tmp', 'w').write(str(os.getpid()))\n"
                    "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\ntime.sleep(120)\n")
    ignoring_pid_files = [scratch / "ignores-1.pid", scratch / "ignores-2.pid"]
    parent = subprocess.Popen(
        [sys.executable, str(parent_program), str(MODULE_PATH), json.dumps({
            "commands": {str(path): [sys.executable, "-c", ignores_stop, str(path)] for path in ignoring_pid_files},
            "at_most_at_once": 2})],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
        # A suite run under nohup or `trap '' HUP` would pass SIGHUP on ignored, and the second stop would do nothing.
        preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))
    deadline = time.monotonic() + CHILD_WAIT_SECONDS
    while not all(path.exists() for path in ignoring_pid_files) and time.monotonic() < deadline:
        time.sleep(0.05)
    both_ignore_stop = all(path.exists() for path in ignoring_pid_files)
    parent.send_signal(signal.SIGTERM)
    time.sleep(1)
    waiting_after_first_stop = parent.poll() is None
    parent.send_signal(signal.SIGHUP)
    try:
        parent.communicate(timeout=10)
        ended_on_second_stop = True
    except subprocess.TimeoutExpired:
        parent.kill()
        parent.communicate()
        ended_on_second_stop = False
    for path in ignoring_pid_files:
        if path.exists() and alive(int(path.read_text())):
            os.kill(int(path.read_text()), signal.SIGKILL)
    check("at once, a second stop signal ends the parent without waiting for children that ignore the first, "
          "with the second signal's own exit code",
          both_ignore_stop and waiting_after_first_stop and ended_on_second_stop
          and parent.returncode == 128 + signal.SIGHUP,
          (both_ignore_stop, waiting_after_first_stop, ended_on_second_stop, parent.returncode))

    # The stop comes while worker 1 holds the launch lock, building a's command, and worker 2 waits for the
    # lock; a's command is built only once the runner has begun to stop, when the first threading.Event is
    # set after the stop signal, so a's child must not start; the stop path's first wait for the lock is
    # made a second long, so worker 2 gets the lock first: b's command is never built, so b's child never starts.
    stopped_while_launching_program = scratch / "stopped-while-launching-parent.py"
    a_launched = scratch / "a-launched"
    stopped_while_launching_program.write_text(PARENT.replace("lambda value: commands[value]", "build").replace(
        "plan = json.loads", """
import atexit, os, signal, threading, time
built = []
atexit.register(lambda: print(f"commands built: {built}", file=sys.stderr, flush=True))
stop_sent = [False]
stop_signalled = [False]
stopping_seen = [False]
real_set = threading.Event.set
def event_set(self):
    real_set(self)
    if stop_signalled[0]:
        stopping_seen[0] = True
threading.Event.set = event_set
real_lock = threading.Lock
class LaunchLockSlowForTheStopPath:
    def __init__(self):
        self.lock = real_lock()
    def acquire(self, *arguments, **keywords):
        if stop_sent[0] and threading.current_thread() is threading.main_thread():
            stop_sent[0] = False
            time.sleep(1)
        return self.lock.acquire(*arguments, **keywords)
    def release(self):
        self.lock.release()
    def __enter__(self):
        self.acquire()
        return self
    def __exit__(self, *error):
        self.release()
def launch_lock():
    threading.Lock = real_lock
    return LaunchLockSlowForTheStopPath()
threading.Lock = launch_lock
def build(value):
    built.append(value)
    if value == "a":
        deadline = time.monotonic() + 20
        while threading.active_count() < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.3)
        stop_sent[0] = True
        stop_signalled[0] = True
        os.kill(os.getpid(), signal.SIGTERM)
        deadline = time.monotonic() + 20
        while not stopping_seen[0] and time.monotonic() < deadline:
            time.sleep(0.01)
    return commands[value]
plan = json.loads""", 1), encoding="utf-8")
    stopped_while_launching = subprocess.run(
        [sys.executable, str(stopped_while_launching_program), str(MODULE_PATH), json.dumps({"commands": {
            "a": child("a", 0, own_file=a_launched, wait_for=scratch / "never"), "b": child("b", 0)},
            "at_most_at_once": 2})],
        capture_output=True, text=True, env=environment, timeout=120)
    check("at once, a stop that comes while one worker builds its input's command and another waits to start "
          "one starts no child at all: neither the one whose command was being built nor the waiting one",
          stopped_while_launching.returncode == 128 + signal.SIGTERM
          and "commands built: ['a']" in stopped_while_launching.stderr and not a_launched.exists()
          and "Never started: --item a, --item b.\n" in stopped_while_launching.stderr, stopped_while_launching)

    # a's read fails; a ends on its own from SIGTERM only once the cleanup wait has timed out, before kill().
    ended_after_timeout_program = scratch / "ended-after-timeout-parent.py"
    ended_after_timeout_pid_file = scratch / "ended-after-timeout.pid"
    ended_after_timeout_program.write_text(PARENT.replace("plan = json.loads", f"""
import os, time
real_communicate = many_inputs.subprocess.Popen.communicate
real_wait = many_inputs.subprocess.Popen.wait
def communicate(self, *arguments, **keywords):
    if {str(ended_after_timeout_pid_file)!r} in self.args:
        deadline = time.monotonic() + {CHILD_WAIT_SECONDS}
        while not os.path.exists({str(ended_after_timeout_pid_file)!r}) and time.monotonic() < deadline:
            time.sleep(0.05)
        raise OSError("the read failed")
    return real_communicate(self, *arguments, **keywords)
def wait(self, timeout=None):
    if timeout is not None and {str(ended_after_timeout_pid_file)!r} in self.args:
        real_wait(self)
        raise many_inputs.subprocess.TimeoutExpired(self.args, timeout)
    return real_wait(self, timeout)
many_inputs.subprocess.Popen.communicate = communicate
many_inputs.subprocess.Popen.wait = wait
plan = json.loads""", 1), encoding="utf-8")
    ended_after_timeout = subprocess.run(
        [sys.executable, str(ended_after_timeout_program), str(MODULE_PATH), json.dumps({"commands": {
            "a": [sys.executable, "-c", ("import os, sys, time\n"
                                         "open(sys.argv[1] + '.tmp', 'w').write(str(os.getpid()))\n"
                                         "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\ntime.sleep(120)\n"),
                  str(ended_after_timeout_pid_file)], "b": child("b", 0)}, "at_most_at_once": 2,
            "cleanup_seconds": 1})],
        capture_output=True, text=True, env=environment, timeout=120)
    check("at once, a child whose output cannot be read and that ends from SIGTERM just after the cleanup wait "
          "times out is not said to have been killed with SIGKILL",
          ended_after_timeout.returncode == 7
          and "(OSError: the read failed)" in ended_after_timeout.stderr
          and "SIGKILL" not in ended_after_timeout.stderr
          and f"{header('b')}\nb first\nb second\n" in ended_after_timeout.stdout, ended_after_timeout)

    # The stop comes while a worker is in its Popen, past its last check for a stop and holding the launch
    # lock, and the other worker waits to launch its input. The Popen wrapper sends the stop and waits up to
    # two seconds for the runner to set it before going on, so the stop is set while that launch is under
    # way; the waiting worker must then start no child, and the child launched must be stopped.
    stop_during_popen_program = scratch / "stop-during-popen-parent.py"
    stop_during_popen_program.write_text(PARENT.replace("plan = json.loads", """
import atexit, os, signal, threading, time
stop_set_during_popen = []
launched = []
atexit.register(lambda: print(f"stop set during the first Popen: {stop_set_during_popen}; launched: {launched}",
                              file=sys.stderr, flush=True))
stop_signalled = [False]
stopping_seen = threading.Event()
real_set = threading.Event.set
def event_set(self):
    real_set(self)
    if stop_signalled[0] and self is not stopping_seen:
        real_set(stopping_seen)
threading.Event.set = event_set
real_popen = many_inputs.subprocess.Popen
class StopDuringFirstPopen(real_popen):
    def __init__(self, command, *arguments, **keywords):
        if not stop_signalled[0]:
            stop_signalled[0] = True
            os.kill(os.getpid(), signal.SIGTERM)
            stopping_seen.wait(2)
            stop_set_during_popen.append(stopping_seen.is_set())
        super().__init__(command, *arguments, **keywords)
        launched.append(command[-1])
many_inputs.subprocess.Popen = StopDuringFirstPopen
plan = json.loads""", 1), encoding="utf-8")
    stop_during_popen = subprocess.run(
        [sys.executable, str(stop_during_popen_program), str(MODULE_PATH), json.dumps({"commands": {
            value: child(value, 0, wait_for=scratch / "never") + [value] for value in ("a", "b")},
            "at_most_at_once": 2})],
        capture_output=True, text=True, env=environment, timeout=120)
    first_launched = re.search(r"launched: \['(\w)'\]", stop_during_popen.stderr)
    other = {"a": "b", "b": "a"}.get(first_launched.group(1)) if first_launched else None
    check("at once, a stop that comes while one worker launches its input is set at once, the other worker "
          "then starts no child, and the child launched is stopped",
          stop_during_popen.returncode == 128 + signal.SIGTERM
          and "stop set during the first Popen: [True]" in stop_during_popen.stderr
          and other is not None and f"Never started: --item {other}.\n" in stop_during_popen.stderr,
          stop_during_popen)

    for at_most_at_once in (0, -1):
        # In a process of its own, because a runner that starts no worker waits for ever.
        try:
            no_slot = subprocess.run(
                [sys.executable, str(parent_program), str(MODULE_PATH), json.dumps({"commands": {
                    "a": child("a", 0), "b": child("b", 0)}, "at_most_at_once": at_most_at_once})],
                capture_output=True, text=True, env=environment, timeout=CHILD_WAIT_SECONDS)
        except subprocess.TimeoutExpired as error:
            no_slot = error
        check(f"at once, at_most_at_once of {at_most_at_once} is a caller's error, refused before any input starts",
              getattr(no_slot, "returncode", None) == 1 and "ValueError: at_most_at_once is" in no_slot.stderr
              and no_slot.stdout == "", no_slot)

    no_newline = run_parent({"a": [sys.executable, "-c", "import sys; sys.stdout.write('a'); sys.stderr.write('e')"],
                             "b": child("b", 0)}, 2)
    check("at once, output that does not end in a newline is given one, so the next header has its own line",
          no_newline.stdout.startswith(f"{header('a')}\na\n{header('b')}\n")
          and no_newline.stderr.startswith(f"{header('a')}\ne\n{header('b')}\n"), no_newline)

print()
if failures:
    print(f"{failures} case(s) failed")
    sys.exit(1)
print("all cases passed")
