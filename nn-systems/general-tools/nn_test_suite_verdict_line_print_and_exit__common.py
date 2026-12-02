#!/usr/bin/env python3
"""An nn-test-suite's verdict line, printed as the last line of its standard output, and its exit.

docs/nedsnodes-wiki/queue/nedsnodes-how-a-test-suite-reports-its-result.md defines the verdict
line, such as `END <UTC time> passed=12 failed=1 #nc_test_suite_fail`.
A suite prints it only once it has run every test case it would run, so a suite cut short never
prints it. scripts/run-all-test-suites.py matches a log's last line against
NN_TEST_SUITE_FAILED_VERDICT_LINE_PATTERN to tell a failing suite that ran to the end from one that
stopped partway.

Load it by path, under the snake_case form of its file name:

    spec = importlib.util.spec_from_file_location(
        "nn_test_suite_verdict_line_print_and_exit__common", <path>)

and end the suite with nn_test_suite_verdict_line_print_and_exit(<passed count>, <failed count>).
"""

import datetime
import re
import sys

NN_TEST_SUITE_PASSED_VERDICT_HASHTAG = "#nc_test_suite_pass"
NN_TEST_SUITE_FAILED_VERDICT_HASHTAG = "#nc_test_suite_fail"
NN_TEST_SUITE_EXIT_PASSED = 0
NN_TEST_SUITE_EXIT_FAILED = 1
# The whole line; its "failed" group is the count of failed test cases.
NN_TEST_SUITE_FAILED_VERDICT_LINE_PATTERN = re.compile(
    r"END \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ passed=\d+ failed=(?P<failed>[1-9]\d*) "
    + re.escape(NN_TEST_SUITE_FAILED_VERDICT_HASHTAG))


def nn_test_suite_verdict_line_build_from_passed_and_failed_counts(
        passed_count, failed_count, now=None):
    """The verdict line for passed_count passed and failed_count failed test cases."""
    when = (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hashtag = (NN_TEST_SUITE_FAILED_VERDICT_HASHTAG if failed_count
               else NN_TEST_SUITE_PASSED_VERDICT_HASHTAG)
    return f"END {when} passed={passed_count} failed={failed_count} {hashtag}"


def nn_test_suite_verdict_line_print_and_exit(passed_count, failed_count):
    """Print the verdict line as the suite's last line of standard output, then exit with its code."""
    # The runner logs standard error with standard output, so a standard error line written
    # after the verdict line would end the log in its place.
    sys.stderr.flush()
    print(nn_test_suite_verdict_line_build_from_passed_and_failed_counts(passed_count, failed_count),
          flush=True)
    sys.exit(NN_TEST_SUITE_EXIT_FAILED if failed_count else NN_TEST_SUITE_EXIT_PASSED)
