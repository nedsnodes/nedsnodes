#!/usr/bin/env python3
"""Tests for merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py.

Real git in a scratch directory: a bare origin holding main and a pull
request's head at refs/pull/7/head, as GitHub keeps it, and a clone of that
origin as the --review-tools-worktree-at-main. The clone's scripts/ holds a
stub for each of the five steps, which logs its arguments and exits with the
code the case gives it, so no worktree is built, no Codex runs and no network
is used. The program runs with GIT_DIR pointing at a directory that does not
exist, so a case passes only if the program drops the variables that
redirect git.

Run: python3 scripts/merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge-test.py
"""

import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name(
        "git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).with_name(
    "merge-lane-pull-request-worktrees-reviewer-brief-codex-review-and-head-tests-run-without-merge.py")
STEPS = ("merge-lane-pull-request-head-and-merged-worktrees-rebuild.py",
         "merge-lane-pull-request-reviewer-brief-compose-with-facts.py",
         "merge-lane-code-review-codex-cell-run-on-pull-request-head.py",
         "merge-lane-pull-request-head-test-run-on-merged-worktree.py",
         "merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py")
GIT_ENVIRONMENT = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}

# A stand-in git that fails as a broken repository does, only when asked whether
# the trigger names a commit, and runs the real git for everything else.
FAILING_REV_PARSE_GIT = r'''#!/usr/bin/env python3
import os, sys
if sys.argv[-1] == os.environ["MERGE_LANE_RUN_WITHOUT_MERGE_TEST_GIT_TRIGGER"] + "^{commit}":
    sys.stderr.write("fatal: injected repository failure\n")
    sys.exit(128)
os.execv(os.environ["MERGE_LANE_RUN_WITHOUT_MERGE_TEST_REAL_GIT"], ["git", *sys.argv[1:]])
'''

# When MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_DIRECTORY is set, each stub
# named in MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_STEPS marks there that it
# started, and waits up to 20 seconds until all of them have, exiting 9 if they
# never do: steps run one after another never all meet.
STUB_STEP = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
step = Path(__file__).name
with open(os.environ["MERGE_LANE_RUN_WITHOUT_MERGE_TEST_STEP_LOG"], "a") as log:
    log.write(json.dumps({"step": step, "argv": sys.argv[1:],
                          "git_dir": os.environ.get("GIT_DIR")}) + "\n")
meeting = os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_DIRECTORY")
meeting_steps = os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_STEPS", "").split()
if meeting and step in meeting_steps:
    (Path(meeting) / step).touch()
    deadline = time.monotonic() + 20
    while not all((Path(meeting) / other).exists() for other in meeting_steps):
        if time.monotonic() > deadline:
            print(step + " never met the other steps")
            sys.exit(9)
        time.sleep(0.05)
    if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_HANG"):
        import signal
        def record_sigterm(signum, frame):
            (Path(meeting) / (step + ".sigterm")).touch()
            if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_IGNORE_SIGTERM") != "1":
                sys.exit(0)
        signal.signal(signal.SIGTERM, record_sigterm)
        (Path(meeting) / (step + ".pid")).write_text(str(os.getpid()))
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            time.sleep(0.05)
if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_SIGNALLED_STEP") == step:
    import signal
    os.kill(os.getpid(), signal.SIGKILL)
extra_lines = int(os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_EXTRA_LINES", "0"))
for number in range(extra_lines if not meeting or step in meeting_steps else 0):
    print(f"{step} extra line {number}")
print(step + " stub output")
sys.exit(int(os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP_EXIT", "0"))
         if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP") == step else 0)
'''

REVIEW_PLAN = "pull-request-review-plan.py"
# Appends its argv to MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_ARGV_LOG when set, then prints
# MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN, or a whole round at the Claude tier, with "head"
# set to the pull request head the program under test fetched last unless the plan names
# one, and "merged_tree" set to a CLEAN merge_into_main_conflict_check_result unless the plan
# has a "merged_tree", and exits MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_EXIT; when that is 1, it prints
# nothing and writes to stderr a refusal shaped like the real plan's, its cause on the first
# line and instructions for someone else after it, unless MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_SILENT;
# with MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_CRASH it instead crashes with a traceback.
STUB_REVIEW_PLAN = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_ARGV_LOG"):
    with open(os.environ["MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_ARGV_LOG"], "a") as log:
        log.write(json.dumps(sys.argv[1:]) + "\n")
exit_code = int(os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_EXIT", "0"))
if os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_CRASH"):
    raise ModuleNotFoundError("No module named 'injected_sibling_module'")
if exit_code == 1:
    if not os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_SILENT"):
        sys.stderr.write("pull-request-review-plan: injected refusal\n"
                         "Send this whole message to the pull request's author: injected instruction\n")
    sys.exit(1)
text = os.environ.get("MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN") or json.dumps(
    {"tier": "claude-and-codex-review-and-head-tests-tier", "delta_tier": None,
     "delta_only_review_applies": None})
try:
    plan = json.loads(text)
except ValueError:
    plan = None
if isinstance(plan, dict) and "head" not in plan:
    repository = sys.argv[sys.argv.index("--repository") + 1]
    plan["head"] = subprocess.run(
        ["git", "-C", repository, "rev-parse", "FETCH_HEAD"], capture_output=True,
        text=True, check=True).stdout.strip()
    text = json.dumps(plan)
if isinstance(plan, dict) and "merged_tree" not in plan:
    plan["merged_tree"] = {"tree": "1" * 40, "conflicting_paths": [], "error": None,
                           "merge_into_main_conflict_check_result": "CLEAN"}
    text = json.dumps(plan)
print(text)
sys.exit(exit_code)
'''

failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + detail.replace("\n", "\n      "))


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True,
                          text=True, check=True, env=GIT_ENVIRONMENT).stdout.strip()


def commit_file(repository, name):
    (repository / name).write_text(name + "\n")
    git(repository, "add", ".")
    git(repository, "commit", "-q", "-m", name)
    return git(repository, "rev-parse", "HEAD")


def build_repositories(scratch):
    """Return (checkout, main commit, nn-head-commit reviewed before, nn-head-commit, merge base)."""
    origin = scratch / "origin.git"
    author = scratch / "author"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True,
                   env=GIT_ENVIRONMENT)
    subprocess.run(["git", "init", "-q", "-b", "main", str(author)], check=True,
                   env=GIT_ENVIRONMENT)
    merge_base = commit_file(author, "base.txt")
    git(author, "checkout", "-q", "-b", "topic")
    head_reviewed_before = commit_file(author, "topic-round-1.txt")
    git(author, "push", "-q", str(origin), "main:refs/heads/main", "topic:refs/pull/7/head")
    checkout = scratch / "checkout"
    subprocess.run(["git", "clone", "-q", str(origin), str(checkout)], check=True,
                   env=GIT_ENVIRONMENT)
    # The checkout fetched the earlier nn-head-commit in the earlier round.
    git(checkout, "fetch", "-q", "origin", "refs/pull/7/head")
    head_commit = commit_file(author, "topic-round-2.txt")
    git(author, "checkout", "-q", "main")
    main_commit = commit_file(author, "main-moved-on.txt")
    git(author, "push", "-q", "--force", str(origin), "main:refs/heads/main",
        "topic:refs/pull/7/head")
    (checkout / "scripts").mkdir()
    for step in STEPS:
        (checkout / "scripts" / step).write_text(STUB_STEP)
    (checkout / "scripts" / REVIEW_PLAN).write_text(STUB_REVIEW_PLAN)
    return checkout, main_commit, head_reviewed_before, head_commit, merge_base


def run_program(scratch, checkout, helpers, specifications, *options, failing_step=None,
                failing_exit="3", number="7", environment_changes=None):
    log = scratch / "steps.log"
    log.unlink(missing_ok=True)
    specifications_file = scratch / "brief-specifications.json"
    if isinstance(specifications, str):
        specifications_file.write_text(specifications)
    elif specifications is None:
        specifications_file.unlink(missing_ok=True)
    else:
        specifications_file.write_text(json.dumps(specifications))
    completed = subprocess.run(
        [sys.executable, str(PROGRAM), number, str(specifications_file), *options,
         "--merge-lane-worktrees-and-outputs-directory", str(helpers),
         "--merge-lane-review-worktrees-directory", str(helpers / "wt"),
         "--review-tools-worktree-at-main", str(checkout)],
        capture_output=True, text=True,
        env={**{key: value for key, value in GIT_ENVIRONMENT.items()
                if not key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))},
             "GIT_DIR": str(scratch / "no-such-git-directory"),
             "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_STEP_LOG": str(log),
             "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_ARGV_LOG": str(scratch / "plan-argv.log"),
             "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP": failing_step or "",
             "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP_EXIT": failing_exit,
             **(environment_changes or {})})
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return completed, calls, specifications_file


def head_of(checkout):
    return git(checkout, "rev-parse", "HEAD")


def ran_in_order_then_together(calls, steps):
    """Whether the calls are steps[:2] in order, then the rest in any order."""
    names = [call["step"] for call in calls]
    return names[:2] == list(steps[:2]) and sorted(names[2:]) == sorted(steps[2:])


def argv_of(calls, step):
    return next((call["argv"] for call in calls if call["step"] == step), None)


class StdoutFailingFromSecondWrite:
    """A stdout whose first print succeeds and whose every later one raises BrokenPipeError."""

    def __init__(self):
        self.writes = 0

    def write(self, text):
        self.writes += 1
        if self.writes > 1:
            raise BrokenPipeError(32, "Broken pipe")
        return len(text)

    def flush(self):
        pass


def check_start_line_failure_still_runs_every_step(scratch):
    """Steps 3 to 5 run in-process, so the failure lands on step 4's start line."""
    spec = importlib.util.spec_from_file_location("run_without_merge_under_test", PROGRAM)
    program = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(program)
    ended = scratch / "start-line-failure-ended"
    ended.mkdir()

    def step_command(step, arguments, step_arguments):
        return [sys.executable, "-c",
                "import pathlib, sys; print('a line'); print('another line'); "
                "pathlib.Path(sys.argv[1]).touch()", str(ended / step)]

    program.step_command = step_command
    stdout, real_stdout = StdoutFailingFromSecondWrite(), sys.stdout
    sys.stdout = stdout
    try:
        program.run_steps_at_the_same_time(
            [(position, STEPS[position - 1], []) for position in (3, 4, 5)], None)
        outcome = "returned"
    except program.OutputCouldNotBeWritten as failure:
        outcome = f"OutputCouldNotBeWritten {failure} {failure.exit_codes}"
    except BaseException as failure:
        outcome = f"{type(failure).__name__} {failure}"
    finally:
        sys.stdout = real_stdout
    check("when stdout fails on a step's start line, every step still starts and ends, the "
          "failure is raised as OutputCouldNotBeWritten, and nothing more is written",
          outcome.startswith("OutputCouldNotBeWritten") and "{3: 0, 4: 0, 5: 0}" in outcome
          and sorted(path.name for path in ended.iterdir()) == sorted(STEPS[2:])
          and stdout.writes == 2,
          f"{outcome}; ended {sorted(path.name for path in ended.iterdir())}; "
          f"writes {stdout.writes}")


def main():
    scratch = Path(tempfile.mkdtemp(prefix="merge-lane-run-without-merge-test-")).resolve()
    try:
        checkout, main_commit, head_reviewed_before, head_commit, merge_base = (
            build_repositories(scratch))
        helpers = scratch / "merge-helpers"
        filled_in_file = (helpers / "briefs"
                          / "reviewer-brief-specifications-pr7-with-head-and-main-commits-from-origin.json")
        check_start_line_failure_still_runs_every_step(scratch)
        directory_options = ["--merge-lane-worktrees-and-outputs-directory", str(helpers),
                             "--merge-lane-review-worktrees-directory", str(helpers / "wt"),
                             "--review-tools-worktree-at-main", str(checkout)]
        first_round = {"tag": "7a", "number": 7, "title": "t", "author": "a", "tests": [],
                       "hazards": "none", "claude_reviewer": True, "overlaps": "none"}
        fix_round = {**first_round, "reviewed_before": head_reviewed_before,
                     "previous_reviews": "one review", "new_commits": "one commit",
                     "answer": "fixed"}

        check("the review tools worktree starts behind origin's main",
              head_of(checkout) == merge_base)
        completed, calls, specifications_file = run_program(scratch, checkout, helpers,
                                                            [first_round])
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
        check("a first round with no head or main runs steps 1 and 2 in order, then steps 3 "
              "to 5, and exits 0",
              completed.returncode == 0 and ran_in_order_then_together(calls, STEPS), detail)
        check("each step gets the one head and main commit, the filled-in copy, the merge "
              "base as the Codex base, the head as the Codex step's expected head, and both directory options",
              [argv_of(calls, step) for step in STEPS] == [
                  ["7", head_commit, main_commit, *directory_options],
                  [str(filled_in_file), *directory_options],
                  ["7", merge_base, "--expected-head-commit", head_commit, "--main-commit", main_commit,
                   *directory_options],
                  ["7", "--head-commit", head_commit, "--main-commit", main_commit, *directory_options],
                  ["7", "7a", head_commit, *directory_options]], detail)
        filled_in = json.loads(filled_in_file.read_text()) if filled_in_file.exists() else None
        check("the filled-in copy is the entry with origin's full head and main added",
              filled_in == [{**first_round, "head": head_commit, "main": main_commit}],
              f"{filled_in}")
        check("the brief specifications file given is not changed",
              json.loads(specifications_file.read_text()) == [first_round])
        check("the review tools worktree is moved to origin's main",
              head_of(checkout) == main_commit, head_of(checkout))
        check("GIT_DIR does not reach the steps",
              all(call["git_dir"] is None for call in calls), detail)
        check("the output names the commits, passes each step's output through and says "
              "nothing was merged",
              f"PR 7: head {head_commit}, main {main_commit}, Codex review base {merge_base} "
              f"(merge base)" in completed.stdout
              and all(f"{step} stub output" in completed.stdout for step in STEPS[:2])
              and all(f"step {position} of 5 | {step} stub output" in completed.stdout
                      for position, step in enumerate(STEPS[2:], start=3))
              and completed.stdout.rstrip().endswith(
                  "PR 7: all 5 steps exited 0; nothing was merged."), detail)

        completed, calls, _ = run_program(scratch, checkout, helpers,
                                          [{**first_round, "claude_reviewer": False}])
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
        check("an entry whose claude_reviewer is false runs steps 1 to 4, skips step 5 and says "
              "why, and exits 0",
              completed.returncode == 0 and ran_in_order_then_together(calls, STEPS[:4])
              and f"step 5 of 5: {STEPS[4]}: skipped, because the entry's claude_reviewer is "
                  f"false" in completed.stdout
              and completed.stdout.rstrip().endswith(
                  "PR 7: steps 1, 2, 3, 4 exited 0 and step 5 was skipped, as intended, for the "
                  "reason on each skipped step's line above; nothing was merged."),
              detail)

        no_reviewer = ("the review plan puts this round at no-reviewer-tier, which calls for "
                       "no reviewer")
        reviewed_before_option = ("--head-commit-reviewed-before", head_reviewed_before)
        for case, entry, options, plan in (
                ("a whole round the review plan puts at no-reviewer-tier", first_round, (),
                 {"tier": "no-reviewer-tier", "delta_tier": None,
                  "delta_only_review_applies": None}),
                ("a fix-round reviewed by its new commits alone, whose delta tier is "
                 "no-reviewer-tier", fix_round, reviewed_before_option,
                 {"tier": "claude-and-codex-review-and-head-tests-tier",
                  "delta_tier": "no-reviewer-tier", "delta_only_review_applies": True,
                  "earlier_reviewed_head": head_reviewed_before})):
            (scratch / "plan-argv.log").unlink(missing_ok=True)
            completed, calls, _ = run_program(
                scratch, checkout, helpers, [entry], *options,
                environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(plan)})
            plan_argv = (scratch / "plan-argv.log").read_text().splitlines()
            check(f"{case}: the review plan is asked for pull request 7 in the review tools "
                  f"worktree, as JSON",
                  [json.loads(line) for line in plan_argv]
                  == [["--pull-request", "7", "--repository", str(checkout), "--json"]],
                  f"{plan_argv}")
            detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
            check(f"{case} runs steps 1, 2 and 4, runs neither Codex nor the Claude reviewer, "
                  f"says why, and exits 0",
                  completed.returncode == 0
                  and [call["step"] for call in calls] == [STEPS[0], STEPS[1], STEPS[3]]
                  and f"step 3 of 5: {STEPS[2]}: skipped, because {no_reviewer}."
                  in completed.stdout
                  and f"step 5 of 5: {STEPS[4]}: skipped, because {no_reviewer}."
                  in completed.stdout
                  and "review tier of this round no-reviewer-tier" in completed.stdout
                  and completed.stdout.rstrip().endswith(
                      "PR 7: steps 1, 2, 4 exited 0 and steps 3 and 5 were skipped, as "
                      "intended, for the reason on each skipped step's line above; nothing "
                      "was merged."), detail)

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [fix_round], *reviewed_before_option,
            environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(
                {"tier": "no-reviewer-tier",
                 "delta_tier": "claude-and-codex-review-and-head-tests-tier",
                 "delta_only_review_applies": True,
                 "earlier_reviewed_head": head_reviewed_before})})
        check("a fix-round whose delta tier calls for reviewers runs all five steps, though the "
              "whole pull request is at no-reviewer-tier",
              completed.returncode == 0 and ran_in_order_then_together(calls, STEPS),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        delta_plan_at_no_reviewer_tier = {
            "tier": "claude-and-codex-review-and-head-tests-tier",
            "delta_tier": "no-reviewer-tier", "delta_only_review_applies": True,
            "earlier_reviewed_head": head_reviewed_before}
        for case, entry, options, plan in (
                ("a whole run, started without --head-commit-reviewed-before, given a plan "
                 "whose delta tier is no-reviewer-tier", first_round, (),
                 delta_plan_at_no_reviewer_tier),
                ("a fix-round whose plan's delta starts from another earlier reviewed head",
                 fix_round, reviewed_before_option,
                 {**delta_plan_at_no_reviewer_tier, "earlier_reviewed_head": merge_base})):
            completed, calls, _ = run_program(
                scratch, checkout, helpers, [entry], *options,
                environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(plan)})
            check(f"{case} takes the plan's whole tier and runs all five steps",
                  completed.returncode == 0 and ran_in_order_then_together(calls, STEPS)
                  and "review tier of this round claude-and-codex-review-and-head-tests-tier"
                  in completed.stdout,
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        other_head = "0" * 40
        completed, calls, _ = run_program(
            scratch, checkout, helpers, [first_round],
            environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(
                {"tier": "no-reviewer-tier", "delta_tier": None,
                 "delta_only_review_applies": None, "head": other_head})})
        check("a review plan for another head than the one this run fetched exits 2 before any "
              "step, naming both heads and saying to run again",
              completed.returncode == 2 and calls == []
              and completed.stdout.startswith("PR 7: no step run: ")
              and f"its plan is for head '{other_head}', not for this run's head {head_commit}"
              in completed.stdout
              and "Run this program again with the same arguments." in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [first_round],
            environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_EXIT": "3"})
        check("a review plan that exits 3 has still printed its plan, so every step runs",
              completed.returncode == 0 and ran_in_order_then_together(calls, STEPS),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        user_text_start = ("tell the user this text, adding anything you already tried: \"On "
                           + socket.gethostname() + ", the review of pull request 7 stopped "
                           "before any step ran, because main's "
                           "scripts/pull-request-review-plan.py exited 1")
        subagent_line = ("If you are a subagent, pass that text, with anything you already "
                         "tried, to the agent that dispatched you instead of telling the "
                         "user.\n")
        for case, changes, says in (
                ("refuses, its whole message in the status line and only its first line, the "
                 "cause, in the text for the user",
                 {"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_EXIT": "1"},
                 "exited 1, so this round's review tier is not known. The review plan said: "
                 "pull-request-review-plan: injected refusal\nSend this whole message to the "
                 "pull request's author: injected instruction\nIf the review plan's message, "
                 "quoted above after \"The review plan said:\", names a cause you can fix, "
                 "fix it, then run this program again once with the same arguments.\nIf it "
                 "names no cause you can fix, or this program refuses this way again after "
                 "your fix, " + user_text_start + ", so the review tier is not known; the "
                 "review cannot start until that failure is fixed. It said: "
                 "pull-request-review-plan: injected refusal\"\n" + subagent_line),
                ("crashes with a traceback, only the traceback's last line, the exception, "
                 "in the text for the user",
                 {"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_CRASH": "1"},
                 "review cannot start until that failure is fixed. It said: "
                 "ModuleNotFoundError: No module named 'injected_sibling_module'\"\n"
                 + subagent_line),
                ("exits 1 saying nothing",
                 {"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_EXIT": "1",
                  "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN_SILENT": "1"},
                 "exited 1, so this round's review tier is not known. The review plan said "
                 "nothing on stderr.\nTell the user this text: \"On " + socket.gethostname()
                 + ", the review of pull request 7 stopped before any step ran, because "
                 "main's scripts/pull-request-review-plan.py exited 1 and said nothing, so "
                 "the review tier is not known; the review cannot start until that failure "
                 "is fixed.\"\nIf you are a subagent, pass that text to the agent that "
                 "dispatched you instead of telling the user.\n"),
                ("prints no JSON", {"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": "not json"},
                 "but its output is not a plan with this round's tier"),
                ("prints a plan with no tier",
                 {"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(
                     {"tier": None, "delta_tier": None, "delta_only_review_applies": None})},
                 "but its plan's tier field for this round holds None, not a tier name such "
                 "as 'no-reviewer-tier'")):
            completed, calls, _ = run_program(scratch, checkout, helpers, [first_round],
                                              environment_changes=changes)
            check(f"a review plan that {case} exits 2 before any step, saying why",
                  completed.returncode == 2 and calls == []
                  and completed.stdout.startswith("PR 7: no step run: ")
                  and says in completed.stdout,
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        whole_round_plan = {"tier": "claude-and-codex-review-and-head-tests-tier", "delta_tier": None,
                            "delta_only_review_applies": None}
        clean_git_merged_tree = {"tree": "1" * 40, "conflicting_paths": [], "error": None}
        def run_again_lines(result):
            return ("so it is not known whether pull request 7's head " + head_commit
                    + " merges into main.\nRun this program again in a minute with the "
                    "same arguments; it fetches the head again itself, and this cause usually "
                    "passes.\nIf this was the third run in a row refused this way, stop running "
                    "it and tell the user this text: \"On "
                    + socket.gethostname() + ", the review of pull request 7 cannot "
                    "start: three tries a minute apart could not learn from GitHub "
                    "whether its head merges into main (" + result + ").\"\nIf you are a "
                    "subagent, pass that text to the agent that dispatched you instead of "
                    "telling the user.\n")
        for case, merged_tree, says in (
                ("CONFLICT, as when GitHub reports CONFLICTING for a head git merges cleanly",
                 {**clean_git_merged_tree, "merge_into_main_conflict_check_result": "CONFLICT"},
                 "PR 7: no step run: the review plan's "
                 "merged_tree.merge_into_main_conflict_check_result is CONFLICT: pull request 7's "
                 "head " + head_commit + " conflicts with main, by git merge-tree or by GitHub, "
                 "as the plan's merged tree line says, and GitHub refuses to merge it, so a "
                 "review of this head could never merge.\n"
                 "Send the pull request's author agent-seat, with Claude Code's SendMessage "
                 "tool, this text: \"Pull request 7 conflicts with main at " + head_commit
                 + ", so GitHub will not merge it and its review did not start. Merge main into "
                 "its branch and push; the merge-lane then reviews the new nn-head-commit.\"\n"
                 "If the user opened the pull request, or no live agent-seat did, tell the user "
                 "that text instead.\nIf you are a subagent, pass that text to the agent that "
                 "dispatched you instead.\nThen leave the pull request until its author pushes a "
                 "new nn-head-commit.\n"),
                ("UNKNOWN, as when GitHub still answers UNKNOWN after the plan's reads",
                 {**clean_git_merged_tree, "merge_into_main_conflict_check_result": "UNKNOWN"},
                 "PR 7: no step run: the review plan's "
                 "merged_tree.merge_into_main_conflict_check_result is UNKNOWN: GitHub had not "
                 "yet worked out whether the head merges into main, after the plan read its "
                 "answer several times, " + run_again_lines("UNKNOWN")),
                ("UNREADABLE, as when gh fails on a read again",
                 {**clean_git_merged_tree, "merge_into_main_conflict_check_result": "UNREADABLE"},
                 "PR 7: no step run: the review plan's "
                 "merged_tree.merge_into_main_conflict_check_result is UNREADABLE: gh failed "
                 "when the plan read GitHub's answer a second or later time, or the pull "
                 "request's head moved between those reads, "
                 + run_again_lines("UNREADABLE")),
                ("UNREADABLE because git merge-tree failed, which no retry in a minute clears",
                 {**clean_git_merged_tree, "error": "fatal: injected merge-tree failure",
                  "merge_into_main_conflict_check_result": "UNREADABLE",
                  "merge_into_main_unreadable_cause": "git_merge_tree_failed"},
                 "PR 7: no step run: the review plan's "
                 "merged_tree.merge_into_main_conflict_check_result is UNREADABLE: git merge-tree "
                 "could not merge pull request 7's head " + head_commit + " into origin/main "
                 "(fatal: injected merge-tree failure), so it is not known whether the head merges "
                 "into main.\nIf git's error names a commit or object missing from this checkout, "
                 "run git fetch origin in it, then run this program again with the same arguments.\n"
                 "Otherwise, or if the next run is refused the same way, stop running it and tell "
                 "the user this text: \"On " + socket.gethostname() + ", the review of pull request "
                 "7 cannot start: git merge-tree could not merge its head " + head_commit + " into "
                 "main (fatal: injected merge-tree failure).\"\n"),
                ("UNREADABLE because the pull request moved between the plan's reads",
                 {**clean_git_merged_tree, "merge_into_main_conflict_check_result": "UNREADABLE",
                  "merge_into_main_unreadable_cause": "pull_request_changed_between_reads"},
                 "PR 7: no step run: the review plan's "
                 "merged_tree.merge_into_main_conflict_check_result is UNREADABLE: pull request 7 "
                 "was pushed or retargeted while the plan read GitHub's answer, so the answer is "
                 "about another merge than head " + head_commit + " into main.\nRun this program "
                 "again now with the same arguments; it reads the pull request's new head and base "
                 "branch.\n"),
                ("absent", clean_git_merged_tree,
                 "the review plan's merged_tree.merge_into_main_conflict_check_result holds "
                 "None, not one of CLEAN, CONFLICT, UNKNOWN or UNREADABLE"),
                ("a value outside the list", {**clean_git_merged_tree,
                                              "merge_into_main_conflict_check_result": "MERGEABLE"},
                 "holds 'MERGEABLE', not one of CLEAN, CONFLICT, UNKNOWN or UNREADABLE")):
            completed, calls, _ = run_program(
                scratch, checkout, helpers, [first_round],
                environment_changes={"MERGE_LANE_RUN_WITHOUT_MERGE_TEST_PLAN": json.dumps(
                    {**whole_round_plan, "merged_tree": merged_tree})})
            check(f"a review plan whose merge_into_main_conflict_check_result is {case} exits 2 "
                  f"and starts no step, saying why",
                  completed.returncode == 2 and calls == [] and says in completed.stdout,
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [{**fix_round, "head": head_commit[:10],
                                          "main": main_commit,
                                          "reviewed_before": head_reviewed_before[:10]}],
            "--head-commit-reviewed-before", head_reviewed_before[:12])
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
        check("a fix-round's Codex base is the full nn-head-commit reviewed before, its expected head the "
              "full head commit, and abbreviated commits in the file and the option are accepted",
              completed.returncode == 0 and len(calls) == 5
              and argv_of(calls, STEPS[2]) == ["7", head_reviewed_before, "--expected-head-commit", head_commit,
                                               "--main-commit", main_commit, *directory_options]
              and "(nn-head-commit reviewed before)" in completed.stdout, detail)
        filled_in = json.loads(filled_in_file.read_text())
        check("a head named in the file is replaced by its full commit in the filled-in copy",
              filled_in[0]["head"] == head_commit and filled_in[0]["main"] == main_commit,
              f"{filled_in}")
        check("an abbreviated reviewed_before is written into the filled-in copy as the full "
              "commit the Codex review runs from",
              filled_in[0]["reviewed_before"] == head_reviewed_before, f"{filled_in}")

        stand_in_directory = scratch / "failing-rev-parse-git"
        stand_in_directory.mkdir()
        (stand_in_directory / "git").write_text(FAILING_REV_PARSE_GIT)
        (stand_in_directory / "git").chmod(0o755)
        completed, calls, _ = run_program(
            scratch, checkout, helpers, [fix_round],
            "--head-commit-reviewed-before", head_reviewed_before,
            environment_changes={
                "PATH": f"{stand_in_directory}{os.pathsep}{GIT_ENVIRONMENT['PATH']}",
                "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_REAL_GIT": shutil.which("git"),
                "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_GIT_TRIGGER": head_reviewed_before})
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
        check("git failing while resolving --head-commit-reviewed-before exits 2 with git's "
              "exit code and error, not as a commit missing from the checkout",
              completed.returncode == 2 and calls == []
              and "exit 128: fatal: injected repository failure" in completed.stdout
              and "is not a commit in" not in completed.stdout, detail)

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [fix_round],
            "--head-commit-reviewed-before", git(checkout, "rev-parse", f"{head_reviewed_before}^{{tree}}"))
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
        check("a tree given as --head-commit-reviewed-before exits 2 with git's error and its own "
              "instructions, not as a commit missing from the checkout",
              completed.returncode == 2 and calls == []
              and "expected commit type" in completed.stdout
              and "is not a commit in" not in completed.stdout
              and "If git's error says the value is not a commit, correct "
                  "--head-commit-reviewed-before" in completed.stdout
              and "If the message above names a cause you can fix" not in completed.stdout, detail)

        for field, expected in (("head", head_commit), ("main", main_commit)):
            completed, calls, _ = run_program(
                scratch, checkout, helpers,
                [{**first_round, field: git(checkout, "rev-parse", f"{expected}^{{tree}}")}])
            detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
            check(f"a tree in the entry's {field} exits 2 with git's error, naming the field and "
                  f"origin's {field} commit it should be",
                  completed.returncode == 2 and calls == []
                  and "expected commit type" in completed.stdout
                  and f"the brief specifications file's entry's {field}," in completed.stdout
                  and f"it should be origin's {field} commit, {expected}." in completed.stdout
                  and f"delete {field} from the entry, and this program fills it in" in completed.stdout,
                  detail)

        for position, step in enumerate(STEPS[:2], start=1):
            completed, calls, _ = run_program(scratch, checkout, helpers, [first_round],
                                              failing_step=step, failing_exit="5")
            detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
            check(f"step {position} failing stops the run there, names the step and its exit "
                  f"code, and exits 1",
                  completed.returncode == 1
                  and [call["step"] for call in calls] == list(STEPS[:position])
                  and f"PR 7: stopped at step {position} of 5, {step}, which exited 5; "
                      f"no later step ran, and nothing was merged." in completed.stdout,
                  detail)

        meeting = scratch / "meeting"

        def run_with_meeting(entry, failing_step, meeting_steps):
            shutil.rmtree(meeting, ignore_errors=True)
            meeting.mkdir()
            return run_program(
                scratch, checkout, helpers, [entry], failing_step=failing_step,
                failing_exit="5", environment_changes={
                    "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_DIRECTORY": str(meeting),
                    "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_STEPS": " ".join(meeting_steps)})

        for position, step in enumerate(STEPS[2:], start=3):
            completed, calls, _ = run_with_meeting(first_round, step, STEPS[2:])
            detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}"
            others = [f"step {other} exited 0, so its review is posted;" if other == 5
                      else f"step {other} exited 0;" for other in (3, 4, 5) if other != position]
            check(f"step {position} failing while the other two of steps 3 to 5 run with it "
                  f"names it, its exit code and what the other two did, and exits 1",
                  completed.returncode == 1 and ran_in_order_then_together(calls, STEPS)
                  and f"step {position}, {step}, exited 5" in completed.stdout
                  and all(other in completed.stdout for other in others)
                  and "never met the other steps" not in completed.stdout
                  and completed.stdout.count("nothing was merged.") == 1, detail)
            expected_arguments = {3: ["7", merge_base, "--expected-head-commit", head_commit, "--main-commit", main_commit], 4: ["7", "--head-commit", head_commit, "--main-commit", main_commit],
                                  5: ["7", "7a", head_commit]}
            rerun_line = (f"  step {position}: "
                          + shlex.join([sys.executable, str(checkout / "scripts" / step),
                                        *expected_arguments[position], *directory_options]))
            check(f"step {position} failing ends with that step's own command, with the same "
                  f"commits, and no other step's",
                  completed.stdout.rstrip().endswith(rerun_line)
                  and all(f"  step {other}: " not in completed.stdout
                          for other in (3, 4, 5) if other != position),
                  f"expected last line {rerun_line!r}\n{detail}")

        completed, calls, _ = run_with_meeting({**first_round, "claude_reviewer": False},
                                               STEPS[3], STEPS[2:4])
        check("a failed step, with step 5 skipped, says step 5 was skipped",
              completed.returncode == 1
              and f"PR 7: step 3 exited 0; step 4, {STEPS[3]}, exited 5; step 5 was skipped; "
                  f"nothing was merged." in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")
        check("a failed step 4's rerun command uses the same commits, main included",
              "the command uses the same commits" in completed.stdout
              and shlex.join(["--main-commit", main_commit]) in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [first_round], environment_changes={
                "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_SIGNALLED_STEP": STEPS[3]})
        check("a step killed by a signal, whose exit code is negative, counts as failed",
              completed.returncode == 1
              and f"step 4, {STEPS[3]}, exited -9" in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        completed, calls, _ = run_program(
            scratch, checkout, helpers, [first_round], environment_changes={
                "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_EXTRA_LINES": "3000"})
        check("every line of steps 3 to 5 is passed through before the run's last line",
              completed.returncode == 0
              and all(f"step {position} of 5 | {step} extra line 2999" in completed.stdout
                      for position, step in enumerate(STEPS[2:], start=3))
              and completed.stdout.rstrip().endswith(
                  "PR 7: all 5 steps exited 0; nothing was merged."),
              f"exit {completed.returncode}\n{completed.stdout[-2000:]}{completed.stderr}")

        program_environment = {
            **{key: value for key, value in GIT_ENVIRONMENT.items()
               if not key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))},
            "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_STEP_LOG": str(scratch / "steps.log"),
            "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_DIRECTORY": str(meeting),
            "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_MEETING_STEPS": " ".join(STEPS[2:])}

        def alive(pid):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return False
            return True

        def interrupt_while_steps_run(ignore_sigterm):
            """Return (step pids, pids still running after, the program's exit code, seconds
            from the interrupt to its end)."""
            shutil.rmtree(meeting, ignore_errors=True)
            meeting.mkdir()
            (scratch / "brief-specifications.json").write_text(json.dumps([first_round]))
            interrupted = subprocess.Popen(
                [sys.executable, str(PROGRAM), "7", str(scratch / "brief-specifications.json"),
                 *directory_options], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env={**program_environment, "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_HANG": "1",
                     "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_IGNORE_SIGTERM": ignore_sigterm})
            pid_files = [meeting / (step + ".pid") for step in STEPS[2:]]
            deadline = time.monotonic() + 30
            while not all(pid_file.exists() and pid_file.read_text() for pid_file in pid_files):
                if time.monotonic() > deadline or interrupted.poll() is not None:
                    break
                time.sleep(0.05)
            step_pids = [int(pid_file.read_text()) for pid_file in pid_files
                         if pid_file.exists() and pid_file.read_text()]
            interrupted_at = time.monotonic()
            interrupted.send_signal(signal.SIGINT)
            try:
                interrupted.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                interrupted.kill()
                interrupted.communicate()
            took = time.monotonic() - interrupted_at
            time.sleep(0.5)
            still_running = [pid for pid in step_pids if alive(pid)]
            for pid in still_running:
                os.kill(pid, signal.SIGKILL)
            return step_pids, still_running, interrupted.returncode, took

        step_pids, still_running, exit_code, _ = interrupt_while_steps_run("0")
        sigterm_files = sorted(path.name for path in meeting.glob("*.sigterm"))
        check("an interrupt while steps 3 to 5 run stops all three steps, sending SIGTERM to "
              "step 5 alone",
              len(step_pids) == 3 and still_running == [] and exit_code != 0
              and sigterm_files == [STEPS[4] + ".sigterm"],
              f"step pids {step_pids}, still running {still_running}, exit {exit_code}, "
              f"SIGTERM received by {sigterm_files}")

        step_pids, still_running, exit_code, took = interrupt_while_steps_run("1")
        check("an interrupt kills step 5 when it is still running after SIGTERM, within "
              "about 10 seconds",
              len(step_pids) == 3 and still_running == [] and exit_code != 0
              and (meeting / (STEPS[4] + ".sigterm")).exists() and 9 <= took < 30,
              f"step pids {step_pids}, still running {still_running}, exit {exit_code}, "
              f"took {took:.1f} seconds")

        def close_stdout_while_steps_run(failing_step, failing_exit, signalled_step=""):
            """Run the program with nothing reading its stdout, then close that pipe."""
            shutil.rmtree(meeting, ignore_errors=True)
            meeting.mkdir()
            (scratch / "brief-specifications.json").write_text(json.dumps([first_round]))
            stdout_closed = subprocess.Popen(
                [sys.executable, str(PROGRAM), "7", str(scratch / "brief-specifications.json"),
                 *directory_options], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={**program_environment,
                     "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_EXTRA_LINES": "10000",
                     "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP": failing_step,
                     "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_FAILING_STEP_EXIT": failing_exit,
                     "MERGE_LANE_RUN_WITHOUT_MERGE_TEST_SIGNALLED_STEP": signalled_step})
            started_files = [meeting / step for step in STEPS[2:]]
            deadline = time.monotonic() + 30
            while not all(started_file.exists() for started_file in started_files):
                if time.monotonic() > deadline or stdout_closed.poll() is not None:
                    break
                time.sleep(0.05)
            # Nothing has read the program's stdout, so its pipe is full or filling; closing
            # the reading end makes every later write fail.
            stdout_closed.stdout.close()
            try:
                stdout_closed.wait(timeout=60)
                ended = True
            except subprocess.TimeoutExpired:
                stdout_closed.kill()
                stdout_closed.wait()
                ended = False
            stderr = stdout_closed.stderr.read().decode(errors="replace")
            stdout_closed.stderr.close()
            return ended, stdout_closed.returncode, stderr

        ended, returncode, stderr = close_stdout_while_steps_run(STEPS[3], "3")
        check("when the program's stdout closes while steps 3 to 5 print, it keeps reading "
              "their output, so it ends, and exits 1 naming the error",
              ended and returncode == 1
              and f"PR 7: the stdout of scripts/{PROGRAM.name} failed while its steps 3 to 5 "
                  f"ran at the same time ([Errno 32] Broken pipe)" in stderr
              and f"  step 3 exited 0: read its records in "
                  f"{helpers / 'cx' / ('pr7-' + merge_base[:8])}, and do not run it again\n"
                  in stderr
              and f"  step 4 exited 3: run it alone, with the same commits, to see its "
                  f"message: {shlex.join([sys.executable, str(checkout / 'scripts' / STEPS[3]), '7', '--head-commit', head_commit, '--main-commit', main_commit, *directory_options])}\n"
                  in stderr
              and f"  step 5 exited 0: read its records in "
                  f"{helpers / 'claude-reviews' / ('pr7-' + head_commit)}*, and do not run it "
                  f"again, because it has posted its Claude review\n" in stderr
              and stderr.count(sys.executable) == 1
              and "may have posted" not in stderr,
              f"ended {ended}, exit {returncode}\n{stderr[-2000:]}")

        ended, returncode, stderr = close_stdout_while_steps_run(STEPS[4], "1")
        claude_reviews = helpers / "claude-reviews" / ("pr7-" + head_commit)
        check("when the program's stdout fails and step 5 exited nonzero, its line says the "
              "review may be posted even so, and runs the step again only when none is",
              ended and returncode == 1
              and f"  step 5 exited 1, and may have posted its Claude review even so: if "
                  f"{claude_reviews}* holds a posted.txt, read it, and if it shows a posted "
                  f"review or cannot tell, check the pull request's reviews on GitHub; run the "
                  f"step alone, with the same commits, only when no review of it is posted: "
                  f"{shlex.join([sys.executable, str(checkout / 'scripts' / STEPS[4]), '7', str(first_round['tag']), head_commit, *directory_options])}\n"
                  in stderr,
              f"ended {ended}, exit {returncode}\n{stderr[-2000:]}")

        ended, returncode, stderr = close_stdout_while_steps_run(STEPS[2], "2",
                                                                 signalled_step=STEPS[4])
        check("when the program's stdout fails, a signal killed step 5 and step 3 exited 2, "
              "step 5's line says the review may be posted even so, and step 3's does not",
              ended and returncode == 1
              and f"  step 5 exited -{signal.SIGKILL.value}, and may have posted its Claude "
                  f"review even so: if {claude_reviews}* holds a posted.txt" in stderr
              and "  step 3 exited 2: run it alone, with the same commits, to see its message: "
                  in stderr,
              f"ended {ended}, exit {returncode}\n{stderr[-2000:]}")

        generic_instruction = ("If the message above names a cause you can fix, fix it and "
                               "run this again.\nOtherwise, tell the user this message.")
        correct_the_file = "Correct the file and run this again."
        file_or_flag = ("Correct whichever of the two is wrong, the file's entry or the "
                        "--head-commit-reviewed-before option, which a first round leaves out, "
                        "and run this again.")
        def rewrite_or_delete(field, commit):
            return (f"If the entry's judgments hold for {commit}, delete {field} from the "
                    f"entry, and this program fills it in.\n"
                    f"If they do not, rewrite the judgments for {commit} and delete {field} "
                    f"from the entry.\nThen run this again.")
        # The instruction each refusal over the file must end with, when not correct_the_file.
        refusal_instructions = {
            "a head that is not origin's head": rewrite_or_delete("head", head_commit),
            "a head that names no commit": rewrite_or_delete("head", head_commit),
            "a main that is not origin's main": rewrite_or_delete("main", main_commit),
            "a fix-round entry without --head-commit-reviewed-before": file_or_flag,
            "--head-commit-reviewed-before with a first-round entry": file_or_flag,
            "a reviewed_before that differs from --head-commit-reviewed-before": file_or_flag,
        }
        specification_refusals = [
            ("a head that is not origin's head", [{**first_round, "head": head_reviewed_before}],
             [], f"its head is {head_reviewed_before}, but origin's head commit is "
                 f"{head_commit}"),
            ("a main that is not origin's main", [{**first_round, "main": merge_base}], [],
             f"its main is {merge_base}, but origin's main commit is {main_commit}"),
            ("a head that names no commit", [{**first_round, "head": "no-such-commit"}], [],
             "its head is no-such-commit"),
            ("two entries", [first_round, {**first_round, "number": 8}], [],
             "exactly one entry"),
            ("an entry for another pull request", [{**first_round, "number": 8}], [],
             "its one entry is not for pull request 7"),
            ("a first-round entry with no tag or hazards",
             [{k: v for k, v in first_round.items() if k not in ("tag", "hazards")}], [],
             "its entry has no tag, hazards, which the brief step reads"),
            ("an entry with no claude_reviewer",
             [{k: v for k, v in first_round.items() if k != "claude_reviewer"}], [],
             "its entry has no claude_reviewer"),
            ("an entry whose claude_reviewer is not true or false",
             [{**first_round, "claude_reviewer": "yes"}], [],
             "its claude_reviewer is 'yes', not true or false"),
            ("a fix-round entry without --head-commit-reviewed-before", [fix_round], [],
             "but --head-commit-reviewed-before was not given"),
            ("--head-commit-reviewed-before with a first-round entry", [first_round],
             ["--head-commit-reviewed-before", head_reviewed_before],
             "but its entry has no reviewed_before"),
            ("a fix-round entry with no previous_reviews, new_commits or answer",
             [{k: v for k, v in fix_round.items()
               if k not in ("previous_reviews", "new_commits", "answer")}],
             ["--head-commit-reviewed-before", head_reviewed_before],
             "its entry has no previous_reviews, new_commits, answer, which the brief step "
             "reads"),
            ("a fix-round entry with no answer", [{k: v for k, v in fix_round.items()
                                                    if k != "answer"}],
             ["--head-commit-reviewed-before", head_reviewed_before],
             "its entry has no answer, which the brief step reads"),
            ("a reviewed_before that differs from --head-commit-reviewed-before",
             [{**fix_round, "reviewed_before": merge_base}],
             ["--head-commit-reviewed-before", head_reviewed_before],
             f"its reviewed_before is {merge_base}, but --head-commit-reviewed-before is "
             f"{head_reviewed_before}"),
        ]
        other_refusals = [
            ("--head-commit-reviewed-before that names no commit", [fix_round],
             ["--head-commit-reviewed-before", "no-such-commit"],
             "--head-commit-reviewed-before no-such-commit is not a commit"),
            ("a brief specifications file that is not JSON", "[{not json", [],
             "could not read the brief specifications file"),
            ("a missing brief specifications file", None, [],
             "could not read the brief specifications file"),
        ]
        # Behind origin's main again, so a refusal that moved it would show.
        git(checkout, "checkout", "-q", "--detach", merge_base)
        filled_in_file.unlink()
        for name, specifications, options, expected in specification_refusals + other_refusals:
            completed, calls, _ = run_program(scratch, checkout, helpers, specifications,
                                              *options)
            check(f"{name} exits 2 before any step runs, without moving the review tools "
                  f"worktree or writing the filled-in copy",
                  completed.returncode == 2 and calls == []
                  and completed.stdout.startswith("PR 7: no step run: ")
                  and expected in completed.stdout
                  and head_of(checkout) == merge_base and not filled_in_file.exists(),
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")
            if (name, specifications, options, expected) in specification_refusals:
                instruction = refusal_instructions.get(name, correct_the_file)
                check(f"{name} ends with its one instruction and not the generic one",
                      completed.stdout.rstrip().endswith(instruction)
                      and generic_instruction not in completed.stdout, completed.stdout)

        completed, _, _ = run_program(scratch, checkout, helpers, [fix_round],
                                      "--head-commit-reviewed-before", "no-such-commit")
        check("a --head-commit-reviewed-before that names no commit gets its own instructions, "
              "not the generic one",
              "If the commit is right, fetch it into" in completed.stdout
              and completed.stdout.rstrip().endswith(
                  "run this again with --head-commit-reviewed-before set to the nn-head-commit "
                  "that was reviewed before.")
              and generic_instruction not in completed.stdout, completed.stdout)
        completed, _, _ = run_program(scratch, checkout, helpers, "[{not json")
        check("an unreadable brief specifications file gets the generic instruction alone",
              completed.stdout.rstrip().endswith(generic_instruction)
              and correct_the_file not in completed.stdout, completed.stdout)

        completed, calls, _ = run_program(scratch, checkout, helpers,
                                          [{**first_round, "number": 9}], number="9")
        check("a pull request origin has no head for exits 2 before any step runs, with the "
              "generic instruction",
              completed.returncode == 2 and calls == []
              and "git fetch -q origin refs/pull/9/head" in completed.stdout
              and completed.stdout.rstrip().endswith(generic_instruction),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        helpers.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(helpers / "briefs", ignore_errors=True)
        (helpers / "briefs").write_text("a file where the briefs directory belongs\n")
        completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
        (helpers / "briefs").unlink()
        check("a filled-in copy that cannot be written exits 2 before any step runs, without "
              "moving the review tools worktree",
              completed.returncode == 2 and calls == []
              and "could not write the brief specifications with head and main filled in"
                  in completed.stdout
              and completed.stdout.rstrip().endswith(generic_instruction)
              and head_of(checkout) == merge_base,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        # An untracked file where main has a tracked one makes the checkout refuse.
        in_the_way = checkout / "main-moved-on.txt"
        in_the_way.write_text("not main's content\n")
        completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
        in_the_way.unlink()
        check("a checkout that would overwrite changes in the review tools worktree exits 2 "
              "before any step runs, with the one instruction to tell the user and keep the "
              "changes, and not the generic one",
              completed.returncode == 2 and calls == []
              and f"git checkout -q --no-overwrite-ignore --detach {main_commit} in {checkout} exited"
                  in completed.stdout
              and completed.stdout.rstrip().endswith(
                  f"Tell the user this message and wait for the user's answer. Leave the "
                  f"changes in {checkout} as they are, whatever git suggests above: do not "
                  f"move, remove, discard, stash or overwrite them, because they may be "
                  f"someone's unsaved work.")
              and generic_instruction not in completed.stdout
              and head_of(checkout) == merge_base,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        # The same file, ignored: without --no-overwrite-ignore, git replaces it with main's,
        # and the only copy is lost.
        exclude = Path(git(checkout, "rev-parse", "--path-format=absolute",
                           "--git-common-dir")) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude_before = exclude.read_text() if exclude.exists() else None
        exclude.write_text("main-moved-on.txt\n")
        in_the_way.write_text("the only copy\n")
        completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
        survived = in_the_way.read_text()
        in_the_way.unlink()
        if exclude_before is None:
            exclude.unlink()
        else:
            exclude.write_text(exclude_before)
        check("a checkout over an ignored file at a path main tracks exits 2 before any step runs, "
              "with the instruction to tell the user and keep the changes, and the file survives",
              completed.returncode == 2 and calls == []
              and "main-moved-on.txt" in completed.stdout
              and completed.stdout.rstrip().endswith(
                  "because they may be someone's unsaved work.")
              and survived == "the only copy\n"
              and head_of(checkout) == merge_base,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}\n{survived}")

        # A held index lock makes the checkout fail for a reason other than local changes.
        index_lock = Path(git(checkout, "rev-parse", "--absolute-git-dir")) / "index.lock"
        index_lock.write_text("")
        completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
        index_lock.unlink()
        check("a checkout that fails for another reason exits 2 with the generic instruction "
              "alone",
              completed.returncode == 2 and calls == []
              and f"git checkout -q --no-overwrite-ignore --detach {main_commit} in {checkout} exited"
                  in completed.stdout
              and completed.stdout.rstrip().endswith(generic_instruction)
              and "leave the changes" not in completed.stdout
              and head_of(checkout) == merge_base,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        completed = subprocess.run([sys.executable, str(PROGRAM), "--help"],
                                   capture_output=True, text=True, env=GIT_ENVIRONMENT)
        check("--help says runs at the same time need separate review tools worktrees",
              "Runs at the same time need separate --review-tools-worktree-at-main worktrees"
              in " ".join(completed.stdout.split()), completed.stdout)

        for step in (*STEPS, REVIEW_PLAN):
            stub = checkout / "scripts" / step
            stub.rename(stub.with_suffix(".away"))
            completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
            stub.with_suffix(".away").rename(stub)
            check(f"a review tools worktree at main without {step} exits 2 before any step "
                  f"runs, saying main lacks it and to run main's copy of this program, and "
                  f"not to move the worktree to main",
                  completed.returncode == 2 and calls == []
                  and f"{checkout / 'scripts' / step} is missing" in completed.stdout
                  and f"now at origin's main, {head_of(checkout)}" in completed.stdout
                  and f"Run this again as {checkout / 'scripts' / PROGRAM.name}"
                  in completed.stdout
                  and completed.stdout.rstrip().endswith(
                      "If main's copy refuses the same way, tell the user this message.")
                  and "move it to main" not in completed.stdout.lower()
                  and generic_instruction not in completed.stdout,
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        program_spec = importlib.util.spec_from_file_location("run_without_merge", PROGRAM)
        program = importlib.util.module_from_spec(program_spec)
        program_spec.loader.exec_module(program)
        what_stopped, instruction = (
            program.review_tools_worktree_at_main_step_script_missing_refusal_message(
                STEPS[0], PROGRAM.resolve().parents[1], "0" * 40))
        check("run from main's own copy, a missing step script is only to be told to the user, "
              "as main having renamed or removed it",
              instruction == "Tell the user this message."
              and "main has renamed or removed the script" in what_stopped
              and "is not main's" not in what_stopped, f"{what_stopped}\n{instruction}")

        def run_in_process_with_repository_root(repository_root, tools_worktree):
            # In-process, so the worktree is made from a scratch repository whose origin is
            # the scratch origin, never from this repository and GitHub; under the same
            # isolated git settings as run_program, so the caller's git config cannot refuse it.
            saved_root = program.common.REPOSITORY_ROOT
            saved_environment = dict(os.environ)
            program.common.REPOSITORY_ROOT = repository_root
            os.environ.clear()
            os.environ.update(GIT_ENVIRONMENT)
            output = io.StringIO()
            try:
                with contextlib.redirect_stdout(output):
                    exit_code = program.main([
                        "7", str(scratch / "no-such-brief-specifications.json"),
                        "--merge-lane-worktrees-and-outputs-directory", str(helpers),
                        "--merge-lane-review-worktrees-directory", str(helpers / "wt"),
                        "--review-tools-worktree-at-main", str(tools_worktree)])
            finally:
                program.common.REPOSITORY_ROOT = saved_root
                os.environ.clear()
                os.environ.update(saved_environment)
            return exit_code, output.getvalue()

        made_worktree = scratch / "review-tools-worktree-made-by-the-run"
        exit_code, output = run_in_process_with_repository_root(checkout, made_worktree)
        check("a review tools worktree that does not exist is made, and the run goes on to "
              "fetch from its origin",
              exit_code == 2 and (made_worktree / ".git").is_file()
              and "could not read the brief specifications file" in output
              and "is missing" not in output,
              f"exit {exit_code}\n{output}")

        # A path under a regular file, which git cannot create from the scratch clone, so
        # the failure never reaches a checkout that encloses the scratch directory.
        regular_file = scratch / "a-regular-file"
        regular_file.write_text("not a directory\n")
        unmade_worktree = regular_file / "review-tools-worktree-that-cannot-be-made"
        worktrees_before = git(checkout, "worktree", "list", "--porcelain")
        exit_code, output = run_in_process_with_repository_root(checkout, unmade_worktree)
        check("a review tools worktree that cannot be made exits 2 before any step, naming "
              "git's failure, with the generic instruction, and registers no worktree",
              exit_code == 2 and not unmade_worktree.exists()
              and git(checkout, "worktree", "list", "--porcelain") == worktrees_before
              and f"git worktree add -q --detach {unmade_worktree} HEAD in {checkout} "
                  f"exited" in output
              and output.rstrip().endswith(generic_instruction),
              f"exit {exit_code}\n{output}")

        # Last, because it moves origin's main: main gains a step script that the review
        # tools worktree's older commit lacks, so the scripts are looked for only after
        # the worktree is checked out at main.
        author = scratch / "author"
        (author / "scripts").mkdir()
        (author / "scripts" / STEPS[4]).write_text(STUB_STEP)
        git(author, "add", ".")
        git(author, "commit", "-q", "-m", "a step script on main")
        main_with_step = git(author, "rev-parse", "HEAD")
        git(author, "push", "-q", str(scratch / "origin.git"), "main:refs/heads/main")
        git(checkout, "checkout", "-q", "--detach", merge_base)
        (checkout / "scripts" / STEPS[4]).unlink()
        completed, calls, _ = run_program(scratch, checkout, helpers, [first_round])
        check("a step script that only main has is found after the worktree is moved to main, "
              "and all five steps run",
              completed.returncode == 0 and ran_in_order_then_together(calls, STEPS)
              and head_of(checkout) == main_with_step,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")

        # The author merges main into the reviewed head, then commits a fix.
        git(author, "checkout", "-q", "topic")
        git(author, "merge", "-q", "--no-ff", "-m", "merge main", "main")
        merged_main_head = commit_file(author, "topic-round-3-fix.txt")
        git(author, "push", "-q", str(scratch / "origin.git"), "topic:refs/pull/7/head")
        completed, calls, _ = run_program(
            scratch, checkout, helpers, [fix_round | {"reviewed_before": head_commit}],
            "--head-commit-reviewed-before", head_commit)
        codex_base = (argv_of(calls, STEPS[2]) or [None, None])[1]
        codex_files = (git(checkout, "diff", "--name-only", codex_base, merged_main_head).split()
                       if codex_base else [])
        check("a fix-round whose head merged main gets the merge base with main as its Codex "
              "base, so the Codex diff holds none of main's changes",
              completed.returncode == 0 and codex_base == main_with_step
              and codex_files == ["topic-round-1.txt", "topic-round-2.txt",
                                  "topic-round-3-fix.txt"]
              and "(merge base, because the commits since the nn-head-commit reviewed before "
                  "hold merge commit(s) " in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n"
              f"Codex base {codex_base}, files {codex_files}")

        git(author, "checkout", "-q", "-B", "rewritten", merge_base)
        commit_file(author, "topic-rewritten.txt")
        git(author, "push", "-q", "--force", str(scratch / "origin.git"),
            "rewritten:refs/pull/7/head")
        completed, calls, _ = run_program(
            scratch, checkout, helpers, [fix_round | {"reviewed_before": merged_main_head}],
            "--head-commit-reviewed-before", merged_main_head)
        check("a fix-round whose head does not descend from the nn-head-commit reviewed before "
              "gets the merge base with main as its Codex base",
              completed.returncode == 0
              and argv_of(calls, STEPS[2])[:2] == ["7", merge_base]
              and "(merge base, because the head does not descend from the nn-head-commit "
                  "reviewed before)" in completed.stdout,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n{calls}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
