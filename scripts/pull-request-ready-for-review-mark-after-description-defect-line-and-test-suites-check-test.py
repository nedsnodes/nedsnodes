#!/usr/bin/env python3
"""Tests for scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py.

Run: python3 scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check-test.py
Prints one line per case and exits non-zero if any case fails.

main() is called with a fake runner standing in for gh, git and the test suite runner, so each
answer and each failure is injected and nothing reaches GitHub. A fake test suite run writes its
report and junit.xml into a log directory it names on its report's first line, as the runner does,
and HOME points at a scratch directory, so
main's failed suites record is one each case writes. Five cases run the program as a command: one
shows it starts and reads its argument, and four send it a stop signal while its test run runs, two
of them just before it blocks reading the runner's output.
"""

import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_removal_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).with_name("git-redirecting-environment-removal-test-fixture.py"))
_removal_module = importlib.util.module_from_spec(_removal_spec)
_removal_spec.loader.exec_module(_removal_module)
_removal_module.remove_git_redirecting_environment_variables_from_this_process()

_verdict_line_spec = importlib.util.spec_from_file_location(
    "nn_test_suite_verdict_line_print_and_exit__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "nn_test_suite_verdict_line_print_and_exit__common.py")
verdict_line = importlib.util.module_from_spec(_verdict_line_spec)
_verdict_line_spec.loader.exec_module(verdict_line)

PROGRAM_PATH = (Path(__file__).resolve().parent / "pull-request-ready-for-review-mark-after-"
                "description-defect-line-and-test-suites-check.py")
_specification = importlib.util.spec_from_file_location("pull_request_ready_for_review_mark",
                                                        PROGRAM_PATH)
program = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(program)

_stop_signal_driver_spec = importlib.util.spec_from_file_location(
    "stop_signal_sent_just_before_the_second_test_runner_output_read_driver__common",
    Path(__file__).with_name("stop_signal_sent_just_before_the_second_test_runner_output_read_driver__common.py"))
stop_signal_driver = importlib.util.module_from_spec(_stop_signal_driver_spec)
_stop_signal_driver_spec.loader.exec_module(stop_signal_driver)

# Long enough that a program acting on the signal only when the runner ends is told apart from one
# acting at once, even on a loaded machine.
SILENT_RUNNER_SECONDS = 60

failures = []
passes = []


def process_is_running(process_id):
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    return True


def stop_outcome_with_output_reader(process):
    """program.stop_test_runner_by_sigterm_then_sigkill_after_grace_and_return_stop_outcome on process, with the output reader the program starts."""
    reader = threading.Thread(target=program.reader_thread_keep_each_test_runner_stdout_line_then_end_marker_or_read_error,
                              args=(process.stdout, program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition()), daemon=True)
    reader.start()
    return program.stop_test_runner_by_sigterm_then_sigkill_after_grace_and_return_stop_outcome(process, reader)


class StderrFileDescriptorCaptured:
    """What is written on file descriptor 2, where the stop path writes its reports with os.write,
    from now until restore()."""

    def __init__(self):
        sys.stderr.flush()
        self.file = tempfile.TemporaryFile()
        self.saved = os.dup(2)
        os.dup2(self.file.fileno(), 2)

    def getvalue(self):
        self.file.seek(0)
        return self.file.read().decode(errors="replace")

    def restore(self):
        os.dup2(self.saved, 2)
        os.close(self.saved)
        self.file.close()


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
        passes.append(case_name)
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


HEAD = "a" * 40
OTHER = "b" * 40
MERGE_BASE = "c" * 40
BRANCH = "example-topic-branch"
CHECKOUT = "/work/pull-request-checkout"
URL = "https://github.com/example/example/pull/77"
GOOD_BODY = "Adds a command.\n\n#no_defect_fixed\n"


def completed(command, status=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(command, status, stdout, stderr)


def view_answer(**fields):
    pull_request = {"number": 77, "title": "Adds a command", "url": URL, "state": "OPEN",
                    "isDraft": True, "headRefOid": HEAD, "headRefName": BRANCH,
                    "body": GOOD_BODY}
    pull_request.update(fields)
    return json.dumps(pull_request)


def ancestors(*pairs):
    """git merge-base --is-ancestor answering yes for each (ancestor, descendant) pair given,
    and no for every other."""
    return lambda command: completed(command, 0 if tuple(command[3:5]) in pairs else 1)


class FakeRunner:
    """Answers gh pr view, git rev-parse HEAD, git branch --show-current, git rev-parse --verify, git
    merge-base --is-ancestor, git status, git merge-base origin/main HEAD, the test suite runner
    and gh pr ready; any of them can be replaced by a behaviour(command) that returns or raises.
    Records each call."""

    def __init__(self, view=None, rev_parse=None, status=None, suites=None, ready=None,
                 branch=None, has_commit=None, ancestor=None, merge_base=None, worktree_add=None,
                 worktree_remove=None):
        self.behaviours = {
            "view": view or (lambda command: completed(command, 0, view_answer())),
            "rev-parse": rev_parse or (lambda command: completed(command, 0,
                                                                   f"{CHECKOUT}\n{HEAD}\n")),
            "branch": branch or (lambda command: completed(command, 0, BRANCH + "\n")),
            "has-commit": has_commit or (lambda command: completed(command, 0)),
            "ancestor": ancestor or ancestors(),
            "status": status or (lambda command: completed(command, 0, "")),
            "merge-base": merge_base or (lambda command: completed(command, 0, MERGE_BASE + "\n")),
            "worktree-add": worktree_add or (lambda command: completed(command, 0)),
            "suites": suites or (lambda command: completed(command, 0)),
            "worktree-remove": worktree_remove or (lambda command: completed(command, 0)),
            "ready": ready or (lambda command: completed(command, 0)),
        }
        self.calls = []
        self.commands = {}
        self.options = {}

    def __call__(self, command, **options):
        if command[:3] == ["gh", "pr", "view"]:
            kind = "view"
        elif command[:3] == ["git", "rev-parse", "--verify"]:
            kind = "has-commit"
        elif command[:2] == ["git", "rev-parse"]:
            kind = "rev-parse"
        elif command == ["git", "branch", "--show-current"]:
            kind = "branch"
        elif command[:3] == ["git", "merge-base", "--is-ancestor"]:
            kind = "ancestor"
        elif command == program.UNCOMMITTED_CHANGES_COMMAND:
            kind = "status"
        elif command[:3] == ["git", "merge-base", "origin/main"]:
            kind = "merge-base"
        elif command[:3] == ["git", "worktree", "add"]:
            kind = "worktree-add"
        elif command[:3] == ["git", "worktree", "remove"]:
            kind = "worktree-remove"
        elif command[0] == "python3" and command[1].endswith("/scripts/run-all-test-suites.py"):
            kind = "suites"
        elif command[:3] == ["gh", "pr", "ready"]:
            kind = "ready"
        else:
            raise AssertionError(f"unexpected command {command}")
        self.calls.append(kind)
        self.commands[kind] = command
        self.options[kind] = options
        return self.behaviours[kind](command)


STOP_OPENING = "the test run was stopped, so the step that needed it was not done."
RERUN_LINE = "run the example command again."
STOP_LINES_PASSED = []


def lines_run_by(runner):
    """The test suite run answered by runner, its whole output given line by line at its end.
    The stop opening and rerun line it is given are kept in STOP_LINES_PASSED."""
    def lines_runner(command, cwd, line_received, stop_opening, rerun_line):
        STOP_LINES_PASSED.append((stop_opening, rerun_line))
        answer = runner(command, cwd=cwd)
        for line in (answer.stdout or "").splitlines(keepends=True):
            line_received(line)
        return answer.returncode
    return lines_runner


def run(runner, argv=("77",)):
    output, errors = io.StringIO(), io.StringIO()
    try:
        status = program.main(list(argv), runner, output, errors, lines_run_by(runner))
    except Exception as error:  # A crash is this case's failure, not the suite's.
        status = repr(error)
    return status, output.getvalue(), errors.getvalue()


def raises(error):
    def behaviour(command):
        raise error
    return behaviour


def answers(stdout):
    return lambda command: completed(command, 0, stdout)


def in_turn(*behaviours):
    """Each call answered by the next behaviour; the last answers every later call."""
    remaining = list(behaviours)
    return lambda command: (remaining.pop(0) if len(remaining) > 1 else remaining[0])(command)


def exits(status, stderr=""):
    return lambda command: completed(command, status, "", stderr)


RECORDED_COMMIT = "d" * 40
EARLIEST_FAILED_COMMIT = "9" * 40
SUITE = "scripts/example-test.py"
RECORDED_CASE = "a case main fails"
NEW_CASE = "a case this pull request breaks"


def record_written(home, suites, earliest_failed_commit=None, written_before_earliest_failed_commit=False):
    """main's failed suites record under home, holding each (suite, case, commit); the earliest
    failing commit is commit unless given, and absent from a record written before the field."""
    path = Path(home) / ".local" / "state" / "nedsnodes" / "failed-after-merge-test-suites-on-main.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {}
    for suite, case, commit in suites:
        record.setdefault(suite, {"failed_tests": {}})["failed_tests"][case] = {
            "commit": commit, "last_failed_commit": commit, "pull_request": "1", "log": None,
            "failed_at": "2026-11-26T00:00:00Z", "repair_task_agent_seat": None,
            "repair_task_id": None}
        if not written_before_earliest_failed_commit:
            record[suite]["failed_tests"][case]["earliest_failed_commit"] = earliest_failed_commit or commit
    path.write_text(json.dumps(record))
    return path


VERDICT_LINE = program.test_suite_runner.test_suite_verdict_line_module()


LOG_DIRECTORIES_MADE = []


def run_log_directory_made():
    """A new log directory, as the runner makes under its temporary log directories' parent."""
    LOG_DIRECTORIES_MADE.append(Path(tempfile.mkdtemp(prefix="run-all-test-suites-")))
    return LOG_DIRECTORIES_MADE[-1]


def run_completed_naming_log_directory(command, status, log_dir):
    """The runner's exit, its output's first line naming log_dir as the runner's report does."""
    return completed(command, status,
                     f"scripts/run-all-test-suites.py: /checkout at {HEAD} (clean); 1 suites listed "
                     f"by git; -j 1{program.test_suite_runner.FIRST_REPORT_LINE_LOG_DIRECTORY_MARK}"
                     f"{log_dir}\n")


def suites_failing(cases, report_extra="", write_junit=True,
                   verdict_line=True, footer="", fail_line_extra="",
                   verdict_line_text=VERDICT_LINE.test_suite_verdict_line(1, 1), suite_exit=1,
                   output_complete=True, passing_case="a passing case"):
    """A test suite run that exits 1 with each (suite, case) failing, writing its report, each
    suite's log, ending with footer, then the failed verdict line when verdict_line, and
    junit.xml into a log directory its output names."""
    def behaviour(command):
        log_dir = run_log_directory_made()
        suites = sorted({suite for suite, _ in cases})
        for suite in suites:
            failed = [case for named, case in cases if named == suite]
            log = log_dir / f"{suite}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(f"PASS: {passing_case}\n" + "".join(f"FAIL: {case}\n" for case in failed)
                           + footer
                           + (verdict_line_text + "\n" if verdict_line else ""))
        (log_dir / program.test_suite_runner.REPORT_FILE_NAME).write_text(
            "".join(f"{program.test_suite_runner.FAILED_SUITE_LINE_PREFIX}{suite} exit 1"
                    f"{fail_line_extra} — log {log_dir}/{suite}.log\n" for suite in suites)
            + report_extra
            + f"{program.test_suite_runner.SUMMARY_LINE_PREFIX} 0 passed, {len(suites)} failed\n")
        if write_junit:
            (log_dir / program.test_suite_runner.JUNIT_XML_FILE_NAME).write_text(
                "<testsuites>" + "".join(
                    f'<testsuite name="{suite}" judged="true" '
                    f'ran_to_the_end="true" exit="{suite_exit}" '
                    f'output_complete="{str(output_complete).lower()}">'
                    + "".join(f'<testcase name="{case}"><failure message="x"/></testcase>'
                              for named, case in cases if named == suite)
                    + f'<testcase name="{passing_case}"/></testsuite>' for suite in suites)
                + "</testsuites>")
        return run_completed_naming_log_directory(command, 1, log_dir)
    return behaviour


def real_suite_run_by_the_runners_own_code(suite_command):
    """A test suite run of one real suite, suite_command, its standard error merged into its
    standard output as the runner merges them, its log and junit.xml written by the runner's own
    code."""
    def behaviour(command):
        log_dir = run_log_directory_made()
        log = log_dir / f"{SUITE}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        suite = subprocess.Popen(suite_command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cases = []
        with open(log, "wb") as log_file:
            program.test_suite_runner.copy_lines_of_suite_output(suite.stdout, log_file, 0.0, cases)
        exit_code = suite.wait()
        program.test_suite_runner.write_case_times_suite_resources_and_junit_xml_of_run(
            log_dir, [{"suite": SUITE, "exit": exit_code, "seconds": 1.0, "log": log,
                       "skips": [], "output_complete": True,
                       "cases": program.test_suite_runner
                       .test_cases_with_failing_case_names_resolved_against_the_suites_other_case_names(
                           cases)}])
        (log_dir / program.test_suite_runner.REPORT_FILE_NAME).write_text(
            f"{program.test_suite_runner.FAILED_SUITE_LINE_PREFIX}{SUITE} exit {exit_code} — log "
            f"{log}\n{program.test_suite_runner.SUMMARY_LINE_PREFIX} 0 passed, 1 failed\n")
        return run_completed_naming_log_directory(command, 1, log_dir)
    return behaviour


def sh_suite(*lines, suite_exit=1):
    """A test suite run of one real sh suite that prints lines, then exits with suite_exit."""
    return real_suite_run_by_the_runners_own_code(
        ["sh", "-c", 'for line in "$@"; do printf "%s\\n" "$line"; done; '
         f"exit {suite_exit}", "sh", *lines])


def sh_e_suite_cut_short_at_recorded_case_by_the_runner(after_fail_line=""):
    """A test suite run of one sh -e suite that prints its recorded failing case, then
    after_fail_line, and stops at the failing command after it, before its verdict line."""
    return real_suite_run_by_the_runners_own_code(
        ["sh", "-ec", f'echo "PASS: a passing case"; echo "FAIL: {RECORDED_CASE}"; '
                      f'{after_fail_line}false; echo "FAIL: a later case"; '
                      f'echo "{VERDICT_LINE.test_suite_verdict_line(1, 2)}"'])


def python_suite_ending_with_the_shared_verdict_line(after_verdict_line=""):
    """A test suite run of one Python suite that fails its recorded case, then ends by calling
    test_suite_verdict_line_print_and_exit, which prints its verdict line; after_verdict_line is
    Python run at exit, after the verdict line."""
    common = (Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
              / "nn_test_suite_verdict_line_print_and_exit__common.py")
    return real_suite_run_by_the_runners_own_code(
        [sys.executable, "-u", "-c",
         "import atexit, importlib.util, sys\n"
         f"spec = importlib.util.spec_from_file_location('verdict', {str(common)!r})\n"
         "verdict = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(verdict)\n"
         f"atexit.register(lambda: {after_verdict_line or 'None'})\n"
         "print('PASS: a passing case')\n"
         f"print('FAIL: {RECORDED_CASE}')\n"
         "verdict.test_suite_verdict_line_print_and_exit(1, 1)\n"])


NO_VERDICT_LINE_REFUSAL = (f"the log of {SUITE} (log ", ") does not end with a whole failed verdict line")
RETRY_LINE = ("Run this command again once. If it fails the same way, tell the user, in one "
              "sentence, that pull request 77 could not be marked ready for review")


def main():
    home = tempfile.mkdtemp(prefix="ready-command-test-home-")
    os.environ["HOME"] = home
    # The program keeps a refused run's log directory, so the cases make theirs under home.
    tempfile.tempdir = home
    # Every check passes: the pull request is marked ready, after the test suites ran.
    runner = FakeRunner()
    status, output, errors = run(runner)
    check("a draft with a defect line, its head checked out and passing suites is marked ready, "
          "the suites running before gh pr ready",
          status == program.EXIT_MARKED_READY
          and runner.calls == ["view", "rev-parse", "status", "merge-base", "worktree-add", "suites", "worktree-remove", "view", "ready"]
          and f"#77 ({URL}) is marked ready for review." in output
          and "merge-lane-2" not in output + errors,
          (status, runner.calls, output, errors))
    check("the ready command gives the test run its own stop opening and a rerun line naming "
          "itself and the pull request's number, since the fix-round check runs it too",
          STOP_LINES_PASSED[-1] == (
              program.MESSAGE_PREFIX + "the test run was stopped, so the pull request was not "
              "marked ready.",
              f"to mark the pull request ready, run python3 scripts/{PROGRAM_PATH.name} 77 again, "
              "from the pull request's checkout."),
          STOP_LINES_PASSED[-1:])
    added = runner.commands["worktree-add"]
    scratch = added[5]
    check("the test suites run in a detached scratch worktree of the pushed nn-head-commit, with that "
          "worktree's own runner, selecting the suites whose recorded inputs changed since the "
          "checked HEAD commit's merge base with origin/main, named by its hash, waiting for the machine's test lock, and the "
          "scratch worktree is removed after",
          runner.commands["merge-base"] == ["git", "merge-base", "origin/main", HEAD]
          and added[:5] == ["git", "worktree", "add", "--quiet", "--detach"] and added[6] == HEAD
          and not scratch.startswith(CHECKOUT)
          and runner.options["suites"]["cwd"] == scratch
          and runner.commands["suites"] == [
              "python3", scratch + "/scripts/run-all-test-suites.py",
              "--only-suites-whose-recorded-inputs-changed-since", MERGE_BASE,
              "--wait-for-lock-seconds", "3600"]
          and runner.commands["worktree-remove"] == ["git", "worktree", "remove", "--force", scratch]
          and f"running, in a scratch worktree of {HEAD[:12]}, {scratch}/scripts/run-all-test-suites.py "
              f"--only-suites-whose-recorded-inputs-changed-since {MERGE_BASE} "
              f"--wait-for-lock-seconds 3600\n" in output,
          (runner.commands, output))

    # A failing test case main's failed suites record holds, at a main commit the head holds.
    record_written(home, [(SUITE, RECORDED_CASE, RECORDED_COMMIT)])
    runner = FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)))
    status, output, errors = run(runner)
    check("a pull request whose only failing test case is on main's failed suites record, at a "
          "main commit its head holds, is marked ready, naming that case",
          status == program.EXIT_MARKED_READY
          and runner.calls == ["view", "rev-parse", "status", "merge-base", "worktree-add", "suites",
                               "worktree-remove", "ancestor", "view", "ready"]
          and runner.commands["ancestor"] == ["git", "merge-base", "--is-ancestor",
                                              RECORDED_COMMIT, HEAD]
          and "every failing test case is main's" in output
          and f"  {SUITE}: {RECORDED_CASE}\n" in output
          and not LOG_DIRECTORIES_MADE[-1].exists(),
          (status, runner.calls, output, errors))

    record_written(home, [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
                   earliest_failed_commit=EARLIEST_FAILED_COMMIT)
    runner = FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((EARLIEST_FAILED_COMMIT, HEAD)))
    status, output, errors = run(runner)
    check("a recorded failing test case whose recorded commit the head lacks is waived when the "
          "head holds the earliest main commit known to fail it",
          status == program.EXIT_MARKED_READY
          and runner.commands["ancestor"] == ["git", "merge-base", "--is-ancestor",
                                              EARLIEST_FAILED_COMMIT, HEAD]
          and f"  {SUITE}: {RECORDED_CASE}\n" in output,
          (status, runner.calls, output, errors))
    record_written(home, [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
                   written_before_earliest_failed_commit=True)
    runner = FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)))
    status, output, errors = run(runner)
    check("a failing test case on a record written before earliest_failed_commit existed is "
          "waived when the head holds its recorded commit",
          status == program.EXIT_MARKED_READY
          and runner.commands["ancestor"] == ["git", "merge-base", "--is-ancestor",
                                              RECORDED_COMMIT, HEAD]
          and f"  {SUITE}: {RECORDED_CASE}\n" in output,
          (status, runner.calls, output, errors))
    record_written(home, [(SUITE, RECORDED_CASE, RECORDED_COMMIT)])

    # Whatever footer a suite prints, or none, its verdict line shows it ran to the end.
    for footer in ["FAILED: 1 failure(s)\n", "FAILED (failures=1)\n", ""]:
        runner = FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)], footer=footer),
                            ancestor=ancestors((RECORDED_COMMIT, HEAD)))
        status, output, errors = run(runner)
        check(f"a recorded failing test case in a suite whose log ends {footer!r} and then its "
              "failed verdict line is waived",
              status == program.EXIT_MARKED_READY and f"  {SUITE}: {RECORDED_CASE}\n" in output,
              (status, output, errors))
    runner = FakeRunner(suites=python_suite_ending_with_the_shared_verdict_line(),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)))
    status, output, errors = run(runner)
    check("a recorded failing test case in a real Python suite ending with the shared "
          "test_suite_verdict_line_print_and_exit is waived, and the log is removed once it is "
          "marked ready",
          status == program.EXIT_MARKED_READY and f"  {SUITE}: {RECORDED_CASE}\n" in output
          and not LOG_DIRECTORIES_MADE[-1].exists(),
          (status, output, errors))

    runner = FakeRunner(suites=sh_suite(f"FAIL: {RECORDED_CASE}",
                                        "Traceback (most recent call last):",
                                        VERDICT_LINE.test_suite_verdict_line(0, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)))
    status, output, errors = run(runner)
    check("a recorded failing test case in a real suite that prints a traceback as its detail, "
          "then its failed verdict line, is waived",
          status == program.EXIT_MARKED_READY and f"  {SUITE}: {RECORDED_CASE}\n" in output,
          (status, output, errors))

    # A log directory that cannot be removed after gh pr ready: its parent refuses the removal.
    runner = FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)))
    remove_tree = program.shutil.rmtree

    def removal_refused(path, *arguments, **options):
        if path in LOG_DIRECTORIES_MADE:
            raise PermissionError(13, "Permission denied", str(path))
        return remove_tree(path, *arguments, **options)

    program.shutil.rmtree = removal_refused
    try:
        status, output, errors = run(runner)
    finally:
        program.shutil.rmtree = remove_tree
    check("a log directory that cannot be removed after gh pr ready is named with the error, the "
          "pull request already marked ready",
          status == program.EXIT_MARKED_READY and runner.calls[-1] == "ready"
          and f"#77 ({URL}) is already marked ready for review, but the test run's log directory "
              f"{LOG_DIRECTORIES_MADE[-1]} was not removed: " in output
          and "Permission denied" in output and LOG_DIRECTORIES_MADE[-1].is_dir(),
          (status, output, errors))

    # The test run's lines arrive while it runs: the child waits for the first to be received.
    with tempfile.TemporaryDirectory() as scratch:
        received = Path(scratch, "received")
        lines = []

        def first_line_marks_received(line):
            lines.append(line)
            received.touch()

        status = program.run_passing_on_each_output_line(
            [sys.executable, "-c",
             "import pathlib, sys, time\n"
             "print('first', flush=True)\n"
             "deadline = time.monotonic() + 30\n"
             f"while not pathlib.Path({str(received)!r}).exists() and time.monotonic() < deadline:\n"
             "    time.sleep(0.01)\n"
             f"print('seen' if pathlib.Path({str(received)!r}).exists() else 'not seen')\n"
             "sys.exit(3)\n"], scratch, first_line_marks_received, STOP_OPENING, RERUN_LINE)
        check("each line of the test run's output is received while the run is still going, and its "
              "exit status is returned", (status, lines) == (3, ["first\n", "seen\n"]),
              (status, lines))

        # A runner line that is not UTF-8 stops the run; the runner, stopped, then writes more
        # than a pipeful, which is still read, so it ends of the SIGTERM and is not killed.
        captured_stderr = StderrFileDescriptorCaptured()
        try:
            try:
                program.run_passing_on_each_output_line(
                    [sys.executable, "-c",
                     # os.write, not sys.stdout: a SIGTERM landing while the first write still
                     # holds stdout's buffer makes the handler's write a reentrant call that
                     # raises, and the runner's stderr is this test's captured file descriptor 2.
                     "import os, signal, time\n"
                     "def stopped(*_):\n"
                     "    left = memoryview(b'x' * 1000000)\n"
                     "    while left:\n"
                     "        left = left[os.write(1, left):]\n"
                     "    os._exit(0)\n"
                     "signal.signal(signal.SIGTERM, stopped)\n"
                     "os.write(1, b'\\xff\\n')\n"
                     "time.sleep(60)\n"], scratch, lambda line: None, STOP_OPENING, RERUN_LINE)
                raised = None
            except UnicodeDecodeError as error:
                raised = error
            report = captured_stderr.getvalue()
        finally:
            captured_stderr.restore()
        check("after a runner line that is not UTF-8, the rest of its output is still read, so "
              "the runner writing more than a pipeful as it stops ends of SIGTERM and no stop "
              "report is written", raised is not None and report == "", (raised, report))

        # A stop signal is sent from inside the pass-on thread, and the run waits there until the
        # main thread has acted on it, so the stop lands at that thread's exact step.
        def run_stopped_from_pass_on(runner_source, line_received):
            captured_stderr = StderrFileDescriptorCaptured()
            try:
                with program.stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
                    try:
                        program.run_passing_on_each_output_line(
                            [sys.executable, "-c", runner_source], scratch, line_received,
                            STOP_OPENING, RERUN_LINE)
                        stop = None
                    except SystemExit as error:
                        stop = error.code
                return stop, captured_stderr.getvalue()
            finally:
                captured_stderr.restore()

        def stop_signal_sent_and_acted_on():
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(0.05)

        first_line_runner = "import time\nprint('log directory line', flush=True)\ntime.sleep(60)\n"

        # A stop landing just after the first line is taken to be passed on, before it is.
        class LinesStoppedAfterFirstTaken(program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition):
            stopped = False

            def item_at(self, index):
                line = super().item_at(index)
                if not LinesStoppedAfterFirstTaken.stopped:
                    LinesStoppedAfterFirstTaken.stopped = True
                    stop_signal_sent_and_acted_on()
                return line

        taken_lines = []
        saved_lines = program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition
        program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition = LinesStoppedAfterFirstTaken
        try:
            stop, report = run_stopped_from_pass_on(first_line_runner, taken_lines.append)
        finally:
            program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition = saved_lines
        check("a stop landing just after the runner's first line was taken to be passed on, "
              "before it was, still passes that line on once",
              stop == 128 + signal.SIGTERM and taken_lines == ["log directory line\n"]
              and "not pass on" not in report, (stop, taken_lines, report))

        # A stop landing just after a line was passed on, before that was recorded.
        passed_lines = []

        def stopped_after_passing_on(line):
            passed_lines.append(line)
            stop_signal_sent_and_acted_on()

        stop, report = run_stopped_from_pass_on(first_line_runner, stopped_after_passing_on)
        check("a stop landing just after a line was passed on does not pass it on again",
              stop == 128 + signal.SIGTERM and passed_lines == ["log directory line\n"]
              and "not pass on" not in report, (stop, passed_lines, report))

        # Passing a line on fails, as on a closed stdout, just after a stop signal landed.
        def copy_failing_after_stop(line):
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(0.05)
            raise program.StepFailed("copying the test run's output failed (closed stdout)")

        stop, report = run_stopped_from_pass_on(first_line_runner, copy_failing_after_stop)
        check("a pass-on that fails after a stop signal is reported on stderr with the lines not "
              "passed on, and the signal's exit status is kept",
              stop == 128 + signal.SIGTERM
              and "Passing the test run's output on to this command's output failed (copying the "
                  "test run's output failed (closed stdout))" in report
              and "these lines, given here instead:\nlog directory line\n" in report,
              (stop, report))

        # A stop while passing a line on blocks on a full stdout pipe that nothing reads.
        full_read, full_write = os.pipe()
        os.set_blocking(full_write, False)
        try:
            while True:
                os.write(full_write, b"x" * 65536)
        except BlockingIOError:
            pass
        os.set_blocking(full_write, True)
        full_stdout = os.fdopen(full_write, "w")
        terminated = Path(scratch, "terminated")

        def pass_on_to_full_stdout(line):
            full_stdout.write(line * 100000)
            full_stdout.flush()

        timer = threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGTERM))
        started = time.monotonic()
        timer.start()
        try:
            stop, report = run_stopped_from_pass_on(
                "import os, pathlib, signal, time\n"
                "def stop(number, frame):\n"
                f"    pathlib.Path({str(terminated)!r}).touch()\n"
                "    os._exit(1)\n"
                "signal.signal(signal.SIGTERM, stop)\n"
                "print('log directory line', flush=True)\n"
                "time.sleep(60)\n", pass_on_to_full_stdout)
            stop_seconds = time.monotonic() - started
        finally:
            timer.cancel()
            os.close(full_read)
        check("a stop while passing a line on blocks on a full stdout pipe still stops the runner "
              "and ends, writing on stderr the lines not passed on",
              stop == 128 + signal.SIGTERM and terminated.exists() and stop_seconds < 10
              and "The stop came before this command had passed on to its output" in report
              and "these lines, given here instead:\nlog directory line\n" in report,
              (stop, terminated.exists(), stop_seconds, report))

        # A pass-on failure with every line already passed on is still reported; a pass-on that
        # ended has nothing to report.
        all_passed = program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition()
        all_passed.put("only line\n")
        stop = SystemExit(143)
        failed_with_none_left = program.stop_left_test_runner_output_lines_not_passed_on_stderr_report_build(
            {"passed": 1, "end": OSError("closed")}, all_passed, stop)
        ended_with_none_left = program.stop_left_test_runner_output_lines_not_passed_on_stderr_report_build(
            {"passed": 1, "end": program.TEST_RUNNER_OUTPUT_END_MARKER}, all_passed, stop)
        check("a pass-on failure with no line left says so, and a pass-on that ended reports "
              "nothing",
              failed_with_none_left.endswith("did not pass on any line, since none was waiting.\n")
              and "(closed)" in failed_with_none_left and ended_with_none_left == "",
              (failed_with_none_left, ended_with_none_left))

        # A stop before the pass-on thread has started, or before it has passed anything on: the
        # report is made from the lines counted as passed on, not from whether that thread runs.
        none_passed = program.OutputLinesOfTestRunnerKeptInOrderUntilPassedOnWithWaitCondition()
        none_passed.put("log directory line\n")
        before_any_passed = program.stop_left_test_runner_output_lines_not_passed_on_stderr_report_build(
            {"passed": 0, "end": None}, none_passed, stop)
        check("a stop before any line was passed on reports the lines read, though the pass-on "
              "thread never ran",
              "these lines, given here instead:\nlog directory line\n" in before_any_passed,
              before_any_passed)

        # End to end, in a process of its own: a stop while passing a line on blocks on a full
        # stdout pipe nobody reads, once with stderr apart and once on that same pipe (2>&1).
        stop_driver = (
            "import importlib.util, pathlib, sys, time\n"
            f"spec = importlib.util.spec_from_file_location('program', {str(PROGRAM_PATH)!r})\n"
            "program = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(program)\n"
            "scratch = pathlib.Path(sys.argv[1])\n"
            "def line_received(line):\n"
            "    (scratch / 'passing').touch()\n"
            "    sys.stdout.write(line * 100000)\n"
            "    sys.stdout.flush()\n"
            "with program.stop_signals_raise_system_exit_then_exit_at_once_after_cleanup():\n"
            "    try:\n"
            "        program.run_passing_on_each_output_line(\n"
            "            [sys.executable, '-c', \"import time; print('log directory line', flush=True); "
            "time.sleep(60)\"], str(scratch), line_received, 'stopped.', 'run it again.')\n"
            "    finally:\n"
            "        (scratch / 'cleaned-up').touch()\n")
        for label, stderr_on_stdout in (("with stderr apart", False),
                                        ("with stderr on the same pipe", True)):
            with tempfile.TemporaryDirectory() as driver_scratch:
                full_read, full_write = os.pipe()
                os.set_blocking(full_write, False)
                try:
                    while True:
                        os.write(full_write, b"x" * 65536)
                except BlockingIOError:
                    pass
                os.set_blocking(full_write, True)
                stderr_file = tempfile.TemporaryFile()
                driver = subprocess.Popen(
                    [sys.executable, "-c", stop_driver, driver_scratch], stdout=full_write,
                    stderr=full_write if stderr_on_stdout else stderr_file)
                os.close(full_write)
                deadline = time.monotonic() + 30
                while (not Path(driver_scratch, "passing").exists()
                       and time.monotonic() < deadline):
                    time.sleep(0.02)
                time.sleep(0.3)
                started = time.monotonic()
                driver.send_signal(signal.SIGTERM)
                try:
                    status = driver.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    driver.kill()
                    status = driver.wait()
                seconds = time.monotonic() - started
                os.close(full_read)
                stderr_file.seek(0)
                driver_errors = stderr_file.read().decode(errors="replace")
                stderr_file.close()
                cleaned_up = Path(driver_scratch, "cleaned-up").exists()
            check(f"a stop while passing a line on blocks on a full stdout pipe, {label}, reaches "
                  "the caller's cleanup and exits 143 at once",
                  status == 128 + signal.SIGTERM and cleaned_up and seconds < 10
                  and (stderr_on_stdout
                       or "these lines, given here instead:\nlog directory line\n" in driver_errors),
                  (status, cleaned_up, seconds, driver_errors))

        # After the runner's last line, a stop signal landing inside Popen.wait can leave its
        # waitpid lock held, so the end of the run is waited for without Popen.wait.
        class PopenWaitRefused(subprocess.Popen):
            def wait(self, timeout=None):
                raise AssertionError("Popen.wait called")

        saved_popen = program.subprocess.Popen
        program.subprocess.Popen = PopenWaitRefused
        try:
            status = program.run_passing_on_each_output_line(
                [sys.executable, "-c", "import sys\nprint('last', flush=True)\nsys.exit(3)\n"],
                scratch, lambda line: None, STOP_OPENING, RERUN_LINE)
        except AssertionError as error:
            status = error
        finally:
            program.subprocess.Popen = saved_popen
        check("the end of the test run is waited for without Popen.wait, and its exit status is "
              "returned", status == 3, status)

        started = Path(scratch, "pid")

        def stop_at_first_line(line):
            started.write_text(line)
            raise RuntimeError("stopped")

        reported, ended = Path(scratch, "reported"), Path(scratch, "ended")
        try:
            program.run_passing_on_each_output_line(
                [sys.executable, "-c",
                 "import os, pathlib, signal, sys, time\n"
                 "def stop(signal_number, frame):\n"
                 "    left = b'x' * 200000\n"  # more than a pipe holds
                 "    while left:\n"
                 "        left = left[os.write(1, left):]\n"
                 f"    pathlib.Path({str(reported)!r}).touch()\n"
                 "    sys.exit(2)\n"
                 "signal.signal(signal.SIGTERM, stop)\n"
                 "print(os.getpid(), flush=True)\n"
                 "time.sleep(60)\n"
                 f"pathlib.Path({str(ended)!r}).touch()\n"], scratch, stop_at_first_line,
                STOP_OPENING, RERUN_LINE)
            stopped = None
        except RuntimeError as error:
            stopped = str(error)
        check("an error while a line is received is raised, once the test run has been sent SIGTERM "
              "and has ended itself, its output read to the end",
              stopped == "stopped" and reported.exists() and not ended.exists()
              and not Path("/proc", started.read_text().strip()).exists(),
              (stopped, reported.exists(), ended.exists()))

        try:
            program.run_passing_on_each_output_line(
                [sys.executable, "-c", "import os, signal, time; "
                                       "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                                       "print(os.getpid(), flush=True); time.sleep(60)"],
                scratch, stop_at_first_line, STOP_OPENING, RERUN_LINE)
            stopped = None
        except RuntimeError as error:
            stopped = str(error)
        check("an error while a line is received ends a test run that ignores SIGTERM too",
              stopped == "stopped" and not Path("/proc", started.read_text().strip()).exists(),
              stopped)

        stopped_by = Path(scratch, "stopped-by")
        try:
            program.run_passing_on_each_output_line(
                [sys.executable, "-c",
                 "import os, pathlib, signal, sys, time\n"
                 "def stop(number, frame):\n"
                 f"    pathlib.Path({str(stopped_by)!r}).write_text(signal.Signals(number).name)\n"
                 "    sys.exit(1)\n"
                 "signal.signal(signal.SIGTERM, stop)\n"
                 "print(os.getpid(), flush=True)\n"
                 "time.sleep(60)\n"], scratch, stop_at_first_line, STOP_OPENING,
                RERUN_LINE)
        except RuntimeError:
            pass
        check("the test run is stopped with SIGTERM, on which the runner kills its suites",
              stopped_by.exists() and stopped_by.read_text() == "SIGTERM", "SIGTERM not received")

        def run_capturing_stderr(command, line_received):
            errors = StderrFileDescriptorCaptured()
            try:
                program.run_passing_on_each_output_line(command, scratch, line_received, STOP_OPENING,
                                                       RERUN_LINE)
            except RuntimeError:
                pass
            report = errors.getvalue()
            errors.restore()
            return report

        errors = run_capturing_stderr(
            [sys.executable, "-c", "import os, signal, time; "
                                   "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                                   "print(os.getpid(), flush=True); time.sleep(60)"],
            stop_at_first_line)
        check("a test run killed after the grace is said on stderr, naming how to find a suite's "
              "process group it left stopped",
              "did not end within 1 s of SIGTERM and was killed" in errors
              and f"is under {scratch}." in errors and "kill -KILL -- -<its pgid>" in errors, errors)
        check("the kill report opens with its caller's stop opening, ends with its caller's rerun "
              "line, leaves this command's own process group out of the search, and finds a "
              "stopped group with lsof, which the Mac has, not /proc, which it lacks",
              errors.startswith(STOP_OPENING + " The test runner, pid ")
              and errors.endswith(f"If none is left: {RERUN_LINE}\n")
              and f"whose process group is not {os.getpgrp()}, the one this command and the test runner are in," in errors
              and "lsof -a -d cwd -p <pid>" in errors and "/proc" not in errors, errors)

        ended_on_its_own = Path(scratch, "ended_on_its_own")
        errors = run_capturing_stderr(
            [sys.executable, "-c",
             # os.write, not print: a SIGTERM landing while print still holds stdout's
             # buffer makes the handler's write a reentrant call that raises.
             "import os, pathlib, signal\n"
             "def stop(number, frame):\n"
             "    left = memoryview(b'x' * 1000000)\n"
             "    while left:\n"
             "        left = left[os.write(1, left):]\n"
             f"    pathlib.Path({str(ended_on_its_own)!r}).touch()\n"
             "    os._exit(1)\n"
             "signal.signal(signal.SIGTERM, stop)\n"
             "os.write(1, f'{os.getpid()}\\n'.encode())\n"
             "while True:\n"
             "    signal.pause()\n"], stop_at_first_line)
        check("a test run that writes more than a pipe holds as it stops is read until it ends, "
              "not killed, and nothing is said on stderr",
              ended_on_its_own.exists() and errors == "", errors)

        # A stop signal landing inside Popen.wait can leave its waitpid lock held; stopping the
        # runner must not wait on that Popen again, or it blocks for ever.
        runner_process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE,
            text=True)
        runner_process._waitpid_lock.acquire()
        stop_result = []
        stopper = threading.Thread(
            target=lambda: stop_result.append(
                stop_outcome_with_output_reader(runner_process)),
            daemon=True)
        stopper.start()
        stopper.join(timeout=10)
        ended = not stopper.is_alive()
        runner_process._waitpid_lock.release()
        if not ended:
            runner_process.kill()
        runner_process.stdout.close()
        check("a runner whose Popen waitpid lock an interrupted wait left held is still stopped, "
              "ended by its SIGTERM and not reported as killed",
              ended and stop_result == [program.TEST_RUNNER_ENDED_WITHOUT_SIGKILL] and runner_process.returncode == -signal.SIGTERM,
              (ended, stop_result, runner_process.returncode))

        # An interrupted Popen.wait can reap the runner before recording its exit status.
        reaped_process = subprocess.Popen([sys.executable, "-c", "pass"])
        os.waitpid(reaped_process.pid, 0)
        check("a runner reaped behind Popen's back counts as ended",
              program.process_ended_within(reaped_process, 1) is True)

        # The runner can end of SIGTERM after the grace runs out but before the SIGKILL. The
        # child's end closes its copy of the pipe's write end, so EOF there says it has ended.
        ended_read, ended_write = os.pipe()

        class EndsJustBeforeTheKill(subprocess.Popen):
            def kill(self):
                while os.read(ended_read, 1):
                    pass
                super().kill()

        saved_grace = program.TEST_RUNNER_STOP_GRACE_SECONDS
        program.TEST_RUNNER_STOP_GRACE_SECONDS = 0.2
        try:
            late_process = EndsJustBeforeTheKill(
                [sys.executable, "-c",
                 "import os, signal, time\n"
                 "def stop(number, frame):\n"
                 "    time.sleep(0.5)\n"
                 "    os._exit(3)\n"
                 "signal.signal(signal.SIGTERM, stop)\n"
                 "print('ready', flush=True)\n"
                 "time.sleep(60)\n"], stdout=subprocess.PIPE, text=True, pass_fds=(ended_write,))
            os.close(ended_write)
            late_process.stdout.readline()
            outcome = stop_outcome_with_output_reader(late_process)
            late_process.stdout.close()
        finally:
            program.TEST_RUNNER_STOP_GRACE_SECONDS = saved_grace
            os.close(ended_read)
        check("a runner that ends of SIGTERM after the grace but before the SIGKILL is not "
              "reported as killed",
              outcome == program.TEST_RUNNER_ENDED_WITHOUT_SIGKILL and late_process.returncode == 3,
              (outcome, late_process.returncode))

        # A SIGKILL from outside, before the stop, ends the runner within the grace.
        outside_killed = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                          stdout=subprocess.PIPE, text=True)
        os.kill(outside_killed.pid, signal.SIGKILL)
        outcome = stop_outcome_with_output_reader(outside_killed)
        outside_killed.stdout.close()
        outside_report = program.test_runner_stop_problem_stderr_report_build(outcome, outside_killed.pid, scratch,
                                                        STOP_OPENING, RERUN_LINE)
        check("a runner killed from outside before the grace ran out is not reported as killed "
              "by this command, and its suites' process groups are still reported as possibly "
              "left behind",
              outcome == program.TEST_RUNNER_KILLED_FROM_OUTSIDE
              and outside_killed.returncode == -signal.SIGKILL
              and "a SIGKILL this command did not send" in outside_report
              and "and was killed" not in outside_report
              and "did not end within" not in outside_report
              and f"is under {scratch}." in outside_report
              and "kill -KILL -- -<its pgid> once" in outside_report
              and "Then repeat the search above." in outside_report
              and f"whose process group is not {os.getpgrp()}, the one this command and the test runner are in," in outside_report
              and outside_report.endswith(f"If none is left: {RERUN_LINE}\n"),
              (outcome, outside_killed.returncode, outside_report))

        # A SIGKILL from outside can end the runner after the grace, just before this command's
        # SIGKILL, which Popen.kill then does not send: the kill report searches for running
        # process groups too, since this command cannot show its own SIGKILL ended the runner.
        killed_read, killed_write = os.pipe()

        class KilledFromOutsideJustBeforeTheKill(subprocess.Popen):
            def kill(self):
                os.kill(self.pid, signal.SIGKILL)
                while os.read(killed_read, 1):
                    pass
                super().kill()

        program.TEST_RUNNER_STOP_GRACE_SECONDS = 0.2
        try:
            boundary_process = KilledFromOutsideJustBeforeTheKill(
                [sys.executable, "-c",
                 "import signal, time\n"
                 "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                 "print('ready', flush=True)\n"
                 "time.sleep(60)\n"], stdout=subprocess.PIPE, text=True,
                pass_fds=(killed_write,))
            os.close(killed_write)
            boundary_process.stdout.readline()
            outcome = stop_outcome_with_output_reader(boundary_process)
            boundary_process.stdout.close()
        finally:
            program.TEST_RUNNER_STOP_GRACE_SECONDS = saved_grace
            os.close(killed_read)
        boundary_report = program.test_runner_stop_problem_stderr_report_build(outcome, boundary_process.pid, scratch,
                                                         STOP_OPENING, RERUN_LINE)
        check("a runner a SIGKILL from outside ends just before this command's own is reported "
              "with a search for running process groups, not only suspended ones",
              outcome == program.TEST_RUNNER_KILLED
              and "may still be running or suspended" in boundary_report
              and "STAT begins with T" not in boundary_report
              and "kill -KILL -- -<its pgid> once" in boundary_report,
              (outcome, boundary_report))

        # A runner still alive after SIGKILL keeps its stdout open, so the reader thread never
        # reaches its end; the stop must not wait for it before the scratch worktree's cleanup.
        held_read, held_write = os.pipe()

        class StuckRunnerHoldingItsPipe:
            pid = 424243
            returncode = None

            def __init__(self, *arguments, **keywords):
                os.write(held_write, b"first line\n")
                self.stdout = os.fdopen(held_read, encoding="utf-8")

            def terminate(self):
                pass

            def kill(self):
                pass

            def wait(self, timeout=None):
                raise AssertionError("waited through Popen")

        def stop_at_first_line(line):
            raise RuntimeError("stopped")

        saved_popen, saved_waitpid = program.subprocess.Popen, program.os.waitpid
        program.subprocess.Popen = StuckRunnerHoldingItsPipe
        program.os.waitpid = lambda pid, options: (0, 0)
        program.TEST_RUNNER_STOP_GRACE_SECONDS = 0.2
        captured_stderr = StderrFileDescriptorCaptured()
        stop_result = []

        def run_and_record():
            try:
                program.run_passing_on_each_output_line(["runner"], scratch, stop_at_first_line,
                                                       STOP_OPENING, RERUN_LINE)
            except RuntimeError as error:
                stop_result.append(str(error))

        try:
            stopping = threading.Thread(target=run_and_record, daemon=True)
            stopping.start()
            stopping.join(timeout=10)
            stopped_in_time = not stopping.is_alive()
            held_report = captured_stderr.getvalue()
        finally:
            program.subprocess.Popen, program.os.waitpid = saved_popen, saved_waitpid
            program.TEST_RUNNER_STOP_GRACE_SECONDS = saved_grace
            captured_stderr.restore()
            os.close(held_write)
        check("a stop whose runner is not reaped after SIGKILL and keeps its stdout open still "
              "ends, after its report, without waiting for the pipe's end",
              stopped_in_time and stop_result == ["stopped"]
              and "was not seen to end" in held_report,
              (stopped_in_time, stop_result, held_report))

        # A runner stuck in an uninterruptible disk wait is not reaped even after SIGKILL;
        # a process waitpid never reaps stands in for it.
        class StuckRunner:
            pid = 424242
            returncode = None
            stdout = io.StringIO()
            signals = []

            def terminate(self):
                self.signals.append("SIGTERM")

            def kill(self):
                self.signals.append("SIGKILL")

        stuck = StuckRunner()
        saved_waitpid = program.os.waitpid
        program.TEST_RUNNER_STOP_GRACE_SECONDS = 0.2
        program.os.waitpid = lambda pid, options: (0, 0)
        try:
            outcome = stop_outcome_with_output_reader(stuck)
        finally:
            program.os.waitpid = saved_waitpid
            program.TEST_RUNNER_STOP_GRACE_SECONDS = saved_grace
        report = program.test_runner_stop_problem_stderr_report_build(outcome, stuck.pid, scratch, STOP_OPENING,
                                                 RERUN_LINE)
        check("a runner not seen to end after SIGKILL is reported as possibly still running, "
              "naming its pid, how to kill it by pid, and how to find its suites' process groups",
              outcome == program.TEST_RUNNER_NOT_CONFIRMED_ENDED
              and f"The test runner, pid {stuck.pid}, did not end within" in report
              and "was not seen to end" in report and "may still be running" in report
              and f"run kill -KILL {stuck.pid};" in report and "the one this command is in" in report
              and f"is under {scratch}." in report and "kill -KILL -- -<its pgid> once" in report
              and report.startswith(STOP_OPENING) and report.endswith(f"If none is left: {RERUN_LINE}\n")
              and stuck.signals == ["SIGTERM", "SIGKILL"],
              (outcome, report, stuck.signals))

        # A stop signal landing inside Popen.wait can leave its waitpid lock held, and
        # subprocess.run then waits on that Popen again as it unwinds; a Popen.wait that fails
        # stands in for that blocked wait.
        def popen_wait_blocked(self, timeout=None):
            raise AssertionError("waited through Popen")

        saved_wait = subprocess.Popen.wait
        subprocess.Popen.wait = popen_wait_blocked
        try:
            finished = program.git_or_gh_command_run_reaping_with_os_waitpid(
                [sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); "
                                       "sys.exit(4)"], timeout=30)
            try:
                program.git_or_gh_command_run_reaping_with_os_waitpid(
                    [sys.executable, "-c", "import time; time.sleep(60)"], timeout=0.3)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
            stop_raised = None
            started = time.monotonic()
            timer = threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM))
            with program.stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
                timer.start()
                try:
                    program.git_or_gh_command_run_reaping_with_os_waitpid(
                        ["sleep", "60"], timeout=30)
                except BaseException as error:
                    stop_raised = type(error).__name__
            stop_seconds = time.monotonic() - started
        finally:
            subprocess.Popen.wait = saved_wait
        check("the program's git and gh steps run, time out and stop on SIGTERM without waiting "
              "through Popen",
              (finished.returncode, finished.stdout, finished.stderr) == (4, "out\n", "err\n")
              and timed_out and stop_raised == "SystemExit" and stop_seconds < 10
              and program.main.__defaults__[1] is program.git_or_gh_command_run_reaping_with_os_waitpid,
              (finished, timed_out, stop_raised, stop_seconds))

    # Output that cannot be decoded, such as a git status path in invalid UTF-8 with
    # core.quotePath false, must fail the step that needs it, not read as empty output, and must
    # not fail a step whose output is not needed, such as git worktree add with a hook that
    # prints it.
    not_utf8 = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'?? \\xff\\n')"]
    try:
        program.run_command(not_utf8, program.git_or_gh_command_run_reaping_with_os_waitpid, 30,
                            "git status", "Retry.")
        undecodable = "no error"
    except program.StepFailed as refusal:
        undecodable = str(refusal)
    check("a git or gh step whose needed output cannot be decoded fails as a named step, rather "
          "than reading as empty output",
          undecodable.startswith("git status failed: ") and "not UTF-8" in undecodable
          and undecodable.endswith("\nRetry."), undecodable)
    try:
        program.run_command(not_utf8, program.git_or_gh_command_run_reaping_with_os_waitpid, 30,
                            "git worktree add", "Retry.", output_needed=False)
        unneeded = "succeeded"
    except Exception as error:  # pylint: disable=broad-except
        unneeded = repr(error)
    check("a step whose output is not needed succeeds though its output is not UTF-8",
          unneeded == "succeeded", unneeded)
    errors_not_utf8 = program.git_or_gh_command_run_reaping_with_os_waitpid(
        [sys.executable, "-c", "import sys; sys.stderr.buffer.write(b'bad \\xff'); sys.exit(1)"],
        30)
    check("a step's stderr that is not UTF-8 is still quoted, with the bad bytes replaced",
          errors_not_utf8.stderr == "bad \ufffd", errors_not_utf8.stderr)

    # A stop signal landing just after the child starts must still kill it, so a gh pr ready
    # cannot go on after this command has exited. A SystemExit raised at the first step after
    # Popen, and at any thread start, stands in for that signal.
    with tempfile.TemporaryDirectory() as scratch:
        marker = Path(scratch) / "child-went-on"
        saved_ended_within, saved_start = program.process_ended_within, threading.Thread.start
        calls = []

        def ended_within_stopped_first(process, seconds):
            calls.append(seconds)
            if len(calls) == 1:
                raise SystemExit(143)
            return saved_ended_within(process, seconds)

        def start_stopped(self):
            raise SystemExit(143)

        program.process_ended_within, threading.Thread.start = ended_within_stopped_first, start_stopped
        try:
            try:
                program.git_or_gh_command_run_reaping_with_os_waitpid(
                    [sys.executable, "-c", "import sys, time; time.sleep(1); "
                                           "open(sys.argv[1], 'w').close()", str(marker)], timeout=30)
                stop_raised = None
            except SystemExit:
                stop_raised = "SystemExit"
        finally:
            program.process_ended_within, threading.Thread.start = saved_ended_within, saved_start
        time.sleep(2)
        check("a stop signal landing just after a git or gh step's child starts kills the child",
              stop_raised == "SystemExit" and not marker.exists(), (stop_raised, marker.exists()))

    # A stop signal landing after the test runner starts, while its output reader or its pass-on
    # thread is being started, must still stop the runner and leave the stop's own exit, not a
    # join's RuntimeError. A SystemExit raised there stands in for that signal.
    runner_source = ("import sys, time; print('started', flush=True); time.sleep(1); "
                     "open(sys.argv[1], 'w').close()")
    saved_start = threading.Thread.start
    for place, stopped_call in (("while its output reader starts", 1),
                                ("while its pass-on thread starts", 2)):
        with tempfile.TemporaryDirectory() as scratch:
            marker = Path(scratch) / "runner-went-on"
            calls = []

            def start_stopped_at_call(thread):
                calls.append(thread)
                if len(calls) == stopped_call:
                    raise SystemExit(143)
                return saved_start(thread)

            threading.Thread.start = start_stopped_at_call
            errors = io.StringIO()
            saved_stderr, sys.stderr = sys.stderr, errors
            try:
                program.run_passing_on_each_output_line(
                    [sys.executable, "-c", runner_source, str(marker)], scratch, lambda line: None,
                    STOP_OPENING, RERUN_LINE)
                stop_raised = None
            except BaseException as error:
                stop_raised = type(error).__name__
            finally:
                threading.Thread.start = saved_start
                sys.stderr = saved_stderr
            time.sleep(2)
            check(f"a stop signal landing after the test runner starts, {place}, stops the runner "
                  "and exits as stopped",
                  stop_raised == "SystemExit" and not marker.exists(),
                  (stop_raised, marker.exists(), errors.getvalue()))

    # A stop that interrupted the reader's start can leave it running but not yet marked
    # started, which join refuses.
    class ReaderNotYetMarkedStarted:
        def join(self, timeout=None):
            raise RuntimeError("cannot join thread before it is started")

    unmarked = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                stdout=subprocess.PIPE, text=True)
    try:
        outcome = program.stop_test_runner_by_sigterm_then_sigkill_after_grace_and_return_stop_outcome(unmarked, ReaderNotYetMarkedStarted())
    finally:
        unmarked.stdout.close()
    check("stopping the test runner when its reader is running but not yet marked started "
          "ends the runner without raising",
          outcome == program.TEST_RUNNER_ENDED_WITHOUT_SIGKILL and unmarked.returncode is not None,
          (outcome, unmarked.returncode))

    # The runner's output reader failing to start for another reason, as when no thread can be
    # made, must still stop and reap the runner, and that failure must reach the caller.
    with tempfile.TemporaryDirectory() as scratch:
        marker = Path(scratch) / "runner-went-on"

        def no_thread(*arguments, **options):
            raise MemoryError()

        threading.Thread.start = no_thread
        errors = io.StringIO()
        saved_stderr, sys.stderr = sys.stderr, errors
        try:
            program.run_passing_on_each_output_line(
                [sys.executable, "-c", runner_source, str(marker)], scratch, lambda line: None,
                STOP_OPENING, RERUN_LINE)
            raised = None
        except BaseException as error:
            raised = type(error).__name__
        finally:
            threading.Thread.start = saved_start
            sys.stderr = saved_stderr
        time.sleep(2)
        check("the test runner's output reader failing to start stops the runner and raises "
              "that failure",
              raised == "MemoryError" and not marker.exists(),
              (raised, marker.exists(), errors.getvalue()))

    # This command's own output cannot be written while the test run goes on.
    class OutputGone(io.StringIO):
        def write(self, text):
            if text.startswith("test run line"):
                raise BrokenPipeError(32, "Broken pipe")
            return super().write(text)

    output, errors = OutputGone(), io.StringIO()
    runner = FakeRunner(suites=answers("test run line\n"))
    status = program.main(["77"], runner=runner, output=output, errors=errors,
                          lines_runner=lines_run_by(runner))
    check("a failure to write this command's own output during the run is reported as that",
          status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and "ready" not in runner.calls
          and "copying the test run's output to this command's output failed ([Errno 32] Broken pipe), "
              "so the test run was stopped before its end. " in errors.getvalue()
          and RETRY_LINE in errors.getvalue() and "could not be run" not in errors.getvalue(),
          (status, runner.calls, errors.getvalue()))

    # The same failure on a real pipe: the bytes left in standard output's buffer must not make
    # the interpreter's flush at exit fail again and change the exit status to 120.
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        ended = subprocess.run(
            [sys.executable, "-c",
             "import importlib.util, sys\n"
             f"spec = importlib.util.spec_from_file_location('program', {str(PROGRAM_PATH)!r})\n"
             "program = importlib.util.module_from_spec(spec)\n"
             "spec.loader.exec_module(program)\n"
             "sys.stdout.write('test run line\\n')\n"
             "sys.exit(program.exit_status_with_standard_output_flushed("
             "program.EXIT_MARK_READY_REFUSED_OR_FAILED))\n"],
            stdout=write_end, stderr=subprocess.PIPE, text=True, timeout=60, check=False)
    finally:
        os.close(write_end)
    check("when this command's standard output is a pipe closed before the end, it exits with its "
          "own status, 1, and the interpreter prints no second flush failure",
          ended.returncode == program.EXIT_MARK_READY_REFUSED_OR_FAILED
          and "Exception ignored" not in ended.stderr, (ended.returncode, ended.stderr))

    # The log directory outlives a refusal or failure after the run, up to gh pr ready.
    for label, runner in [
            ("gh pr ready fails", FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                                              ancestor=ancestors((RECORDED_COMMIT, HEAD)),
                                              ready=exits(1, "HTTP 502"))),
            ("the nn-head-commit moved while the suites ran",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD)),
                        view=in_turn(answers(view_answer()),
                                     answers(view_answer(headRefOid="e" * 40)))))]:
        status, output, errors = run(runner)
        check(f"when {label} after a waived run, the run's log directory is kept",
              status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and LOG_DIRECTORIES_MADE[-1].is_dir(),
              (status, errors))

    runner = FakeRunner(suites=lambda command: completed(command, 1, "no first report line\n"))
    status, output, errors = run(runner)
    check("a failing run whose output names no log directory is refused, saying so",
          status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and "ready" not in runner.calls
          and "the run's output named no log directory, so its failing test cases are not named" in errors
          and "and the run's output named no log directory." in errors,
          (status, errors))

    for label, runner, record, expected_lines in [
            ("a new failing test case beside a recorded one in the same suite",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE), (SUITE, NEW_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"main commit the nn-head-commit holds: {SUITE}: {NEW_CASE} (log ", f"{SUITE}.log)."]),
            ("a failing test case on the record at a main commit the head lacks",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)])),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"main commit the nn-head-commit holds: {SUITE}: {RECORDED_CASE} (log ", f"{SUITE}.log)."]),
            ("a real suite with no case line the runner reads, the suite's own name on the record",
             FakeRunner(suites=sh_suite("not a case line", VERDICT_LINE.test_suite_verdict_line(0, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, SUITE, RECORDED_COMMIT)],
             [f"{SUITE} failed with no FAIL line the runner reads naming the failing test case"]),
            ("a real suite with a PASS line and no FAIL line, the suite's exit on the record",
             FakeRunner(suites=sh_suite("PASS: a passing case",
                                        VERDICT_LINE.test_suite_verdict_line(1, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, f"{SUITE} exit", RECORDED_COMMIT)],
             [f"{SUITE} failed with no FAIL line the runner reads naming the failing test case"]),
            ("a failing test case in a real suite whose recorded name starts with a passing case's "
             "name",
             FakeRunner(suites=sh_suite("PASS: timeout", "FAIL: timeout: fast",
                                        VERDICT_LINE.test_suite_verdict_line(1, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, "timeout: fast", RECORDED_COMMIT)],
             [f"{SUITE}: timeout: fast. So which of the cases main's",
              "or a name that starts with another case's name and \": \": "]),
            ("a recorded failing test case in a suite whose log does not end with its failed "
             "verdict line",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)], verdict_line=False,
                                              footer="1 case(s) failed\n"),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a sh -e suite cut short at it, judged by the "
             "runner's own junit.xml",
             FakeRunner(suites=sh_e_suite_cut_short_at_recorded_case_by_the_runner(),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a sh -e suite cut short at it after a diagnostic "
             "line that reads like a count of failures",
             FakeRunner(suites=sh_e_suite_cut_short_at_recorded_case_by_the_runner(
                 after_fail_line='echo "0 subprocesses failed to start"; '),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a sh -e suite cut short at it after a diagnostic "
             "line that ends with the verdict hashtag",
             FakeRunner(suites=sh_e_suite_cut_short_at_recorded_case_by_the_runner(
                 after_fail_line='echo "expected verdict #nc_test_suite_fail"; '),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a suite whose last line is a FAIL line ending with "
             "the verdict hashtag",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)], verdict_line_text=(
                 "FAIL: a later case #nc_test_suite_fail")),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a Python suite whose shared verdict line is followed "
             "by a standard error warning",
             FakeRunner(suites=python_suite_ending_with_the_shared_verdict_line(
                 after_verdict_line="sys.stderr.write('warning: a leftover temporary file\\n')"),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL) + ["so a standard error line after the verdict line "
                                              "also ends it"]),
            ("a recorded failing test case whose suite's log ends with the bare verdict hashtag",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)],
                                              verdict_line_text="#nc_test_suite_fail"),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a real suite whose verdict line counts one more "
             "failure than it names",
             FakeRunner(suites=sh_suite(f"FAIL: {RECORDED_CASE}",
                                        VERDICT_LINE.test_suite_verdict_line(0, 2)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a real suite that prints a blank line after its "
             "verdict line",
             FakeRunner(suites=sh_suite(f"FAIL: {RECORDED_CASE}",
                                        VERDICT_LINE.test_suite_verdict_line(0, 1), ""),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             list(NO_VERDICT_LINE_REFUSAL)),
            ("a recorded failing test case in a real suite that exits 2 after its failed verdict "
             "line",
             FakeRunner(suites=sh_suite(f"FAIL: {RECORDED_CASE}",
                                        VERDICT_LINE.test_suite_verdict_line(0, 1), suite_exit=2),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"{SUITE} (exit 2) did not exit with status 1"]),
            ("a recorded failing test case in a suite whose output was not complete when the "
             "runner reported it",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)], output_complete=False),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"the runner could not tell that {SUITE} had stopped writing its log"]),
            ("a failing test case in a real suite where a passing case shares its recorded name",
             FakeRunner(suites=sh_suite(f"PASS: {RECORDED_CASE}", f"FAIL: {RECORDED_CASE}",
                                        VERDICT_LINE.test_suite_verdict_line(1, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"{SUITE}: {RECORDED_CASE}. So which of the cases main's"]),
            ("a failing test case in a real suite, its recorded name a passing case's name and a "
             "detail",
             FakeRunner(suites=sh_suite("PASS: a shared case", "FAIL: a shared case: ''",
                                        VERDICT_LINE.test_suite_verdict_line(1, 1)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, "a shared case: ''", RECORDED_COMMIT)],
             [f"{SUITE}: a shared case: ''. So which of the cases main's"]),
            ("two failing test cases of a real suite that share one recorded name",
             FakeRunner(suites=sh_suite(f"FAIL: {RECORDED_CASE}", f"FAIL: {RECORDED_CASE}",
                                        VERDICT_LINE.test_suite_verdict_line(0, 2)),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"{SUITE}: {RECORDED_CASE}. So which of the cases main's"]),
            ("a recorded failing test case in a suite with a process killed at its memory ceiling",
             FakeRunner(suites=suites_failing(
                 [(SUITE, RECORDED_CASE)],
                 fail_line_extra=", OUT OF MEMORY: the kernel killed 1 of its processes at its "
                                 "memory ceiling of 4 GB"),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             [f"the kernel killed processes of {SUITE} at the suite's memory ceiling (OUT OF "
              "MEMORY)"]),
            ("a recorded failing test case in a run that also has a suite NOT RUN",
             FakeRunner(suites=suites_failing(
                 [(SUITE, RECORDED_CASE)],
                 report_extra=f"{program.test_suite_runner.NOT_RUN_SUITE_LINE_PREFIX}scripts/other-test.py\n"),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             ["the run reported a problem besides failing suites, or did not reach its SUMMARY "
              "line."]),
            ("a recorded failing test case in a run that wrote no junit.xml",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)], write_junit=False),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             ["its failing test cases could not be named: ", "junit.xml does not exist."]),
            ("a failing test case when main's failed suites record is not JSON",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=ancestors((RECORDED_COMMIT, HEAD))),
             None,
             ["main's failed suites record could not be read: could not read "]),
            ("a recorded failing test case whose main commit git cannot find",
             FakeRunner(suites=suites_failing([(SUITE, RECORDED_CASE)]),
                        ancestor=exits(128, f"fatal: Not a valid commit name {RECORDED_COMMIT}")),
             [(SUITE, RECORDED_CASE, RECORDED_COMMIT)],
             ["merge-base --is-ancestor exited with status 128: fatal: Not a valid commit name",
              "If git's error says the commit is not a valid commit name: run git fetch origin "
              "main, then run this again."])]:
        path = record_written(home, record or [])
        if record is None:
            path.write_text("{not json")
        status, output, errors = run(runner)
        check(f"{label} is refused before gh pr ready, naming why the failure is not main's",
              status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and "ready" not in runner.calls
              and all(line in errors for line in expected_lines)
              and f"the run's logs are in {LOG_DIRECTORIES_MADE[-1]}, which a later test run on Linux removes two days after this one" in errors
              and LOG_DIRECTORIES_MADE[-1].is_dir(),
              (status, runner.calls, errors))
    record_written(home, [])

    # Already ready: nothing to do, nothing run.
    runner = FakeRunner(view=answers(view_answer(isDraft=False)))
    status, output, errors = run(runner)
    check("a pull request already ready for review is left as it is, with nothing run",
          status == program.EXIT_MARKED_READY and runner.calls == ["view"]
          and "already ready for review, so it was left as it is." in output
          and "merge-lane-2" not in output + errors,
          (status, output, errors))

    # Refusals, each before gh pr ready.
    for label, runner, expected_calls, expected_lines in [
            ("a closed pull request", FakeRunner(view=answers(view_answer(state="CLOSED"))),
             ["view"], ["is closed, not open, so it cannot be marked ready for review.",
                        "If you meant another pull request: run this again with its number.",
                        "If you meant this one: do not reopen it yourself. "
                        "Tell the user, in one sentence, that it is closed and you meant to mark "
                        "it ready for review, and ask whether to reopen it;",
                        "If the answer is yes: run gh pr reopen 77, then run this again.",
                        "If the answer is no: leave it closed, and do not run this again for "
                        "it."]),
            ("a merged pull request", FakeRunner(view=answers(view_answer(state="MERGED"))),
             ["view"], ["is merged, not open, so it cannot be marked ready for review.",
                        "If you meant this one: its review is over, so there "
                        "is nothing to mark."]),
            ("a pull request in a state gh did not report before",
             FakeRunner(view=answers(view_answer(state="LOCKED"))),
             ["view"], ["is locked, not open, so it cannot be marked ready for review.",
                        "If you meant this one: tell the user, in one sentence, that gh reports "
                        "its state as 'locked';"]),
            ("a checkout on another branch than the pull request's",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        branch=answers("some-other-branch\n")),
             ["view", "rev-parse", "branch"],
             [f"this checkout's HEAD, {'b' * 12}, is not #77 ({URL})'s pushed nn-head-commit, "
              f"{'a' * 12}", f"This checkout is on branch some-other-branch, not the pull "
              f"request's branch {BRANCH}: run this again from the checkout that has {BRANCH} "
              "checked out; git worktree list names each checkout of this clone with its "
              f"branch. If no checkout has it, make one with python3 "
              f"scripts/agent-seat-worktree-create-with-owner-file.py {BRANCH}, which prints its "
              "path, and run this again there."]),
            ("a checkout on a detached HEAD",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"), branch=answers("\n")),
             ["view", "rev-parse", "branch"],
             [f"This checkout is on a detached HEAD, not the pull request's branch {BRANCH}"]),
            ("a checkout that has not fetched the pushed head",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        has_commit=exits(1)),
             ["view", "rev-parse", "branch", "has-commit"],
             [f"This checkout does not have the pushed commit yet: run git fetch origin {BRANCH}, "
              "then run this again, and it names what to do next."]),
            ("a checkout with commits the pull request lacks",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        ancestor=ancestors((HEAD, OTHER))),
             ["view", "rev-parse", "branch", "has-commit", "ancestor"],
             [f"This checkout has commits the pull request lacks: push them with git push origin "
              f"HEAD:{BRANCH}, then run this again."]),
            ("a checkout behind the pull request",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        ancestor=ancestors((OTHER, HEAD))),
             ["view", "rev-parse", "branch", "has-commit", "ancestor", "ancestor"],
             [f"The pull request has commits this checkout lacks: run git pull --ff-only origin "
              f"{BRANCH}, then run this again."]),
            ("a checkout and pull request that each have commits the other lacks",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n")),
             ["view", "rev-parse", "branch", "has-commit", "ancestor", "ancestor"],
             [f"This checkout and the pull request each have commits the other lacks: run git "
              f"pull --no-rebase origin {BRANCH}, which merges the pull request's commits into "
              f"this checkout, then git push origin HEAD:{BRANCH}, then run this again.",
              "If git reports a merge conflict: stop, run git merge --abort, and tell the user, "
              "or the agent that dispatched you, which files conflict."]),
            ("a checkout with an uncommitted change to a tracked file",
             FakeRunner(status=answers(" M scripts/example.py\n")),
             ["view", "rev-parse", "status"],
             [f"this checkout has 1 uncommitted change(s), which #77 ({URL})'s pushed commits do not "
              "hold and which may belong in them; marking it ready makes its nn-head-commit a "
              "frozen-head.",
              "The changes, as git status --porcelain lists them:\n  M scripts/example.py\n",
              "If the changes belong in the pull request: commit them, push with git push origin "
              f"HEAD:{BRANCH}, then run this again; it runs the test suites on the pushed commits"
              ", keeps the pull request a draft while any fails, and marks it ready for review when "
              "they pass.",
              "If they do not: set them aside with git stash push -u -m <a name no entry in git "
              "stash list has>, then run this again. Keep them stashed until this command has "
              "marked the pull request ready, even if it refuses again for another reason; then "
              "bring them back: find your entry's commit, the "
              "first word of the line that ends with the name you gave with -m, with git stash list "
              "--format='%H %gs', and run git stash apply <that commit>.",
              "If the apply reports a conflict: keep the stash entry, and tell the user, or the "
              "agent that dispatched you, which files conflict.",
              "If the apply succeeds: find the entry's current stash@{<n>} on the line that "
              "ends with the name you gave with -m, with git stash list, and drop it with git stash drop "
              "stash@{<n>}."]),
            ("a checkout with an uncommitted change, on a branch whose name the shell would "
             "split",
             FakeRunner(view=answers(view_answer(headRefName="odd;branch")),
                        status=answers(" M scripts/example.py\n")),
             ["view", "rev-parse", "status"],
             ["push with git push origin HEAD:'odd;branch', then run this again; it runs the test "
              "suites on the pushed commits"]),
            ("a pushed commit whose object fails its hash check, which git rev-parse --verify "
             "reports with exit 1 and an error",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        has_commit=exits(1, "error: hash mismatch " + HEAD)),
             ["view", "rev-parse", "branch", "has-commit"],
             ["looking for the pushed nn-head-commit in this checkout failed: git rev-parse "
              f"--verify exited with status 1: error: hash mismatch {HEAD}."]),
            ("a checkout with untracked files that are not ignored",
             FakeRunner(status=answers("?? notes.txt\n?? more.txt\n")),
             ["view", "rev-parse", "status"],
             ["this checkout has 2 uncommitted change(s)",
              "lists them:\n  ?? notes.txt\n  ?? more.txt\n"]),
            ("a placeholder description with no defect line",
             FakeRunner(view=answers(view_answer(body="Work in progress.\n"))),
             ["view", "rev-parse", "status"],
             ["description has no line beginning \"#root_cause\"",
              "Write the current description to a file outside this repository, such as a file "
              "in your scratchpad, with gh pr view 77 --json body -q .body > <file>.",
              "or, when the cause stays or was not found, \"#root_cause_not_fixed <the cause "
              "that stays, or that it was not found, and why> #follow_up <full https://github.com/ "
              "link to the issue or pull request that will fix it or look for it>\"; when "
              "neither exists yet, file an issue with the /ghi-write skill first.",
              "Put each such line on a line of its own, anywhere in the description, such as "
              "at its end. Replace any placeholder text with what the pull request changes,",
              "Then upload the file with gh pr edit 77 --body-file <file>, which replaces the "
              "whole description"]),
            ("an empty description", FakeRunner(view=answers(view_answer(body=None))),
             ["view", "rev-parse", "status"],
             ["description has no line beginning \"#root_cause\""]),
            ("a checkout whose merge base with origin/main git cannot find",
             FakeRunner(merge_base=exits(128, "fatal: Not a valid object name origin/main\n")),
             ["view", "rev-parse", "status", "merge-base"],
             ["finding this checkout's merge base with origin/main failed: git merge-base "
              "origin/main exited with status 128: fatal: Not a valid object name origin/main.",
              "Nothing was changed on GitHub.",
              "If git's error says origin/main is not a valid object name: run git fetch origin "
              "main, then run this again.",
              "If git gave any other error, or none: " + RETRY_LINE]),
            ("a checkout with no merge base with origin/main", FakeRunner(merge_base=exits(1)),
             ["view", "rev-parse", "status", "merge-base"],
             ["git merge-base origin/main exited with status 1, printing no error.",
              "If git gave any other error, or none: " + RETRY_LINE]),
            ("a failing test suite", FakeRunner(suites=lambda command: run_completed_naming_log_directory(
                 command, 1, run_log_directory_made())),
             ["view", "rev-parse", "status", "merge-base", "worktree-add", "suites", "worktree-remove"],
             ["the test suites exited with status 1, so #77",
              "The failing suites are named above, and the run's logs are in ",
              "Fix the cause of each failure that is not main's and commit the fix; then push, and run "
              "this again: it runs the test suites on the pushed fix, keeps the pull request a "
              "draft while any fails, and marks it ready for review when they pass.",
              "If git or a pre-push hook refuses the push: do what its message says, push again, "
              "then run this again; if it names nothing to do, tell the user, or the agent that "
              "dispatched you, what it printed."]),
            ("a test suite runner that stops before judging every suite",
             FakeRunner(suites=lambda command: run_completed_naming_log_directory(
                 command, 2, run_log_directory_made())), ["view", "rev-parse", "status", "merge-base", "worktree-add", "suites", "worktree-remove"],
             ["scripts/run-all-test-suites.py exited with status 2, before judging every suite, "
              "so #77",
              "Its error is above, and the run's logs are in ", RETRY_LINE]),
            ("a push that moves the pull request's head while the test suites run",
             FakeRunner(view=in_turn(answers(view_answer()), answers(view_answer(headRefOid=OTHER)))),
             ["view", "rev-parse", "status", "merge-base", "worktree-add", "suites", "worktree-remove",
              "view"],
             [f"#77 ({URL})'s pushed nn-head-commit moved from {HEAD[:12]} to {OTHER[:12]} while the "
              "test suites ran, so they did not test it,",
              "Nothing was changed on GitHub.",
              "Run this command again: it tests the new nn-head-commit, or names what to do first "
              "when this checkout is not at it."])]:
        status, output, errors = run(runner)
        check(f"{label} is refused before gh pr ready, saying why and what to do",
              status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and runner.calls == expected_calls
              and all(line in errors for line in expected_lines), (status, runner.calls, errors))

    # Only the lines for the pull request's actual state are printed.
    _, _, errors = run(FakeRunner(view=answers(view_answer(state="MERGED"))))
    check("a merged pull request's refusal leaves out what to do with a closed one",
          "reopen" not in errors and "If the answer is" not in errors, errors)
    _, _, errors = run(FakeRunner(view=answers(view_answer(state="CLOSED"))))
    check("a closed pull request's refusal leaves out what to do with a merged one",
          "review is over" not in errors, errors)
    _, _, errors = run(FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                  ancestor=ancestors((HEAD, OTHER))))
    check("a checkout ahead of the pull request is told only how to push",
          "git pull" not in errors and "git fetch" not in errors
          and "not the pull request's branch" not in errors, errors)
    _, _, errors = run(FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                  has_commit=exits(1, "error: hash mismatch " + HEAD)))
    check("a pushed commit that git reports as corrupt is not read as one to fetch",
          "git fetch" not in errors, errors)
    runner = FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        has_commit=lambda command: completed(command, 0, "",
                                                             "warning: refname is ambiguous"))
    _, _, errors = run(runner)
    check("a yes from git that also prints a warning is still a yes",
          runner.calls == ["view", "rev-parse", "branch", "has-commit", "ancestor", "ancestor"]
          and "failed" not in errors, (runner.calls, errors))

    # A branch name the shell would split or expand is quoted in each command printed.
    odd = "it's-a-topic-branch"
    for label, runner, expected in [
            ("not fetched", FakeRunner(view=answers(view_answer(headRefName=odd)),
                                       rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                       branch=answers(odd + "\n"), has_commit=exits(1)),
             "git fetch origin 'it'\"'\"'s-a-topic-branch',"),
            ("ahead", FakeRunner(view=answers(view_answer(headRefName=odd)),
                                 rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                 branch=answers(odd + "\n"), ancestor=ancestors((HEAD, OTHER))),
             "git push origin HEAD:'it'\"'\"'s-a-topic-branch',"),
            ("behind", FakeRunner(view=answers(view_answer(headRefName=odd)),
                                  rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                  branch=answers(odd + "\n"), ancestor=ancestors((OTHER, HEAD))),
             "git pull --ff-only origin 'it'\"'\"'s-a-topic-branch',"),
            ("diverged", FakeRunner(view=answers(view_answer(headRefName=odd)),
                                    rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                                    branch=answers(odd + "\n")),
             "git pull --no-rebase origin 'it'\"'\"'s-a-topic-branch', which")]:
        _, _, errors = run(runner)
        check(f"a branch name holding a quote is shell-quoted in the {label} command",
              expected in errors, errors)

    # Failures of gh, git and python3, each reported with its cause and what to do.
    for label, runner, expected_lines in [
            ("gh pr view exits nonzero",
             FakeRunner(view=exits(4, "To get started with GitHub CLI, please run:  gh auth "
                                      "login\nmore")),
             ["reading pull request 77 failed: gh pr view exited with status 4: To get "
              "started with GitHub CLI, please run:  gh auth login.", RETRY_LINE]),
            ("gh pr view is killed by a signal", FakeRunner(view=exits(-9)),
             ["gh pr view exited with status -9, printing no error.", RETRY_LINE]),
            ("gh pr view exits nonzero printing nothing", FakeRunner(view=exits(1)),
             ["gh pr view exited with status 1, printing no error."]),
            ("gh cannot be run",
             FakeRunner(view=raises(FileNotFoundError(2, "No such file or directory", "gh"))),
             ["reading pull request 77 failed: gh could not be run (", RETRY_LINE]),
            ("gh pr view does not answer in time",
             FakeRunner(view=raises(subprocess.TimeoutExpired(["gh"], 60))),
             ["gh pr view did not answer within 60 seconds."]),
            ("gh pr view prints what is not JSON", FakeRunner(view=answers("not json")),
             ["gh pr view exited 0 but did not print a JSON object holding state, isDraft, "
              "headRefOid and headRefName; it printed 'not json'.", RETRY_LINE]),
            ("gh pr view leaves out headRefOid",
             FakeRunner(view=answers(json.dumps({"state": "OPEN", "isDraft": True,
                                                 "headRefName": BRANCH}))),
             ["did not print a JSON object holding state, isDraft, headRefOid and headRefName; "
              "it printed '{\"state\": \"OPEN\", \"isDraft\": true, \"headRefName\": "
              f"\"{BRANCH}\"}}'."]),
            ("gh pr view leaves out headRefName",
             FakeRunner(view=answers(json.dumps({"state": "OPEN", "isDraft": True,
                                                 "headRefOid": HEAD}))),
             ["did not print a JSON object holding state, isDraft, headRefOid and headRefName"]),
            ("gh pr view prints a JSON list", FakeRunner(view=answers("[]")),
             ["did not print a JSON object holding state, isDraft, headRefOid and headRefName; "
              "it printed '[]'."]),
            ("gh pr view prints more than the message shows",
             FakeRunner(view=answers("x" * 1000)),
             [f"it printed '{'x' * program.GH_PR_VIEW_NOT_JSON_OUTPUT_ERROR_EXCERPT_CHARACTERS}'."]),
            ("git rev-parse fails",
             FakeRunner(rev_parse=exits(128, "fatal: not a git repository")),
             ["reading this checkout's HEAD failed: git rev-parse --show-toplevel exited with "
              "status 128: fatal: not a git repository.",
              "If git's error says this is not a git repository: run this again from the pull "
              "request's own checkout.", "If git gave any other error: Run this command again "
              "once."]),
            ("git rev-parse prints one line, not the checkout and HEAD",
             FakeRunner(rev_parse=answers(HEAD + "\n")),
             ["reading this checkout's HEAD failed: git rev-parse --show-toplevel HEAD printed 1 "
              "lines, not 2.", RETRY_LINE]),
            ("git status fails",
             FakeRunner(status=exits(128, "fatal: index file corrupt")),
             ["reading this checkout's uncommitted changes failed: git status --porcelain "
              "exited with status 128: fatal: index file corrupt.",
              "If git gave any other error: Run this command again once."]),
            ("git branch --show-current fails",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        branch=exits(129, "error: unknown option")),
             ["reading this checkout's branch failed: git branch --show-current exited with "
              "status 129: error: unknown option.", "If git gave any other error: Run this "
              "command again once."]),
            ("the pushed commit is in the clone but cannot be read",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        has_commit=exits(128, "error: inflate: data stream error")),
             ["looking for the pushed nn-head-commit in this checkout failed: git rev-parse "
              "--verify exited with status 128: error: inflate: data stream error.",
              "If git gave any other error: Run this command again once."]),
            ("git merge-base fails",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        ancestor=exits(128, "fatal: Not a valid commit name")),
             ["comparing this checkout's HEAD with the pushed nn-head-commit failed: git "
              "merge-base --is-ancestor exited with status 128: fatal: Not a valid commit name.",
              "If git gave any other error: Run this command again once."]),
            ("git merge-base is killed by a signal",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"), ancestor=exits(-9)),
             ["comparing this checkout's HEAD with the pushed nn-head-commit failed: git "
              "merge-base --is-ancestor exited with status -9, printing no error."]),
            ("git merge-base cannot be run",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        ancestor=raises(FileNotFoundError(2, "No such file", "git"))),
             ["comparing this checkout's HEAD with the pushed nn-head-commit failed: git could "
              "not be run ("]),
            ("git merge-base does not answer in time",
             FakeRunner(rev_parse=answers(f"{CHECKOUT}\n{OTHER}\n"),
                        ancestor=raises(subprocess.TimeoutExpired(["git"], 30))),
             ["git merge-base --is-ancestor did not answer within 30 seconds."]),
            ("python3 cannot run the test suites",
             FakeRunner(suites=raises(FileNotFoundError(2, "No such file", "python3"))),
             ["running the test suites failed: python3 could not be run (", RETRY_LINE]),
            ("git cannot make the scratch worktree",
             FakeRunner(worktree_add=exits(128, "fatal: could not create directory")),
             ["making the scratch worktree the test suites run in failed: git worktree add exited "
              "with status 128: fatal: could not create directory.",
              "Nothing was changed on GitHub.", RETRY_LINE]),
            ("the second read of the pull request fails",
             FakeRunner(view=in_turn(answers(view_answer()), exits(1, "HTTP 502: Bad Gateway"))),
             ["reading pull request 77 failed: gh pr view exited with status 1: HTTP 502: Bad "
              "Gateway.", "Nothing was changed on GitHub.", RETRY_LINE]),
            ("gh pr ready fails",
             FakeRunner(ready=exits(1, "HTTP 502: Bad Gateway")),
             [f"marking #77 ({URL}) ready for review failed: gh pr ready exited with status "
              "1: HTTP 502: Bad Gateway.",
              "The test suites passed, but GitHub may or may not have marked it ready for "
              "review. Running this command again finds out", RETRY_LINE])]:
        status, output, errors = run(runner)
        check(f"when {label}, the program exits 1 and says what failed and what to do",
              status == program.EXIT_MARK_READY_REFUSED_OR_FAILED
              and all(line in errors for line in expected_lines), (status, errors))

    # A scratch worktree git cannot remove does not change the test result, either way.
    runner = FakeRunner(worktree_remove=exits(1, "fatal: cannot remove"))
    status, output, errors = run(runner)
    check("when the scratch worktree cannot be removed after passing suites, it says so and still "
          "marks the pull request ready",
          status == program.EXIT_MARKED_READY and runner.calls[-1] == "ready"
          and "was not removed: git worktree remove exited with status 1: fatal: cannot remove. "
              "The test result stands.\n" in output
          and "If git worktree list still names it: run git worktree prune.\n" in output,
          (status, runner.calls, output, errors))
    runner = FakeRunner(suites=exits(1), worktree_remove=exits(1, "fatal: cannot remove"))
    status, output, errors = run(runner)
    check("when the scratch worktree cannot be removed after a failing suite, the refusal still "
          "names the failing suite and gh pr ready is not run",
          status == program.EXIT_MARK_READY_REFUSED_OR_FAILED and "ready" not in runner.calls
          and "the test suites exited with status 1" in errors and "was not removed" in output,
          (status, runner.calls, output, errors))

    # With real git: an edit to the live checkout during the run does not reach the tested tree.
    with tempfile.TemporaryDirectory() as parent:
        clone = Path(parent, "clone")
        seen = Path(parent, "seen-by-test-runner.txt")
        (clone / "scripts").mkdir(parents=True)
        (clone / "tracked.txt").write_text("committed\n")
        (clone / "scripts" / "run-all-test-suites.py").write_text(
            "from pathlib import Path\n"
            f"Path({str(seen)!r}).write_text((Path(__file__).resolve().parents[1] / 'tracked.txt')"
            ".read_text())\n")
        for setup in (["git", "init", "-q", "-b", "main"], ["git", "add", "."],
                      ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                       "commit.gpgsign=false", "commit", "-q", "-m", "base"],
                      ["git", "update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(setup, cwd=clone, check=True, timeout=60, capture_output=True)
        real_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=clone, text=True, check=True,
                                   timeout=60, stdout=subprocess.PIPE).stdout.strip()

        def real_git_with_fake_gh(command, **options):
            if command[:3] == ["gh", "pr", "view"]:
                return completed(command, 0, view_answer(headRefOid=real_head))
            if command[:3] == ["gh", "pr", "ready"]:
                return completed(command, 0)
            if command[0] == "python3":
                (clone / "tracked.txt").write_text("edited during the run\n")
            options.setdefault("cwd", clone)
            return subprocess.run(command, capture_output=True, text=True, **options)

        status, output, errors = run(real_git_with_fake_gh)
        worktrees = subprocess.run(["git", "worktree", "list"], cwd=clone, text=True, check=True,
                                   timeout=60, stdout=subprocess.PIPE).stdout.splitlines()
        check("with real git, the test runner reads the pushed commit's file, not an edit made to "
              "the checkout during the run, and the scratch worktree is gone after",
              status == program.EXIT_MARKED_READY and seen.read_text() == "committed\n"
              and len(worktrees) == 1, (status, output, errors, worktrees))

    # With real git and the program as a command: a stop signal during the test run.
    def run_as_command_with_fake_runner(parent, fake_runner_source, wrap_command=lambda command: command):
        """(the completed command, the seconds it took, the clone's git worktree list, what is left in
        the program's temporary directory), the program run on a real clone whose test runner is
        fake_runner_source."""
        clone, bin_directory, temporary_directory = (
            Path(parent, name) for name in ("clone", "bin", "program-temporary-directory"))
        (clone / "scripts").mkdir(parents=True)
        bin_directory.mkdir()
        temporary_directory.mkdir()
        (clone / "scripts" / "run-all-test-suites.py").write_text(fake_runner_source)
        for setup in (["git", "init", "-q", "-b", BRANCH], ["git", "add", "."],
                      ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                       "commit.gpgsign=false", "commit", "-q", "-m", "base"],
                      ["git", "update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(setup, cwd=clone, check=True, timeout=60, capture_output=True)
        real_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=clone, text=True, check=True,
                                   timeout=60, stdout=subprocess.PIPE).stdout.strip()
        (bin_directory / "gh").write_text(
            f"#!{sys.executable}\nprint({view_answer(headRefOid=real_head)!r})\n")
        (bin_directory / "gh").chmod(0o755)
        started_at = time.monotonic()
        try:
            command = subprocess.run(
                wrap_command([sys.executable, str(PROGRAM_PATH), "77"]), cwd=clone, text=True,
                timeout=120, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=dict(os.environ, TMPDIR=str(temporary_directory),
                         PATH=f"{bin_directory}{os.pathsep}{os.environ['PATH']}"))
        except subprocess.TimeoutExpired as error:
            command = subprocess.CompletedProcess(error.cmd, None, error.stdout or "",
                                                  error.stderr or "")
        seconds = time.monotonic() - started_at
        worktrees = subprocess.run(["git", "worktree", "list"], cwd=clone, text=True, check=True,
                                   timeout=60, stdout=subprocess.PIPE).stdout.splitlines()
        return command, seconds, worktrees, list(temporary_directory.iterdir())

    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        with tempfile.TemporaryDirectory() as parent:
            command, seconds, worktrees, left = run_as_command_with_fake_runner(
                parent, "import os, time\n"
                        f"os.kill(os.getppid(), {int(stop_signal)})\n"
                        "time.sleep(20)\n")
            check(f"run as a command, {stop_signal.name} during the test run stops the runner, removes "
                  f"the scratch worktree and its directory, and exits {128 + stop_signal}",
                  command.returncode == 128 + stop_signal and "running, in a scratch worktree" in command.stdout
                  and len(worktrees) == 1 and left == [] and seconds < 15,
                  (command.returncode, seconds, worktrees, left, command.stdout, command.stderr))

    # A stop signal that lands just before the program blocks reading the runner's output, while
    # the runner prints nothing, is acted on at once, not when the runner next writes or ends.
    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        with tempfile.TemporaryDirectory() as parent:
            runner_started = Path(parent, "runner-started")
            command, seconds, worktrees, left = run_as_command_with_fake_runner(
                parent, "import os, pathlib, time\n"
                        f"pathlib.Path({str(runner_started)!r}).write_text(f'{{os.getpid()}} {{time.time()}}')\n"
                        "print(os.getpid(), flush=True)\n"
                        f"time.sleep({SILENT_RUNNER_SECONDS})\n",
                lambda program_command: stop_signal_driver.command(stop_signal, program_command))
            ended_at = time.time()
            runner, started_at = (runner_started.read_text().split() if runner_started.exists()
                                  else ("0", "0"))
            seconds_after_runner_start = ended_at - float(started_at)
            check(f"run as a command, {stop_signal.name} landing just before a blocking read of the "
                  "silent test runner's output stops the runner at once, removes the scratch worktree, "
                  f"and exits {128 + stop_signal}",
                  command.returncode == 128 + stop_signal and runner_started.exists()
                  and seconds_after_runner_start < SILENT_RUNNER_SECONDS / 3
                  and not process_is_running(int(runner)) and len(worktrees) == 1 and left == [],
                  (command.returncode, seconds_after_runner_start, worktrees, left, command.stdout,
                   command.stderr))

    # The uncommitted-changes command with real git: an untracked file is listed even when the
    # clone's settings hide untracked files from git status.
    with tempfile.TemporaryDirectory() as clone:
        for setup in (["git", "init", "-q", clone],
                      ["git", "-C", clone, "config", "status.showUntrackedFiles", "no"]):
            subprocess.run(setup, check=True, timeout=60)
        Path(clone, "notes.txt").write_text("not committed\n")
        hidden = subprocess.run(["git", "status", "--porcelain"], cwd=clone, text=True,
                                stdout=subprocess.PIPE, check=True, timeout=60).stdout
        listed = subprocess.run(program.UNCOMMITTED_CHANGES_COMMAND, cwd=clone, text=True,
                                stdout=subprocess.PIPE, check=True, timeout=60).stdout
    check("with status.showUntrackedFiles=no, the program's git status still lists an "
          "untracked file, which plain git status --porcelain hides",
          hidden == "" and "?? notes.txt" in listed, (hidden, listed))

    # The program as a command: a bad argument exits 2, before any gh call.
    command = subprocess.run([sys.executable, str(PROGRAM_PATH), "not-a-number"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             timeout=60, check=False)
    check("run as a command with a pull request number that is not a number, it exits 2",
          command.returncode == 2 and "invalid int value" in command.stderr,
          (command.returncode, command.stderr))

    tempfile.tempdir = None
    shutil.rmtree(home)
    print()
    if failures:
        print(f"{len(failures)} case(s) failed")


if __name__ == "__main__":
    main()
    verdict_line.test_suite_verdict_line_print_and_exit(len(passes), len(failures))
