"""Run a Python program with a stop signal sent to itself just before it blocks reading the test runner's
output a second time, for the tests of the programs that read the runner through
run_passing_on_each_output_line.

Run as a program, it takes the signal's number, the program's path and the program's arguments, and runs the
program as __main__ with subprocess.Popen patched: for a command that names scripts/run-all-test-suites.py
with its standard output piped, the second read of that output blocks SIGTERM and SIGHUP in the reading
thread, sends the signal to this process, reads, and unblocks them. A thread that reads with the signals
blocked does not take them, so a program that reads the runner in its main thread is stopped only once that
read returns, when the runner writes again or ends: the window where a signal lands after CPython's last
check for pending signals and before read() blocks, made certain.
"""

import os
import runpy
import signal
import subprocess
import sys

SIGNALS_HELD_DURING_THE_READ = {signal.SIGTERM, signal.SIGHUP}
TEST_RUNNER_PATH_END = "run-all-test-suites.py"


def command(signal_number, program_command):
    """The command that runs program_command, an interpreter, a program path and its arguments, under this
    driver with signal_number sent just before the second read of the runner's output."""
    return [program_command[0], os.path.abspath(__file__), str(int(signal_number)), *program_command[1:]]


class OutputWithStopSignalBeforeSecondRead:
    def __init__(self, stream, signal_number):
        self.stream, self.signal_number, self.reads = stream, signal_number, 0

    def __iter__(self):
        return self

    def __next__(self):
        self.reads += 1
        if self.reads == 2:
            signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS_HELD_DURING_THE_READ)
            try:
                os.kill(os.getpid(), self.signal_number)
                line = self.stream.readline()
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS_HELD_DURING_THE_READ)
        else:
            line = self.stream.readline()
        if not line:
            raise StopIteration
        return line

    def __getattr__(self, name):
        return getattr(self.stream, name)


def run_program_with_signal_before_second_runner_read(signal_number, program, arguments):
    original_popen = subprocess.Popen

    class Popen(original_popen):
        def __init__(self, args, *positional, **options):
            super().__init__(args, *positional, **options)
            if (options.get("stdout") is subprocess.PIPE and not isinstance(args, (str, bytes))
                    and any(str(word).endswith(TEST_RUNNER_PATH_END) for word in args)):
                self.stdout = OutputWithStopSignalBeforeSecondRead(self.stdout, signal_number)

    subprocess.Popen = Popen
    sys.argv = [program, *arguments]
    runpy.run_path(program, run_name="__main__")


USAGE = ("Usage: stop_signal_sent_just_before_the_second_test_runner_output_read_driver__common.py "
         "<signal number> <program path> [<program argument> ...]\n")

if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        sys.stdout.write(USAGE + "\n" + __doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.stderr.write(USAGE)
        sys.exit(2)
    run_program_with_signal_before_second_runner_read(int(sys.argv[1]), sys.argv[2], sys.argv[3:])
