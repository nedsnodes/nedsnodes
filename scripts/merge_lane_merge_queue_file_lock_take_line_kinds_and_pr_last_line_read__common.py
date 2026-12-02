"""The merge queue file's line kinds, its lock, and the reading of a pull request's last line.

scripts/merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py and
scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py
load this module by its file path, so the merge queue program's check of the line it chose
and the merge program's check of that line before its retarget and each merge try read the
file alike. The module is not run on its own.
"""
import fcntl
import re
from pathlib import Path

APPROVED_LINE = re.compile(r"^(?P<hold>HOLD-\S+ )?(?P<pr>[0-9]+) (?P<head>[0-9a-f]{40}) "
                           r"(?P<since>\S+) (?P<author>\S+)")
DONE_LINE = re.compile(r"^(MERGED|DROPPED-\S+) (?P<pr>[0-9]+)\b")
HELD_LINE = re.compile(r"^HELD (?P<pr>[0-9]+)\b")
SKIPPED_LINE = re.compile(r"^(NOTE\b|#|\s*$)")


def merge_queue_file_exclusive_lock_take(merge_queue_file):
    """Return the merge queue file's lock file, open and locked; closing it releases the lock.

    The lanes append under this lock, so a line read while it is held is not half written.
    """
    lock = open(f"{merge_queue_file}.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def last_line(lines, number):
    """Return the place and text of pull request number's last line, or None.

    The place tells a new approval from an earlier equal one; the text tells an edit made in
    place, such as a HOLD- put in front of the line.
    """
    last = None
    for place, line in enumerate(lines):
        match = APPROVED_LINE.match(line) or DONE_LINE.match(line) or HELD_LINE.match(line)
        if match and int(match["pr"]) == number:
            last = place, line
    return last


def merge_queue_file_pull_request_last_line_and_its_place_read_under_lock(merge_queue_file, number):
    """Return last_line() for the merge queue file as it is under its lock.

    Raises OSError when the file cannot be read, a file that is not UTF-8 included, so a caller
    that handles an unreadable file handles both.
    """
    with merge_queue_file_exclusive_lock_take(merge_queue_file):
        try:
            text = Path(merge_queue_file).read_text()
        except UnicodeDecodeError as error:
            raise OSError(f"{merge_queue_file} is not UTF-8: {error}") from error
        return last_line(text.splitlines(), number)
