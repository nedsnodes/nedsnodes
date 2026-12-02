"""Where test runs write their log directories, shared by the programs that write there and the
daily sweep that deletes what they leave.

It imports nothing of this project's, so an error in a writer cannot stop the sweep from loading it.
"""

from pathlib import Path

# On disk, because ned-box's /tmp is a tmpfs, where every retained log directory holds RAM.
TEMPORARY_LOG_DIRECTORIES_PARENT_WHEN_TMPDIR_IS_UNSET = (
    Path.home() / ".cache" / "run-all-test-suites-temporary-log-directories")
PULL_REQUEST_HEAD_TEST_RUN_DIRECTORY_NAME = "nedschorus-pull-request-head-test-run"
