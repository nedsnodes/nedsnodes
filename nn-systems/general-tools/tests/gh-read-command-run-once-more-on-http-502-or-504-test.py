#!/usr/bin/env python3
"""Tests for gh-read-command-run-once-more-on-http-502-or-504.py, run as a program with a fake `gh` first on PATH.

The fake gh appends its arguments to a file and answers its nth call with the case's nth answer.
The program's function is tested here for text=True, and otherwise through the programs that
load it, in their own test suites.

Run: python3 nn-systems/general-tools/tests/gh-read-command-run-once-more-on-http-502-or-504-test.py
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = Path(__file__).resolve().parents[1] / "gh-read-command-run-once-more-on-http-502-or-504.py"
_verdict_line_spec = importlib.util.spec_from_file_location(
    "nn_test_suite_verdict_line_print_and_exit__common",
    PROGRAM.with_name("nn_test_suite_verdict_line_print_and_exit__common.py"))
verdict_line = importlib.util.module_from_spec(_verdict_line_spec)
_verdict_line_spec.loader.exec_module(verdict_line)
FAKE_GH = """#!/bin/bash
printf '%s\\n' "$*" >>"$FAKE_GH_DIRECTORY/calls"
number=$(wc -l <"$FAKE_GH_DIRECTORY/calls")
number=$((number))
cat "$FAKE_GH_DIRECTORY/stdout-$number"
cat "$FAKE_GH_DIRECTORY/stderr-$number" >&2
exit "$(cat "$FAKE_GH_DIRECTORY/exit-$number")"
"""
# Not UTF-8, and with a carriage return.
GOOD = (b"page \xff\r\n", b"hint: \xfe\n", 0)
GATEWAY_502 = (b"cut off", b"HTTP 502: 502 Bad Gateway (https://api.github.com/graphql)\n", 1)
GATEWAY_504 = (b"cut off", b"gh: Gateway Timeout \xff (HTTP 504)\n", 1)
results = []


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + ("" if condition else f": {detail}"))
    results.append(condition)


def run_program(answers, run=None):
    """Run the program, or run(command, environment), with gh giving answers in turn; return what it gave and gh's calls."""
    with tempfile.TemporaryDirectory(prefix="gh-read-command-test-") as scratch:
        directory = Path(scratch)
        (directory / "gh").write_text(FAKE_GH)
        (directory / "gh").chmod(0o755)
        for number, (stdout, stderr, code) in enumerate(answers, 1):
            (directory / f"stdout-{number}").write_bytes(stdout)
            (directory / f"stderr-{number}").write_bytes(stderr)
            (directory / f"exit-{number}").write_text(str(code))
        environment = {**os.environ, "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}",
                       "FAKE_GH_DIRECTORY": str(directory)}
        if run is None:
            completed = subprocess.run(
                [sys.executable, str(PROGRAM), "api", "a path", "--paginate"], capture_output=True,
                env=environment)
        else:
            completed = run([str(directory / "gh"), "api", "a path", "--paginate"], environment)
        calls = (directory / "calls").read_text().splitlines()
    return (completed.stdout, completed.stderr, completed.returncode), calls


CALL = "api a path --paginate"
for name, answers, calls_expected in (
        ("a command that succeeds is run once", [GOOD], 1),
        ("HTTP 502 and then a success gives only the success", [GATEWAY_502, GOOD], 2),
        ("HTTP 504 and then a success gives only the success", [GATEWAY_504, GOOD], 2),
        ("HTTP 504 twice gives the second failure, and gh is not run a third time", [GATEWAY_504, GATEWAY_504, GOOD], 2),
        ("HTTP 504 and then HTTP 401 gives the HTTP 401",
         [GATEWAY_504, (b"", b"gh: Bad credentials (HTTP 401)\n", 4)], 2),
        ("HTTP 401 is not run again", [(b"", b"gh: Bad credentials (HTTP 401)\n", 4), GOOD], 1),
        ("HTTP 503 is not run again", [(b"", b"gh: Service Unavailable (HTTP 503)\n", 1), GOOD], 1),
        ("a success that mentions HTTP 504 on standard error is not run again",
         [(b"[]", b"hint: HTTP 504\n", 0), GOOD], 1)):
    given, calls = run_program(answers)
    check(name, given == answers[calls_expected - 1] and calls == [CALL] * calls_expected,
          f"gave {given!r} after {len(calls)} call(s)")

_gh_read_command_spec = importlib.util.spec_from_file_location("gh_read_command", PROGRAM)
gh_read_command = importlib.util.module_from_spec(_gh_read_command_spec)
_gh_read_command_spec.loader.exec_module(gh_read_command)


def run_function_as_text(command, environment):
    return gh_read_command.gh_read_command_run_once_more_on_http_502_or_504(
        command, text=True, env=environment)


given, calls = run_program([GATEWAY_504, (b"one\r\ntwo\n", b"hint\n", 0)], run_function_as_text)
check("with text=True, bytes that are not UTF-8 in a failed first run do not stop the second, "
      "whose output is text with its line ends as \\n",
      given == ("one\ntwo\n", "hint\n", 0) and len(calls) == 2, f"gave {given!r} after {len(calls)} call(s)")

verdict_line.nn_test_suite_verdict_line_print_and_exit(results.count(True), results.count(False))
