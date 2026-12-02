#!/usr/bin/env python3
"""Mark one draft pull request ready for review, after checking it is fit for review.

Usage: python3 scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py <pull request number>

Run it from the pull request's own checkout, with its nn-head-commit checked out, as a background
command: step 4 can wait up to an hour for the machine's test lock, and an agent's tool stops a
foreground command at its time limit. In order, it:
1. reads the pull request with gh, and stops when it is not open, or is already ready for review;
2. refuses when the checkout's HEAD is not the pull request's pushed nn-head-commit, naming the
   one case that applies (another branch is checked out, the pushed commit has not been fetched,
   or the checkout is ahead, behind, or both), or when git status shows an uncommitted change or
   an untracked file that is not ignored, whatever status.showUntrackedFiles says, because such
   a change may belong in the pull request, whose nn-head-commit becomes a frozen-head when it is
   marked ready;
3. refuses a description with no defect line (#root_cause, #root_cause_not_fixed or
   #no_defect_fixed), read by the same reader scripts/merge-gate.sh uses; a placeholder
   description has none;
4. runs the test suites whose recorded inputs changed since the checkout's merge base with
   origin/main, so a change main made after the branch started selects no suite unless a suite's
   recording no longer matches the checkout, as when a recording made on main read main's copy of
   a file or listed a new file this checkout lacks, in a scratch worktree of the pushed
   nn-head-commit, with that worktree's own scripts/run-all-test-suites.py, waiting for the
   machine's test lock where the runner takes one, and refuses when any fails, unless every
   failing test case is main's: main's failed suites record, which
   scripts/merge-lane-failed-after-merge-test-suites-on-main-record.py reads, holds it, and the
   nn-head-commit holds the earliest main commit known to fail it, as the merge
   program judges a merge into a branch other than main. Such a run counts as passing only when
   failing suites were its one problem, no suite had a process killed at its memory ceiling,
   each failing suite exited with status 1 and left no process holding its output
   open, every failing test case was named by a case line, and not as the suite's path, or that
   path and " exit", the names the runner gives a failure no case line names, so a case a suite
   itself names so is refused too, the last line of its log is, whole, its failed
   verdict line, such as `END <UTC time> passed=12 failed=1 #nc_test_suite_fail`,
   which a suite prints with
   nn-systems/general-tools/nn_test_suite_verdict_line_print_and_exit__common.py once it has run
   every case, that line's failed count is the number of its failing cases in junit.xml, and no
   other case of the suite shares a failing case's name, or has a name that a failing case's name
   starts with, followed by ": ". The log merges the suite's standard error into its
   standard output, so a standard error line after the verdict line refuses. The run's log
   directory is the runner's own temporary one, which a later run removes two days after the run
   on Linux; this command removes it once the pull request is marked ready, and names it when it
   refuses or cannot remove it. The run's output is copied line by line as it arrives, so a run
   stopped partway has already named its log directory;
5. reads the pull request again, and refuses when its nn-head-commit is no longer the commit
   tested;
6. marks the pull request ready for review with gh pr ready.

It does not check what scripts/merge-gate.sh checks again before merging, such as a not-fixed
line's #follow_up link, and it does not stop anyone from marking a pull request ready for
review on GitHub's page. Every refusal comes before step 6, so a refusal changes nothing on
GitHub. A failure of gh, git or python3 is printed with its cause, and exits 1, like a refusal.

SIGTERM or SIGHUP stops the test run, removes the scratch worktree and exits. Not handled: a
signal that arrives while git worktree add or git worktree remove runs stops git with no message,
and git worktree list may then still name a worktree whose directory is gone; git worktree prune
removes that entry.

Exit codes: 0 marked ready for review, or already was; 1 refused or failed; 2 bad arguments;
143 stopped by SIGTERM, 129 by SIGHUP.
"""

import argparse
import contextlib
import importlib.util
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SCRIPTS_DIRECTORY = Path(__file__).resolve().parent
_defect_line_reader_spec = importlib.util.spec_from_file_location(
    "pull_request_description_defect_line_root_cause_status_and_follow_up_link_reader",
    SCRIPTS_DIRECTORY / "pull-request-description-defect-line-root-cause-status-and-follow-up-link-reader.py")
defect_line_reader = importlib.util.module_from_spec(_defect_line_reader_spec)
_defect_line_reader_spec.loader.exec_module(defect_line_reader)
_test_suite_runner_spec = importlib.util.spec_from_file_location(
    "run_all_test_suites", SCRIPTS_DIRECTORY / "run-all-test-suites.py")
test_suite_runner = importlib.util.module_from_spec(_test_suite_runner_spec)
_test_suite_runner_spec.loader.exec_module(test_suite_runner)
_failed_suites_record_spec = importlib.util.spec_from_file_location(
    "merge_lane_failed_after_merge_test_suites_on_main_record",
    SCRIPTS_DIRECTORY / "merge-lane-failed-after-merge-test-suites-on-main-record.py")
failed_suites_record = importlib.util.module_from_spec(_failed_suites_record_spec)
_failed_suites_record_spec.loader.exec_module(failed_suites_record)
_stop_signals_spec = importlib.util.spec_from_file_location(
    "stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common",
    SCRIPTS_DIRECTORY.parent / "nn-systems" / "general-tools"
    / "stop_signal_sigterm_or_sighup_raises_system_exit_so_cleanup_runs__common.py")
stop_signals = importlib.util.module_from_spec(_stop_signals_spec)
_stop_signals_spec.loader.exec_module(stop_signals)
STOP_SIGNAL_EXIT_STATUSES = {128 + number for number in stop_signals.STOP_SIGNALS}

EXIT_MARKED_READY = 0
EXIT_MARK_READY_REFUSED_OR_FAILED = 1
GH_TIMEOUT_SECONDS = 60.0
GIT_TIMEOUT_SECONDS = 30.0
# git worktree add checks out the whole tree.
SCRATCH_WORKTREE_GIT_TIMEOUT_SECONDS = 300.0
TEST_RUNNER_MACHINE_LOCK_WAIT_ARGUMENTS = ["--wait-for-lock-seconds",
                                           f"{test_suite_runner.MACHINE_LOCK_WAIT_SECONDS_SUGGESTED:g}"]
GH_PR_VIEW_NOT_JSON_OUTPUT_ERROR_EXCERPT_CHARACTERS = 300
TEST_RUNNER_EXIT_SOME_SUITE_FAILED = 1
# A Claude agent-session that ends sends its background commands SIGTERM, and SIGKILL about 1.4
# seconds later, so the runner's stop and the worktree's removal must fit in that.
TEST_RUNNER_STOP_GRACE_SECONDS = 1.0
TEST_RUNNER_ENDED_WITHOUT_SIGKILL = "ended"
TEST_RUNNER_KILLED = "killed"
TEST_RUNNER_NOT_CONFIRMED_ENDED = "not confirmed ended"
TEST_RUNNER_KILLED_FROM_OUTSIDE = "killed from outside"
# CPython runs a signal handler only in the main thread, between bytecodes: a stop signal that
# lands just before a blocking wait starts is acted on when the wait ends, so the main thread
# waits for the runner's lines in waits this short, and a reader thread does the blocking read.
STOP_SIGNAL_LONGEST_WAIT_SECONDS = 0.2
GIT_MERGE_BASE_IS_ANCESTOR_NO = 1
# --untracked-files=normal overrides a status.showUntrackedFiles=no setting, which would hide
# untracked files from the check.
UNCOMMITTED_CHANGES_COMMAND = ["git", "status", "--porcelain", "--untracked-files=normal"]
# The runner's FAIL line for a suite with a process killed at its memory ceiling holds this.
SUITE_KILLED_AT_MEMORY_CEILING_MARK = ", OUT OF MEMORY: "
EXIT_STATUS_OF_SUITE_WITH_FAILED_CASES = 1
MESSAGE_PREFIX = "pull request ready for review: "
# Messages follow docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
NOTHING_CHANGED_LINE = "Nothing was changed on GitHub."
RETRY_THEN_USER_INSTRUCTION = (
    "Run this command again once. If it fails the same way, tell the user, in one sentence, that "
    "pull request {number} could not be marked ready for review, quoting the error above; if you "
    "are a subagent, tell the agent that dispatched you instead.")


class StepFailed(Exception):
    """A step refused the pull request, or could not run; the message says which and why."""


def selective_test_run_command(checkout, merge_base):
    """The run of the suites whose recorded inputs changed since merge_base, the checkout's merge
    base with origin/main, with checkout's own runner, which tests the checkout it sits in; the
    runner beside this program may sit in another checkout."""
    return ["python3", str(Path(checkout) / "scripts" / "run-all-test-suites.py"),
            "--only-suites-whose-recorded-inputs-changed-since", merge_base]


def first_stderr_line(completed):
    return ((completed.stderr or "").strip().splitlines() or [""])[0]


def run_or_failure_cause(argv, runner, timeout, ok_codes):
    """Run argv; return (completed, None) when it exits with one of ok_codes, else (None, the
    cause of the failure in words)."""
    try:
        completed = runner(argv, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"{' '.join(argv[:3])} did not answer within {timeout:.0f} seconds"
    except OSError as error:
        return None, f"{argv[0]} could not be run ({error})"
    if completed.returncode in ok_codes:
        return completed, None
    line = first_stderr_line(completed)
    return None, (f"{' '.join(argv[:3])} exited with status {completed.returncode}"
                  + (f": {line}" if line else ", printing no error"))


def run_command(argv, runner, timeout, what, instructions, output_needed=True):
    """Run argv for its output; raise StepFailed, ending with instructions, when it cannot run,
    exits nonzero, or, when output_needed, prints output that is not UTF-8."""
    completed, cause = run_or_failure_cause(argv, runner, timeout, (0,))
    if cause:
        raise StepFailed(f"{what} failed: {cause}.\n{instructions}")
    text = completed.stdout or ""
    if not output_needed:
        return text
    try:
        text.encode()
    except UnicodeEncodeError:
        raise StepFailed(f"{what} failed: {' '.join(argv[:3])} printed output that is not "
                         f"UTF-8.\n{instructions}") from None
    return text


def process_ended_within(process, seconds):
    """Whether process has ended, reaped here, within seconds. A stop signal can land while
    Popen.wait holds its waitpid lock and leave the lock held, so this never waits through
    Popen: a second Popen.wait would then block for ever."""
    deadline = time.monotonic() + seconds
    while process.returncode is None:
        try:
            pid, status = os.waitpid(process.pid, os.WNOHANG)
        except ChildProcessError:
            # The interrupted Popen.wait reaped it before it could record the exit status.
            return True
        if pid:
            process.returncode = os.waitstatus_to_exitcode(status)
            break
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)
    return True


def git_or_gh_command_run_reaping_with_os_waitpid(argv, timeout):
    """subprocess.run for this program's git and gh steps, which reaps the process itself, as
    process_ended_within says why: subprocess.run, unwinding from a stop signal, waits on its
    Popen again. Output goes to files, not pipes, so no thread reads it. Bytes that are not
    UTF-8 are kept in stdout as surrogate escapes, for run_command to refuse when it needs the
    output, and replaced in stderr, which is only quoted in messages."""
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        process = None
        try:
            # First in the try, so that a stop signal landing after the child starts kills it.
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=stdout,
                                       stderr=stderr)
            if not process_ended_within(process, timeout):
                raise subprocess.TimeoutExpired(argv, timeout)
        except BaseException:
            if process is not None and process.returncode is None:
                process.kill()
                process_ended_within(process, TEST_RUNNER_STOP_GRACE_SECONDS)
            raise
        stdout.seek(0)
        stderr.seek(0)
        return subprocess.CompletedProcess(
            argv, process.returncode, stdout.read().decode(errors="surrogateescape"),
            stderr.read().decode(errors="replace"))


def stop_test_runner_by_sigterm_then_sigkill_after_grace_and_return_stop_outcome(process, reader):
    """SIGTERM the test runner, while reader goes on reading its output; SIGKILL it
    after TEST_RUNNER_STOP_GRACE_SECONDS. Return TEST_RUNNER_KILLED only when the grace ran out
    and its exit status says the SIGKILL ended it, since it can end of SIGTERM between the grace
    running out and the SIGKILL; TEST_RUNNER_KILLED_FROM_OUTSIDE when a SIGKILL this command did
    not send ended it within the grace, before it could stop its suites; and
    TEST_RUNNER_NOT_CONFIRMED_ENDED when it is not reaped within a grace after the SIGKILL, as
    for a process stuck in an uninterruptible disk wait. Its stdout is closed only once read to
    its end: closing it waits for the reader, which a runner still alive keeps reading. With no
    reader, or one that a stop kept from starting, nothing reads the output: a runner that fills
    the pipe as it stops is killed after the grace, and the report says so."""
    process.terminate()
    if process_ended_within(process, TEST_RUNNER_STOP_GRACE_SECONDS):
        outcome = (TEST_RUNNER_KILLED_FROM_OUTSIDE if process.returncode == -signal.SIGKILL
                   else TEST_RUNNER_ENDED_WITHOUT_SIGKILL)
    else:
        process.kill()
        if not process_ended_within(process, TEST_RUNNER_STOP_GRACE_SECONDS):
            outcome = TEST_RUNNER_NOT_CONFIRMED_ENDED
        elif process.returncode == -signal.SIGKILL:
            outcome = TEST_RUNNER_KILLED
        else:
            outcome = TEST_RUNNER_ENDED_WITHOUT_SIGKILL
    reading = False
    if reader is not None:
        try:
            reader.join(timeout=TEST_RUNNER_STOP_GRACE_SECONDS)
            reading = reader.is_alive()
        except RuntimeError:
            # A stop that interrupted reader.start() leaves a thread join refuses, which may
            # be reading all the same.
            reading = True
    if not reading:
        process.stdout.close()
    return outcome


def test_runner_stop_problem_stderr_report_build(outcome, pid, cwd, stop_opening, rerun_line):
    """The stderr report of a test runner's stop that may have left its suites' process groups
    behind, or ''. stop_opening says, for the program that ran the runner, what the stop left
    undone; rerun_line, how to run that program again: each caller has its own."""
    own_group = os.getpgrp()
    stopped = f"{stop_opening} The test runner, pid {pid}, "
    late = f"did not end within {TEST_RUNNER_STOP_GRACE_SECONDS:g} s of SIGTERM "
    confirm = ("Then repeat the search above. If a process group is still there: ask the user, "
               "in an approval-walk, to end it, naming its pgid, and do not run this command again "
               "until it has ended.\n")
    find = ("run ps -eo pid,pgid,stat,args and look for a process whose process group is not "
            f"{own_group}, the one this command and the test runner are in, and whose current "
            f"directory, which lsof -a -d cwd -p <pid> prints, is under {cwd}.\n")
    kill_groups = ("For each process group found: run kill -KILL -- -<its pgid> once.\n"
                   + confirm)
    again = f"If none is left: {rerun_line}\n"
    if outcome == TEST_RUNNER_KILLED:
        # Popen.kill sends nothing to a runner a SIGKILL from outside has just ended, so this
        # command cannot show its own SIGKILL ended it: running groups are searched for too.
        return (stopped + late + "and was killed, so its suites' process groups may still be "
                "running or suspended.\n"
                "To find them: " + find + kill_groups + again)
    if outcome == TEST_RUNNER_KILLED_FROM_OUTSIDE:
        return (stopped + "was ended by a SIGKILL this command did not send, before it "
                "could stop its suites, so their process groups may still be running or "
                "suspended.\n"
                "To find them: " + find + kill_groups + again)
    if outcome == TEST_RUNNER_NOT_CONFIRMED_ENDED:
        return (stopped + late + "and was not seen to end within "
                f"{TEST_RUNNER_STOP_GRACE_SECONDS:g} s of the SIGKILL that followed, so it and "
                "its suites' process groups may still be running.\n"
                f"To find them: look for pid {pid} with ps -p {pid}, then "
                + find
                + f"If pid {pid} is still there: run kill -KILL {pid}; kill it by its pid, since "
                "its process group is the one this command is in.\n"
                "For each process group the search found: run kill -KILL -- -<its pgid> once.\n"
                + confirm + again)
    return ""


TEST_RUNNER_OUTPUT_END_MARKER = object()


class OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition:
    """The lines read from the runner's output, in order, then TEST_RUNNER_OUTPUT_END_MARKER or the exception
    reading raised. They are kept, not taken off: a line taken off a queue is held only by the
    thread passing it on, and a stop that comes before that thread records it loses it."""

    def __init__(self):
        self.items = []
        self.added = threading.Condition()

    def put(self, item):
        with self.added:
            self.items.append(item)
            self.added.notify()

    def item_at(self, index):
        with self.added:
            while len(self.items) <= index:
                self.added.wait()
            return self.items[index]

    def lines_from(self, index):
        with self.added:
            return [item for item in self.items[index:] if isinstance(item, str)]


def reader_thread_keep_each_test_runner_stdout_line_then_end_marker_or_read_error(stream, lines):
    """Put each line read from stream on lines, then TEST_RUNNER_OUTPUT_END_MARKER, or the exception reading raised.
    After that exception, such as a decode error, read the rest without decoding and drop it: the
    runner, stopped, writes its report, and blocks writing it when nothing reads the pipe."""
    try:
        for line in stream:
            lines.put(line)
    except Exception as error:
        lines.put(error)
        try:
            while stream.buffer.read1():
                pass
        except (OSError, ValueError):
            pass
    else:
        lines.put(TEST_RUNNER_OUTPUT_END_MARKER)


def pass_on_thread_send_each_kept_test_runner_output_line_to_line_received_until_end_marker(lines, line_received, passing):
    """Pass each line of lines to line_received, counting them in passing["passed"], until
    TEST_RUNNER_OUTPUT_END_MARKER or an exception comes in lines or line_received raises one; then put it in
    passing["end"]. Run in its own thread: CPython runs a signal handler only in the main
    thread, so no stop can land between passing a line on and counting it."""
    while True:
        item = lines.item_at(passing["passed"])
        if passing["stopped"]:
            return
        if not isinstance(item, str):
            passing["end"] = item
            return
        try:
            line_received(item)
        except BaseException as error:
            passing["end"] = error
            return
        passing["passed"] += 1


def stderr_write_waiting_at_most(text, seconds):
    """Write text on file descriptor 2 with os.write, waiting for it at most seconds. On a stop,
    stderr can be a full pipe nobody reads, shared with stdout under 2>&1, and the caller's
    cleanup must still run: a write left blocked here holds no lock of sys.stderr's, so it keeps
    nothing else from writing and the process from ending."""
    if not text:
        return

    def write_all():
        left = memoryview(text.encode(errors="replace"))
        try:
            while left:
                left = left[os.write(2, left):]
        except OSError:
            pass

    writer = threading.Thread(target=write_all, daemon=True)
    writer.start()
    writer.join(seconds)


def stop_left_test_runner_output_lines_not_passed_on_stderr_report_build(passing, lines, stop):
    """The stderr report, or '', of a stop that left lines of the test run's output not counted
    as passed on: because passing one on raised something other than stop, or because the stop
    came before passing them on had begun or ended, as on a full stdout pipe. A stop that is the
    pass-on's own failure, or the read's, is the caller's to report."""
    failure = passing["end"]
    if failure is stop:
        # The stop is the pass-on's own failure, or the read's, which the caller reports.
        return ""
    left = lines.lines_from(passing["passed"])
    if isinstance(failure, BaseException):
        why = (f"Passing the test run's output on to this command's output failed ({failure}), so "
               "the stop that followed did not pass on ")
    elif left:
        why = ("The stop came before this command had passed on to its output, or wholly passed "
               "on, ")
    else:
        return ""
    if not left:
        return why + "any line, since none was waiting.\n"
    return why + "these lines, given here instead:\n" + "".join(
        line if line.endswith("\n") else line + "\n" for line in left)


def run_passing_on_each_output_line(command, cwd, line_received, stop_opening, rerun_line):
    """Run command in cwd, calling line_received with each line of its standard output as it
    arrives; return its exit status. If anything stops this first, stop the command too: with
    SIGTERM, on which the test runner kills its suites, its further output still read so that
    it can write its report, then, if it is slow to end, SIGKILL, said on stderr, since the
    runner may then have left a suite's process group stopped, or may not have ended at all.
    Lines read before the stop are still passed on, or, if that fails or blocks, written on
    stderr. A stop signal is acted on within STOP_SIGNAL_LONGEST_WAIT_SECONDS."""
    lines = OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition()
    passing = {"passed": 0, "end": None, "stopped": False}
    process = reader = writer = None
    try:
        # First in the try, so that a stop signal landing once Popen has returned stops the runner.
        process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, text=True)
        # Daemons: a runner's suite that keeps the pipe open, or a stdout nobody reads, must not
        # keep this program alive.
        reader = threading.Thread(target=reader_thread_keep_each_test_runner_stdout_line_then_end_marker_or_read_error,
                                  args=(process.stdout, lines), daemon=True)
        writer = threading.Thread(target=pass_on_thread_send_each_kept_test_runner_output_line_to_line_received_until_end_marker,
                                  args=(lines, line_received, passing), daemon=True)
        reader.start()
        writer.start()
        while writer.is_alive():
            writer.join(STOP_SIGNAL_LONGEST_WAIT_SECONDS)
        if passing["end"] is not TEST_RUNNER_OUTPUT_END_MARKER:
            raise passing["end"]
        while not process_ended_within(process, STOP_SIGNAL_LONGEST_WAIT_SECONDS):
            pass
    except BaseException as stop:
        if process is None:
            raise
        # The runner is stopped first: passing a line on writes to this command's output, which
        # can block, and must not keep the runner from being stopped.
        outcome = stop_test_runner_by_sigterm_then_sigkill_after_grace_and_return_stop_outcome(process, reader)
        try:
            if writer is not None and writer.ident is not None:
                writer.join(STOP_SIGNAL_LONGEST_WAIT_SECONDS)
            # The pass-on thread passes nothing on after this, so each line is either counted
            # as passed on or in the report.
            passing["stopped"] = True
            stderr_write_waiting_at_most(
                stop_left_test_runner_output_lines_not_passed_on_stderr_report_build(
                    passing, lines, stop), STOP_SIGNAL_LONGEST_WAIT_SECONDS)
        finally:
            stderr_write_waiting_at_most(
                test_runner_stop_problem_stderr_report_build(outcome, process.pid, cwd,
                                                             stop_opening, rerun_line),
                STOP_SIGNAL_LONGEST_WAIT_SECONDS)
        raise
    process.stdout.close()
    return process.returncode


def test_run_status_and_log_directory_in_scratch_worktree(commit, merge_base, runner, lines_runner,
                                                          output, retry, number):
    """(the test runner's exit status, and the log directory its output names, or None) on a
    detached scratch worktree of commit, so a change to this checkout while the runner waits for
    the machine's test lock does not reach the run. Each line of the runner's output is copied to
    output as it arrives. A failure to remove the worktree is printed and does not change the status."""
    with tempfile.TemporaryDirectory(prefix="ready-command-test-suites-") as scratch:
        checkout = str(Path(scratch) / "checkout")
        run_command(["git", "worktree", "add", "--quiet", "--detach", checkout, commit], runner,
                    SCRATCH_WORKTREE_GIT_TIMEOUT_SECONDS,
                    "making the scratch worktree the test suites run in", retry,
                    output_needed=False)
        try:
            command = [*selective_test_run_command(checkout, merge_base),
                       *TEST_RUNNER_MACHINE_LOCK_WAIT_ARGUMENTS]
            output.write(MESSAGE_PREFIX + f"running, in a scratch worktree of {commit[:12]}, "
                         + " ".join(command[1:]) + "\n")
            output.flush()
            mark = test_suite_runner.FIRST_REPORT_LINE_LOG_DIRECTORY_MARK
            named = []

            def line_received(line):
                try:
                    output.write(line)
                    output.flush()
                except OSError as error:
                    raise StepFailed("copying the test run's output to this command's output "
                                     f"failed ({error}), so the test run was stopped before its "
                                     f"end. {retry}") from None
                if mark in line:
                    named.append(line.split(mark, 1)[1].strip())

            try:
                status = lines_runner(
                    command, checkout, line_received,
                    MESSAGE_PREFIX + "the test run was stopped, so the pull request was not "
                    "marked ready.",
                    f"to mark the pull request ready, run python3 scripts/{Path(__file__).name} "
                    f"{number} again, from the pull request's checkout.")
            except OSError as error:
                raise StepFailed("running the test suites failed: python3 could not be run "
                                 f"({error}). {retry}") from None
            return status, (Path(named[0]) if named else None)
        finally:
            _, cause = run_or_failure_cause(
                ["git", "worktree", "remove", "--force", checkout], runner,
                SCRATCH_WORKTREE_GIT_TIMEOUT_SECONDS, (0,))
            if cause:
                output.write(MESSAGE_PREFIX + f"the scratch worktree {checkout} was not removed: "
                             f"{cause}. The test result stands.\n"
                             "If git worktree list still names it: run git worktree prune.\n")


def failing_test_cases_already_failing_on_main_and_why_not_all_are(log_dir, head, runner, git_failed):
    """(the failed test cases of the run whose logs are in log_dir that are main's, as "suite: case"
    names, and why not every failure of the run is main's, or None when every one is)."""
    report_file = log_dir / test_suite_runner.REPORT_FILE_NAME
    try:
        report = report_file.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return [], f"{report_file} could not be read ({error}), so its failing test cases are not named"
    if not test_suite_runner.run_all_test_suites_output_parse_whether_failed_suites_were_the_runs_only_problem(
            TEST_RUNNER_EXIT_SOME_SUITE_FAILED, report):
        return [], ("the run reported a problem besides failing suites, or did not reach its "
                    "SUMMARY line")
    killed = sorted(test_suite_runner.suites_on_runner_lines(
        [line for line in report.splitlines() if SUITE_KILLED_AT_MEMORY_CEILING_MARK in line],
        test_suite_runner.FAILED_SUITE_LINE_PREFIX))
    if killed:
        return [], (f"the kernel killed processes of {', '.join(killed)} at the suite's memory "
                    "ceiling (OUT OF MEMORY), so its cases may not all have run")
    verdicts, junit_error = test_suite_runner.run_verdicts_by_suite(
        report.splitlines(), log_dir / test_suite_runner.JUNIT_XML_FILE_NAME)
    if junit_error:
        return [], f"its failing test cases could not be named: {junit_error}"
    try:
        recorded = failed_suites_record.failed_after_merge_test_suites_on_main_record_read()
    except failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable as error:
        return [], f"main's failed suites record could not be read: {error}"
    mains, not_mains = [], []
    for suite, verdict in sorted(verdicts.items()):
        on_record = recorded.get(suite, {}).get("failed_tests", {})
        for test, log in sorted(verdict["failed"].items()):
            name = suite if test == suite else f"{suite}: {test}"
            first_failed = on_record.get(test, {}).get("earliest_failed_commit")
            if first_failed and git_answers_yes(
                    ["git", "merge-base", "--is-ancestor", first_failed, head], runner,
                    f"asking git whether {head[:12]} holds {first_failed[:12]}, the earliest "
                    f"main commit known to fail {name}", git_failed):
                mains.append(name)
            else:
                not_mains.append(f"{name} (log {log})" if log else name)
    if not_mains or not mains:
        return mains, ("main's failed suites record does not hold these failing test cases at a "
                       "main commit the nn-head-commit holds: "
                       + ("; ".join(not_mains) or "junit.xml names none, though the run failed"))
    failing = {suite: verdict for suite, verdict in verdicts.items() if verdict["failed"]}
    # junit.xml names a failure that no case line names for its suite, or for the suite's exit.
    unnamed = sorted(suite for suite, verdict in failing.items()
                     if {suite, f"{suite} exit"} & set(verdict["failed"]))
    if unnamed:
        return [], (f"{', '.join(unnamed)} failed with no FAIL line the runner reads naming the "
                    "failing test case, so which case failed cannot be told")
    # The runner reports only its own exit status, 1 for any failing suite.
    other_exits = sorted(f"{suite} (exit {verdict['exit']})" for suite, verdict in failing.items()
                         if verdict["exit"] != str(EXIT_STATUS_OF_SUITE_WITH_FAILED_CASES))
    if other_exits:
        return [], (f"{', '.join(other_exits)} did not exit with status "
                    f"{EXIT_STATUS_OF_SUITE_WITH_FAILED_CASES}, the exit status of a suite that ran "
                    "every case and failed some, so it may have failed in another way too")
    still_open = sorted(suite for suite, verdict in failing.items()
                        if not verdict["output_complete"])
    if still_open:
        return [], (f"the runner could not tell that {', '.join(still_open)} had stopped writing "
                    "its log, as when a process the suite started still holds its output open or "
                    "the run is not on Linux, so the log may not hold its last line")
    # The record and junit.xml name a case, not where in the suite it is. A FAIL line whose case
    # shares a passing case's name keeps its detail, as in "<name>: <detail>", so beside a case
    # "timeout", a case named "timeout: fast" cannot be told from it and is refused too.
    shared_names = sorted(f"{suite}: {test}" for suite, verdict in failing.items()
                          for test in verdict["failed"]
                          if sum(1 for name in verdict["test_names"]
                                 if name == test or test.startswith(name + ": ")) > 1)
    if shared_names:
        return [], (f"each of these failing cases has the same name as another case of its suite, "
                    "or a name that starts with another case's name and \": \": "
                    f"{'; '.join(shared_names)}. So which of the cases main's "
                    "record holds cannot be told; rename cases until none of the suite's has "
                    "another's name, or a name that starts with another's name and \": \"")
    # The runner's ran_to_the_end passes a sh -e suite that stopped after a FAIL line, and fails a
    # suite that prints a traceback as a case's detail, so the waiver is judged instead by the
    # verdict line the suite prints only once it has run every case.
    no_verdict_line = sorted(
        f"{suite} (log {log})" for suite, verdict in failing.items()
        for log in [next(iter(verdict["failed"].values()))]
        if not test_suite_runner.does_test_suite_log_end_with_its_failed_verdict_line(
            log, len(verdict["failed"])))
    if no_verdict_line:
        return [], (f"the log of {', '.join(no_verdict_line)} does not end with a whole failed "
                    "verdict line whose failed count is the number of the suite's failing cases in "
                    "junit.xml, such as \"END <UTC time> passed=12 failed=1 "
                    f"{test_suite_runner.test_suite_verdict_line_module().TEST_SUITE_FAILED_VERDICT_HASHTAG}\", which a suite "
                    "prints last, once it has run every case, so a failure may be unnamed or its "
                    "later cases may not have run. "
                    "The log holds the suite's standard error too, so a standard error line after "
                    "the verdict line also ends it. A suite prints the line by ending with "
                    "test_suite_verdict_line_print_and_exit of "
                    "nn-systems/general-tools/nn_test_suite_verdict_line_print_and_exit__common.py; "
                    "if this suite does not, its recorded failure cannot count as main's until a "
                    "pull request of its own makes it")
    return mains, None


def read_pull_request(number, runner):
    retry = NOTHING_CHANGED_LINE + "\n" + RETRY_THEN_USER_INSTRUCTION.format(number=number)
    text = run_command(["gh", "pr", "view", str(number), "--json",
                        "number,title,url,state,isDraft,headRefOid,headRefName,body"],
                       runner, GH_TIMEOUT_SECONDS, f"reading pull request {number}", retry)
    try:
        pull_request = json.loads(text)
        if not all(field in pull_request
                   for field in ("state", "isDraft", "headRefOid", "headRefName")):
            raise KeyError("state, isDraft, headRefOid or headRefName")
    except (ValueError, KeyError, TypeError):
        raise StepFailed(f"reading pull request {number} failed: gh pr view exited 0 but did not "
                         "print a JSON object holding state, isDraft, headRefOid and headRefName; it printed "
                         f"{text[:GH_PR_VIEW_NOT_JSON_OUTPUT_ERROR_EXCERPT_CHARACTERS]!r}.\n{retry}") from None
    return pull_request


def git_answers_yes(argv, runner, what, instructions,
                    no_codes=(GIT_MERGE_BASE_IS_ANCESTOR_NO,)):
    """Run a git command that answers yes by exiting 0 and no by exiting silently with one of
    no_codes; raise StepFailed when it exits otherwise, prints an error, or cannot run."""
    completed, cause = run_or_failure_cause(argv, runner, GIT_TIMEOUT_SECONDS,
                                            (0, *no_codes))
    if not cause and completed.returncode in no_codes and first_stderr_line(completed):
        cause = (f"{' '.join(argv[:3])} exited with status {completed.returncode}: "
                 f"{first_stderr_line(completed)}")
    if cause:
        raise StepFailed(f"{what} failed: {cause}.\n{instructions}")
    return completed.returncode == 0


def head_mismatch_next_steps(pull_request, head, runner, git_failed):
    """What to do when the checkout's HEAD is not the pushed head: only the case that applies,
    with commands that name the pull request's branch."""
    branch = pull_request["headRefName"]
    quoted = shlex.quote(branch)
    pushed = str(pull_request["headRefOid"])
    current = run_command(["git", "branch", "--show-current"], runner, GIT_TIMEOUT_SECONDS,
                          "reading this checkout's branch", git_failed).strip()
    if current != branch:
        on = f"branch {current}" if current else "a detached HEAD"
        return (f"This checkout is on {on}, not the pull request's branch {branch}: run this "
                f"again from the checkout that has {branch} checked out; git worktree list "
                f"names each checkout of this clone with its branch. If no checkout has it, make "
                f"one with python3 scripts/agent-seat-worktree-create-with-owner-file.py {quoted}, "
                f"which prints its path, and run this again there.")
    # rev-parse --verify --quiet exits 1 silently only for a commit this clone lacks; an object
    # that is there but unreadable prints an error, with exit 128 or, for a hash mismatch, 1.
    pushed_is_here = git_answers_yes(
        ["git", "rev-parse", "--verify", "--quiet", pushed + "^{commit}"], runner,
        "looking for the pushed nn-head-commit in this checkout", git_failed)
    if not pushed_is_here:
        return (f"This checkout does not have the pushed commit yet: run git fetch origin "
                f"{quoted}, then run this again, and it names what to do next.")
    comparing = "comparing this checkout's HEAD with the pushed nn-head-commit"
    if git_answers_yes(["git", "merge-base", "--is-ancestor", pushed, head], runner, comparing,
                       git_failed):
        return (f"This checkout has commits the pull request lacks: push them with git push "
                f"origin HEAD:{quoted}, then run this again.")
    if git_answers_yes(["git", "merge-base", "--is-ancestor", head, pushed], runner, comparing,
                       git_failed):
        return (f"The pull request has commits this checkout lacks: run git pull --ff-only "
                f"origin {quoted}, then run this again.")
    return (f"This checkout and the pull request each have commits the other lacks: run git "
            f"pull --no-rebase origin {quoted}, which merges the pull request's commits into "
            f"this checkout, then git push origin HEAD:{quoted}, then run this again.\n"
            "If git reports a merge conflict: stop, run git merge --abort, and tell the user, or "
            "the agent that dispatched you, which files conflict.")


def check_and_mark_ready(number, runner, lines_runner, output):
    pull_request = read_pull_request(number, runner)
    name = f"#{number} ({pull_request.get('url')})"
    if pull_request["state"] != "OPEN":
        state = str(pull_request["state"]).lower()
        if state == "merged":
            next_steps = ("If you meant this one: its review is over, so there is nothing to "
                          "mark.")
        elif state == "closed":
            next_steps = (
                "If you meant this one: do not reopen it yourself. Tell the user, in one "
                "sentence, that it is closed and you meant to mark it ready for review, and ask "
                "whether to reopen it; if you are a subagent, tell the agent that dispatched you "
                f"instead.\nIf the answer is yes: run gh pr reopen {number}, then run this "
                "again.\nIf the answer is no: leave it closed, and do not run this again for it.")
        else:
            next_steps = ("If you meant this one: tell the user, in one sentence, that gh "
                          f"reports its state as {state!r}; if you are a subagent, tell the "
                          "agent that dispatched you instead.")
        raise StepFailed(f"{name} is {state}, not open, so it cannot be marked ready for review. "
                         f"{NOTHING_CHANGED_LINE}\n"
                         "If you meant another pull request: run this again with its number.\n"
                         + next_steps)
    if pull_request["isDraft"] is not True:
        output.write(MESSAGE_PREFIX + f"{name} is already ready for review, so it was left as "
                     "it is.\n")
        return
    rev_parse_failed = (
        NOTHING_CHANGED_LINE + "\n"
        "If git's error says this is not a git repository: run this again from the pull "
        "request's own checkout.\n"
        "If git gave any other error: " + RETRY_THEN_USER_INSTRUCTION.format(number=number))
    printed = run_command(
        ["git", "rev-parse", "--show-toplevel", "HEAD"], runner, GIT_TIMEOUT_SECONDS,
        "reading this checkout's HEAD", rev_parse_failed).splitlines()
    if len(printed) != 2:
        raise StepFailed("reading this checkout's HEAD failed: git rev-parse --show-toplevel HEAD "
                         f"printed {len(printed)} lines, not 2.\n{rev_parse_failed}")
    _, head = printed
    if head != pull_request["headRefOid"]:
        raise StepFailed(
            f"this checkout's HEAD, {head[:12]}, is not {name}'s pushed nn-head-commit, "
            f"{str(pull_request['headRefOid'])[:12]}, so the test suites would not test the "
            f"commits under review. {NOTHING_CHANGED_LINE}\n"
            + head_mismatch_next_steps(pull_request, head, runner, rev_parse_failed))
    changed = run_command(
        UNCOMMITTED_CHANGES_COMMAND, runner, GIT_TIMEOUT_SECONDS,
        "reading this checkout's uncommitted changes", rev_parse_failed).splitlines()
    if changed:
        raise StepFailed(
            f"this checkout has {len(changed)} uncommitted change(s), which {name}'s pushed commits "
            "do not hold and which may belong in them; marking it ready makes its nn-head-commit "
            f"a frozen-head. {NOTHING_CHANGED_LINE}\n"
            "The changes, as git status --porcelain lists them:\n"
            + "".join(f"  {line.strip()}\n" for line in changed)
            + "If the changes belong in the pull request: commit them, push with git push origin "
            f"HEAD:{shlex.quote(pull_request['headRefName'])}, then run this again; it runs the test "
            "suites on the pushed commits, keeps the pull request a draft while any fails, and marks "
            "it ready for review when they pass.\n"
            "If they do not: set them aside with git stash push -u -m <a name no entry in git "
            "stash list has>, then run this again. Keep them stashed until this command has "
            "marked the pull request ready, even if it refuses again for another reason; then "
            "bring them back: find your entry's commit, the first "
            "word of the line that ends with the name you gave with -m, with git stash list --format='%H %gs', "
            "and run git stash apply <that commit>.\n"
            "If the apply reports a conflict: keep the stash entry, and tell the user, or the "
            "agent that dispatched you, which files conflict.\n"
            "If the apply succeeds: find the entry's current stash@{<n>} on the line that ends "
            "with the name you gave with -m, with git stash list, and drop it with git stash drop "
            "stash@{<n>}.")
    if not defect_line_reader.pull_request_description_defect_lines(pull_request.get("body") or ""):
        raise StepFailed(
            f"{name}'s description has no line beginning \"#root_cause\", "
            "\"#root_cause_not_fixed\" or \"#no_defect_fixed\", so it is still a placeholder, "
            "or does not say whether the pull request fixes a defect, and scripts/merge-gate.sh "
            f"would refuse to merge it. {NOTHING_CHANGED_LINE}\n"
            "Write the current description to a file outside this repository, such as a file in "
            f"your scratchpad, with gh pr view {number} --json body -q .body > <file>. Add to that "
            "file, for each defect the pull request fixes, a line \"#root_cause <the cause the "
            "change removes>\", or, when the cause stays or was not found, \"#root_cause_not_fixed "
            "<the cause that stays, or that it was not found, and why> #follow_up <full "
            "https://github.com/ link to the issue or pull request that will fix it or look for "
            "it>\"; when neither exists yet, file an issue with the /ghi-write skill first. When "
            "the pull request fixes no defect, add the line \"#no_defect_fixed\". Put each such "
            "line on a line of its own, anywhere in the description, such as at its end. Replace "
            "any placeholder text with what the pull request changes, because its reviewers read "
            "the description once it is ready for review; this command checks only the defect "
            "lines. Then upload the "
            f"file with gh pr edit {number} --body-file <file>, which replaces the whole "
            "description, and run this again.")
    merge_base = run_command(
        ["git", "merge-base", "origin/main", head], runner, GIT_TIMEOUT_SECONDS,
        "finding this checkout's merge base with origin/main",
        NOTHING_CHANGED_LINE + "\n"
        "If git's error says origin/main is not a valid object name: run git fetch origin main, "
        "then run this again.\n"
        "If git gave any other error, or none: "
        + RETRY_THEN_USER_INSTRUCTION.format(number=number)).strip()
    status, log_dir = test_run_status_and_log_directory_in_scratch_worktree(
        head, merge_base, runner, lines_runner, output,
        NOTHING_CHANGED_LINE + "\n" + RETRY_THEN_USER_INSTRUCTION.format(number=number), number)
    logs_named = (f"the run's logs are in {log_dir}, which a later test run on Linux removes two "
                  "days after this one" if log_dir else "the run's output named no log directory")
    stays_a_draft = (f"so {name} stays a draft pull request: its pushed commits must pass the "
                     "test suites before it is marked ready for review, which starts their review.")
    mains, why_not_every_failure_is_mains = [], None
    if status == TEST_RUNNER_EXIT_SOME_SUITE_FAILED and log_dir is None:
        why_not_every_failure_is_mains = ("the run's output named no log directory, so its "
                                          "failing test cases are not named")
    elif status == TEST_RUNNER_EXIT_SOME_SUITE_FAILED:
        try:
            mains, why_not_every_failure_is_mains = failing_test_cases_already_failing_on_main_and_why_not_all_are(
                log_dir, head, runner,
                NOTHING_CHANGED_LINE + "\n"
                "If git's error says the commit is not a valid commit name: run git fetch origin "
                "main, then run this again.\n"
                "If git gave any other error: " + RETRY_THEN_USER_INSTRUCTION.format(number=number))
        except StepFailed as failure:
            raise StepFailed(f"judging the failing test run, of which {logs_named}: {failure}") from None
    if why_not_every_failure_is_mains:
        raise StepFailed(
            f"the test suites exited with status {status}, {stays_a_draft} The failing suites "
            f"are named above, and {logs_named}. A failing test case counts as "
            "main's, and lets the pull request be marked ready, only when main's failed suites "
            "record holds it at a main commit the nn-head-commit holds, and here "
            f"{why_not_every_failure_is_mains}.\n"
            "Fix the cause of each failure that is not main's and commit the fix; then push, and run this "
            "again: it runs the test suites on the pushed fix, keeps the pull request a draft "
            "while any fails, and marks it ready for review when they pass.\n"
            "If git or a pre-push hook refuses the push: do what its message says, push again, then "
            "run this again; if it names nothing to do, tell the user, or the agent that dispatched you, "
            "what it printed.")
    if status not in (0, TEST_RUNNER_EXIT_SOME_SUITE_FAILED):
        raise StepFailed(
            f"scripts/run-all-test-suites.py exited with status {status}, before judging every "
            "suite, "
            f"{stays_a_draft} Its error is above, and {logs_named}.\n"
            + RETRY_THEN_USER_INSTRUCTION.format(number=number))
    if mains:
        output.write(MESSAGE_PREFIX + "every failing test case is main's, so the test suites "
                     "count as passing: main's failed suites record holds each one at a main "
                     "commit the nn-head-commit holds:\n"
                     + "".join(f"  {test}\n" for test in mains))
    head_after_tests = read_pull_request(number, runner)["headRefOid"]
    if head_after_tests != head:
        raise StepFailed(
            f"{name}'s pushed nn-head-commit moved from {head[:12]} to "
            f"{str(head_after_tests)[:12]} while the test suites ran, so they did not test it, "
            f"{stays_a_draft} {NOTHING_CHANGED_LINE}\n"
            "Run this command again: it tests the new nn-head-commit, or names what to do first "
            "when this checkout is not at it.")
    run_command(
        ["gh", "pr", "ready", str(number)], runner, GH_TIMEOUT_SECONDS,
        f"marking {name} ready for review",
        "The test suites passed, but GitHub may or may not have marked it ready for review. "
        "Running this command again finds out: it says so when the pull request is already "
        "ready for review, and otherwise runs the test suites again before gh pr ready.\n"
        + RETRY_THEN_USER_INSTRUCTION.format(number=number), output_needed=False)
    output.write(MESSAGE_PREFIX + f"{name} is marked ready for review.\n")
    if log_dir:
        try:
            shutil.rmtree(log_dir)
        except OSError as error:
            output.write(MESSAGE_PREFIX + f"{name} is already marked ready for review, but the "
                         f"test run's log directory {log_dir} was not removed: {error}. A later "
                         "test run on Linux removes it two days after this one.\n")


@contextlib.contextmanager
def stop_signals_raise_system_exit_then_exit_at_once_after_cleanup():
    """stop_signals' block, then, once a stop's SystemExit has unwound through the block's
    finally clauses, os._exit with its status: the interpreter's own exit flushes sys.stdout,
    which a pass-on thread still blocked writing to a full pipe holds locked, so that exit would
    wait for ever, or abort."""
    try:
        with stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
            yield
    except SystemExit as stop:
        if stop.code in STOP_SIGNAL_EXIT_STATUSES:
            os._exit(stop.code)
        raise


def main(argv=None, runner=git_or_gh_command_run_reaping_with_os_waitpid, output=sys.stdout, errors=sys.stderr,
         lines_runner=run_passing_on_each_output_line):
    parser = argparse.ArgumentParser(
        description="Mark one draft pull request ready for review, after checking that this "
                    "checkout's HEAD is its pushed nn-head-commit, that its description has a "
                    "defect line, and that the test suites pass.")
    parser.add_argument("pull_request_number", type=int)
    arguments = parser.parse_args(argv)
    try:
        with stop_signals_raise_system_exit_then_exit_at_once_after_cleanup():
            check_and_mark_ready(arguments.pull_request_number, runner, lines_runner, output)
    except StepFailed as refusal:
        errors.write(MESSAGE_PREFIX + str(refusal) + "\n")
        return EXIT_MARK_READY_REFUSED_OR_FAILED
    return EXIT_MARKED_READY


def exit_status_with_standard_output_flushed(status):
    """status, once standard output is flushed. When the flush fails, standard output is pointed
    at /dev/null, because the interpreter flushes it again at exit and, on a second failure,
    exits 120 in place of status."""
    try:
        sys.stdout.flush()
    except OSError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return status


if __name__ == "__main__":
    sys.exit(exit_status_with_standard_output_flushed(main()))
