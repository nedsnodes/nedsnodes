#!/usr/bin/env python3
"""Run one gh command that only reads from GitHub, and run it once more, at once, when it fails with HTTP 502 or 504.

Usage: python3 gh-read-command-run-once-more-on-http-502-or-504.py <gh's arguments>

Give it only gh commands that read: it does not check, and after a 502 or 504 GitHub may have
done a write that running it again would repeat.

A failed run counts as a 502 or 504 when "HTTP 502" or "HTTP 504" stands anywhere in its
standard error, so a GH_DEBUG log that holds one makes another failure run once more too.

Only the last run's standard output, standard error and exit code are passed on, so
nothing a failed first run printed is mixed into the result. Python programs load this
file by path and call gh_read_command_run_once_more_on_http_502_or_504(), which raises
OSError when gh cannot be started; scripts/merge-gate.sh runs the file as a program.

Exit code: gh's own when gh exits, and another nonzero code when gh is killed by a signal
or cannot be started, the latter with Python's traceback on standard error; -h or --help
alone prints this and exits 0.
"""

import io
import re
import subprocess
import sys

# `gh pr view` prints "HTTP 502: 502 Bad Gateway (...)", and `gh api` prints "gh: Bad Gateway (HTTP 502)".
GH_GATEWAY_ERROR_PATTERN = re.compile(rb"\bHTTP 50[24]\b")


def gh_read_command_run_once_more_on_http_502_or_504(command, text=False, **subprocess_run_options):
    """Run `command`, a gh command that only reads, and return the last run's CompletedProcess.

    With text, its output is decoded as subprocess.run's text=True does, once the last run is known."""
    def run():
        return subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                              **subprocess_run_options)

    completed = run()
    if completed.returncode != 0 and GH_GATEWAY_ERROR_PATTERN.search(completed.stderr):
        completed = run()
    if text:
        completed.stdout, completed.stderr = (
            io.TextIOWrapper(io.BytesIO(output)).read()
            for output in (completed.stdout, completed.stderr))
    return completed


def main(gh_arguments):
    if gh_arguments in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    completed = gh_read_command_run_once_more_on_http_502_or_504(["gh", *gh_arguments])
    sys.stdout.buffer.write(completed.stdout)
    sys.stderr.buffer.write(completed.stderr)
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
