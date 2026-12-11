#!/usr/bin/env python3
"""Run one waiting pull request's head test run ahead of its review, while no other test run runs on ned-box.

Usage:
  scripts/merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs.py [seams]

The seams are flags the tests use; cron passes none, so each takes its default:
  --clone                      the clone this program is in
  --state-directory            ~/.local/state/nedsnodes/<this program's name>
  --outputs-directory          /home/nedlern/nedsnodes-logs/merge-lane-waiting-pull-request-head-test-runs-ahead-of-review
  --review-worktrees-directory ~/.cache/<this program's name>-review-worktrees
  --merge-lane-worktrees-and-outputs-directory  the merge-lanes' own, as their helpers default it
  --runner-lock-file           scripts/run-all-test-suites.py's default lock file, whose run
                               records say which test runs are running
  --task-list-directory        test-systems-master's task list

A merge-lane starts a pull request's head test run only when it reviews the pull request,
so while claude is out no head test run starts. This program, which cron starts every 10
minutes on ned-box, runs those head test runs with no claude, in time no other test run
uses, and saves each run's passing recordings where the lane's later head test run of the
same pull request reads them, so that run leaves those suites out.

WHAT ONE RUN DOES, in order:
  1. Takes its own lock, in --state-directory, without waiting; when another run holds it,
     exits 0.
  2. Exits 0 when a test run is running: when a run record beside --runner-lock-file names a
     runner process that is still alive. A record that cannot be read counts as running.
  3. Reads the open pull requests from GitHub, with the merge account's token, as the
     merge-lanes' open pull request watcher reads them, and those labeled high-priority.
     It keeps those that wait for a merge-lane verdict on their newest commit, as the watcher
     judges it, and orders them as the merge-lanes take them: high-priority first, then
     oldest first.
  4. Fetches main, then takes the first of those pull requests whose nn-head-commit has no
     head test run and merges cleanly with main, by `git merge-tree`. A head has a head test
     run when this program's state file lists it, or when a test log the merge-lanes'
     head test runs filed under hr/pr<n>/log-store tested a merge commit whose second parent
     is that head. Exits 0 when no pull request is left.
  5. Readies its own outputs directory and makes or moves its review tools worktree to main.
     In the outputs directory, tripwire-bin, hr/store and hr/pr<n>/recorded-inputs are
     symbolic links to the merge-lanes' own: the run selects by the merge-lanes' store and
     saves its passing recordings where the lane's head test run of that pull request reads
     them. Its test log goes under its own hr/pr<n>/log-store, which the merge program never
     reads, so it never becomes the after-merge test run's comparison commit.
  6. Checks again as in step 2, then records the head in the state file, so a run that is
     killed or times out is not started again for that head.
  7. Runs the review tools worktree's
     scripts/merge-lane-pull-request-head-test-run-on-merged-worktree.py on that pull
     request, with its head and main pinned and every directory its own, so it never
     rebuilds a worktree a merge-lane uses. The run gets RUNNER_TIMEOUT_SECONDS; past it,
     its process group gets SIGTERM, then SIGKILL after RUNNER_STOP_GRACE_SECONDS.
  8. Removes the pr<n>-merged worktree, printing why when it cannot, and records the run's
     exit code in the state file.

It starts one run at a time and no run while another test run runs; a run it has started
goes on to its end when another test run starts meanwhile.

THE STATE FILE, state.json in --state-directory, a JSON object written whole to a temporary
file renamed into place:
  tried   a list of {"pull_request", "head", "main", "started", "ended", "exit"}, one per head
          this program started a run for; "ended" and "exit" are null until the run ends, and
          "exit" stays null for a run stopped at its time limit. Entries of pull requests no
          longer waiting are dropped. A missing or unreadable file counts as an empty list.

EXIT. 0 a run ended, whatever its suites did, or there was nothing to do; 4 a step failed,
as the printed line says. stopped-runs-in-a-row.json in --state-directory counts the runs that
exited 4 in a row, and any other exit removes it; at the STOPPED_RUNS_IN_A_ROW_BEFORE_TASK-th,
the run opens a task on test-systems-master's task list, unless one with its subject is open.

SCHEDULE. Installed on ned-box alone by
nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py, from the table beside
it, scheduled-jobs-on-each-machine.json, at minutes 5, 15, ... 55: five minutes off
scripts/no-sandbox-test-suites-run-on-main-in-a-quiet-gap.py's minutes, so the two do not
both find ned-box quiet at the same moment and start together:

    5-59/10 * * * * /usr/bin/python3 /home/nedlern/Projects/nedsnodes/scripts/merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs.py >> /home/nedlern/.claude/merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs.log 2>&1
"""

import argparse
import datetime
import fcntl
import importlib.util
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

PROGRAM = "merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs"
REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_DIRECTORY = Path.home() / ".local" / "state" / "nedsnodes" / PROGRAM
DEFAULT_OUTPUTS_DIRECTORY = Path(
    "/home/nedlern/nedsnodes-logs/merge-lane-waiting-pull-request-head-test-runs-ahead-of-review")
DEFAULT_REVIEW_WORKTREES_DIRECTORY = Path.home() / ".cache" / f"{PROGRAM}-review-worktrees"
HEAD_TEST_RUN_PROGRAM = Path("scripts") / "merge-lane-pull-request-head-test-run-on-merged-worktree.py"
HEAD_TEST_RUN_RECORDS_UNDER_LOG_STORE = Path("pull-request-head-test-runs") / "ned-box"

# Read at run time, so the tests can shorten them.
RUNNER_TIMEOUT_SECONDS = 3600
RUNNER_STOP_GRACE_SECONDS = 60
GIT_TIMEOUT_SECONDS = 300
# Half an hour of runs, so a passing GitHub or network fault opens no task.
STOPPED_RUNS_IN_A_ROW_BEFORE_TASK = 3
STOPPED_TASK_SUBJECT = f"{PROGRAM} stopped {STOPPED_RUNS_IN_A_ROW_BEFORE_TASK} runs in a row"

EXIT_DONE = 0
EXIT_STEP_FAILED = 4


def module_loaded_by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = module_loaded_by_path(
    "merge_lane_pull_request_helpers_common",
    Path(__file__).resolve().with_name("merge-lane-pull-request-helpers-common-options-paths-and-token.py"))
runner = common.run_all_test_suites
agent_seat_task_list = module_loaded_by_path(
    "agent_seat_task_list_new_pending_task_write__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools" / "agent_seat_task_list_new_pending_task_write__common.py")
watcher = module_loaded_by_path(
    "merge_lane_open_prs_watch_and_reviewer_assign",
    Path(__file__).resolve().with_name("merge-lane-open-prs-watch-and-reviewer-assign.py"))


class StepFailed(Exception):
    pass


def now_stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(text):
    print(f"{now_stamp()} {PROGRAM}: {text}", flush=True)


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clone", type=Path, default=REPOSITORY_ROOT)
    parser.add_argument("--state-directory", type=Path, default=DEFAULT_STATE_DIRECTORY)
    parser.add_argument("--outputs-directory", type=Path, default=DEFAULT_OUTPUTS_DIRECTORY)
    parser.add_argument("--review-worktrees-directory", type=Path,
                        default=DEFAULT_REVIEW_WORKTREES_DIRECTORY)
    parser.add_argument("--merge-lane-worktrees-and-outputs-directory", type=Path,
                        default=common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY)
    parser.add_argument("--runner-lock-file", type=Path, default=runner.DEFAULT_LOCK_FILE)
    parser.add_argument("--task-list-directory", type=Path,
                        default=Path.home() / ".claude" / "tasks" / "nedsnodes-test-systems-master-tasks")
    arguments = parser.parse_args(argv)
    for name, value in vars(arguments).items():
        if isinstance(value, Path):
            setattr(arguments, name, value.resolve())
    return arguments


def git(directory, *arguments, check=True):
    completed = subprocess.run(
        ["git", "-C", str(directory), *arguments], capture_output=True, text=True,
        env=runner.environment_without_git_redirecting_variables(), stdin=subprocess.DEVNULL,
        timeout=GIT_TIMEOUT_SECONDS)
    if check and completed.returncode != 0:
        raise StepFailed(f"git {' '.join(arguments)} in {directory} exited "
                         f"{completed.returncode}: {completed.stderr.strip()}")
    return completed


def test_runs_running(runner_lock_file):
    """The run records whose runner still runs, or that cannot be read, with why each counts."""
    runs = runner.run_records_directory_for_lock_file(runner_lock_file)
    running = []
    for path in sorted(runs.glob("*.json")) if runs.is_dir() else []:
        try:
            record = json.loads(path.read_text())
            pid, start_ticks = record["runner"]["pid"], record["runner"]["start_ticks"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            running.append(f"{path} cannot be read ({error}), so it counts as running")
            continue
        if runner.process_alive(pid, start_ticks):
            running.append(f"{path}: runner process {pid}, logging to {record.get('log_dir')}")
    return running


def waiting_pull_requests_in_review_order():
    """The open pull requests that wait for a merge-lane verdict, high-priority first, then oldest."""
    try:
        token = common.read_merge_account_token()
    except common.MergeAccountTokenUnusable as error:
        raise StepFailed(f"the open pull requests cannot be read: {error}") from error
    pull_requests, reason = watcher.fetch_open_pull_requests(common.REPOSITORY, token)
    if reason is not None:
        raise StepFailed(f"reading the open pull requests from GitHub failed: {reason}")
    labeled = watcher.run_gh(
        ["pr", "list", "--repo", common.REPOSITORY, "--label", "high-priority", "--state",
         "open", "--limit", "1000", "--json", "number"], token)
    try:
        if labeled.returncode != 0:
            raise ValueError(f"gh exited {labeled.returncode}: {labeled.stderr.strip()}")
        high_priority = {entry["number"] for entry in json.loads(labeled.stdout)}
    except (ValueError, KeyError, TypeError) as error:
        raise StepFailed(f"reading the pull requests labeled high-priority failed: {error}") from error
    waiting = [each for each in pull_requests if watcher.pull_request_waits_for_merge_lane_verdict(each)]
    return sorted(waiting, key=lambda each: (each["number"] not in high_priority,
                                             each["created_at"], each["number"]))


def state_read(path):
    try:
        tried = json.loads(path.read_text())["tried"]
        if not isinstance(tried, list):
            raise ValueError("its tried is not a list")
        return {"tried": tried}
    except FileNotFoundError:
        return {"tried": []}
    except (OSError, ValueError, KeyError, TypeError) as error:
        say(f"the state file {path} cannot be read ({error}); it counts as empty, so a head "
            f"run before may be run again")
        return {"tried": []}


def state_write(path, state):
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    try:
        temporary.write_text(json.dumps(state, indent=1) + "\n")
        os.replace(temporary, path)
    except OSError as error:
        raise StepFailed(f"the state file {path} cannot be written: {error}") from error


def merge_lane_head_test_run_tested(arguments, number, head):
    """Whether a merge-lane head test run filed a test log of a merge commit of this head."""
    records = (arguments.merge_lane_worktrees_and_outputs_directory / "hr" / f"pr{number}"
               / "log-store" / HEAD_TEST_RUN_RECORDS_UNDER_LOG_STORE)
    for record in sorted(records.glob("*.txt")) if records.is_dir() else []:
        second_parent = git(arguments.clone, "rev-parse", "--verify", "-q",
                            f"{record.stem}^2", check=False)
        if second_parent.returncode == 0 and second_parent.stdout.strip() == head:
            return True
    return False


def merges_cleanly(arguments, number, head, main):
    """Whether the head, fetched from the pull request, merges with main without a conflict."""
    git(arguments.clone, "fetch", "-q", "--no-write-fetch-head", "origin",
        f"refs/pull/{number}/head")
    if git(arguments.clone, "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode != 0:
        # The pull request moved since GitHub listed it; the next run sees its new head.
        return False
    merged = git(arguments.clone, "merge-tree", "--write-tree", "--quiet", main, head, check=False)
    if merged.returncode not in (0, 1):
        raise StepFailed(f"git merge-tree {main} {head} in {arguments.clone} exited "
                         f"{merged.returncode}: {merged.stderr.strip()}")
    return merged.returncode == 0


def symbolic_link_made(link, target):
    """Make link point at target, or leave it when it already does."""
    if link.is_symlink() and Path(os.readlink(link)) == target:
        return
    if link.exists() or link.is_symlink():
        raise StepFailed(f"{link} exists and is not a symbolic link to {target}.\n"
                         f"Remove {link}, then run this program again.")
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target)


def outputs_directory_readied(arguments, number):
    lanes = arguments.merge_lane_worktrees_and_outputs_directory
    outputs = arguments.outputs_directory
    try:
        (lanes / "hr" / f"pr{number}" / "recorded-inputs").mkdir(parents=True, exist_ok=True)
        symbolic_link_made(outputs / "tripwire-bin", lanes / "tripwire-bin")
        symbolic_link_made(outputs / "hr" / "store", lanes / "hr" / "store")
        symbolic_link_made(outputs / "hr" / f"pr{number}" / "recorded-inputs",
                           lanes / "hr" / f"pr{number}" / "recorded-inputs")
    except OSError as error:
        raise StepFailed(f"the outputs directory {outputs} cannot be readied: {error}") from error


def review_tools_worktree_at(arguments, main):
    tools = arguments.review_worktrees_directory / "main"
    if tools.is_dir():
        git(tools, "checkout", "-q", "--detach", main)
    else:
        arguments.review_worktrees_directory.mkdir(parents=True, exist_ok=True)
        git(arguments.clone, "worktree", "add", "-q", "--detach", str(tools), main)
    return tools


def head_test_run_exit_code(arguments, tools, number, head, main):
    """Run the head test run in a process group of its own; its exit code, or None at its time limit."""
    command = [sys.executable, str(tools / HEAD_TEST_RUN_PROGRAM), str(number),
               "--head-commit", head, "--main-commit", main,
               "--merge-lane-worktrees-and-outputs-directory", str(arguments.outputs_directory),
               "--merge-lane-review-worktrees-directory", str(arguments.review_worktrees_directory),
               "--review-tools-worktree-at-main", str(tools)]
    run = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        return run.wait(timeout=RUNNER_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        say(f"PR {number}'s head test run passed its time limit of {RUNNER_TIMEOUT_SECONDS} s; "
            f"stopping it")
        os.killpg(run.pid, signal.SIGTERM)
        try:
            run.wait(timeout=RUNNER_STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
        return None


def one_run(arguments):
    running = test_runs_running(arguments.runner_lock_file)
    if running:
        return EXIT_DONE
    state_file = arguments.state_directory / "state.json"
    state = state_read(state_file)
    waiting = waiting_pull_requests_in_review_order()
    git(arguments.clone, "fetch", "-q", "--no-write-fetch-head", "origin",
        "+refs/heads/main:refs/remotes/origin/main")
    main = git(arguments.clone, "rev-parse", "--verify", "refs/remotes/origin/main^{commit}").stdout.strip()
    waiting_numbers = {each["number"] for each in waiting}
    state["tried"] = [entry for entry in state["tried"]
                      if isinstance(entry, dict) and entry.get("pull_request") in waiting_numbers]
    tried = {(entry["pull_request"], entry.get("head")) for entry in state["tried"]}
    chosen = next((each for each in waiting
                   if (each["number"], each["head_sha"]) not in tried
                   and not merge_lane_head_test_run_tested(arguments, each["number"], each["head_sha"])
                   and merges_cleanly(arguments, each["number"], each["head_sha"], main)), None)
    if chosen is None:
        state_write(state_file, state)
        return EXIT_DONE
    number, head = chosen["number"], chosen["head_sha"]
    outputs_directory_readied(arguments, number)
    tools = review_tools_worktree_at(arguments, main)
    running = test_runs_running(arguments.runner_lock_file)
    if running:
        say(f"not started for PR {number}: a test run started meanwhile ({running[0]})")
        state_write(state_file, state)
        return EXIT_DONE
    entry = {"pull_request": number, "head": head, "main": main, "started": now_stamp(),
             "ended": None, "exit": None}
    state["tried"].append(entry)
    state_write(state_file, state)
    say(f"PR {number}: head test run of {head[:12]} merged onto main {main[:12]} starts")
    exit_code = head_test_run_exit_code(arguments, tools, number, head, main)
    merged = arguments.review_worktrees_directory / f"pr{number}-merged"
    if merged.exists():
        removed = git(arguments.clone, "worktree", "remove", "--force", str(merged), check=False)
        if removed.returncode != 0:
            say(f"{merged} could not be removed ({removed.stderr.strip()}); the next run's "
                f"rebuild of it removes it first")
    entry["ended"], entry["exit"] = now_stamp(), exit_code
    state_write(state_file, state)
    say(f"PR {number}: head test run ended, exit {exit_code}; its recordings are in "
        f"{arguments.merge_lane_worktrees_and_outputs_directory / 'hr' / f'pr{number}' / 'recorded-inputs'}")
    return EXIT_DONE


def stopped(arguments, why):
    """Print why the run stopped; at the STOPPED_RUNS_IN_A_ROW_BEFORE_TASK-th stop in a row, open
    a task on test-systems-master's task list. Return the exit status."""
    say(f"stopped: {why}")
    streak_file = arguments.state_directory / "stopped-runs-in-a-row.json"
    try:
        streak = json.loads(streak_file.read_text())
        streak = {"runs": int(streak["runs"]), "since": str(streak["since"])}
    except (OSError, ValueError, KeyError, TypeError):
        streak = {"runs": 0, "since": now_stamp()}
    streak["runs"] += 1
    try:
        streak_file.write_text(json.dumps(streak) + "\n")
    except OSError as error:
        say(f"the count of stopped runs in {streak_file} cannot be written ({error}), so no task "
            f"is opened for repeated stops")
        return EXIT_STEP_FAILED
    if streak["runs"] == STOPPED_RUNS_IN_A_ROW_BEFORE_TASK:
        log = Path.home() / ".claude" / f"{PROGRAM}.log"
        try:
            agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject(
                arguments.task_list_directory, STOPPED_TASK_SUBJECT,
                f"{PROGRAM}.py, which cron runs every 10 minutes on ned-box, has stopped "
                f"{streak['runs']} runs in a row since {streak['since']}, so no waiting pull "
                f"request's head test run has run ahead of its review since then; the merge-lanes' "
                f"own head test runs are not affected. The last run stopped because: {why}\n"
                f"Each run's line is in {log}. Find the cause from those lines and fix it; the "
                f"next run that does not stop resets the count.")
        except OSError as error:
            say(f"a task for the repeated stops could not be opened in "
                f"{arguments.task_list_directory}: {error}")
    return EXIT_STEP_FAILED


def main(argv=None):
    arguments = parse_arguments(argv)
    try:
        arguments.state_directory.mkdir(parents=True, exist_ok=True)
        lock = open(arguments.state_directory / ".lock", "a")
    except OSError as error:
        say(f"stopped: this program's lock in {arguments.state_directory} cannot be opened: "
            f"{error}")
        return EXIT_STEP_FAILED
    with lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return EXIT_DONE
        try:
            code = one_run(arguments)
        except (StepFailed, subprocess.TimeoutExpired, OSError) as error:
            return stopped(arguments, error)
        (arguments.state_directory / "stopped-runs-in-a-row.json").unlink(missing_ok=True)
        return code


if __name__ == "__main__":
    sys.exit(main())
