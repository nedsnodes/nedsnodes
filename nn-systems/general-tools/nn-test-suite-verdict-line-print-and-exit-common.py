#!/usr/bin/env python3
"""An nn-test-suite's verdict line, printed as the last line of its standard output, and its exit.

docs/nedsnodes-wiki/queue/nedsnodes-how-a-test-suite-reports-its-result.md defines the verdict
line, such as `END 2026-11-24T23:10:02Z passed=12 failed=1 #nc_test_suite_fail`.
A suite prints it only once it has run every test case it would run, so a suite cut short never
prints it. scripts/run-all-test-suites.py matches a log's last line against
TEST_SUITE_FAILED_VERDICT_LINE_PATTERN to tell a failing suite that ran to the end from one that
stopped partway.

Load it by path, under the snake_case form of its file name:

    spec = importlib.util.spec_from_file_location(
        "nn_test_suite_verdict_line_print_and_exit_common", <path>)

and end the suite with test_suite_verdict_line_print_and_exit(<passed count>, <failed count>).
"""

import datetime
import re
import sys

TEST_SUITE_PASSED_VERDICT_HASHTAG = "#nc_test_suite_pass"
TEST_SUITE_FAILED_VERDICT_HASHTAG = "#nc_test_suite_fail"
TEST_SUITE_EXIT_PASSED = 0
TEST_SUITE_EXIT_FAILED = 1
# The whole line, as the exit-code page writes it; the hashtag glossary's spelling, with a closing
# "#", and the bare hashtag the page wrote before the END line count too.
TEST_SUITE_FAILED_VERDICT_LINE_PATTERN = re.compile(
    r"(?:END \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ passed=\d+ failed=[1-9]\d* )?"
    + re.escape(TEST_SUITE_FAILED_VERDICT_HASHTAG) + "#?")


def test_suite_verdict_line(passed_count, failed_count, now=None):
    """The verdict line for passed_count passed and failed_count failed test cases."""
    when = (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hashtag = TEST_SUITE_FAILED_VERDICT_HASHTAG if failed_count else TEST_SUITE_PASSED_VERDICT_HASHTAG
    return f"END {when} passed={passed_count} failed={failed_count} {hashtag}"


def test_suite_verdict_line_print_and_exit(passed_count, failed_count):
    """Print the verdict line as the suite's last line of standard output, then exit with its code."""
    # The runner logs standard error with standard output, so a standard error line written
    # after the verdict line would end the log in its place.
    sys.stderr.flush()
    print(test_suite_verdict_line(passed_count, failed_count), flush=True)
    sys.exit(TEST_SUITE_EXIT_FAILED if failed_count else TEST_SUITE_EXIT_PASSED)
