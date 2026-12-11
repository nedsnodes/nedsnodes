#!/usr/bin/env python3
"""Merge one pull request through merge-gate.sh, retargeting the pull requests stacked on it first.

Usage:
  scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py <pull request number>
      <nn-head-commit, all 40 characters>
      [--merge-lane-worktrees-and-outputs-directory DIR] [--merge-lane-review-worktrees-directory DIR] [--review-tools-worktree-at-main DIR]
      [--after-merge-test-run-in-background-record-file FILE]
      [--merge-queue-file FILE --merge-queue-line-number N --merge-queue-line LINE]

Runs --review-tools-worktree-at-main's scripts/merge-gate.sh, never the pull
request's own copy, with the two arguments. A third argument, such as the
reviewed-since time the gate once took, stops the program before it runs
anything, with the form to use. While the gate
refuses with "mergeStateStatus is UNKNOWN", it runs the gate again, 5 seconds
apart, at most 8 times in all. When the gate passes, the merge command it
prints must be exactly the one this program expects; then every open pull
request whose base branch is this pull request's branch is retargeted to this
pull request's base branch, and the merge command runs. While the merge
command fails with GitHub's "Base branch was modified. Review and try the merge
again.", which GitHub gives when another merge moves the base branch during
this one, the program runs the merge command again, 5 seconds apart, at most 3
times in all. Whether the pull
request merged is decided by the state the program then reads from GitHub,
not by the merge command's exit code: a GitHub error after the merge is done,
such as a 502 on the response, makes the command exit nonzero over a merged
pull request. When it does, the program checks that the pull request's branch
is gone from GitHub, since the command's --delete-branch part may not have
run, and deletes it when it is there. When the state cannot be read, a merge
command that exited 0 counts as a merge. Once the pull request has merged, git in --review-tools-worktree-at-main removes the pull request's
review worktrees, pr<n>-head and pr<n>-merged, with any changes in them; a
worktree not there is left alone.

Then main is tested where the merge changed it: the program fetches the merge
commit alone from origin into --review-tools-worktree-at-main, which updates no
remote-tracking branch, makes a detached worktree pr<n>-merge-commit-on-main-worktree
at the merge commit GitHub reports, and runs that worktree's own
scripts/run-all-test-suites.py with --merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight, which
gives its suites CPU priority over other test runs' suites, when that runner
takes it, and with --only-suites-whose-recorded-inputs-changed-since
once for each commit it compares with, so only the suites whose recorded inputs
changed since a tested tree run: a suite runs only when the comparison with every
such commit selects it, except that the runner judges a suite the head test run
leaves out by the first commit given alone, so the program gives the suite
selection main commit below first. Two commits are compared with when both are known. One is
the suite selection main commit, the newest main commit after whose after-merge test run
this program exited 0, which the program reads from
~/.local/state/nedsnodes/merge-lane-after-merge-test-run-suite-selection-main-commit.txt
and uses when git says it is an ancestor of the merge commit. When the
program is to exit 0 after a merge into main, as it does when the test run
failed only tests already on the failed suites record below, it writes the
merge commit to that file just before its closing message, unless the file
names the merge commit or a commit descending from it: the suite selection main commit
moves forward, never back, so when two after-merge test runs overlap and the
later commit's run finishes first, the earlier commit's run leaves the later
commit in the file. After any other exit the file stays as it was; a
merge into another branch leaves both that file and the failed suites record
as they were. A suite on that record is still run on every later merge, by the
rerun below, though the suite selection main commit has moved past the commit that first
failed it. When the file is missing and the file of its former name,
newest-main-commit-whose-after-merge-test-run-left-no-test-failing.txt, is
there, the program first renames that file to it. The file is not used when it
is missing, unreadable, malformed, or names a commit that is not an ancestor,
which the program prints. The other is the pr<n>-merged commit the head test run passed on: of the
records pull-request-head-test-run.py filed under hr/pr<n>/log-store in the
worktrees and outputs directory, one test log per pr<n>-merged commit, named
by its hash, the program takes each test log whose last record says it tested
that commit and exited 0, and uses the one started last. When there is no
such record, a test log cannot be read, or git cannot read the commit, which
the program prints, no head test run gives a commit. When the suite selection main commit
is not known, the nn-head-commit, which predates main's newer merges and so
selects more suites, never fewer, takes its place as the first commit; so with
neither known, the program compares with the nn-head-commit alone, and with no
head test run's commit, with the first commit alone; the program prints which.
When the test runner at the merge commit predates comparing with several
commits, the program compares with the first commit alone and says so. It also
gives the runner --every-suite-runs-only-when-a-file-that-runs-every-suite-differs-since
with the merge commit's first parent, so every suite runs only when the merged
pull request's own change adds, changes, renames or deletes a file the
runner's EVERY_SUITE_RUNS_WHEN_THESE_CHANGE names; when the runner at the
merge commit predates that option, it leaves it out and says so. The page
docs/nedsnodes-wiki/nedsnodes-how-the-test-runner-selects-which-nn-test-suites-a-test-run-runs.md
says why both comparisons are made. The run's suite logs and test-run-report.txt go in
<merge-lane-worktrees-and-outputs-directory>/pr<n>-after-merge-test-run-logs-<the
merge commit's first 12 characters>. The program prints the run's SUMMARY line,
each failed suite's line, and that directory, then removes the worktree.
In that worktree, before the test run, it adopts into hr/store, the recordings
every merge-lane head test run selects by, each recording that passed and
matches the merge commit's files from hr/pr<n>/recorded-inputs, where this pull
request's head test runs saved their recordings, and then removes that
directory, even when the adoption failed, because no later merge reads it.
Next it adopts the same way from hr/store into the runner's default
recorded-inputs directory, which the after-merge test run selects by: a suite
whose recording there is stale, but whose recording in hr/store matches the
merge commit, such as one the head test run passed on the same files, is then
not selected again. After the run, it adopts from the runner's default
directory, where the after-merge test run saved its recordings, into hr/store.
It prints how many it adopted each time. A failed adoption or removal does not
stop what follows: the program goes on, and exits 3.

After that run the program keeps failed tests in view, in the record of
scripts/merge-lane-failed-after-merge-test-suites-on-main-record.py, whose
notice merge-gate.sh prints. It runs each recorded suite the selective run did
not run, with --only-suites-named, and reads each test's verdict from the
runs' junit.xml. A recorded test leaves the record when it passes; when its
suite ran to the end, at a later commit than the one where the test last
failed, failed no test, and reported nothing for it, not even a skip; or when git no longer
lists its suite at the merge commit. It prints the name of each test that
leaves. Each failed test not yet recorded joins it, and those tests together
get one repair task, on the task list of the agent-seat that authored the
merged branch's last commit. When that agent-seat has no task list or no
checkout, no task is opened and the STOP message says to ask the user. A
merge whose only failures are tests already recorded, with every suite run
to the end and every step done, prints a notice and exits 0, because their
repair task is already open; a new failed test in a recorded suite exits 3.
A merge into a branch other than main leaves the record as it was, reruns no
suite and opens no repair task, because the record and its repair tasks cover
main alone. A failed test counts as main's when the record holds it and the
merge commit descends from the earliest main commit known to fail it: the
branch then holds main's failure. Such failures alone, with every suite run to
the end and every step done, print a notice and exit 0. Any other failed test,
one the record does not hold or one the branch was cut before main began
failing, is a STOP, exit 3, that names the branch and tells the pull request's
author and the user, since only that author can fix it before the branch
merges into main.

The merge command deletes the pull request's branch, and GitHub closes every
open pull request whose base branch is deleted. The retarget is here, not in
merge-gate.sh, because the gate only reads GitHub and its callers may run it
without merging; a retarget belongs just before a merge that is about to run.

Every gh call runs with GH_TOKEN read from the merge account's token file,
the file merge-gate.sh reads, so the gate, the retargets and the merge use one
token.

A gh read that fails with HTTP 502 or 504 is run once more, at once; a retarget,
the merge command and the deletion of the branch are not, because they write.

Before the gate runs, this program fetches origin in
--review-tools-worktree-at-main and checks that worktree out, detached, at
origin/main, so a stale worktree never lets an older gate decide a merge. It
refuses instead when the worktree holds work of its own, which a checkout
could lose or carry along: a branch checked out, a HEAD that is not an
ancestor of origin/main, a change to a tracked file, or a merge, rebase,
cherry-pick, revert or bisect in progress. Untracked files, ignored ones
included, stay: where origin/main tracks a path such a file is at, git
refuses the checkout and the program stops. A review whose Codex cell runs
from the same worktree at the same time may fail when the checkout moves
files under it; such a review is run again.

One run of this program at a time merges: each run first takes
merge-program.lock in --merge-lane-worktrees-and-outputs-directory, waiting for
it, and holds it until it exits, so no merge starts while another run is merging
or waiting for its after-merge test run. When the program exits 3 or 4, it writes
merge-queue-stopped.txt in that directory, naming the pull request and the exit
code; the merge queue program starts no merge while that file exists, and this
program, once it holds the lock, merges nothing and exits 2 while it exists. When
the lock file cannot be opened, the program merges nothing and exits 2.

Without --after-merge-test-run-in-background-record-file, whether run by cron, by hand
or by the merge queue program for its --merge-only merge, the program, once it holds the
lock and has read no stop file, waits, holding the lock, until no after-merge test run in
the background whose record is in the after-merge-test-runs-in-background directory of
--merge-lane-worktrees-and-outputs-directory is still going, printing that it is waiting.
A record the merge queue program moves into that directory's handled/ directory counts as
ended. Then, if merge-queue-stopped.txt is now there, or a record not yet handled holds an
exit code other than 0, or none at all, as when its run was killed, or cannot be read, the
program merges nothing and exits 2.

Only the merge queue program gives --after-merge-test-run-in-background-record-file, a
file in the after-merge-test-runs-in-background directory; without it the program waits
for the after-merge test run, as above. With it, once the
pull request has merged and the steps before the test run are done, the program starts a
process of its own that runs every step from the after-merge test run on, the go-ahead
program below included, writing all it prints to FILE with .out in place of FILE's
suffix, and holding an flock on that output file until it ends. The program writes FILE,
JSON with the pull request, the merge commit, that process's id and the output file, then
prints where the run's output goes and exits 5, which frees merge-program.lock while the
run goes on. When the run ends, its process adds to FILE the exit code this program would
have exited with, from 0 to 4 as below, and then, on 3 or 4, writes merge-queue-stopped.txt
as above; the merge queue program, which reads FILE, handles that exit code. A FILE with no
exit code once the flock is free means the run ended with no result, as when it was killed.
When the
output file cannot be opened or FILE cannot be written, the program says so, runs the
after-merge test run itself instead, and exits 3, or the run's own code when that is not
0.

Only the merge queue program gives --merge-queue-file, --merge-queue-line-number and
--merge-queue-line, all three or none: the queue file, and the pull request's last line in it
when the merge queue program chose it, with that line's number. With them, the program reads
the pull request's last line in FILE, under the flock on FILE with .lock added that the lanes
append under, once after the gate passes and before the retarget, and again before each try of
the merge command. When that line is no longer the one given, at the number given, as when a
lane appended a HOLD- line, or FILE cannot be read, the program merges nothing, prints a STOP
line saying why, and exits 6, after which the merge queue program reads the pull request's new
line and chooses again. When that happens before a try of the merge command, the pull requests
the program retargeted are set back onto this pull request's branch first, since on their new
base branch the merge queue could merge one, with this branch's commits, before this pull
request; a set-back that fails is printed with how to do it by hand, and the program exits 2
instead, which stops the merge queue. A line appended while a try of the merge command runs is
read only after it.

Last, once the pull request has merged, the program runs
merge-lane-open-prs-not-changes-requested-count-then-next-agent-seat-go-ahead-to-open-surviving-mutant-test-prs.py,
beside it, with the merge account's GH_TOKEN, and prints what it printed:
`RELEASED <agent-seat>` when it sent that agent-seat the release message, what
failed when it could not, or the count of pull requests waiting for merge-lane-2. When it exits 2 or another code it does
not document, the program prints that too; the exit code below never depends
on it.

Exit codes: 0 merged, with the review worktrees removed, and main's after-merge
test run passed; 1 the gate refused,
printed a merge command other than the expected one, or the pull request is
not merged after the merge command ran; 2 the token file could not be read or
was empty, --review-tools-worktree-at-main has no scripts/merge-gate.sh, could
not be fetched, holds work of its own or could not be checked out at origin/main, the gate could not run or exited with
a code it does not document, a read or a retarget on GitHub failed, the merge queue options
were not given together, or a retargeted pull request could not be set back, each
before any merge; 3 merged, but a step after the merge was not done: a review
worktree or the pr<n>-merge-commit-on-main-worktree worktree could not be removed, the
pull request's branch could not be read or deleted after a merge command that exited
nonzero, the after-merge test run did not pass, because a test failed that is not main's
known failure (on main, one not already on the failed suites record; on the branch merged
into, one the record does not hold or one the record says main first failed at a commit
the branch does not hold), a suite did not run to the end, the runner gave no full verdict, or the
merge commit could not be read or its worktree made, or recordings could not be adopted, or
hr/pr<n>/recorded-inputs could not be removed, or the failed suites record could not be read
or written, its suites could not be run again, a repair task could not be opened, or the
merge commit could not be recorded as the suite selection main commit;
stdout names which; 4 the merge command exited nonzero and the pull request's state
could not be read, so whether it merged is unknown: read its state before doing
anything else; 5 merged, and the after-merge test run goes on in the background, with
--after-merge-test-run-in-background-record-file alone; 6 not merged, because the pull
request's merge queue line changed or the merge queue file could not be read, with
--merge-queue-file alone, and every retargeted pull request set back.
"""

import argparse
import datetime
import fcntl
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

_common_spec = importlib.util.spec_from_file_location(
    "merge_lane_pull_request_helpers_common", Path(__file__).resolve().with_name(
        "merge-lane-pull-request-helpers-common-options-paths-and-token.py"))
common = importlib.util.module_from_spec(_common_spec)
_common_spec.loader.exec_module(common)
_gh_read_command_spec = importlib.util.spec_from_file_location(
    "gh_read_command_run_once_more_on_http_502_or_504",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "gh-read-command-run-once-more-on-http-502-or-504.py")
gh_read_command = importlib.util.module_from_spec(_gh_read_command_spec)
_gh_read_command_spec.loader.exec_module(gh_read_command)
_head_test_run_spec = importlib.util.spec_from_file_location(
    "pull_request_head_test_run", Path(__file__).resolve().with_name(
        "pull-request-head-test-run.py"))
head_test_run = importlib.util.module_from_spec(_head_test_run_spec)
_head_test_run_spec.loader.exec_module(head_test_run)
_failed_suites_record_spec = importlib.util.spec_from_file_location(
    "merge_lane_failed_after_merge_test_suites_on_main_record", Path(__file__).resolve().with_name(
        "merge-lane-failed-after-merge-test-suites-on-main-record.py"))
failed_suites_record = importlib.util.module_from_spec(_failed_suites_record_spec)
_failed_suites_record_spec.loader.exec_module(failed_suites_record)
_task_write_spec = importlib.util.spec_from_file_location(
    "agent_seat_task_list_new_pending_task_write__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "agent_seat_task_list_new_pending_task_write__common.py")
task_write = importlib.util.module_from_spec(_task_write_spec)
_task_write_spec.loader.exec_module(task_write)
_merge_queue_file_spec = importlib.util.spec_from_file_location(
    "merge_lane_merge_queue_file_lock_take_line_kinds_and_pr_last_line_read__common",
    Path(__file__).resolve().with_name(
        "merge_lane_merge_queue_file_lock_take_line_kinds_and_pr_last_line_read__common.py"))
merge_queue_file = importlib.util.module_from_spec(_merge_queue_file_spec)
_merge_queue_file_spec.loader.exec_module(merge_queue_file)

REPOSITORY = common.REPOSITORY
# Messages to agents follow docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.

# merge-gate.sh keeps this text in the first line of its UNKNOWN refusal.
MERGE_STATE_UNKNOWN_REFUSAL = "mergeStateStatus is UNKNOWN"
MERGE_GATE_TRIES = 8
SECONDS_BETWEEN_MERGE_GATE_TRIES = 5
MERGE_COMMAND_HEADING = "MERGE WITH THIS EXACT COMMAND:"
# GitHub's refusal when another merge moved the base branch during this one; nothing merged.
BASE_BRANCH_MODIFIED_MERGE_REFUSAL = "Base branch was modified. Review and try the merge again."
MERGE_TRIES = 3
SECONDS_BETWEEN_MERGE_TRIES = 5
# The words git prints when a checkout would overwrite files, tracked or untracked.
CHECKOUT_WOULD_OVERWRITE_FILES = "would be overwritten by checkout"
# Present in the git directory while each operation is in progress.
OPERATION_IN_PROGRESS_GIT_PATHS = {
    "MERGE_HEAD": "a merge", "rebase-merge": "a rebase", "rebase-apply": "a rebase",
    "CHERRY_PICK_HEAD": "a cherry-pick", "REVERT_HEAD": "a revert", "BISECT_LOG": "a bisect"}

# gh pr list returns 30 pull requests unless told otherwise; a stacked pull
# request beyond the limit would be missed and then closed by the merge.
OPEN_PULL_REQUEST_LIST_LIMIT = 1000

EXIT_MERGED = 0
EXIT_REFUSED = 1
EXIT_COULD_NOT_RUN = 2
EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE = 3
EXIT_MERGE_OUTCOME_UNKNOWN = 4
EXIT_MERGED_AND_AFTER_MERGE_TEST_RUN_GOES_ON_IN_BACKGROUND = 5
EXIT_NOT_MERGED_MERGE_QUEUE_LINE_CHANGED_OR_UNREADABLE = 6
# Outcomes after which main may be failing or untested, so the merge queue must not go on.
EXITS_THAT_STOP_THE_MERGE_QUEUE = (EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE,
                                   EXIT_MERGE_OUTCOME_UNKNOWN)
# Both in --merge-lane-worktrees-and-outputs-directory; the merge queue program reads them.
MERGE_PROGRAM_RUN_LOCK_FILE_NAME = "merge-program.lock"
MERGE_QUEUE_STOP_FILE_NAME = "merge-queue-stopped.txt"
AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME = "after-merge-test-runs-in-background"
MERGE_GATE_DOCUMENTED_EXITS = (0, 1, 2)
MERGE_GATE = Path("scripts") / "merge-gate.sh"
SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM = Path(__file__).resolve().with_name(
    "merge-lane-open-prs-not-changes-requested-count-then-next-agent-seat-go-ahead-to-open-surviving-mutant-test-prs.py")
# 0 named an agent-seat to release, 3 named none; 1, Python's status for a crash, is not an answer.
SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_ANSWERS = (0, 3)


def parse_arguments(argv):
    parser = argparse.ArgumentParser(
        description="Run merge-gate.sh for one pull request; when it passes, retarget the "
                    "open pull requests based on its branch, then run the merge command the "
                    "gate printed.")
    parser.add_argument("pull_request", help="the pull request's number")
    parser.add_argument("head_commit", help="the nn-head-commit, all 40 characters")
    parser.add_argument("extra_arguments", nargs="*", help=argparse.SUPPRESS)
    common.add_directory_options(parser, "the after-merge test runs' logs")
    parser.add_argument("--after-merge-test-run-in-background-record-file", type=Path,
                        help="run the after-merge test run in the background and record it "
                             "in this file; only the merge queue program gives it")
    parser.add_argument("--merge-queue-file", type=Path,
                        help="merge only while --merge-queue-line is still, at "
                             "--merge-queue-line-number, the pull request's last line in this "
                             "file; only the merge queue program gives the three")
    parser.add_argument("--merge-queue-line-number", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--merge-queue-line", help=argparse.SUPPRESS)
    return common.resolve_path_options(parser.parse_args(argv))


def run(command, environment):
    return subprocess.run(command, capture_output=True, text=True, env=environment,
                          stdin=subprocess.DEVNULL)


def gh_read(command, environment):
    return gh_read_command.gh_read_command_run_once_more_on_http_502_or_504(
        command, text=True, env=environment)


git_error = common.run_all_test_suites.git_failure_stderr_first_line_or_printed_no_error_text


def gh_error(completed):
    return completed.stderr.strip() or f"gh exited {completed.returncode} and printed no error"


def merge_gate_after_retries(arguments, environment, wait):
    """Return the last run of the gate, stdout and stderr together."""
    for attempt in range(1, MERGE_GATE_TRIES + 1):
        gate = subprocess.run(
            ["bash", str(arguments.review_tools_worktree_at_main / MERGE_GATE),
             arguments.pull_request, arguments.head_commit],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=environment,
            stdin=subprocess.DEVNULL)
        if (gate.returncode == 0 or MERGE_STATE_UNKNOWN_REFUSAL not in gate.stdout
                or attempt == MERGE_GATE_TRIES):
            return gate
        print(f"try {attempt}: {MERGE_STATE_UNKNOWN_REFUSAL}", flush=True)
        wait(SECONDS_BETWEEN_MERGE_GATE_TRIES)


def merge_after_retries(command, environment, wait, arguments):
    """Return (the last run of the merge command, None), or (None, why the merge queue line
    changed) when it changed before a try."""
    for attempt in range(1, MERGE_TRIES + 1):
        changed = merge_queue_line_changed(arguments)
        if changed:
            return None, changed
        merge = run(command, environment)
        if (merge.returncode == 0 or BASE_BRANCH_MODIFIED_MERGE_REFUSAL not in merge.stderr
                or attempt == MERGE_TRIES):
            return merge, None
        print(f"merge try {attempt} of {MERGE_TRIES}: GitHub refused the merge because main "
              f"moved during it; this program runs the merge command again in "
              f"{SECONDS_BETWEEN_MERGE_TRIES} seconds", flush=True)
        wait(SECONDS_BETWEEN_MERGE_TRIES)


def review_tools_worktree_moved_to_main_refusal_message(worktree):
    """Fetch origin in worktree and check it out, detached, at origin/main unless it holds
    work of its own; return None when it is at origin/main, else what to do."""
    environment = common.run_all_test_suites.environment_without_git_redirecting_variables()

    def git(*arguments):
        return subprocess.run(["git", "-C", str(worktree), *arguments], capture_output=True,
                              text=True, env=environment, stdin=subprocess.DEVNULL)

    def could_not_read(what, failed):
        return (f"could not read {what} in {worktree}: {git_error(failed)}\n"
                f"Tell the user this message as printed, from its STOP line, which quotes git's "
                f"error, through this line.")

    fetch = git("fetch", "--quiet", "origin")
    if fetch.returncode != 0:
        return (f"could not fetch origin in {worktree}, so whether its merge-gate.sh is "
                f"main's cannot be told: {git_error(fetch)}\n"
                f"Run this again once; if it fails the same way, tell the user this message as "
                f"printed, from its STOP line, which quotes git's error, through this line.")
    head = git("rev-parse", "HEAD")
    main = git("rev-parse", "origin/main")
    if head.returncode != 0 or main.returncode != 0:
        return could_not_read("HEAD and origin/main", head if head.returncode != 0 else main)
    head, main = head.stdout.strip(), main.stdout.strip()
    if head == main:
        return None

    own_work = []
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD")
    if branch.returncode not in (0, 1):
        return could_not_read("whether a branch is checked out", branch)
    if branch.returncode == 0:
        own_work.append(f"the branch {branch.stdout.strip()} is checked out")
    ancestor = git("merge-base", "--is-ancestor", head, main)
    if ancestor.returncode not in (0, 1):
        return could_not_read(f"whether HEAD {head[:8]} is an ancestor of origin/main", ancestor)
    if ancestor.returncode == 1:
        own_work.append(f"HEAD {head[:8]} is not an ancestor of origin/main, so it may hold "
                        f"commits main lacks")
    status = git("status", "--porcelain", "--untracked-files=no")
    if status.returncode != 0:
        return could_not_read("the changes to tracked files", status)
    changed = [line[3:] for line in status.stdout.splitlines()]
    if changed:
        own_work.append(f"a tracked file is changed, such as {changed[0]}")
    names = list(OPERATION_IN_PROGRESS_GIT_PATHS)
    git_paths = git("rev-parse", *(argument for name in names
                                   for argument in ("--git-path", name)))
    if git_paths.returncode != 0:
        return could_not_read("where git keeps its operation state", git_paths)
    for name, git_path in zip(names, git_paths.stdout.splitlines()):
        if (worktree / git_path).exists():
            own_work.append(f"{OPERATION_IN_PROGRESS_GIT_PATHS[name]} is in progress")
    leave_it = (f"Leave {worktree} as it is: do not move, remove, discard, stash or overwrite "
                f"anything in it unless the user tells you to, because it may be someone's "
                f"unsaved work.")
    subagent = "If you are a subagent, ask the agent that dispatched you instead."
    if own_work:
        return (f"{worktree} is at {head[:8]}, not at origin/main {main[:8]}, and holds work "
                f"of its own, so this program does not check out origin/main in it: "
                f"{'; '.join(own_work)}.\n"
                f"{leave_it}\n"
                f"Tell the user that merges stop until that work is kept elsewhere and "
                f"{worktree} is detached at origin/main or an older commit of main, with no "
                f"change to a tracked file and no operation in progress; name the work, and ask how the user wants it "
                f"kept and who does it. Once {worktree} is in that state, run this program "
                f"again, which then checks out origin/main in it itself. {subagent}")
    # By name, not the commit read above: a parallel run may already have moved the worktree
    # to a newer main, and origin/main only moves forward.
    checkout = git("checkout", "--quiet", "--no-overwrite-ignore", "--detach", "origin/main")
    if checkout.returncode != 0:
        could_not_check_out = (f"could not check {worktree} out at origin/main, so its "
                               f"merge-gate.sh may not be main's")
        if CHECKOUT_WOULD_OVERWRITE_FILES in checkout.stderr:
            # Whole, because the files git lists are on the lines after its first.
            return (f"{could_not_check_out}: {checkout.stderr.strip()}\n"
                    f"{leave_it} Do not move or remove the files git lists, whatever git "
                    f"suggests above.\n"
                    f"Tell the user that merges stop until the files git lists are gone from "
                    f"{worktree}; name them, and ask how the user wants them kept and who moves "
                    f"them. Once they are gone, run this program again. {subagent}")
        return (f"{could_not_check_out}: {git_error(checkout)}\n"
                f"Run this program again once; if it fails the same way, tell the user this "
                f"message as printed, from its STOP line, which quotes git's error, through "
                f"this line.")
    print(f"checked out origin/main in {worktree}, which was at {head[:8]}", flush=True)
    return None


def merge_queue_line_changed(arguments):
    """Return None while the merge queue line the merge queue program checked is still the pull
    request's last line, or with no --merge-queue-file; otherwise why not."""
    if arguments.merge_queue_file is None:
        return None
    try:
        last = (merge_queue_file
                .merge_queue_file_pull_request_last_line_and_its_place_read_under_lock(
                    arguments.merge_queue_file, int(arguments.pull_request)))
    except OSError as error:
        return (f"{arguments.merge_queue_file} could not be read, so whether a lane held the pull "
                f"request after the merge queue program chose it is unknown: {error}")
    if last == (arguments.merge_queue_line_number - 1, arguments.merge_queue_line):
        return None
    if last is None:
        return (f"pull request {arguments.pull_request} no longer has a line in "
                f"{arguments.merge_queue_file}, so it was taken out of the merge queue after the "
                f"merge queue program chose it")
    return (f"pull request {arguments.pull_request}'s last line in {arguments.merge_queue_file} "
            f"is now line {last[0] + 1}, {last[1]!r}, not line "
            f"{arguments.merge_queue_line_number}, {arguments.merge_queue_line!r}, so a lane "
            f"changed its state, as with a HOLD- line, after the merge queue program chose it")


def merge_queue_line_changed_stop(pull_request, changed, retargeted, branch, environment):
    """Print why nothing merges, set the retargeted pull requests back onto branch, and return
    the exit code."""
    print(f"STOP: not merged: {changed}.", flush=True)
    if not retargeted_pull_requests_set_back(pull_request, retargeted, branch, environment):
        return EXIT_COULD_NOT_RUN
    print("Nothing needs doing: the merge queue program reads the merge queue file again and "
          "chooses again.")
    return EXIT_NOT_MERGED_MERGE_QUEUE_LINE_CHANGED_OR_UNREADABLE


def retargeted_pull_requests_set_back(pull_request, retargeted, branch, environment):
    """Retarget each pull request in retargeted back onto branch; return whether all were."""
    all_set_back = True
    for number in retargeted:
        edit = run(["gh", "pr", "edit", str(number), "--repo", REPOSITORY, "--base", branch],
                   environment)
        if edit.returncode != 0:
            all_set_back = False
            print(f"STOP: could not set pull request #{number} back onto {branch}: "
                  f"{gh_error(edit)}\n"
                  f"On its new base branch the merge queue program could merge it, with "
                  f"{branch}'s commits, before pull request {pull_request}, which was not "
                  f"merged.\n"
                  f"Set it back by hand: gh pr edit {number} --repo {REPOSITORY} --base {branch}\n"
                  f"Then resume the merge queue as its STOPPED notice for pull request "
                  f"{pull_request} says.")
            continue
        print(f"set pull request #{number} back onto {branch}, since this merge did not happen",
              flush=True)
    return all_set_back


def printed_merge_command(gate_output):
    lines = gate_output.splitlines()
    for index, line in enumerate(lines[:-1]):
        if line == MERGE_COMMAND_HEADING:
            return lines[index + 1].strip()
    return None


def stacked_pull_requests_retarget(pull_request, environment):
    """Retarget the open pull requests based on this one's branch.

    Return (exit code, the pull request's branch, None when it could not be read, the numbers
    retargeted).
    """
    view = gh_read(["gh", "pr", "view", pull_request, "--repo", REPOSITORY,
                    "--json", "headRefName,baseRefName"], environment)
    if view.returncode != 0:
        print(f"STOP: not merged: could not read pull request {pull_request}'s branch, so the "
              f"pull requests based on it could not be found: {gh_error(view)}\n"
              f"Run this again once; if it fails the same way, tell the user this message as "
              f"printed, from its STOP line, which quotes gh's error, through this line.")
        return EXIT_COULD_NOT_RUN, None, []
    branches = json.loads(view.stdout)
    branch, base = branches["headRefName"], branches["baseRefName"]

    listing = gh_read(["gh", "pr", "list", "--repo", REPOSITORY, "--state", "open",
                       "--limit", str(OPEN_PULL_REQUEST_LIST_LIMIT),
                       "--json", "number,baseRefName"], environment)
    if listing.returncode != 0:
        print(f"STOP: not merged: could not list the open pull requests, so those based on "
              f"{branch} could not be found: {gh_error(listing)}\n"
              f"Run this again once; if it fails the same way, tell the user this message as "
              f"printed, from its STOP line, which quotes gh's error, through this line.")
        return EXIT_COULD_NOT_RUN, branch, []
    stacked = sorted(entry["number"] for entry in json.loads(listing.stdout)
                     if entry["baseRefName"] == branch)
    if not stacked:
        print(f"no open pull request is based on {branch}")
        return EXIT_MERGED, branch, []

    for number in stacked:
        edit = run(["gh", "pr", "edit", str(number), "--repo", REPOSITORY, "--base", base],
                   environment)
        if edit.returncode != 0:
            print(f"STOP: not merged: could not retarget pull request #{number} from {branch} "
                  f"to {base}: {gh_error(edit)}\n"
                  f"The merge deletes {branch}, and GitHub would then close #{number}.\n"
                  f"Retarget #{number} by hand: gh pr edit {number} --repo {REPOSITORY} "
                  f"--base {base}\n"
                  f"Then run this again.")
            return EXIT_COULD_NOT_RUN, branch, []
        print(f"retargeted pull request #{number} from {branch} to {base}; if this merge "
              f"does not happen, set it back with: gh pr edit {number} --repo {REPOSITORY} "
              f"--base {branch}", flush=True)
    return EXIT_MERGED, branch, stacked


def merged_branch_deleted(branch, environment):
    """Delete the merged pull request's branch from GitHub when it is still there; return
    an exit code."""
    path = f"repos/{REPOSITORY}/branches/{branch}"
    read = gh_read(["gh", "api", path], environment)
    if read.returncode != 0 and "HTTP 404" in read.stderr:
        print(f"the branch {branch} is gone from GitHub")
        return EXIT_MERGED
    by_hand = f"gh api -X DELETE repos/{REPOSITORY}/git/refs/heads/{branch}"
    if read.returncode != 0:
        print(f"STOP: merged, but whether the branch {branch} is gone from GitHub could not "
              f"be read: {gh_error(read)}\n"
              f"If it is still there, delete it: {by_hand}\n"
              f"If that fails, tell the user this message as printed, from its STOP line, which "
              f"quotes gh's error, through this line, and the error the deletion command printed.")
        return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
    deletion = run(["gh", "api", f"repos/{REPOSITORY}/git/refs/heads/{branch}",
                    "-X", "DELETE"], environment)
    if deletion.returncode != 0:
        # GitHub's own deletion for the merge can remove the branch between the read and the
        # delete; a second read tells that apart from a delete that failed, whatever error
        # text the delete got.
        reread = gh_read(["gh", "api", path], environment)
        if reread.returncode != 0 and "HTTP 404" in reread.stderr:
            print(f"the branch {branch} is gone from GitHub")
            return EXIT_MERGED
        if reread.returncode != 0:
            print(f"STOP: merged, but the branch {branch} could not be deleted, and whether it "
                  f"is gone from GitHub could not be read.\n"
                  f"The deletion's error: {gh_error(deletion)}\n"
                  f"The read's error: {gh_error(reread)}\n"
                  f"If it is still there, delete it: {by_hand}\n"
                  f"If that fails, tell the user this message as printed, from its STOP line "
                  f"through this line, and the error the deletion command printed.")
            return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
        print(f"STOP: merged, but the branch {branch} is still on GitHub and could not be "
              f"deleted: {gh_error(deletion)}\n"
              f"Delete it: {by_hand}\n"
              f"If that fails, tell the user this message as printed, from its STOP line, which "
              f"quotes gh's error, through this line, and the error the deletion command printed.")
        return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
    print(f"deleted the branch {branch}, which the merge command left on GitHub")
    return EXIT_MERGED


def review_worktrees_remove(arguments):
    """Remove the pull request's review worktrees; return an exit code."""
    checkout = arguments.review_tools_worktree_at_main
    exit_code = EXIT_MERGED
    for worktree in (common.pull_request_head_worktree(arguments, arguments.pull_request),
                     common.pull_request_merged_worktree(arguments, arguments.pull_request)):
        if not worktree.exists():
            continue
        removal = subprocess.run(
            ["git", "-C", str(checkout), "worktree", "remove", "--force", str(worktree)],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
            env=common.run_all_test_suites.environment_without_git_redirecting_variables())
        if removal.returncode != 0:
            print(f"STOP: merged, but the review worktree {worktree} was not removed: git "
                  f"worktree remove exited {removal.returncode}: {git_error(removal)}\n"
                  f"If git names a cause you can fix, fix it and remove the worktree: "
                  f"git -C {checkout} worktree remove --force {worktree}\n"
                  f"Otherwise, tell the user this message as printed, from its STOP line, which "
                  f"quotes git's error, through this line.")
            exit_code = EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
            continue
        print(f"removed the review worktree {worktree}")
    return exit_code


def head_test_run_passed_merged_commit(arguments):
    """Return (the pr<n>-merged commit of the newest passing head test run record, None),
    or (None, why no record gave one)."""
    kind = (common.pull_request_head_test_run_log_store_root_directory(arguments, arguments.pull_request)
            / head_test_run.PULL_REQUEST_HEAD_TEST_RUNS_KIND_DIRECTORY_NAME)
    newest = None
    for test_log in sorted(kind.glob("*/*.txt")):
        commit = test_log.stem
        try:
            started, record = (
                head_test_run.pull_request_head_test_run_test_log_split_into_records(
                    test_log.read_text(encoding="utf-8"))[-1])
        except (OSError, UnicodeDecodeError,
                head_test_run.PullRequestHeadTestRunTestLogNotWholeRecordsError) as error:
            print(f"the head test run record {test_log} could not be read, so it is not "
                  f"used: {error}\n"
                  f"Nothing to do: without it the test run selects more suites, never fewer.")
            continue
        if not head_test_run.pull_request_head_test_run_record_passed_on_commit_check(
                record, commit):
            continue
        if newest is None or started > newest[0]:
            newest = (started, commit)
    if newest is None:
        return None, f"no readable head test run record under {kind} passed"
    return newest[1], None


def recordings_matching_the_merge_commit_adopted(worktree, source, which_source, into,
                                                  without_them):
    """Adopt into into the recordings under source that match worktree, at the merge commit;
    print what happened and return False when adoption failed. without_them says what runs
    do while into lacks them."""
    runner = common.run_all_test_suites
    try:
        adopted = runner.adopt_passing_recordings_that_match_the_checkout(worktree, into, [source])
    except (runner.CouldNotRun, OSError) as error:
        # A refusal's lines after its first tell the agent to rerun the runner, which is not
        # what failed here; the lines below say what to do instead.
        what_failed = str(error).partition("\n")[0]
        print(f"STOP: merged, but the recordings in {source}, {which_source}, were not adopted "
              f"into {into}: {what_failed}\n"
              f"{without_them} Nothing else waits on this adoption: the program goes on and "
              f"exits 3, and the next merge adopts its own recordings.\n"
              f"If the error names a cause you can fix, fix it; nothing needs to be run again. "
              f"Otherwise, tell the user this message as printed, from its STOP line, which "
              f"quotes the error, through this line.")
        return False
    print(f"adopted {len(adopted)} recordings into {into} from {source}, {which_source}; a "
          f"recording is adopted only when its run passed and it matches the merge commit")
    return True


def merged_branch_last_commit_author_name_read(worktree, merge_commit, environment):
    """The author name of the merged branch's last commit, or None when git cannot read it."""
    author = subprocess.run(
        ["git", "-C", str(worktree), "log", "-1", "--format=%an", f"{merge_commit}^2"],
        capture_output=True, text=True, env=environment, stdin=subprocess.DEVNULL)
    return author.stdout.strip() or None if author.returncode == 0 else None


def test_named(suite, test):
    """A failed test as a reader sees it; a suite with no case lines is its own one test."""
    return suite if test == suite else f"{suite}: {test}"


def repair_task_opened(arguments, merge_commit, seat, failed_tests):
    """Open one repair task on seat's list for {suite: {test: log}}; return (seat, id, why none,
    the writer's error when it raised after writing the task, else None)."""
    task_list = Path.home() / ".claude" / "tasks" / f"nedsnodes-{seat}-tasks"
    if not seat or not task_list.is_dir() or not (Path.home() / "agents" / seat).is_dir():
        return None, None, (f"the merged branch's author, {seat or 'unknown'}, has no task "
                            f"list or no checkout on this machine"), None
    named = " ".join(sorted(failed_tests))
    logs = "\n".join(f"- {test_named(suite, test)}: {log}"
                     for suite, tests in sorted(failed_tests.items())
                     for test, log in sorted(tests.items()))
    count = sum(len(tests) for tests in failed_tests.values())
    description = (
        f"The after-merge test run of main at {merge_commit} failed, after pull request "
        f"{arguments.pull_request} merged. Merges go on while main fails, so this needs a fix "
        f"on main.\n\nFailed tests and their logs:\n{logs}\n\n"
        f"Reproduce in a detached worktree at origin/main: python3 scripts/run-all-test-suites.py "
        f"--only-suites-named {named}\n"
        f"Open a pull request that fixes the cause. Complete this task once it merges; the next "
        f"after-merge test run then takes each passing test off the record that "
        f"scripts/merge-gate.sh shows.")
    subject = f"Main fails after pull request {arguments.pull_request}: fix {count} failed test(s)"
    try:
        task_id = task_write.agent_seat_task_list_new_pending_task_write(
            task_list, subject, description)
    except task_write.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError as error:
        # The task stands on the list, so the record names it.
        return seat, error.task_id, None, (task_list, error)
    except OSError as error:
        return None, None, f"the repair task could not be written to {task_list}: {error}", None
    return seat, task_id, None, None


def repair_task_no_longer_open(seat, task_id):
    """True when the task is completed or gone; an unreadable task file counts as gone, because
    a second repair task costs less than a failing test nobody is assigned."""
    task_file = Path.home() / ".claude" / "tasks" / f"nedsnodes-{seat}-tasks" / f"{task_id}.json"
    try:
        return json.loads(task_file.read_text(encoding="utf-8")).get("status") == "completed"
    except (OSError, ValueError, AttributeError):
        return True


def test_skipped(test, verdict):
    """Whether a SKIP line of the suite names test; its text is the name, then ": " and why."""
    return any(text == test or text.startswith(test + ": ") for text in verdict["skipped"])


TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE = (
    "Tell the pull request's author, and the user, this message as printed, from its "
    "STOP line through this line, with the FAIL and NOT RUN suite lines printed above "
    "it, if any.")


def failed_suites_kept_in_view(arguments, merge_commit, worktree, log_dir, environment, lines):
    """Update the failed suites record from this run and a rerun of the suites it left out.

    Return {"complete": whether every step worked and every suite that gave a verdict ran to the
    end, "new_tests": the {suite: {test: log}} this merge newly failed, "seat" and "task_id" of
    their repair task, the task_id None when none was opened, "why_none", and "record_empty":
    whether the record holds no test once this run has updated it}. Each step that did not work
    prints its own STOP line."""
    runner = common.run_all_test_suites
    kept = {"complete": True, "new_tests": {}, "seat": None, "task_id": None, "why_none": None,
            "record_empty": True}
    tell_the_user = (
        "The merge is done and later merges are not held up, but merge-gate.sh may not show "
        "tests failing on main until the record works.\n"
        "If the error names a cause you can fix, fix it; the next after-merge test run then "
        "records its own failures. This test run's failed suites, listed above, are not on the "
        "record, so send them to the pull request's author.\n"
        "Otherwise tell the user: \"The record of test suites failing on main could not be "
        "updated on ned-box, so the merge gate may not show them. Merges go on.\", followed by "
        "the error. If you are a subagent, tell the agent that dispatched you instead.")
    try:
        recorded = failed_suites_record.failed_after_merge_test_suites_on_main_record_read()
    except failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable as error:
        print(f"STOP: merged, but the failed suites record was not updated: {error}\n"
              f"{tell_the_user}")
        kept["complete"] = False
        return kept
    if not recorded and not any(line.startswith(runner.FAILED_SUITE_LINE_PREFIX)
                                for line in lines):
        return kept

    verdicts, junit_error = runner.run_verdicts_by_suite(lines, log_dir / runner.JUNIT_XML_FILE_NAME)
    if junit_error:
        print(f"STOP: merged, but this test run's failed tests could not be named: {junit_error}\n"
              f"{tell_the_user}")
        kept["complete"] = False
    still_to_run = sorted(set(recorded) - set(verdicts))
    gone = set()
    if still_to_run:
        listed = subprocess.run(["git", "-C", str(worktree), "ls-files", "--", *still_to_run],
                                capture_output=True, text=True, env=environment,
                                stdin=subprocess.DEVNULL)
        if listed.returncode != 0:
            print(f"STOP: merged, but the recorded failed suites were not run again: git "
                  f"ls-files failed: {git_error(listed)}\n{tell_the_user}")
            kept["complete"] = False
            still_to_run = []
        else:
            tracked = set(listed.stdout.splitlines())
            gone = set(still_to_run) - tracked
            still_to_run = [suite for suite in still_to_run if suite in tracked]
    if still_to_run:
        print(f"rerunning the {len(still_to_run)} recorded failed suite(s) that this selective "
              f"test run left out", flush=True)
        rerun_log_dir = log_dir.with_name(log_dir.name + "-recorded-failed-suites")
        rerun = subprocess.run(
            [sys.executable, str(worktree / "scripts" / "run-all-test-suites.py"),
             "--only-suites-named", *still_to_run,
             "--leave-recorded-inputs-and-failure-history-unchanged",
             "--log-dir", str(rerun_log_dir)],
            cwd=worktree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env=environment, stdin=subprocess.DEVNULL)
        rerun_lines = rerun.stdout.splitlines()
        rerun_gave_every_verdict = (
            runner.run_all_test_suites_output_parse_whether_failed_suites_were_the_runs_only_problem(
                rerun.returncode, rerun.stdout)
            or (rerun.returncode == 0
                and any(line.startswith(runner.SUMMARY_LINE_PREFIX) for line in rerun_lines)))
        rerun_verdicts, rerun_junit_error = runner.run_verdicts_by_suite(
            rerun_lines, rerun_log_dir / runner.JUNIT_XML_FILE_NAME)
        if not rerun_gave_every_verdict:
            print(f"STOP: merged, but the recorded failed suites could not all be run again: the "
                  f"runner exited {rerun.returncode}. Each suite it gave no verdict stays on the "
                  f"record. Its output was:\n{rerun.stdout.rstrip()}\n{tell_the_user}")
            kept["complete"] = False
        elif rerun_junit_error:
            print(f"STOP: merged, but the rerun's failed tests could not be named: "
                  f"{rerun_junit_error}. They stay on the record.\n{tell_the_user}")
            kept["complete"] = False
        verdicts.update({suite: verdict for suite, verdict in rerun_verdicts.items()
                         if suite in still_to_run})
    for suite, verdict in sorted(verdicts.items()):
        if not verdict["ran_to_the_end"]:
            print(f"STOP: merged, but {suite} did not run to the end: it was killed, passed its "
                  f"time limit, or stopped after a case line with no verdict, so its later cases "
                  f"have none.\n{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
            kept["complete"] = False

    opened_again = []
    could_not_open_again = []
    removed = []
    undecided = {}
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def observed_at(suite, test, fields, strictly_later):
        # A run of an older commit says nothing about a failure a newer run observed.
        last = fields["last_failed_commit"]
        if strictly_later and last == merge_commit:
            return False
        ancestor = subprocess.run(
            ["git", "-C", str(worktree), "merge-base", "--is-ancestor", last, merge_commit],
            capture_output=True, text=True, env=environment, stdin=subprocess.DEVNULL)
        if ancestor.returncode not in (0, 1):
            undecided.setdefault(test_named(suite, test), []).append(
                f"git could not say whether the commit it last failed at, {last}, is an ancestor "
                f"of the merge commit, {merge_commit}: {git_error(ancestor)}")
        return ancestor.returncode == 0

    def earlier_than_earliest_failed(suite, test, fields):
        # Runs can finish out of order, so a run of an older commit may find a failure that a
        # newer commit's run recorded first.
        earliest = fields["earliest_failed_commit"]
        if earliest == merge_commit:
            return False
        ancestor = subprocess.run(
            ["git", "-C", str(worktree), "merge-base", "--is-ancestor", merge_commit, earliest],
            capture_output=True, text=True, env=environment, stdin=subprocess.DEVNULL)
        if ancestor.returncode not in (0, 1):
            undecided.setdefault(test_named(suite, test), []).append(
                f"git could not say whether the merge commit, {merge_commit}, is an ancestor of the "
                f"earliest commit it is known to fail at, {earliest}: {git_error(ancestor)}")
        return ancestor.returncode == 0

    def why_it_leaves(suite, test, fields):
        if suite in gone:
            return "git no longer lists its suite" if observed_at(suite, test, fields, False) else None
        verdict = verdicts.get(suite)
        if verdict is None:
            return None
        if test in verdict["passed"]:
            return "it passed" if observed_at(suite, test, fields, False) else None
        if test in verdict["failed"]:
            if observed_at(suite, test, fields, True):
                fields["last_failed_commit"] = merge_commit
            elif earlier_than_earliest_failed(suite, test, fields):
                fields["earliest_failed_commit"] = merge_commit
            return None
        if test_skipped(test, verdict) or not verdict["ran_to_the_end"]:
            return None
        # A failed suite may have stopped before this case, by a crash at import, a shell suite's
        # set -e or a sys.exit(1), and the runner still counts it as run to the end so that a
        # suite that only ever reports by its exit code gets no STOP. Only a suite that failed
        # nothing shows it reached every case.
        if verdict["failed"]:
            return None
        if not observed_at(suite, test, fields, True):
            return None
        # One SKIP line can stand for a group of cases, so a test it covered looks unreported.
        skips = "; ".join(verdict["skipped"])
        return ("its suite ran to the end and reported nothing for it" + (
            f", but the suite printed SKIP lines naming other cases ({skips}); if one of them "
            f"covers this test, the test was not run" if skips else ""))

    to_open = {"new_tests": {}, "again": {}}
    # What the first save left on each test whose repair task opens after it; the second save
    # names the task only on an entry still holding that, since another run may have changed it.
    left_by_first_save = {}
    closed_task_of_test = {}

    def change(suites):
        for suite in list(suites):
            tests = suites[suite]["failed_tests"]
            for test, fields in list(tests.items()):
                why = why_it_leaves(suite, test, fields)
                if why:
                    del tests[test]
                    removed.append((suite, test, why))
            if not tests:
                del suites[suite]

        new_tests, to_open_again = {}, {}
        for suite, verdict in verdicts.items():
            on_record = suites.get(suite, {}).get("failed_tests", {})
            for test, log in verdict["failed"].items():
                fields = on_record.get(test)
                if fields is None:
                    new_tests.setdefault(suite, {})[test] = log
                elif (fields["repair_task_id"] is not None and repair_task_no_longer_open(
                        fields["repair_task_agent_seat"], fields["repair_task_id"])):
                    to_open_again.setdefault(fields["repair_task_agent_seat"], {}).setdefault(
                        suite, {})[test] = log
                    closed_task_of_test[(suite, test)] = (fields["repair_task_agent_seat"],
                                                          fields["repair_task_id"])
                    # As for a new test: if the second save fails, the closed task's id must
                    # not stay, or the next merge opens a second task beside this one.
                    fields["repair_task_agent_seat"] = fields["repair_task_id"] = None
                    left_by_first_save[(suite, test)] = (fields["commit"], fields["failed_at"])

        # Repair tasks open only once the record is saved, so a failed write cannot leave a
        # task whose tests the next merge, finding them unrecorded, gives a second task.
        for suite, tests in new_tests.items():
            on_record = suites.setdefault(suite, {"failed_tests": {}})["failed_tests"]
            for test, log in tests.items():
                on_record[test] = {"commit": merge_commit, "earliest_failed_commit": merge_commit,
                                   "last_failed_commit": merge_commit,
                                   "pull_request": arguments.pull_request, "log": log,
                                   "failed_at": now, "repair_task_agent_seat": None,
                                   "repair_task_id": None}
                left_by_first_save[(suite, test)] = (merge_commit, now)
        to_open.update(new_tests=new_tests, again=to_open_again)

    try:
        left = failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock(change)
    except failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable as error:
        print(f"STOP: merged, but the failed suites record was not updated: {error}\n"
              f"{tell_the_user}")
        kept.update(complete=False, new_tests=to_open["new_tests"],
                    why_none="the failed suites record could not be written")
        return kept

    task_of_test = {}
    writer_failed_after_writing = []
    for seat, tests_of_seat in sorted(to_open["again"].items()):
        _, task_id, why_none, writer_error = repair_task_opened(arguments, merge_commit, seat,
                                                                tests_of_seat)
        if writer_error:
            writer_failed_after_writing.append((seat, task_id, writer_error))
        if task_id is None:
            could_not_open_again.append((seat, tests_of_seat, why_none))
            task_of_test.update({(suite, test): closed_task_of_test[(suite, test)]
                                 for suite, tests in tests_of_seat.items() for test in tests})
            continue
        opened_again.append((seat, task_id, tests_of_seat))
        task_of_test.update({(suite, test): (seat, task_id)
                             for suite, tests in tests_of_seat.items() for test in tests})
    if to_open["new_tests"]:
        author = merged_branch_last_commit_author_name_read(worktree, merge_commit, environment)
        seat, task_id, why_none, writer_error = repair_task_opened(
            arguments, merge_commit, author, to_open["new_tests"])
        if writer_error:
            writer_failed_after_writing.append((seat, task_id, writer_error))
        kept.update(new_tests=to_open["new_tests"], seat=seat, task_id=task_id,
                    why_none=why_none)
        if task_id is not None:
            task_of_test.update({(suite, test): (seat, task_id)
                                 for suite, tests in to_open["new_tests"].items()
                                 for test in tests})

    changed_since_first_save = {}
    named_by_second_save = set()

    def tasks_named(suites):
        changed_since_first_save.clear()
        named_by_second_save.clear()
        for (suite, test), (seat, task_id) in task_of_test.items():
            fields = suites.get(suite, {}).get("failed_tests", {}).get(test)
            if fields is None:
                changed_since_first_save[(suite, test)] = (seat, task_id, "took {} off the failed suites record")
            elif (fields["repair_task_id"] is not None
                  or (fields["commit"], fields["failed_at"]) != left_by_first_save[(suite, test)]):
                changed_since_first_save[(suite, test)] = (
                    seat, task_id,
                    "recorded {} anew on the failed suites record, or named another repair task on its entry")
            else:
                fields["repair_task_agent_seat"], fields["repair_task_id"] = seat, task_id
                named_by_second_save.add((seat, task_id))

    if task_of_test:
        try:
            left = failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock(
                tasks_named)
        except failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable as error:
            # The first save cleared each closed task's id, so no later merge sees one to reopen.
            names = "; ".join(f"{test_named(suite, test)} (task #{task_id} on {seat}'s task list)"
                              for (suite, test), (seat, task_id) in sorted(task_of_test.items()))
            print(f"STOP: merged, but the second save of the failed suites record failed: "
                  f"{error}\n"
                  f"So the record does not name the repair tasks just opened, and merge-gate.sh "
                  f"shows those tests with no repair task. The record now holds no repair task for these tests, and no later merge "
                  f"opens one for them, because a merge opens a repair task only for a test new "
                  f"to the record or one whose recorded task is closed: {names}.\n{tell_the_user}")
            kept["complete"] = False
            # The writer runs change() before it writes, so these name what was never saved.
            changed_since_first_save.clear()
            named_by_second_save.clear()
    for (suite, test), (seat, task_id, how) in sorted(changed_since_first_save.items()):
        if closed_task_of_test.get((suite, test)) == (seat, task_id):
            continue
        named = test_named(suite, test)
        if (seat, task_id) in named_by_second_save:
            # The task still covers the record's other tests, so nothing needs doing.
            print(f"Another merge's test run {how.format(named)} after this run saved the "
                  f"record, so the record does not tie {named} to repair task "
                  f"#{task_id} on {seat}'s task list. Task #{task_id} stays open, because the "
                  f"record ties it to other tests.")
            continue
        print(f"STOP: merged, but another merge's test run {how.format(named)} after this run "
              f"saved the record. So repair task #{task_id} on {seat}'s task list, "
              f"which this run opened for {named}, is tied to no test on the record and is not "
              f"needed.\n"
              f"Complete task #{task_id} on {seat}'s task list, with a note that another merge's "
              f"test run {how.format(named)}. If you are a subagent, tell the agent that "
              f"dispatched you instead.")
        kept["complete"] = False
    for seat, task_id, (task_list, error) in writer_failed_after_writing:
        on_record = ("The failed suites record names it."
                     if (seat, task_id) in named_by_second_save else
                     "The failed suites record does not name it; the lines above say why and "
                     "what to do about it.")
        print(f"STOP: merged, but the task writer wrote repair task #{task_id} to {task_list} "
              f"and then failed: {error}. Task #{task_id} stands on {seat}'s task list. "
              f"{on_record}\n"
              f"If the error names a cause you can fix, such as a full disk, fix it; the task "
              f"writer need not be run again. Otherwise tell the user this message as printed, "
              f"from its STOP line through this line. If you are a subagent, tell the agent that "
              f"dispatched you instead.")
        kept["complete"] = False
    for name, what_git_could_not_say in sorted(undecided.items()):
        print(f"STOP: merged, but {name} stays on the failed suites record: "
              f"{'; '.join(what_git_could_not_say)}\n{tell_the_user}")
        kept["complete"] = False
    for suite, test, why in sorted(removed):
        print(f"{test_named(suite, test)} left the failed suites record: {why}")
    for seat, task_id, tests_of_seat in opened_again:
        names = ", ".join(test_named(suite, test) for suite, tests in sorted(tests_of_seat.items())
                          for test in sorted(tests))
        print(f"opened repair task #{task_id} on {seat}'s task list, because its earlier repair "
              f"task is closed and these still fail: {names}")
    for seat, tests_of_seat, why_none in could_not_open_again:
        names = ", ".join(test_named(suite, test) for suite, tests in sorted(tests_of_seat.items())
                          for test in sorted(tests))
        print(f"STOP: merged, but {names} still fail(s), the repair task on {seat}'s task list is "
              f"closed, and no new one could be opened: {why_none}.\n"
              f"Ask the user: \"Main still fails {names}, and no new repair task could go to "
              f"{seat}. I recommend that merge-lane-2 fixes it. Should it?\" If the user says "
              f"yes, merge-lane-2 opens a pull request that fixes it; otherwise do what the user "
              f"says. Merges go on meanwhile. If you are a subagent, ask the agent that "
              f"dispatched you instead.")
        kept["complete"] = False
    kept["record_empty"] = not left
    notice = failed_suites_record.merge_gate_notice(left)
    if notice:
        print(notice)
    return kept


def failed_tests_main_does_not_fail_named(arguments, base_branch, merge_commit, worktree,
                                          environment, log_dir, lines):
    """For a merge into base_branch, not main: name this run's failed tests that are not main's,
    and leave the failed suites record as it was.

    Return a dict of the form failed_suites_kept_in_view returns, with no repair task: the
    record and its repair tasks cover main alone. A failed test is main's when the record holds
    it and merge_commit descends from the earliest main commit known to fail it; a branch cut
    before that commit fails the test for a reason of its own. Each step that did not work
    prints its own STOP line."""
    runner = common.run_all_test_suites
    path = failed_suites_record.failed_suites_record_file()

    held_by_commit = {}

    # Asked once per commit, so that one git fault prints one STOP, not one per test.
    def branch_holds_mains_first_failing_commit(suite, test, first_failed):
        if first_failed in held_by_commit:
            return held_by_commit[first_failed]
        # Walked from first_failed, not from origin/main, which may hold the merge commit itself
        # by the time a reader acts on the STOP; along first parents only, so the commit named is
        # one main's tip once was, not a topic commit main took in through a merge. ^{commit}
        # makes git refuse a blob or tree, of which rev-list would list nothing, as if held.
        ancestor = subprocess.run(
            ["git", "-C", str(worktree), "rev-list", "--first-parent", "--parents",
             f"{first_failed}^{{commit}}", f"^{merge_commit}"],
            capture_output=True, text=True, env=environment, stdin=subprocess.DEVNULL)
        if ancestor.returncode != 0:
            print(f"STOP: pull request {arguments.pull_request} merged into {base_branch!r}, but "
                  f"git could not say whether {base_branch!r} holds {first_failed[:12]}, the "
                  f"earliest main commit known to fail {test_named(suite, test)}, so this "
                  f"program counts the failure of every test first failed there as "
                  f"{base_branch!r}'s own, not main's; the STOP this program prints last lists "
                  f"those failures among the ones that are not main's. `git rev-list "
                  f"--first-parent --parents {first_failed}^{{commit}} ^{merge_commit}`, where "
                  f"{merge_commit[:12]} is the merge commit on {base_branch!r}, said: "
                  f"{git_error(ancestor)}\n"
                  f"{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
            kept["complete"] = False
            held_by_commit[first_failed] = False
            return False
        # Each line is a commit merge_commit lacks, then its first parent; none means it holds
        # first_failed, and the last line's parent is where the branch left main's history.
        lacked = ancestor.stdout.split("\n")[-2].split() if ancestor.stdout.strip() else []
        held_by_commit[first_failed] = not lacked
        if len(lacked) > 1:
            left_main_at[first_failed] = lacked[1]
        return held_by_commit[first_failed]

    left_main_at = {}

    kept = {"complete": True, "new_tests": {}, "seat": None, "task_id": None,
            "why_none": (f"pull request {arguments.pull_request} merged into {base_branch!r}, "
                         f"not main, and this program opens a repair task, a task on the task "
                         f"list of the author of the merge that broke a test, only for a test "
                         f"that fails on main"),
            "record_empty": True,
            "recorded_tests_first_failed_at_a_commit_the_branch_lacks": []}
    print(f"the failed suites record, {path}, was left as it was: pull request "
          f"{arguments.pull_request} merged into {base_branch!r}, not main, and the failed "
          f"suites record holds main's failures alone. A failed test of this run is main's "
          f"failure when the failed suites record holds it and {base_branch!r} holds the "
          f"earliest main commit known to fail it; the last line this program prints says whether any "
          f"failed test needs action.")
    if not any(line.startswith(runner.FAILED_SUITE_LINE_PREFIX) for line in lines):
        return kept
    verdicts, junit_error = runner.run_verdicts_by_suite(lines, log_dir / runner.JUNIT_XML_FILE_NAME)
    if junit_error:
        print(f"STOP: merged into {base_branch!r}, but this test run's failed tests could not "
              f"be named: {junit_error}\n{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
        kept["complete"] = False
        return kept
    try:
        recorded = failed_suites_record.failed_after_merge_test_suites_on_main_record_read()
    except failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable as error:
        print(f"STOP: merged into {base_branch!r}, but {path} could not be read, so every "
              f"failed test of this run is taken as failing on {base_branch!r} alone: {error}\n"
              f"{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
        kept["complete"] = False
        recorded = {}
    for suite, verdict in sorted(verdicts.items()):
        if not verdict["ran_to_the_end"]:
            print(f"STOP: merged into {base_branch!r}, but {suite} did not run to the end: it "
                  f"was killed, passed its time limit, or stopped after a case line with no "
                  f"verdict, so its later cases have none.\n"
                  f"{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
            kept["complete"] = False
        on_record = recorded.get(suite, {}).get("failed_tests", {})
        for test, log in verdict["failed"].items():
            if test in on_record and branch_holds_mains_first_failing_commit(
                    suite, test, on_record[test]["earliest_failed_commit"]):
                continue
            kept["new_tests"].setdefault(suite, {})[test] = log
            if test in on_record and on_record[test]["earliest_failed_commit"] in left_main_at:
                first_failed = on_record[test]["earliest_failed_commit"]
                kept["recorded_tests_first_failed_at_a_commit_the_branch_lacks"].append(
                    (suite, test, first_failed, left_main_at[first_failed]))
    kept["record_path"] = path
    return kept


def after_merge_test_run_closing_message_printed_returning_whether_stop(arguments, merge_commit, run_exit_code, summaries,
                                 failed_suites_were_the_only_problem, kept, every_step_complete,
                                 by_hand, base_branch):
    """Print the after-merge test run's closing message; return whether it is a STOP."""
    runner = common.run_all_test_suites
    tested = "main" if base_branch == "main" else repr(base_branch)
    new_tests = kept["new_tests"]
    if new_tests and base_branch != "main":
        print(f"STOP: merged, but the test run of {tested} at {merge_commit} exited "
              f"{run_exit_code} and failed tests that are not main's failures, as the lines "
              f"above say, so they fail on {tested} for a reason of its own; the failed suites "
              f"are listed above, each with its log.\n"
              f"No repair task was opened: {kept['why_none']}. The pull request's author fixes "
              f"these tests on {tested} before it merges into main.")
        # When two runs on main overlap, an older main commit's run that fails the test too may
        # not have finished yet, so the branch may hold main's failure after all.
        for suite, test, commit, left_main in kept.get(
                "recorded_tests_first_failed_at_a_commit_the_branch_lacks", []):
            print(f"{test_named(suite, test)} is on the failed suites record, "
                  f"{kept.get('record_path')}, which keeps the earliest main commit known to "
                  f"fail it, {commit}. {tested} does not hold that commit, so this program "
                  f"counts the failure as {tested}'s own. It may still be main's: when two of "
                  f"main's after-merge test runs overlap, the run of an earlier commit that "
                  f"fails it too may not have finished yet.\n"
                  f"Before the author fixes it, run {suite} in a worktree at {left_main}, "
                  f"the commit where {tested} left main's history before {commit[:12]}.\n"
                  f"If {test_named(suite, test)} fails there too, the failure is main's: say "
                  f"so when you tell the author and the user, and nothing on {tested} needs "
                  f"fixing for it.\n"
                  f"If that test passes there, {tested} broke it: the author fixes it on "
                  f"{tested}.\n"
                  f"If {suite} is not in that commit"
                  + (f", or does not run {test_named(suite, test)} there"
                     if test_named(suite, test) != suite else "")
                  + f", main gained it after {tested} left, so "
                  f"this check cannot say whose failure it is: say so when you tell the author "
                  f"and the user.")
        print(TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE)
        return True
    if new_tests:
        if run_exit_code == 0:
            print(f"STOP: merged, and the test run of main at {merge_commit} passed, but the "
                  f"rerun of the recorded failed suites failed tests not on the record; they are "
                  f"listed above.")
        else:
            print(f"STOP: merged, but the test run of main at {merge_commit} exited "
                  f"{run_exit_code} and failed tests not on the failed suites record; the failed "
                  f"suites are listed above, each with its log.")
        if kept["task_id"] is not None and every_step_complete:
            print(f"Repair task #{kept['task_id']} is on {kept['seat']}'s task list, so nothing "
                  f"needs sending. Go on with the next merge.")
        elif kept["task_id"] is not None:
            print(f"Repair task #{kept['task_id']} on {kept['seat']}'s task list covers only the "
                  f"newly failed tests; the rest of this test run has no verdict, or a step after "
                  f"the merge did not work, as the lines above say.\n"
                  f"{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
        else:
            tests_named = ", ".join(test_named(suite, test)
                                    for suite, tests in sorted(new_tests.items())
                                    for test in sorted(tests))
            if not every_step_complete:
                print(TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE)
            print(f"No repair task was opened: {kept['why_none']}. Nobody is assigned to fix main.\n"
                  f"Ask the user: \"Main fails {tests_named} after pull request "
                  f"{arguments.pull_request}, and no repair task could go to its author. I "
                  f"recommend that merge-lane-2 fixes it. Should it?\" If the user says yes, "
                  f"merge-lane-2 opens a pull request that fixes it; otherwise do what the user "
                  f"says. Merges go on meanwhile. If you are a subagent, ask the agent that "
                  f"dispatched you instead.")
        return True
    if failed_suites_were_the_only_problem and every_step_complete:
        print(f"the test run of {tested} at {merge_commit} failed only tests already on the "
              f"failed suites record. The merge into main that first failed each one opened its "
              f"repair task or said to ask the user, so nothing is needed for them here. Go on "
              f"with the next merge, if there is one.")
        return False
    if run_exit_code != 0:
        print(f"STOP: merged, but the test run of {tested} at {merge_commit} exited "
              f"{run_exit_code}, so {tested} may be broken; the failed suites, if any, are "
              f"listed above, each with its log.\n{TELL_AUTHOR_AND_USER_THE_STOP_MESSAGE}")
        return True
    if not summaries:
        print(f"STOP: merged, but the test run of {tested} at {merge_commit} exited 0 and "
              f"printed no {runner.SUMMARY_LINE_PREFIX} line, so it gave no verdict on {tested}.\n"
              f"In a detached worktree at {merge_commit}, run: {by_hand}\n"
              f"If that run also prints no {runner.SUMMARY_LINE_PREFIX} line, tell the user "
              f"this message.")
        return True
    return not every_step_complete


def after_merge_test_run_suite_selection_main_commit_file():
    # Read at each call, because a test points HOME at a scratch directory after this loads.
    return (Path.home() / ".local" / "state" / "nedsnodes"
            / "merge-lane-after-merge-test-run-suite-selection-main-commit.txt")


AFTER_MERGE_TEST_RUN_SUITE_SELECTION_MAIN_COMMIT_FORMER_FILE_NAME = (
    "newest-main-commit-whose-after-merge-test-run-left-no-test-failing.txt")


def after_merge_test_run_suite_selection_main_commit_former_file_renamed():
    """Rename the record's file from its former name when only that file is there; print what
    was done or what failed."""
    path = after_merge_test_run_suite_selection_main_commit_file()
    former = path.with_name(AFTER_MERGE_TEST_RUN_SUITE_SELECTION_MAIN_COMMIT_FORMER_FILE_NAME)
    if os.path.lexists(path) or not os.path.lexists(former):
        return
    try:
        os.replace(former, path)
    except OSError as error:
        print(f"{former} was not renamed to {path}: {error}. Nothing to do: this after-merge "
              f"test run compares as though no suite selection main commit were recorded, and the "
              f"program then records its merge commit in {path} as usual.")
        return
    print(f"renamed {former} to {path}")


def after_merge_test_run_suite_selection_main_commit_read(git, merge_commit):
    """Return (the recorded commit, None) when it is an ancestor of merge_commit, or (None, why
    it is not used)."""
    path = after_merge_test_run_suite_selection_main_commit_file()
    try:
        commit = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None, f"{path} does not exist"
    except (OSError, UnicodeDecodeError) as error:
        return None, (f"{path} could not be read: {error}. The next merge the program exits "
                      f"0 after replaces it")
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        return None, (f"{path} does not hold one commit hash of 40 characters. The next merge "
                      f"the program exits 0 after replaces it")
    ancestor = git("merge-base", "--is-ancestor", commit, merge_commit)
    if ancestor.returncode == 1:
        return None, f"{commit[:12]}, which {path} names, is not an ancestor of {merge_commit[:12]}"
    if ancestor.returncode != 0:
        return None, (f"git could not say whether {commit[:12]}, which {path} names, is an "
                      f"ancestor of {merge_commit[:12]}: {git_error(ancestor)}")
    return commit, None


def after_merge_test_run_suite_selection_main_commit_file_contents_described(path):
    """Say what the record at path holds after a failed write, and which commit the next
    after-merge test run compares with because of it."""
    no_record = ("so the next after-merge test run compares with its pull request's head commit, "
                 "or the commit its head test run passed on, and runs more suites than it needs "
                 "until a merge records its commit there.")
    try:
        commit = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return f"{path} does not exist, {no_record}"
    except (OSError, UnicodeDecodeError) as error:
        return f"{path} could not be read back ({error}), {no_record}"
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        return f"{path} now holds {commit[:60]!r}, which is not one commit hash, {no_record}"
    return (f"{path} still holds {commit[:12]}, the commit it held before, so the next "
            f"after-merge test run compares with that older commit, when it is an ancestor of "
            f"the merge, and runs more suites than it needs until a merge records its commit "
            f"there.")


def after_merge_test_run_suite_selection_main_commit_written(merge_commit, git):
    """Record merge_commit as the suite selection main commit, unless the record already names
    merge_commit or a commit descending from it; print what happened and return False when it
    could not be written."""
    path = after_merge_test_run_suite_selection_main_commit_file()
    # Written beside the record and renamed over it, so that a write failing part way, as on a
    # full disk, leaves the record as it was instead of truncated.
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Two after-merge test runs can finish at once; the lock keeps one from reading the
        # record before the other's write and then moving it back.
        with open(path.with_name(path.name + ".lock"), "a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                held = path.read_text(encoding="utf-8").strip()
            except (FileNotFoundError, UnicodeDecodeError, IsADirectoryError):
                held = ""
            # Only "merge_commit is an ancestor of the held commit" keeps the record: an
            # unrelated or unreadable commit is never used, and moving the record back only
            # makes the next run select more suites.
            ancestor = None
            if len(held) == 40 and all(character in "0123456789abcdef" for character in held):
                ancestor = git("merge-base", "--is-ancestor", merge_commit, held)
            if ancestor is not None and ancestor.returncode not in (0, 1):
                print(f"git could not say whether {merge_commit[:12]} is an ancestor of "
                      f"{held[:12]}, which {path} names: {git_error(ancestor)}. The program "
                      f"replaces the record with {merge_commit[:12]}; if {held[:12]} was a later "
                      f"commit of main, the next after-merge test run compares with the older "
                      f"{merge_commit[:12]} and runs more suites than it needs.")
            if ancestor is not None and ancestor.returncode == 0:
                print(f"the merge commit {merge_commit[:12]} was not recorded in {path}: it "
                      f"names {held[:12]}, which is {merge_commit[:12]} or a later commit of "
                      f"main whose after-merge test run finished first, and the suite selection main commit "
                      f"moves only forward. Nothing to do.")
                return True
            temporary.write_text(merge_commit + "\n", encoding="utf-8")
            os.replace(temporary, path)
    except OSError as error:
        left_behind = ""
        try:
            temporary.unlink(missing_ok=True)
        except OSError as cleanup_error:
            left_behind = (f"The temporary file {temporary} could not be removed either: "
                           f"{cleanup_error}. Nothing reads the temporary file as the record, so "
                           f"it does no harm. Once the error's cause is fixed, delete the "
                           f"temporary file: rm {shlex.quote(str(temporary))}\n")
        print(f"STOP: merged, and nothing in main's test run stops the program exiting 0, but {merge_commit[:12]} "
              f"was not recorded in {path}: {error}\n"
              f"{left_behind}"
              f"{after_merge_test_run_suite_selection_main_commit_file_contents_described(path)} "
              f"Nothing else waits on this record: the program exits 3.\n"
              f"If the error names a cause you can fix, such as a permission on a directory, fix "
              f"that cause only: do not write {path} by hand, and nothing needs to be run again, "
              f"because the next merge the program exits 0 after writes it. "
              f"Otherwise, tell the user this message as printed, from its STOP line, which "
              f"quotes the error, through this line.")
        return False
    print(f"recorded the merge commit {merge_commit[:12]} in {path}, so the next after-merge test run selects the "
          f"suites whose recorded inputs changed since it")
    return True


# Only a test runner with this function compares with every commit given; an older one keeps
# the last --only-suites-whose-recorded-inputs-changed-since alone.
TEST_RUNNER_SOURCE_LINE_WHOSE_PRESENCE_SHOWS_THE_RUNNER_SELECTS_SUITES_SINCE_EVERY_COMMIT_GIVEN = (
    "def suites_selected_since_every_commit(")
EVERY_SUITE_RUNS_ONLY_WHEN_OPTION = (
    "--every-suite-runs-only-when-a-file-that-runs-every-suite-differs-since")
# A test runner without the option, such as one on a branch cut before it, refuses it with exit 2.
TEST_RUNNER_SOURCE_TEXT_WHOSE_PRESENCE_SHOWS_THE_RUNNER_ACCEPTS_THE_EVERY_SUITE_RUNS_ONLY_WHEN_OPTION = (
    f'"{EVERY_SUITE_RUNS_ONLY_WHEN_OPTION}"')


def after_merge_test_run_suite_selection_commits_choose(suite_selection_main_commit, head_tested,
                                                        head_commit):
    """The commits the after-merge test run compares with, first commit first. The first, by
    which alone the suites a head test run leaves out are judged, is the suite selection main commit,
    else the nn-head-commit; head_tested,
    when known, comes second."""
    first = suite_selection_main_commit or head_commit
    return [first] if head_tested is None else [first, head_tested]


def after_merge_test_run_command_build(compared_with, merge_commit_first_parent):
    """The test run's command; merge_commit_first_parent, when not None, is given to
    EVERY_SUITE_RUNS_ONLY_WHEN_OPTION, so only the merged pull request's own change can run every
    suite."""
    return "python3 scripts/run-all-test-suites.py " + " ".join(
        [f"--only-suites-whose-recorded-inputs-changed-since {commit}" for commit in compared_with]
        + ([] if merge_commit_first_parent is None
           else [f"{EVERY_SUITE_RUNS_ONLY_WHEN_OPTION} {merge_commit_first_parent}"]))


def after_merge_test_run_by_hand_command(head_commit, merge_commit_text):
    """Return the command that tests main by hand as the after-merge test run would, before the
    program could check whether the recorded suite selection main commit is an ancestor of the merge
    commit: the command makes that check,
    because a recovery printed before the merge commit is fetched cannot. It never adds the
    commit a head test run passed on, since only the merge-commit worktree shows whether git
    can still read that commit and whether its test runner compares with several commits."""
    first_parent = f"{merge_commit_text}^1"
    without_it = after_merge_test_run_command_build(
        after_merge_test_run_suite_selection_commits_choose(None, None, head_commit),
        first_parent)
    path = after_merge_test_run_suite_selection_main_commit_file()
    try:
        commit = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return without_it
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        return without_it
    with_it = after_merge_test_run_command_build(
        after_merge_test_run_suite_selection_commits_choose(commit, None, head_commit),
        first_parent)
    return (f"if git merge-base --is-ancestor {commit} {merge_commit_text}; then "
            f"{with_it}; else {without_it}; fi")


def merge_lane_after_merge_test_run_flag_arguments_or_empty_if_merge_commit_run_all_test_suites_lacks_the_flag(runner_text):
    """The runner's flag that gives an after-merge test run CPU priority, or nothing when the
    runner predates it.

    A merge into a base branch other than main can carry a runner older than the flag, which
    would refuse it. runner_text is None for a runner that was not a regular file or could not
    be read; it gets nothing, and its run reports why."""
    flag = "--merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight"
    return (flag,) if runner_text is not None and flag in runner_text else ()


def after_merge_test_run(arguments, merge_commit, base_branch, steps_before_the_test_run_done):
    """Run the selective test run in a fresh worktree at merge_commit, the merge into base_branch;
    return an exit code. steps_before_the_test_run_done says whether the steps after the merge
    that ran before it exited 0, since the merge commit is recorded only when the program
    exits 0."""
    after_merge_test_run_suite_selection_main_commit_former_file_renamed()
    checkout = arguments.review_tools_worktree_at_main
    head_tested, why_no_head_test_run = head_test_run_passed_merged_commit(arguments)
    by_hand = after_merge_test_run_by_hand_command(arguments.head_commit,
                                                   merge_commit or "<the merge commit>")
    if not merge_commit:
        print(f"STOP: merged, but the merge commit could not be read, so main was not "
              f"tested.\n"
              f"Read it: gh pr view {arguments.pull_request} --repo {REPOSITORY} "
              f"--json mergeCommit\n"
              f"Then, in a detached worktree at that commit, run, with that commit in place "
              f"of <the merge commit>: {by_hand}")
        return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
    environment = common.run_all_test_suites.environment_without_git_redirecting_variables()

    def git(*git_arguments):
        return subprocess.run(["git", "-C", str(checkout), *git_arguments],
                              capture_output=True, text=True, env=environment,
                              stdin=subprocess.DEVNULL)

    worktree = arguments.merge_lane_review_worktrees_directory / f"pr{arguments.pull_request}-merge-commit-on-main-worktree"
    log_dir = (arguments.merge_lane_worktrees_and_outputs_directory
               / f"pr{arguments.pull_request}-after-merge-test-run-logs-{merge_commit[:12]}")
    next_steps = (f"If git names a cause you can fix, fix it; then, in a detached worktree at "
                  f"{merge_commit}, run: {by_hand}\n"
                  f"Otherwise, tell the user this message as printed, from its STOP line, which "
                  f"quotes git's error, through this line.")
    # Not a fetch of every branch: that updates origin/main, which every agent-seat's
    # checkout of the same clone also fetches into, and git refuses the second of two
    # fetches that update it at once with "incorrect old value provided".
    fetch = git("fetch", "--quiet", "--no-write-fetch-head", "origin", merge_commit)
    if fetch.returncode != 0:
        print(f"STOP: merged, but main was not tested: could not fetch origin in {checkout} "
              f"to get the merge commit {merge_commit}: "
              f"{git_error(fetch)}\n{next_steps}")
        return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE
    add = git("worktree", "add", "--detach", str(worktree), merge_commit)
    if add.returncode != 0:
        print(f"STOP: merged, but main was not tested: git worktree add, run in {checkout}, "
              f"could not make the worktree {worktree} at the merge commit {merge_commit}: "
              f"{git_error(add)}\n{next_steps}")
        return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE

    if head_tested is not None:
        # A test log can outlive the pr<n>-merged commit it names, which git prunes once
        # nothing reaches it, and the runner refuses a commit it cannot read.
        readable = git("cat-file", "-e", f"{head_tested}^{{commit}}")
        if readable.returncode != 0:
            why_no_head_test_run = (f"git cannot read {head_tested[:12]}, the commit the head "
                                    f"test run passed on, in {checkout}: {git_error(readable)}")
            head_tested = None
    suite_selection_main_commit, why_no_suite_selection_main_commit = (
        after_merge_test_run_suite_selection_main_commit_read(git, merge_commit))
    compared_with = after_merge_test_run_suite_selection_commits_choose(
        suite_selection_main_commit, head_tested, arguments.head_commit)
    if suite_selection_main_commit is None:
        print(f"no suite selection main commit is used: "
              f"{why_no_suite_selection_main_commit}.")
    if head_tested is None and suite_selection_main_commit is None:
        print(f"selecting the nn-test-suites whose recorded inputs changed since the head "
              f"commit {arguments.head_commit[:12]}, which selects more suites than "
              f"the merge changed: {why_no_head_test_run}.\n"
              f"Nothing to do: this run still tests every suite the merge could have "
              f"changed.")
    elif head_tested is None:
        print(f"selecting the nn-test-suites whose recorded inputs changed since "
              f"{suite_selection_main_commit[:12]}, the suite selection main commit; not also "
              f"since a commit a head test run passed on, "
              f"because {why_no_head_test_run}")
    elif suite_selection_main_commit is None:
        print(f"selecting the nn-test-suites whose recorded inputs changed both since the head "
              f"commit {arguments.head_commit[:12]}, by which alone the suites a head test run "
              f"leaves out are judged, and since {head_tested[:12]}, the commit the head test "
              f"run passed on: pull request {arguments.pull_request}'s head merged with main as "
              f"main was when that run started")
    else:
        print(f"selecting the nn-test-suites whose recorded inputs changed both since "
              f"{suite_selection_main_commit[:12]}, the suite selection main commit, and since "
              f"{head_tested[:12]}, the commit the head test "
              f"run passed on, so a suite runs only when both comparisons select it")
    worktree_runner = worktree / "scripts" / "run-all-test-suites.py"
    # Only a regular file is read: reading a pipe or a device can block the merge program before
    # the run. A runner that is missing, or not a regular file, is left to the run below, which
    # reports it.
    worktree_runner_text = None
    if worktree_runner.is_file():
        try:
            worktree_runner_text = worktree_runner.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            if len(compared_with) > 1:
                print(f"comparing with {compared_with[0][:12]} alone after all: the test runner "
                      f"at the merge commit, {worktree_runner}, could not be read to see whether "
                      f"it compares with several commits ({error}), and an older one would keep "
                      f"only the last one given, {compared_with[-1][:12]}")
                compared_with = compared_with[:1]
    if (len(compared_with) > 1 and worktree_runner_text is not None
            and TEST_RUNNER_SOURCE_LINE_WHOSE_PRESENCE_SHOWS_THE_RUNNER_SELECTS_SUITES_SINCE_EVERY_COMMIT_GIVEN
            not in worktree_runner_text):
        print(f"comparing with {compared_with[0][:12]} alone after all: the test runner at the "
              f"merge commit predates comparing with several commits, and would keep only the "
              f"last one given, {compared_with[-1][:12]}")
        compared_with = compared_with[:1]
    # The merge is made with gh pr merge --merge, so the first parent is the branch before it.
    first_parent = f"{merge_commit}^1"
    *others, last = [f"a file under {path}" if path.endswith("/") else path
                     for path in common.run_all_test_suites.EVERY_SUITE_RUNS_WHEN_THESE_CHANGE]
    files_that_run_every_suite = f"{', '.join(others)} or {last}" if others else last
    if (worktree_runner_text is not None
            and TEST_RUNNER_SOURCE_TEXT_WHOSE_PRESENCE_SHOWS_THE_RUNNER_ACCEPTS_THE_EVERY_SUITE_RUNS_ONLY_WHEN_OPTION
            not in worktree_runner_text):
        print(f"not giving {EVERY_SUITE_RUNS_ONLY_WHEN_OPTION}: the test runner at the merge "
              f"commit {merge_commit[:12]} predates it, so a change since {compared_with[0][:12]} "
              f"to {files_that_run_every_suite}, another pull request's included, runs every "
              f"nn-test-suite. Nothing to do: this run tests more suites than it needs, never "
              f"fewer")
        first_parent = None
    else:
        print(f"the after-merge test run of the merge commit {merge_commit[:12]} runs every "
              f"nn-test-suite only when this pull request's own change, the merge commit "
              f"against its first parent, adds, changes, renames or deletes "
              f"{files_that_run_every_suite}; otherwise it runs only the suites the test runner "
              f"selects by their recorded inputs against "
              f"{' and '.join(commit[:12] for commit in compared_with)}, a suite with no "
              f"recording included, even where another pull request merged before this one "
              f"changed one of those files. Nothing to do: this line says how the run below selects its "
              f"suites")
    by_hand = after_merge_test_run_command_build(compared_with, first_parent)

    runner = common.run_all_test_suites
    store = common.merge_lane_head_test_run_recorded_inputs_store_directory(arguments)
    stale_in_the_store = (f"Until a later merge adopts recordings that match main, merge-lane "
                          f"head test runs select each suite whose recording in {store} is "
                          f"stale, unless its recording in "
                          f"{runner.DEFAULT_RECORDED_INPUTS_DIRECTORY} matches main, and so may run "
                          f"more suites than they need.")
    # Before the test run, so head test runs on the new main find the merged pull request's
    # recordings for the minutes the run takes.
    saved_apart = common.pull_request_head_test_run_saved_recorded_inputs_directory(
        arguments, arguments.pull_request)
    done_before_the_run = recordings_matching_the_merge_commit_adopted(
        worktree, saved_apart, "where this pull request's head test runs saved their recordings",
        store, stale_in_the_store)
    # Removed whether or not adoption succeeded: no later merge reads it.
    try:
        shutil.rmtree(saved_apart)
    except FileNotFoundError:
        pass
    except OSError as error:
        print(f"STOP: merged, but {saved_apart}, which no run reads any more, was not "
              f"removed: {error}\n"
              f"If the error names a cause you can fix, fix it and remove {saved_apart}. "
              f"Otherwise, tell the user this message as printed, from its STOP line, which "
              f"quotes the error, through this line.")
        done_before_the_run = False
    # The run selects by the runner's default directory, which no head test run writes.
    done_before_the_run = recordings_matching_the_merge_commit_adopted(
        worktree, store, "the store merge-lane head test runs select by",
        runner.DEFAULT_RECORDED_INPUTS_DIRECTORY,
        f"So this after-merge test run selects the suites whose recordings in "
        f"{runner.DEFAULT_RECORDED_INPUTS_DIRECTORY} do not match the merge commit, and so may "
        f"run suites again that a head test run passed on the same files.") and done_before_the_run
    print(f"testing {'main' if base_branch == 'main' else repr(base_branch)} at the merge commit "
          f"{merge_commit[:12]}: the suites whose recorded "
          f"inputs changed since {' and since '.join(commit[:12] for commit in compared_with)}",
          flush=True)
    run_all = subprocess.run(
        [sys.executable, str(worktree_runner),
         *[argument for commit in compared_with
           for argument in ("--only-suites-whose-recorded-inputs-changed-since", commit)],
         *merge_lane_after_merge_test_run_flag_arguments_or_empty_if_merge_commit_run_all_test_suites_lacks_the_flag(worktree_runner_text),
         *(() if first_parent is None else (EVERY_SUITE_RUNS_ONLY_WHEN_OPTION, first_parent)),
         "--log-dir", str(log_dir)],
        cwd=worktree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        env=environment, stdin=subprocess.DEVNULL)
    lines = run_all.stdout.splitlines()
    summaries = [line for line in lines if line.startswith(runner.SUMMARY_LINE_PREFIX)]
    for line in lines:
        if line.startswith((runner.FAILED_SUITE_LINE_PREFIX, runner.NOT_RUN_SUITE_LINE_PREFIX)):
            print(line)
    print(summaries[-1] if summaries
          else f"the test run printed no {runner.SUMMARY_LINE_PREFIX} line; its output was:\n"
               f"{run_all.stdout.rstrip()}")
    print(f"the test run's logs and test-run-report.txt: {log_dir}")
    failed_suites_were_the_only_problem = (
        runner.run_all_test_suites_output_parse_whether_failed_suites_were_the_runs_only_problem(
            run_all.returncode, run_all.stdout))
    # Both records name main's state alone: a run on another branch neither clears main's
    # failures nor records its merge commit as main's.
    if base_branch == "main":
        kept = failed_suites_kept_in_view(arguments, merge_commit, worktree, log_dir,
                                          environment, lines)
    else:
        kept = failed_tests_main_does_not_fail_named(arguments, base_branch, merge_commit, worktree,
                                                     environment, log_dir, lines)
    every_step_complete = done_before_the_run and kept["complete"] and (
        failed_suites_were_the_only_problem or (run_all.returncode == 0 and bool(summaries)))
    if not recordings_matching_the_merge_commit_adopted(
            worktree, runner.DEFAULT_RECORDED_INPUTS_DIRECTORY,
            "where the after-merge test run saved its recordings", store, stale_in_the_store):
        every_step_complete = False

    removal = git("worktree", "remove", "--force", str(worktree))
    if removal.returncode != 0:
        print(f"STOP: merged, but the worktree {worktree} was not removed: git worktree "
              f"remove exited {removal.returncode}: {git_error(removal)}\n"
              f"If git names a cause you can fix, fix it and remove the worktree: "
              f"git -C {checkout} worktree remove --force {worktree}\n"
              f"Otherwise, tell the user this message as printed, from its STOP line, which "
              f"quotes git's error, through this line.")
        every_step_complete = False
    else:
        print(f"removed the worktree {worktree}")

    # The closing message below is a STOP exactly when a test failed that is not a known
    # failure or a step did not work, so this records the merge commit only when the program
    # is to exit 0, known failures included.
    if every_step_complete and steps_before_the_test_run_done and not kept["new_tests"]:
        # The record names a main commit; another branch's merge commit there would make the
        # next main merge fall back to comparing with its head commit.
        if base_branch != "main":
            print(f"the merge commit {merge_commit[:12]} was not recorded in "
                  f"{after_merge_test_run_suite_selection_main_commit_file()}: "
                  f"pull request {arguments.pull_request} merged into {base_branch!r}, not "
                  f"main, and that file names only main's commits. Nothing to do: the next "
                  f"merge into main that the program exits 0 after writes its own merge "
                  f"commit there.")
        elif not after_merge_test_run_suite_selection_main_commit_written(merge_commit, git):
            # Its STOP is the closing message: every other step worked, so the closing message
            # would say to go on.
            return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE

    # Chosen once every step has run, so that "nothing needs sending" never follows a step
    # that did not work.
    stop = after_merge_test_run_closing_message_printed_returning_whether_stop(
        arguments, merge_commit, run_all.returncode, summaries,
        failed_suites_were_the_only_problem, kept, every_step_complete, by_hand, base_branch)
    return EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE if stop else EXIT_MERGED


def surviving_mutant_test_prs_go_ahead_printed(environment):
    """Run the go-ahead program and print its output; its outcome never changes the exit code."""
    program = SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM
    go_ahead = subprocess.run([sys.executable, str(program)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, env=environment,
                              stdin=subprocess.DEVNULL)
    print(go_ahead.stdout, end="" if go_ahead.stdout.endswith("\n") or not go_ahead.stdout
          else "\n")
    if go_ahead.returncode not in SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_ANSWERS:
        print(f"{program.name} exited {go_ahead.returncode}, so whether an agent-seat holding "
              f"mutant-test tasks may open its pull requests was not decided; the merge is done "
              f"all the same.\n"
              f"Follow the instructions it printed above; when it printed none, run it once: "
              f"python3 scripts/{program.name}", flush=True)


def main(argv=None, wait=time.sleep):
    arguments = parse_arguments(argv)
    if arguments.extra_arguments:
        print(f"STOP: not merged: this program takes two arguments, the pull request number and the "
              f"nn-head-commit, and was also given {shlex.join(arguments.extra_arguments)}.\n"
              f"If that is a reviewed-since time, leave it out: merge-gate.sh works reviewed-since "
              f"out from the pull request's reviews.\n"
              f"Run it as: scripts/{Path(__file__).name} <pull request number> "
              f"<the nn-head-commit, all 40 characters>")
        return EXIT_COULD_NOT_RUN
    merge_queue_options = (arguments.merge_queue_file, arguments.merge_queue_line_number,
                           arguments.merge_queue_line)
    if any(option is not None for option in merge_queue_options) and None in merge_queue_options:
        print("STOP: not merged: --merge-queue-file, --merge-queue-line-number and "
              "--merge-queue-line are given together or not at all, since the line is checked "
              "at its number in that file; nothing was run.\n"
              "Run it with none of the three; only the merge queue program gives them.")
        return EXIT_COULD_NOT_RUN
    outputs = arguments.merge_lane_worktrees_and_outputs_directory
    lock_path = outputs / MERGE_PROGRAM_RUN_LOCK_FILE_NAME
    try:
        outputs.mkdir(parents=True, exist_ok=True)
        lock = open(lock_path, "a")
    except OSError as error:
        print(f"STOP: not merged: could not open {lock_path}, the lock that lets one merge and "
              f"its after-merge test run go at a time: {error}\n"
              f"Tell the user that merges cannot run because {lock_path} cannot be opened: "
              f"{error}. A subagent tells the agent that dispatched it instead.")
        return EXIT_COULD_NOT_RUN
    with lock:
        # Held through the after-merge test run, or the wait for those in the background, so
        # no caller's merge starts while main's latest test run is still running.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"waiting for {lock_path}: another run of this program is merging or "
                  f"testing main; this run goes on by itself when that one ends", flush=True)
            fcntl.flock(lock, fcntl.LOCK_EX)
        # Read only once the lock is held, since the run that held it may have just written it.
        if merge_queue_stop_printed(outputs, arguments.pull_request):
            return EXIT_COULD_NOT_RUN
        if arguments.after_merge_test_run_in_background_record_file is None:
            records = outputs / AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME
            not_passed = background_after_merge_test_runs_waited_for(records, lock_path)
            # A run that fails writes the stop file before it ends.
            if merge_queue_stop_printed(outputs, arguments.pull_request):
                return EXIT_COULD_NOT_RUN
            if not_passed:
                # On the STOP line itself, since the merge queue keeps only its STOP, FAIL and
                # SUMMARY lines for the STOPPED notice.
                print("STOP: not merged: these after-merge test runs of earlier merges, run in "
                      "the background, ended without passing: " + "; ".join(not_passed) + "\n"
                      + merge_lane_2_next_step(outputs, arguments.pull_request))
                return EXIT_COULD_NOT_RUN
        exit_code = merged_and_main_tested(arguments, wait, lock)
        if exit_code in EXITS_THAT_STOP_THE_MERGE_QUEUE:
            merge_queue_stopped(outputs / MERGE_QUEUE_STOP_FILE_NAME, arguments.pull_request,
                                exit_code)
    return exit_code


def merge_lane_2_next_step(outputs, pull_request):
    queue_program = Path(__file__).resolve().with_name(
        "merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py")
    if outputs.resolve() == common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY.resolve():
        start = f"run: python3 {shlex.quote(str(queue_program))} merge-batch-start\n"
    else:
        # Only the caller knows the merge batches directory that goes with this one.
        start = (f"run python3 {shlex.quote(str(queue_program))} merge-batch-start with the "
                 f"two directories that started the merge batch: its "
                 f"--merge-batches-directory, and --merge-program-outputs-directory "
                 f"{shlex.quote(str(outputs))};\n")
    return (f"No merge may start until merge-lane-2 resumes the merge queue. If you are "
            f"merge-lane-2, {start}"
            f"and do what its STOPPED line says, which covers a stop with or without a "
            f"stopped notice. Otherwise tell merge-lane-2 this message, with Claude Code's "
            f"SendMessage tool, naming pull request {pull_request}.")


def merge_queue_stop_printed(outputs, pull_request):
    """Print why no merge may start and return True when the stop file exists."""
    stop_file = outputs / MERGE_QUEUE_STOP_FILE_NAME
    try:
        stop_reason = stop_file.read_text().strip()
    except FileNotFoundError:
        return False
    except OSError as error:
        stop_reason = f"it exists but could not be read: {error}"
    print(f"STOP: not merged: the merge queue is stopped, because {stop_file} says: "
          f"{stop_reason}\n" + merge_lane_2_next_step(outputs, pull_request))
    return True


def background_after_merge_test_runs_waited_for(records_directory, lock_path):
    """Wait until no after-merge test run in the background is still going; return a line
    for each record not yet handled whose run did not record exit 0."""
    record_files = sorted(records_directory.glob("*.json"))
    going = []
    for record_file in record_files:
        try:
            if after_merge_test_run_in_background_record_read(record_file)["still_going"]:
                going.append(record_file)
        except (OSError, ValueError):
            pass
    if going:
        print(f"waiting, holding {lock_path}: after-merge test runs in the background are "
              f"still going, whose records are {', '.join(str(path) for path in going)}; this "
              f"run goes on by itself once each has ended, and merges only if each passed",
              flush=True)
    not_passed = []
    for record_file in record_files:
        try:
            record = after_merge_test_run_in_background_record_read(record_file, until_ended=True)
        except (OSError, ValueError) as error:
            # The merge queue program moves a handled record into handled/, which ends it.
            if record_file.exists():
                not_passed.append(
                    f"the record {record_file} of an after-merge test run in the background "
                    f"could not be read ({error}), so whether main passes is unknown; its "
                    f"output is in {record_file.with_suffix('.out')}")
            continue
        exit_code = record.get("exit_code")
        if exit_code != EXIT_MERGED:
            what = (f"exited {exit_code}" if exit_code is not None else
                    "ended with no exit code recorded, as when it is killed")
            not_passed.append(
                f"pull request {record['pull_request']}'s after-merge test run in the "
                f"background, of {record['merge_commit']}, process {record['process_id']}, "
                f"{what}, so main may be failing; its record is {record_file}, which the merge "
                f"queue program has not handled, and its output is in {record['output_file']}")
    return not_passed


def merge_queue_stopped(stop_file, pull_request, exit_code):
    """Append the reason to the stop file, which the merge queue program reads before each
    merge; appended, since the merge queue program may be writing its own reason to it."""
    reason = (f"pull request {pull_request}'s merge program exited {exit_code}, "
              f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%M:%SZ}")
    try:
        with open(stop_file, "a") as stop:
            stop.write(reason + "\n")
    except OSError as error:
        print(f"could not write {stop_file}, so the merge queue does not stop for this outcome: "
              f"{error}\n"
              f"Until main is handled, no merge may start: if you are merge-lane-2, append a "
              f"HOLD- line for each waiting pull request to the merge queue file; otherwise "
              f"tell merge-lane-2 this, with Claude Code's SendMessage tool, naming pull "
              f"request {pull_request} and exit {exit_code}.")
        return
    print(f"merge queue stopped: {stop_file} says: {reason}")


def after_merge_test_run_in_background_record_read(record_file, until_ended=False):
    """Return the record of an after-merge test run started in the background, with
    "still_going" added, once the run has ended when until_ended; raise OSError or ValueError
    when it cannot be read or is malformed."""
    def read():
        record = json.loads(record_file.read_text())
        if (not isinstance(record, dict) or not isinstance(record.get("pull_request"), int)
                or not isinstance(record.get("process_id"), int)
                or not isinstance(record.get("merge_commit"), str)
                or not isinstance(record.get("output_file"), str)
                or not isinstance(record.get("exit_code", 0), int)):
            raise ValueError(f"it holds no record of an after-merge test run: {record!r:.300}")
        return record
    record = read()
    with open(record["output_file"]) as output:
        try:
            fcntl.flock(output, fcntl.LOCK_SH | (0 if until_ended else fcntl.LOCK_NB))
        except BlockingIOError:
            return {**record, "still_going": True}
    # Read again: the flock is free only once the run's process, which writes the exit code
    # last, has ended.
    return {**read(), "still_going": False}


def json_file_written_whole(path, data):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data) + "\n")
    os.replace(temporary, path)


def after_merge_test_run_started_in_background(record_file, pull_request, merge_commit, lock,
                                               stop_file, steps_from_the_test_run_on):
    """Run steps_from_the_test_run_on in a process of its own, as the docstring says; return
    exit 5 once it is started and recorded, or the exit code of running it here instead."""
    output_file = record_file.with_suffix(".out")

    def run_here_instead(what_failed, error):
        print(f"STOP: merged, but the after-merge test run could not be started in the "
              f"background: {what_failed}: {error}\n"
              f"This program runs it itself instead, below, and exits 3 even when it passes, so "
              f"that the merge queue stops and the error is seen. If the error names a cause "
              f"you can fix, fix it. If it does not, tell the user this whole message as "
              f"printed, which quotes the error. Either way, the "
              f"merge needs nothing more, and if the test run below fails, its own lines say "
              f"so and what to do.", flush=True)
        exit_code = steps_from_the_test_run_on()
        return (EXIT_MERGED_BUT_A_STEP_AFTER_THE_MERGE_NOT_DONE if exit_code == EXIT_MERGED
                else exit_code)

    try:
        output = open(output_file, "w")
        # Taken before the fork, so the run's process holds it from its first moment.
        fcntl.flock(output, fcntl.LOCK_EX)
    except OSError as error:
        return run_here_instead(f"its output file {output_file} could not be opened", error)
    sys.stdout.flush()
    sys.stderr.flush()
    go_ahead_read, go_ahead_write = os.pipe()
    process_id = os.fork()
    if process_id == 0:
        os.close(go_ahead_write)
        # Without this the run's process would hold merge-program.lock until the run ends.
        lock.close()
        go_ahead = os.read(go_ahead_read, 1)
        os.close(go_ahead_read)
        if not go_ahead:
            os._exit(0)
        os.dup2(output.fileno(), sys.stdout.fileno())
        os.dup2(output.fileno(), sys.stderr.fileno())
        exit_code = 1
        try:
            exit_code = steps_from_the_test_run_on()
        except Exception:
            traceback.print_exc()
        finally:
            try:
                record = json.loads(record_file.read_text())
                json_file_written_whole(record_file, {**record, "exit_code": exit_code})
            except (OSError, ValueError) as error:
                print(f"STOP: this after-merge test run's exit code, {exit_code}, could not be "
                      f"written to {record_file}: {error}\n"
                      f"The merge queue reads a record with no exit code as a run that ended "
                      f"with no result, and stops as for a failed run; handle that stop from "
                      f"the lines above.")
            if exit_code in EXITS_THAT_STOP_THE_MERGE_QUEUE:
                merge_queue_stopped(stop_file, pull_request, exit_code)
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(exit_code)
    os.close(go_ahead_read)
    output.close()
    try:
        json_file_written_whole(record_file, {
            "pull_request": int(pull_request), "merge_commit": merge_commit,
            "process_id": process_id, "output_file": str(output_file)})
    except OSError as error:
        os.close(go_ahead_write)
        os.waitpid(process_id, 0)
        return run_here_instead(f"its record {record_file} could not be written", error)
    os.write(go_ahead_write, b"1")
    os.close(go_ahead_write)
    print(f"the after-merge test run of {merge_commit[:12]} goes on in the background as "
          f"process {process_id}: its output goes to {output_file}, and its exit code to "
          f"{record_file}", flush=True)
    return EXIT_MERGED_AND_AFTER_MERGE_TEST_RUN_GOES_ON_IN_BACKGROUND


def merged_and_main_tested(arguments, wait, lock):
    try:
        token = common.read_merge_account_token()
    except common.MergeAccountTokenUnusable as unusable:
        print(f"STOP: not merged: {unusable}.\n"
              f"Tell the user this message as printed, from its STOP line, which says why the "
              f"token is unusable, through this line: only the user can restore the token.")
        return EXIT_COULD_NOT_RUN
    environment = {**os.environ, "GH_TOKEN": token}

    # Moved first, so the missing-tool check reads main's files; a worktree that does not
    # exist is left to that check, which says how to make it.
    refusal = ((review_tools_worktree_moved_to_main_refusal_message(
                    arguments.review_tools_worktree_at_main)
                if arguments.review_tools_worktree_at_main.is_dir() else None)
               or common.review_tool_missing_message(arguments, MERGE_GATE))
    if refusal:
        print(f"STOP: not merged: {refusal}")
        return EXIT_COULD_NOT_RUN

    gate = merge_gate_after_retries(arguments, environment, wait)
    print(gate.stdout, end="" if gate.stdout.endswith("\n") or not gate.stdout else "\n")
    if gate.returncode not in MERGE_GATE_DOCUMENTED_EXITS:
        print(f"STOP: not merged: merge-gate.sh exited {gate.returncode}, a code it never "
              f"exits with on its own, so bash could not run it as written.\n"
              f"Tell the user this message, with the output above.")
        return EXIT_COULD_NOT_RUN
    if gate.returncode != 0:
        print(f"STOP: not merged: merge-gate.sh exited {gate.returncode}.\n"
              f"Follow the gate's own instructions, printed above.")
        return gate.returncode

    expected = (f"gh pr merge {arguments.pull_request} --repo {REPOSITORY} --merge "
                f"--delete-branch --match-head-commit {arguments.head_commit}")
    printed = printed_merge_command(gate.stdout)
    if printed != expected:
        print(f"STOP: not merged: merge-gate.sh and this program disagree on the merge "
              f"command, so one of them is out of date.\n"
              f"The gate printed: {printed!r}\n"
              f"This program runs only: {expected!r}\n"
              f"Do not merge, by either command.\n"
              f"Tell the user this message: only the user decides which command is right.")
        return EXIT_REFUSED

    changed = merge_queue_line_changed(arguments)
    if changed:
        return merge_queue_line_changed_stop(arguments.pull_request, changed, [], None,
                                             environment)
    retarget_exit, branch, retargeted = stacked_pull_requests_retarget(arguments.pull_request,
                                                                       environment)
    if retarget_exit != EXIT_MERGED:
        return retarget_exit

    merge, changed = merge_after_retries(expected.split(), environment, wait, arguments)
    if changed:
        return merge_queue_line_changed_stop(arguments.pull_request, changed, retargeted, branch,
                                             environment)
    print(merge.stdout, end="")
    print(f"merge exit {merge.returncode}", flush=True)
    merge_error = f"the merge command exited {merge.returncode}" + (
        f": {merge.stderr.strip()}" if merge.stderr.strip() else "")
    state = gh_read(["gh", "pr", "view", arguments.pull_request, "--repo", REPOSITORY,
                     "--json", "state,mergedAt,mergeCommit,baseRefName",
                     "-q", "{state,mergedAt,mc:.mergeCommit.oid,base:.baseRefName}"], environment)
    try:
        read = json.loads(state.stdout) if state.returncode == 0 else None
    except ValueError:
        read = None
    if not isinstance(read, dict):
        print(f"could not read pull request {arguments.pull_request}'s state after the "
              f"merge: {gh_error(state) if state.returncode != 0 else repr(state.stdout)}")
        if merge.returncode != 0:
            print(f"STOP: whether pull request {arguments.pull_request} merged is unknown: "
                  f"{merge_error}\n"
                  f"Read its state: gh pr view {arguments.pull_request} --repo {REPOSITORY} "
                  f"--json state,mergeCommit\n"
                  f"If it is MERGED, do by hand what this program does after a merge: delete "
                  f"the branch {branch} if GitHub still has it, remove the review worktrees and "
                  f"test main at the merge commit. Otherwise, run this again.")
            return EXIT_MERGE_OUTCOME_UNKNOWN
        read = {"state": "MERGED"}
    else:
        print(state.stdout.strip())
    if read.get("state") != "MERGED":
        print(f"STOP: not merged: pull request {arguments.pull_request} is "
              f"{read.get('state')} after the merge command ran; {merge_error}")
        if BASE_BRANCH_MODIFIED_MERGE_REFUSAL in merge.stderr:
            print(f"GitHub refused the merge {MERGE_TRIES} times because main moved during it, "
                  f"as when other merges run at the same time; GitHub's \"Review and try the "
                  f"merge again\" asks for no new review.\n"
                  f"Run this program again once; if it is refused this way again, "
                  f"tell the user that merges keep failing because main moves during each one. "
                  f"If you are a subagent, report it to the agent that dispatched you instead.")
        return EXIT_REFUSED
    branch_exit = EXIT_MERGED
    if merge.returncode != 0:
        print(f"pull request {arguments.pull_request} merged although {merge_error}")
        branch_exit = merged_branch_deleted(branch, environment)
    removal_exit = review_worktrees_remove(arguments)

    def steps_from_the_test_run_on():
        test_exit = after_merge_test_run(arguments, read.get("mc") or "", read.get("base") or "",
                                         removal_exit == branch_exit == EXIT_MERGED)
        surviving_mutant_test_prs_go_ahead_printed(environment)
        return next((code for code in (test_exit, removal_exit, branch_exit)
                     if code != EXIT_MERGED), EXIT_MERGED)
    record_file = arguments.after_merge_test_run_in_background_record_file
    if record_file is None:
        return steps_from_the_test_run_on()
    return after_merge_test_run_started_in_background(
        record_file, arguments.pull_request, read.get("mc") or "", lock,
        arguments.merge_lane_worktrees_and_outputs_directory / MERGE_QUEUE_STOP_FILE_NAME,
        steps_from_the_test_run_on)


if __name__ == "__main__":
    sys.exit(main())
