#!/usr/bin/env python3
"""Run one gh command that only reads from GitHub, and run it once more, at once, when it fails with HTTP 502 or 504.

Usage: python3 gh-read-command-run-once-more-on-http-502-or-504.py <gh's arguments>

Never give it a gh command that writes: after a 502 or 504 GitHub may have done the write.

Only the last run's standard output, standard error and exit code are passed on, so
nothing a failed first run printed is mixed into the result. Python programs load this
file by path and call its function; scripts/merge-gate.sh runs it.

Exit code: gh's own; -h or --help alone prints this and exits 0.
"""

import re
import subprocess
import sys

# `gh pr view` prints "HTTP 502: 502 Bad Gateway (...)", and `gh api` prints "gh: Bad Gateway (HTTP 502)".
GH_GATEWAY_ERROR_PATTERN = re.compile(r"\bHTTP 50[24]\b")


def gh_read_command_run_once_more_on_http_502_or_504(command, **subprocess_run_options):
    """Run `command`, a gh command that only reads, and return the last run's CompletedProcess."""
    def run():
        return subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                              **subprocess_run_options)

    completed = run()
    error_text = completed.stderr
    if isinstance(error_text, bytes):
        error_text = error_text.decode("utf-8", errors="replace")
    if completed.returncode != 0 and GH_GATEWAY_ERROR_PATTERN.search(error_text):
        completed = run()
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
