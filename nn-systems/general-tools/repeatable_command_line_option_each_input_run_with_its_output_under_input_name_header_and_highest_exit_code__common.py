"""Let a program take its one-input option more than once, as in `--pull-request 5238 --pull-request 5309`.

repeatable_command_line_option_add() declares the option on an argparse parser; a program that parses
its own arguments collects every value of the option itself. The program then hands the values, in the
order given, to one of the two runners:

  each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code() runs the program's function for one
  input on each input in turn, in this process, its output printed as it comes.

  each_input_run_at_once_as_own_process_output_under_input_name_header_and_highest_exit_code() runs the program once
  per input as a child process, each input handed to a free slot in the order given, at most
  at_most_at_once at the same time, for work slow enough that the inputs should not wait for each other. Each child's stdout and stderr are captured and
  printed whole, in the order the inputs were given, so one input's lines never mix with another's.
  When this process is stopped, by an exception or by SIGTERM or SIGHUP, no more children are started
  and those still running are sent SIGTERM. The results already in hand are printed at once, each
  under its header; then each stopped child is waited for and what it printed follows under its
  header, and stderr ends by naming the inputs that did not finish and those never started.

With one input, either runner only calls the program's function for one input and returns what it
returns, so the output, the exit code and an unhandled exception are exactly what they were before the
option could be repeated. With more than one, each input's output on stdout, and again on stderr, comes
after that stream's header line naming the input, input_name_header_line_above_its_output_build(); an input that raises an
unhandled exception, or whose child process cannot start, cannot be read or is killed by a signal, gets
exit_code_when_input_did_not_finish, with the cause on stderr, and the other inputs still run. Either
runner returns the highest exit code any input gave.
"""

import importlib.util
import signal
import subprocess
import sys
import threading
import traceback
from pathlib import Path

_stop_signals_spec = importlib.util.spec_from_file_location(
    "stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common",
    Path(__file__).with_name("stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py"))
stop_signals = importlib.util.module_from_spec(_stop_signals_spec)
_stop_signals_spec.loader.exec_module(stop_signals)

# The exit codes of a child that SIGTERM or SIGHUP made clean up and end itself.
STOPPED_CHILD_EXIT_CODES = frozenset({128 + signal.SIGTERM, 128 + signal.SIGHUP})

# The header `head` and `tail` print above each file when given several.
INPUT_NAME_HEADER_LINE_TEMPLATE = "==> {option} {value} <=="


def input_name_header_line_above_its_output_build(option, value):
    return INPUT_NAME_HEADER_LINE_TEMPLATE.format(option=option, value=value)


def repeatable_command_line_option_add(parser, option, **add_argument_keywords):
    """Declare `option` on the argparse `parser` so that every value given is kept, in order, in a list,
    which is empty when the option is not given."""
    add_argument_keywords.setdefault("default", [])
    return parser.add_argument(option, action="append", **add_argument_keywords)


def _stream_bytes_write(stream, data):
    stream.flush()
    buffer = getattr(stream, "buffer", None)
    if buffer is None:
        stream.write(data.decode("utf-8", errors="replace"))
    else:
        buffer.write(data)
        buffer.flush()
    stream.flush()


# An input is command-line text, which Python gives surrogates where a path's name is not valid UTF-8.
def _text_bytes(text):
    return text.encode("utf-8", errors="surrogateescape")


def _ended_with_newline(data):
    return data if not data or data.endswith(b"\n") else data + b"\n"


def _input_output_print(option, value, stdout_bytes=b"", stderr_bytes=b""):
    header = _text_bytes(input_name_header_line_above_its_output_build(option, value) + "\n")
    _stream_bytes_write(sys.stdout, header + _ended_with_newline(stdout_bytes))
    _stream_bytes_write(sys.stderr, header + _ended_with_newline(stderr_bytes))


# Messages follow docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
def _did_not_finish_line(option, value, cause, exit_code):
    return (f"{option} {value}: did not finish, because {cause}, so it counts as exit {exit_code}; "
            f"the other {option} inputs are not affected.\n"
            f"To retry it alone, run the same command again with {option} {value} as the only {option}.\n")


def _run_stopped_lines(option, error, not_finished, never_started):
    def named(values):
        return ", ".join(f"{option} {value}" for value in values)
    lines = f"This run was stopped ({type(error).__name__}: {error}) before every {option} input finished.\n"
    if not_finished:
        lines += f"Did not finish: {named(not_finished)}. What each had printed is above, under its header.\n"
    if never_started:
        lines += f"Never started: {named(never_started)}.\n"
    return lines + (f"The result of every other {option} input is above, under its header.\n"
                    f"To run the inputs named here, run the same command again with only them as {option}.\n")


def each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
        option, inputs, run_one_input, exit_code_when_input_did_not_finish=1):
    """Run run_one_input(value) for each of `inputs` in turn, as the module docstring says."""
    if not inputs:
        raise ValueError(f"no {option} input to run")
    if len(inputs) == 1:
        return run_one_input(inputs[0])
    highest = 0
    for value in inputs:
        _input_output_print(option, value)
        try:
            exit_code = run_one_input(value)
        except Exception:
            traceback.print_exc()
            exit_code = exit_code_when_input_did_not_finish
            print(_did_not_finish_line(option, value, "of the unhandled error above", exit_code),
                  end="", file=sys.stderr)
        sys.stdout.flush()
        sys.stderr.flush()
        highest = max(highest, exit_code)
    return highest


def each_input_run_at_once_as_own_process_output_under_input_name_header_and_highest_exit_code(
        option, inputs, run_one_input, command_for_input, at_most_at_once, *,
        child_cleanup_seconds_after_sigterm, exit_code_when_input_did_not_finish=1):
    """With one input, run_one_input(value); otherwise run the command line command_for_input(value)
    gives for each of `inputs`, as the module docstring says. A child whose output cannot be read is sent
    SIGTERM, then SIGKILL if it has not ended child_cleanup_seconds_after_sigterm later: the caller sizes
    that from its own program's longest shutdown, so that the child's cleanup can finish first."""
    if not inputs:
        raise ValueError(f"no {option} input to run")
    if len(inputs) == 1:
        return run_one_input(inputs[0])
    if at_most_at_once < 1:
        raise ValueError(f"at_most_at_once is {at_most_at_once}; at least one {option} input must run at a time")
    running_lock = threading.Lock()
    running = {}
    stopping = threading.Event()
    # Held by a worker from its last look at the stop until its child is in `running`, so that the stop path,
    # which takes it after setting the stop, waits out a launch already under way.
    stop_or_launch_lock = threading.Lock()
    killed_by_signal = set()
    killed_after_cleanup_wait = set()
    # Each worker takes the next input under running_lock, so the inputs that began are always the first
    # next_input[0], and records its result and marks it done itself, so that a stop at any moment finds
    # every input that began, without relying on which worker threads had finished starting.
    next_input = [0]
    results = {}
    done = [threading.Event() for _ in inputs]

    def run_child(index, value):
        with running_lock:
            if stopping.is_set():
                return None
            command = command_for_input(value)
            with stop_or_launch_lock:
                # Again, because a stop can come while the command is built.
                if stopping.is_set():
                    return None
                child = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                running[index] = child
        try:
            stdout_bytes, stderr_bytes = child.communicate()
        except BaseException:
            # SIGTERM first, so that a child such as a fast read stops what it started in a session of its own.
            child.terminate()
            try:
                child.wait(timeout=child_cleanup_seconds_after_sigterm)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                # The child can end on its own between the timeout and kill(), which then does nothing.
                if child.returncode == -signal.SIGKILL:
                    killed_after_cleanup_wait.add(index)
            raise
        finally:
            with running_lock:
                del running[index]
        exit_code = child.returncode
        if exit_code < 0:
            killed_by_signal.add(index)
            exit_code = exit_code_when_input_did_not_finish
            if not stopping.is_set():
                stderr_bytes = _ended_with_newline(stderr_bytes) + _text_bytes(_did_not_finish_line(
                    option, value, f"signal {-child.returncode} killed its process", exit_code))
        return exit_code, stdout_bytes, stderr_bytes

    def run_child_and_record_result(index, value):
        """Run the input's child and record its result, unless a stop came before it started."""
        try:
            result = run_child(index, value)
            if result is not None:
                results[index] = result
        except BaseException as error:
            cause = f"its process could not be started or read ({type(error).__name__}: {error})"
            if index in killed_after_cleanup_wait:
                cause += (f", and it did not end within {child_cleanup_seconds_after_sigterm} seconds of SIGTERM, "
                          "so it was killed with SIGKILL and what it started in a session of its own may still run")
            results[index] = (exit_code_when_input_did_not_finish, b"", _text_bytes(_did_not_finish_line(
                option, value, cause, exit_code_when_input_did_not_finish)))
        finally:
            done[index].set()

    def worker():
        while True:
            with running_lock:
                if stopping.is_set() or next_input[0] == len(inputs):
                    return
                index = next_input[0]
                next_input[0] += 1
            run_child_and_record_result(index, inputs[index])

    def result_print(index):
        _, stdout_bytes, stderr_bytes = results[index]
        _input_output_print(option, inputs[index], stdout_bytes, stderr_bytes)

    next_to_print = 0
    threads = []
    with stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
        try:
            for _ in range(min(at_most_at_once, len(inputs))):
                # A daemon, so that a second stop signal ends this process without waiting for the children.
                thread = threading.Thread(target=worker, daemon=True)
                thread.start()
                threads.append(thread)
            while next_to_print < len(inputs):
                done[next_to_print].wait()
                result_print(next_to_print)
                next_to_print += 1
        except BaseException as error:
            # Set before either lock is taken, so that no worker that looks again under the launch lock starts a
            # child; the launch lock is then taken only to wait out a launch already under way, whose child is in
            # `running` once it is released and is stopped below.
            stopping.set()
            with stop_or_launch_lock:
                pass
            with running_lock:
                began_before_stop = range(next_input[0])
                told_to_stop = set(running)
                for child in running.values():
                    child.terminate()
            # Printed before the wait, which a stopped child can make long enough for a SIGKILL to end it.
            in_hand = [index for index in range(next_to_print, len(inputs)) if done[index].is_set()]
            try:
                for index in in_hand:
                    if index in results:
                        result_print(index)
            finally:
                for index in began_before_stop:
                    done[index].wait()
                for thread in threads:
                    thread.join()
            for index in range(next_to_print, len(inputs)):
                if index not in in_hand:
                    if index in results:
                        result_print(index)
            not_finished = [inputs[index] for index in sorted(results)
                            if index in killed_by_signal or results[index][0] in STOPPED_CHILD_EXIT_CODES
                            or index in told_to_stop and results[index][0] != 0]
            never_started = [value for index, value in enumerate(inputs) if index not in results]
            if not_finished or never_started:
                _stream_bytes_write(sys.stderr, _text_bytes(
                    _run_stopped_lines(option, error, not_finished, never_started)))
            raise
    for thread in threads:
        thread.join()
    return max(exit_code for exit_code, _, _ in results.values())
