#!/usr/bin/env python3
"""Name the start of each kind of KEPT line that install-scheduled-jobs-on-this-machine.py --remove-not-in-table prints.

The installer starts its KEPT lines with these, and the post-merge wrapper,
install-scheduled-jobs-on-this-machine-after-reference-checkout-merge-and-report-install-failure-as-task-for-installer-owner-agent-seat.py,
tells the kinds apart by them to give each its own instruction.

Load it by path, under the snake_case form of its file name:

    spec = importlib.util.spec_from_file_location(
        "install_scheduled_jobs_output_kept_message_line_starts__common", <path>)
"""

# A crontab line left in place because it also runs a job that is not a program of the clone.
KEPT_CRONTAB_LINE_MESSAGE_START = "KEPT: not in the table — the crontab line"
# A plist, or the LaunchAgents directory, that could not be read.
KEPT_UNREADABLE_PATH_MESSAGE_START = "KEPT: could not read"
