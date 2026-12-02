#!/usr/bin/env python3
"""Tests for scripts/merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs.py.

Each case runs the program's main() in this process against a scratch origin repository and
its clone. The origin holds pull request heads under refs/pull/<n>/head and, in place of
scripts/merge-lane-pull-request-head-test-run-on-merged-worktree.py, a stand-in that records
its arguments, makes pr<n>-merged and exits as the case asks. GitHub is replaced by stand-in
functions for the token, the open pull requests and the high-priority list. No case reads
GitHub, runs a suite, or writes the real state, outputs or merge-lane directories.

Run: python3 scripts/merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs-test.py
(exit 0 = all passed)
"""

import contextlib
import fcntl
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Before anything runs git: a run started with GIT_DIR set must still build this suite's
# scratch repositories where the suite says.
_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_fixture = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(_fixture)
_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM_PATH = Path(__file__).resolve().with_name(
    "merge-lane-waiting-pull-request-head-test-run-ahead-of-review-while-no-other-test-run-runs.py")
spec = importlib.util.spec_from_file_location("ahead_of_review", PROGRAM_PATH)
program = importlib.util.module_from_spec(spec)
spec.loader.exec_module(program)

failures = []


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}")
    if not condition:
        failures.append(name)
        if detail:
            print(f"      {detail!r}"[:1500])


GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null"]

STAND_IN_HEAD_TEST_RUN = '''import json, os, subprocess, sys, time
from pathlib import Path
arguments = sys.argv[1:]
with open(os.environ["AHEAD_TEST_CALLS"], "a") as calls:
    calls.write(json.dumps(arguments) + "\\n")
review = Path(arguments[arguments.index("--merge-lane-review-worktrees-directory") + 1])
tools = Path(arguments[arguments.index("--review-tools-worktree-at-main") + 1])
merged = review / f"pr{arguments[0]}-merged"
mode = os.environ.get("AHEAD_TEST_MODE", "pass")
if mode == "plain-directory":
    merged.mkdir(parents=True)
else:
    subprocess.run(["git", "-C", str(tools), "worktree", "add", "-q", "--detach", str(merged),
                    "HEAD"], check=True)
if mode == "sleep":
    Path(os.environ["AHEAD_TEST_PID_FILE"]).write_text(str(os.getpid()))
    time.sleep(60)
sys.exit(int(os.environ.get("AHEAD_TEST_EXIT", "0")))
'''


def git(directory, *arguments):
    return subprocess.run([*GIT, "-C", str(directory), *arguments], capture_output=True,
                          text=True, check=True).stdout.strip()


def pull_request(number, head, created_at, is_draft=False):
    return {"number": number, "head_sha": head, "created_at": created_at, "is_draft": is_draft,
            "author": "someone", "reviews": [], "mac_claude_reviews": []}


class Scratch:
    def __init__(self, root):
        self.root = root
        self.origin = root / "origin"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        (self.origin / "scripts").mkdir()
        (self.origin / program.HEAD_TEST_RUN_PROGRAM).write_text(STAND_IN_HEAD_TEST_RUN)
        (self.origin / "shared.txt").write_text("base\n")
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "-m", "start")
        self.main = git(self.origin, "rev-parse", "HEAD")
        self.clone = root / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.clone)], check=True)
        self.state_directory = root / "state"
        self.outputs = root / "outputs"
        self.review = root / "review"
        self.lanes = root / "lanes"
        (self.lanes / "tripwire-bin").mkdir(parents=True)
        (self.lanes / "hr" / "store").mkdir(parents=True)
        self.runner_lock = root / "runner" / "run.lock"
        self.task_list = root / "tasks"
        self.task_list.mkdir()
        self.calls = root / "calls.jsonl"
        os.environ["AHEAD_TEST_CALLS"] = str(self.calls)
        os.environ["AHEAD_TEST_MODE"] = "pass"
        os.environ["AHEAD_TEST_EXIT"] = "0"
        self.open_pull_requests = []
        self.high_priority = []

    def pull_request_head(self, number, file_name, text):
        """A commit on main's first commit that changes file_name, published as refs/pull/<n>/head."""
        git(self.origin, "checkout", "-q", "-b", f"pr{number}", self.main)
        (self.origin / file_name).write_text(text)
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "-m", f"pr {number}")
        head = git(self.origin, "rev-parse", "HEAD")
        git(self.origin, "update-ref", f"refs/pull/{number}/head", head)
        git(self.origin, "checkout", "-q", "main")
        return head

    def arguments(self):
        return ["--clone", str(self.clone), "--state-directory", str(self.state_directory),
                "--outputs-directory", str(self.outputs),
                "--review-worktrees-directory", str(self.review),
                "--merge-lane-worktrees-and-outputs-directory", str(self.lanes),
                "--runner-lock-file", str(self.runner_lock),
                "--task-list-directory", str(self.task_list)]

    def run(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = program.main(self.arguments())
        return code, output.getvalue()

    def calls_made(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def tasks(self):
        return [json.loads(path.read_text()) for path in sorted(self.task_list.glob("*.json"))]

    def state(self):
        return json.loads((self.state_directory / "state.json").read_text())

    def run_record(self, name, content):
        runs = program.runner.run_records_directory_for_lock_file(self.runner_lock)
        runs.mkdir(parents=True, exist_ok=True)
        (runs / name).write_text(content)


class GitHubStandIn:
    """Replaces the token, the open pull requests and the high-priority list for one case."""

    def __init__(self, scratch):
        self.scratch = scratch
        self.token_unusable = False
        self.open_pull_requests_failure = None
        self.high_priority_result = None

    def token(self):
        if self.token_unusable:
            raise program.common.MergeAccountTokenUnusable("the token file is empty")
        return "a-token-for-the-test"

    def fetch(self, repository, token):
        if self.open_pull_requests_failure:
            return None, self.open_pull_requests_failure
        return list(self.scratch.open_pull_requests), None

    def run_gh(self, arguments, token):
        if self.high_priority_result is not None:
            return self.high_priority_result
        return subprocess.CompletedProcess(
            arguments, 0, json.dumps([{"number": n} for n in self.scratch.high_priority]), "")


@contextlib.contextmanager
def scratch_case():
    saved = (program.common.read_merge_account_token, program.watcher.fetch_open_pull_requests,
             program.watcher.run_gh, program.RUNNER_TIMEOUT_SECONDS,
             program.RUNNER_STOP_GRACE_SECONDS, program.git, program.test_runs_running)
    with tempfile.TemporaryDirectory() as directory:
        scratch = Scratch(Path(directory).resolve())
        github = GitHubStandIn(scratch)
        program.common.read_merge_account_token = github.token
        program.watcher.fetch_open_pull_requests = github.fetch
        program.watcher.run_gh = github.run_gh
        try:
            yield scratch, github
        finally:
            (program.common.read_merge_account_token, program.watcher.fetch_open_pull_requests,
             program.watcher.run_gh, program.RUNNER_TIMEOUT_SECONDS,
             program.RUNNER_STOP_GRACE_SECONDS, program.git, program.test_runs_running) = saved


def case_runs_the_first_waiting_pull_request_in_review_order():
    with scratch_case() as (scratch, _):
        older = scratch.pull_request_head(11, "a.txt", "a\n")
        labeled = scratch.pull_request_head(12, "b.txt", "b\n")
        draft = scratch.pull_request_head(13, "c.txt", "c\n")
        scratch.open_pull_requests = [
            pull_request(13, draft, "2026-01-01T00:00:00Z", is_draft=True),
            pull_request(11, older, "2026-01-02T00:00:00Z"),
            pull_request(12, labeled, "2026-01-03T00:00:00Z")]
        scratch.high_priority = [12]
        code, output = scratch.run()
        calls = scratch.calls_made()
        check("a quiet machine runs one head test run and exits 0", code == 0 and len(calls) == 1,
              (code, output, calls))
        check("the high-priority pull request goes before an older one, and a draft not at all",
              calls and calls[0][0] == "12", calls)
        expected = ["12", "--head-commit", labeled, "--main-commit", scratch.main,
                    "--merge-lane-worktrees-and-outputs-directory", str(scratch.outputs),
                    "--merge-lane-review-worktrees-directory", str(scratch.review),
                    "--review-tools-worktree-at-main", str(scratch.review / "main")]
        check("the run is pinned to the head and main, with every directory this program's own",
              calls and calls[0] == expected, calls)
        lanes_recordings = scratch.lanes / "hr" / "pr12" / "recorded-inputs"
        check("the run's recordings directory is a link to the merge-lanes' one for that pull request",
              (scratch.outputs / "hr" / "pr12" / "recorded-inputs").resolve() == lanes_recordings
              and lanes_recordings.is_dir())
        check("the run selects by the merge-lanes' store and uses their tripwire-bin",
              (scratch.outputs / "hr" / "store").resolve() == scratch.lanes / "hr" / "store"
              and (scratch.outputs / "tripwire-bin").resolve() == scratch.lanes / "tripwire-bin")
        check("pr<n>-merged is removed after the run", not (scratch.review / "pr12-merged").exists())
        tried = scratch.state()["tried"]
        check("the state file records the head with its exit code",
              len(tried) == 1 and tried[0]["head"] == labeled and tried[0]["exit"] == 0
              and tried[0]["ended"], tried)

        code, output = scratch.run()
        calls = scratch.calls_made()
        check("the next run takes the next pull request, with the review tools worktree moved to main",
              code == 0 and len(calls) == 2 and calls[1][0] == "11", (code, output, calls))
        code, output = scratch.run()
        check("a run with every head already run starts nothing",
              code == 0 and len(scratch.calls_made()) == 2, (code, output))

        scratch.open_pull_requests = [pull_request(11, older, "2026-01-02T00:00:00Z")]
        scratch.run()
        check("a pull request no longer waiting is dropped from the state file",
              [entry["pull_request"] for entry in scratch.state()["tried"]] == [11],
              scratch.state())


def case_skips_a_head_a_merge_lane_already_ran_and_one_that_conflicts():
    with scratch_case() as (scratch, _):
        lane_ran = scratch.pull_request_head(21, "a.txt", "a\n")
        conflicting = scratch.pull_request_head(22, "shared.txt", "the pull request's\n")
        clean = scratch.pull_request_head(23, "c.txt", "c\n")
        (scratch.origin / "shared.txt").write_text("main's\n")
        git(scratch.origin, "commit", "-q", "-am", "main moves")
        git(scratch.clone, "fetch", "-q", "origin", "refs/pull/21/head")
        git(scratch.clone, "checkout", "-q", "--detach", "origin/main")
        git(scratch.clone, "merge", "-q", "--no-ff", "-m", "merge", lane_ran)
        merge = git(scratch.clone, "rev-parse", "HEAD")
        records = (scratch.lanes / "hr" / "pr21" / "log-store"
                   / program.HEAD_TEST_RUN_RECORDS_UNDER_LOG_STORE)
        records.mkdir(parents=True)
        (records / f"{merge}.txt").write_text("a record\n")
        scratch.open_pull_requests = [pull_request(21, lane_ran, "2026-01-01T00:00:00Z"),
                                      pull_request(22, conflicting, "2026-01-02T00:00:00Z"),
                                      pull_request(23, clean, "2026-01-03T00:00:00Z")]
        code, output = scratch.run()
        calls = scratch.calls_made()
        check("a head a merge-lane head test run tested, and a head that conflicts with main, "
              "are passed over", code == 0 and [call[0] for call in calls] == ["23"],
              (code, output, calls))
        code, output = scratch.run()
        check("with no head left, nothing starts", code == 0 and len(scratch.calls_made()) == 1,
              (code, output))


def case_a_running_test_run_starts_nothing():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(31, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(31, head, "2026-01-01T00:00:00Z")]
        start_ticks = program.runner.process_start_ticks(os.getpid())
        scratch.run_record("live.json", json.dumps(
            {"runner": {"pid": os.getpid(), "start_ticks": start_ticks}, "log_dir": "/x"}))
        code, output = scratch.run()
        check("a run record whose runner is alive starts nothing",
              code == 0 and not scratch.calls_made(), (code, output))
        (program.runner.run_records_directory_for_lock_file(scratch.runner_lock) / "live.json").unlink()
        scratch.run_record("torn.json", "{not json")
        code, output = scratch.run()
        check("a run record that cannot be read counts as running",
              code == 0 and not scratch.calls_made(), (code, output))
        scratch.run_record("torn.json", json.dumps({"log_dir": "/x"}))
        code, output = scratch.run()
        check("a run record with no runner counts as running",
              code == 0 and not scratch.calls_made(), (code, output))
        scratch.run_record("torn.json", json.dumps(
            # Above Linux's largest pid, 2**22, so no process has it.
            {"runner": {"pid": 2 ** 22 + 7, "start_ticks": 1}, "log_dir": "/x"}))
        code, output = scratch.run()
        check("a run record whose runner has ended does not hold the run back",
              code == 0 and len(scratch.calls_made()) == 1,
              (code, output))


def case_a_test_run_that_starts_meanwhile_holds_the_run_back():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(41, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(41, head, "2026-01-01T00:00:00Z")]
        answers = iter([[], ["a run that started meanwhile"]])
        program.test_runs_running = lambda lock_file: next(answers)
        code, output = scratch.run()
        check("a test run found at the second look starts nothing, and says so",
              code == 0 and not scratch.calls_made() and "started meanwhile" in output,
              (code, output))
        check("the head is not recorded as run", scratch.state()["tried"] == [], scratch.state())


def case_a_run_past_its_time_limit_is_stopped():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(51, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(51, head, "2026-01-01T00:00:00Z")]
        os.environ["AHEAD_TEST_MODE"] = "sleep"
        pid_file = scratch.root / "stand-in.pid"
        os.environ["AHEAD_TEST_PID_FILE"] = str(pid_file)
        program.RUNNER_TIMEOUT_SECONDS = 2
        program.RUNNER_STOP_GRACE_SECONDS = 2
        code, output = scratch.run()
        pid = int(pid_file.read_text())
        try:
            os.kill(pid, 0)
            ended = False
        except ProcessLookupError:
            ended = True
        check("a run past its time limit is stopped, and this program still exits 0",
              code == 0 and ended and "time limit" in output, (code, output))
        tried = scratch.state()["tried"]
        check("the stopped run is recorded with no exit code, so it is not started again",
              len(tried) == 1 and tried[0]["exit"] is None and tried[0]["ended"], tried)


def case_a_failing_head_test_run_still_exits_0_and_a_leftover_directory_is_reported():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(61, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(61, head, "2026-01-01T00:00:00Z")]
        os.environ["AHEAD_TEST_EXIT"] = "1"
        os.environ["AHEAD_TEST_MODE"] = "plain-directory"
        code, output = scratch.run()
        check("a head test run whose suites fail ends this program with 0",
              code == 0 and scratch.state()["tried"][0]["exit"] == 1, (code, output))
        check("a pr<n>-merged that git cannot remove is reported, and the run goes on",
              "could not be removed" in output, output)


def case_github_failures_stop_the_run():
    for name, arrange in (
            ("an unusable token", lambda github: setattr(github, "token_unusable", True)),
            ("a failed read of the open pull requests",
             lambda github: setattr(github, "open_pull_requests_failure", "HTTP 502")),
            ("a failed read of the high-priority list",
             lambda github: setattr(github, "high_priority_result",
                                    subprocess.CompletedProcess([], 1, "", "gh: boom"))),
            ("a high-priority list that is not JSON",
             lambda github: setattr(github, "high_priority_result",
                                    subprocess.CompletedProcess([], 0, "not json", "")))):
        with scratch_case() as (scratch, github):
            arrange(github)
            code, output = scratch.run()
            check(f"{name} stops the run with exit 4 and says why",
                  code == 4 and "stopped:" in output and not scratch.calls_made(), (code, output))


def case_repeated_stops_open_one_task_and_a_run_that_does_not_stop_resets_the_count():
    with scratch_case() as (scratch, github):
        github.open_pull_requests_failure = "HTTP 502"
        for _ in range(program.STOPPED_RUNS_IN_A_ROW_BEFORE_TASK - 1):
            scratch.run()
        check("stops fewer than the limit in a row open no task", scratch.tasks() == [],
              scratch.tasks())
        code, _ = scratch.run()
        tasks = scratch.tasks()
        check("the stop that reaches the limit opens one task naming the last reason",
              code == 4 and len(tasks) == 1 and tasks[0]["subject"] == program.STOPPED_TASK_SUBJECT
              and "HTTP 502" in tasks[0]["description"], tasks)
        scratch.run()
        check("a further stop opens no second task", len(scratch.tasks()) == 1, scratch.tasks())
        github.open_pull_requests_failure = None
        code, _ = scratch.run()
        check("a run that does not stop removes the count",
              code == 0 and not (scratch.state_directory / "stopped-runs-in-a-row.json").exists())

    with scratch_case() as (scratch, github):
        github.open_pull_requests_failure = "HTTP 502"
        scratch.task_list.rmdir()
        for _ in range(program.STOPPED_RUNS_IN_A_ROW_BEFORE_TASK):
            code, output = scratch.run()
        check("a task that cannot be opened is reported, and the run still exits 4",
              code == 4 and "could not be opened" in output, (code, output))

    with scratch_case() as (scratch, github):
        github.open_pull_requests_failure = "HTTP 502"
        scratch.state_directory.mkdir()
        (scratch.state_directory / "stopped-runs-in-a-row.json").mkdir()
        code, output = scratch.run()
        check("a count that cannot be written is reported, and the run still exits 4",
              code == 4 and "cannot be written" in output, (code, output))


def case_git_failures_stop_the_run():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(71, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(71, head, "2026-01-01T00:00:00Z")]
        git(scratch.clone, "remote", "set-url", "origin", str(scratch.root / "no-such-origin"))
        code, output = scratch.run()
        check("a fetch that fails stops the run with exit 4",
              code == 4 and "git fetch" in output and not scratch.calls_made(), (code, output))

    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(72, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(72, head, "2026-01-01T00:00:00Z")]
        real_git = program.git

        def merge_tree_breaks(directory, *arguments, check=True):
            if arguments[0] == "merge-tree":
                return subprocess.CompletedProcess(arguments, 128, "", "fatal: broken")
            return real_git(directory, *arguments, check=check)
        program.git = merge_tree_breaks
        code, output = scratch.run()
        check("a git merge-tree that fails, rather than finding a conflict, stops the run",
              code == 4 and "merge-tree" in output and not scratch.calls_made(), (code, output))

    with scratch_case() as (scratch, _):
        scratch.pull_request_head(73, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(73, "0" * 40, "2026-01-01T00:00:00Z")]
        code, output = scratch.run()
        check("a head GitHub listed that the fetch did not bring is passed over until it does",
              code == 0 and not scratch.calls_made(), (code, output))


def case_state_and_outputs_failures():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(81, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(81, head, "2026-01-01T00:00:00Z")]
        scratch.state_directory.mkdir()
        (scratch.state_directory / "state.json").write_text("{torn")
        code, output = scratch.run()
        check("an unreadable state file counts as empty, is reported, and the run goes on",
              code == 0 and "cannot be read" in output and len(scratch.calls_made()) == 1,
              (code, output))

    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(82, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(82, head, "2026-01-01T00:00:00Z")]
        (scratch.state_directory / "state.json").mkdir(parents=True)
        code, output = scratch.run()
        check("a state file that cannot be written stops the run before any head test run",
              code == 4 and "cannot be written" in output and not scratch.calls_made(),
              (code, output))

    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(83, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(83, head, "2026-01-01T00:00:00Z")]
        (scratch.outputs / "hr" / "store").mkdir(parents=True)
        code, output = scratch.run()
        check("a directory where a link belongs stops the run and says to remove it",
              code == 4 and f"Remove {scratch.outputs / 'hr' / 'store'}" in output
              and not scratch.calls_made(), (code, output))

    with scratch_case() as (scratch, _):
        scratch.state_directory.parent.mkdir(parents=True, exist_ok=True)
        scratch.state_directory.write_text("a file where the directory belongs")
        code, output = scratch.run()
        check("a lock that cannot be opened stops the run with exit 4",
              code == 4 and "lock" in output, (code, output))


def case_another_run_holding_the_lock_exits_0():
    with scratch_case() as (scratch, _):
        head = scratch.pull_request_head(91, "a.txt", "a\n")
        scratch.open_pull_requests = [pull_request(91, head, "2026-01-01T00:00:00Z")]
        scratch.state_directory.mkdir()
        with open(scratch.state_directory / ".lock", "a") as held:
            fcntl.flock(held.fileno(), fcntl.LOCK_EX)
            code, output = scratch.run()
        check("a run while another holds the lock exits 0 and starts nothing",
              code == 0 and not scratch.calls_made(), (code, output))


for case in (case_runs_the_first_waiting_pull_request_in_review_order,
             case_skips_a_head_a_merge_lane_already_ran_and_one_that_conflicts,
             case_a_running_test_run_starts_nothing,
             case_a_test_run_that_starts_meanwhile_holds_the_run_back,
             case_a_run_past_its_time_limit_is_stopped,
             case_a_failing_head_test_run_still_exits_0_and_a_leftover_directory_is_reported,
             case_github_failures_stop_the_run,
             case_repeated_stops_open_one_task_and_a_run_that_does_not_stop_resets_the_count,
             case_git_failures_stop_the_run,
             case_state_and_outputs_failures,
             case_another_run_holding_the_lock_exits_0):
    case()

print(f"\n{'all cases passed' if not failures else f'{len(failures)} failed: {failures}'}")
sys.exit(1 if failures else 0)
