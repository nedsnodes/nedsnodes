"""Let a program take its one-input option more than once, as in `--pull-request 5238 --pull-request 5309`.

repeatable_command_line_option_add() declares the option on an argparse parser; a program that parses
its own arguments collects every value of the option itself. The program then hands the values, in the
order given, to one of the two runners:

  each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code() runs the program's function for one
  input on each input in turn, in this process, its output printed as it comes.

  each_input_run_at_once_as_own_process_output_under_input_name_header_and_highest_exit_code() runs the program once
  per input as a child process, at most at_most_at_once of them at the same time, for work slow enough
  that the inputs should not wait for each other. Each child's stdout and stderr are captured and
  printed whole, in the order the inputs were given, so one input's lines never mix with another's.
  When this process is stopped, by an exception or by SIGTERM or SIGHUP, the children still running
  are sent SIGTERM and waited for, and no more are started.

With one input, either runner only calls the program's function for one input and returns what it
returns, so the output, the exit code and an unhandled exception are exactly what they were before the
option could be repeated. With more than one, each input's output on stdout, and again on stderr, comes
after that stream's header line naming the input, input_name_header_line_above_its_output_build(); an input that raises an
unhandled exception, or whose child process cannot start or is killed by a signal, gets
exit_code_when_input_did_not_finish, with the cause on stderr, and the other inputs still run. Either
runner returns the highest exit code any input gave.
"""

import importlib.util
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path

_stop_signals_spec = importlib.util.spec_from_file_location(
    "stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs_common",
    Path(__file__).with_name("stop-signal-sigterm-or-sighup-raises-system-exit-so-cleanup-runs-common.py"))
stop_signals = importlib.util.module_from_spec(_stop_signals_spec)
_stop_signals_spec.loader.exec_module(stop_signals)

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


def _input_output_print(option, value, stdout_bytes=None, stderr_bytes=None):
    header = (input_name_header_line_above_its_output_build(option, value) + "\n").encode("utf-8")
    _stream_bytes_write(sys.stdout, header + (stdout_bytes or b""))
    _stream_bytes_write(sys.stderr, header + (stderr_bytes or b""))


# Messages follow docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
def _did_not_finish_line(option, value, cause, exit_code):
    return (f"{option} {value}: did not finish, because {cause}, so it counts as exit {exit_code}; "
            f"the other {option} inputs are not affected.\n"
            f"To retry it alone, run the same command again with {option} {value} as the only {option}.\n")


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
        option, inputs, run_one_input, command_for_input, at_most_at_once,
        exit_code_when_input_did_not_finish=1):
    """With one input, run_one_input(value); otherwise run the command line command_for_input(value)
    gives for each of `inputs`, as the module docstring says."""
    if not inputs:
        raise ValueError(f"no {option} input to run")
    if len(inputs) == 1:
        return run_one_input(inputs[0])
    finished = queue.Queue()
    slots = threading.Semaphore(at_most_at_once)
    running_lock = threading.Lock()
    running = []
    stopping = threading.Event()

    def run_child(index, value):
        with slots:
            with running_lock:
                if stopping.is_set():
                    return
                try:
                    child = subprocess.Popen(command_for_input(value), stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                except Exception as error:
                    finished.put((index, exit_code_when_input_did_not_finish, b"", _did_not_finish_line(
                        option, value, f"its process could not be started ({type(error).__name__}: {error})",
                        exit_code_when_input_did_not_finish).encode("utf-8")))
                    return
                running.append(child)
            stdout_bytes, stderr_bytes = child.communicate()
            with running_lock:
                running.remove(child)
            exit_code = child.returncode
            if exit_code < 0:
                exit_code = exit_code_when_input_did_not_finish
                stderr_bytes += _did_not_finish_line(
                    option, value, f"signal {-child.returncode} killed its process",
                    exit_code).encode("utf-8")
            finished.put((index, exit_code, stdout_bytes, stderr_bytes))

    threads = [threading.Thread(target=run_child, args=(index, value), daemon=True)
               for index, value in enumerate(inputs)]
    highest = 0
    results = {}
    next_to_print = 0
    with stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
        try:
            for thread in threads:
                thread.start()
            while next_to_print < len(inputs):
                index, exit_code, stdout_bytes, stderr_bytes = finished.get()
                results[index] = (exit_code, stdout_bytes, stderr_bytes)
                while next_to_print in results:
                    exit_code, stdout_bytes, stderr_bytes = results.pop(next_to_print)
                    _input_output_print(option, inputs[next_to_print], stdout_bytes, stderr_bytes)
                    highest = max(highest, exit_code)
                    next_to_print += 1
        finally:
            with running_lock:
                stopping.set()
                for child in running:
                    child.terminate()
            for thread in threads:
                if thread.is_alive():
                    thread.join()
    return highest
