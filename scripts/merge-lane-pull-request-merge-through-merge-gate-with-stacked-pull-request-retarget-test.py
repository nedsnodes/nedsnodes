#!/usr/bin/env python3
"""Tests for merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py.

The program is loaded by path and its main() is called in this process, with
a fake scripts/merge-gate.sh in a scratch --review-tools-worktree-at-main,
a clone of a scratch origin repository at its origin/main, a
fake `gh` first on PATH, and HOME pointing at a scratch home that holds the
merge account's token file. The fake
gate answers each run from a numbered output file and exit code the case
writes. The fake `gh` logs every call with the GH_TOKEN it saw and answers
from a routes file the case writes, keyed by its first two arguments, or, for
`gh api`, by whether it reads or deletes the branch; a route that is a list
answers its nth call with its nth entry, and every later call with its last;
it does not filter `gh pr list` by base
branch, so the program's own filter is what each stacked case tests; a route
may remove a directory, such as origin, when it is called, or move origin's main
to a commit. A case may make the merge commit a new commit the clone lacks,
and may give the clone an upload-pack for origin that, once the
merge has run, runs another fetch into the clone while the program's fetch
waits, as another agent-seat's fetch into the same clone does. The
waits between gate runs go to a list instead of sleeping. A case may make the
pull request's review worktrees in a scratch review worktrees directory, as
worktrees of the review tools clone; a pr10-head that is a plain directory
instead makes git worktree remove fail. A route may kill the fake `gh` with
SIGKILL, and a case may put a `git` first on PATH that kills itself on
`git worktree remove`, of any path or of one path, or that fails, by a
signal or exit 1, on any git command holding a given text once the fake
`gh` has run the merge, and runs the real git otherwise. Origin's one commit holds a fake scripts/run-all-test-suites.py,
the runner the after-merge test run starts in its worktree at that commit,
which the fake `gh` reports as the merge commit; the fake runner logs its
arguments and directory and answers from an output file and exit code the
case writes, or passes when the case writes none. A case may add suite files to
origin's commit and, before the program runs, write recordings under the outputs
directory or under the runner's default recorded-inputs directory, which each case
points into its scratch home, or put a plain file or a read-only directory where
hr/store goes so no recording can be saved. The program's
SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM is a fake that logs the GH_TOKEN it
saw and answers from the output and exit code the case gives, so no case reads
GitHub or the log-store through the real one.

Run: python3 scripts/merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget-test.py
"""

import argparse
import fcntl
import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).with_name("merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py")
_spec = importlib.util.spec_from_file_location("merge_lane_pull_request_merge", PROGRAM)
program = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(program)

PULL_REQUEST = "10"
HEAD = "a" * 40
BRANCH = "topic-of-pull-request-10"
TOKEN = "merge-lane-merge-test-token-not-a-credential"
EXPECTED_MERGE = ["pr", "merge", PULL_REQUEST, "--repo", "nedsnodes/nedsnodes", "--merge",
                  "--delete-branch", "--match-head-commit", HEAD]
GATE_PASSED = ("gate passed (#10): approved commit " + HEAD + "\n"
               "MERGE WITH THIS EXACT COMMAND:\n"
               "  gh pr merge 10 --repo nedsnodes/nedsnodes --merge --delete-branch "
               "--match-head-commit " + HEAD + "\n"
               "Run that command with GH_TOKEN set to the merge account's token.\n")
GATE_UNKNOWN = "GATE REFUSED (#10): mergeStateStatus is UNKNOWN\nUNKNOWN: run the gate again.\n"
GATE_REFUSED = "GATE REFUSED (#10): no APPROVED review found\n"

FAKE_GATE = r'''#!/bin/bash
directory=$MERGE_LANE_MERGE_TEST_DIRECTORY
echo "$*" >> "$directory/gate-calls.log"
# macOS's wc pads the count with spaces; the arithmetic expansion drops them.
count=$(( $(wc -l < "$directory/gate-calls.log") ))
[ -f "$directory/gate-$count.out" ] || count=last
cat "$directory/gate-$count.out"
exit "$(cat "$directory/gate-$count.exit")"
'''

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
directory = os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"]
argv = sys.argv[1:]
with open(os.path.join(directory, "gh-calls.log"), "a") as log:
    log.write(json.dumps({"argv": argv, "gh_token": os.environ.get("GH_TOKEN")}) + "\n")
routes = json.load(open(os.path.join(directory, "gh-routes.json")))
if argv[:2] == ["pr", "view"] and "headRefName,baseRefName" in argv:
    key = "view-branches"
elif argv[:2] == ["pr", "view"]:
    key = "view-state"
elif argv[:1] == ["api"]:
    key = "api-delete-branch" if "DELETE" in argv else "api-read-branch"
else:
    key = " ".join(argv[:2])
route = routes.get(key)
if isinstance(route, list):
    calls_so_far = os.path.join(directory, "gh-calls-so-far-" + key.replace(" ", "-"))
    count = int(open(calls_so_far).read()) if os.path.exists(calls_so_far) else 0
    open(calls_so_far, "w").write(str(count + 1))
    route = route[min(count, len(route) - 1)]
if route is None:
    sys.stderr.write("fake gh: unarranged call %r\n" % (argv,))
    sys.exit(97)
if route.get("killed"):
    os.kill(os.getpid(), 9)
if key == "pr merge":
    open(os.path.join(directory, "merge-ran"), "w").close()
if route.get("remove_directory"):
    import shutil
    shutil.rmtree(route["remove_directory"])
if route.get("origin_main_to"):
    import subprocess
    subprocess.run(["git", "--git-dir", route["origin"], "update-ref", "refs/heads/main",
                    route["origin_main_to"]], check=True)
sys.stdout.write(route.get("stdout", ""))
sys.stderr.write(route.get("stderr", ""))
sys.exit(route.get("exit", 0))
'''

EVERY_SUITE_RUNS_ONLY_WHEN = "--every-suite-runs-only-when-a-file-that-runs-every-suite-differs-since"
FAKE_RUNNER = r'''#!/usr/bin/env python3
import json, os, sys
# The merge program reads this line to tell that the runner compares with every commit given:
# def suites_selected_since_every_commit(
# and that it accepts "--every-suite-runs-only-when-a-file-that-runs-every-suite-differs-since"
import time
directory = os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"]
with open(os.path.join(directory, "runner-calls.log"), "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
hold = os.path.join(directory, "runner-holds-in-" + os.path.basename(os.getcwd()))
held_since = time.monotonic()
while os.path.exists(hold) and time.monotonic() - held_since < 120:
    time.sleep(0.05)
answer = os.path.join(directory, "runner")
if "--only-suites-named" in sys.argv and os.path.exists(answer + "-rerun.out"):
    answer += "-rerun"
if os.path.exists(answer + ".out"):
    output, code = open(answer + ".out").read(), int(open(answer + ".exit").read())
else:
    output, code = ("PASS scripts/some-test.py (1s)\n"
                    "SUMMARY: 1 passed, 0 failed, 1 total; fake runner\n"), 0
if ("SUMMARY:" in output or os.path.exists(answer + ".junit")) and "--log-dir" in sys.argv and not os.path.exists(
        os.path.join(directory, "runner-writes-no-junit")):
    log_dir = sys.argv[sys.argv.index("--log-dir") + 1]
    os.makedirs(log_dir, exist_ok=True)
    if os.path.exists(answer + ".junit"):
        junit = open(answer + ".junit").read()
    else:
        # Each suite on a PASS or FAIL line is the one test named for it, as the runner writes a
        # suite that printed no case line.
        verdicts, failure = {}, '<failure message="x"/>'
        for line in output.splitlines():
            if line.startswith(("PASS ", "FAIL ")):
                verdicts.setdefault(line.split()[1], line.startswith("FAIL "))
        junit = "<testsuites>" + "".join(
            f'<testsuite name="{suite}" ran_to_the_end="true" judged="true">'
            f'<testcase name="{suite}">{failure if failed else ""}'
            f"</testcase></testsuite>" for suite, failed in sorted(verdicts.items())) + "</testsuites>"
    open(os.path.join(log_dir, "junit.xml"), "w").write(junit)
sys.stdout.write(output)
sys.stdout.flush()
if code < 0:
    os.kill(os.getpid(), -code)
sys.exit(code)
'''
# The clone's upload-pack for origin. Once the merge has run, at the first fetch that asks
# origin for objects, it runs another fetch into the clone to its end before serving the
# first: the first fetch has by then read origin/main's old value, as when another agent-seat
# fetches into the same clone at the same moment.
COMPETING_FETCH_UPLOAD_PACK = r'''#!/usr/bin/env python3
import os, subprocess, sys
directory = os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"]
marker = os.path.join(directory, "competing-fetch-ran")
child = subprocess.Popen(["git", "upload-pack", *sys.argv[1:]], stdin=subprocess.PIPE)
while True:
    chunk = os.read(0, 65536)
    if not chunk:
        break
    if (b"want " in chunk and os.path.exists(os.path.join(directory, "merge-ran"))
            and not os.path.exists(marker)):
        open(marker, "w").close()
        subprocess.run(["git", "-C", os.path.join(directory, "review-tools"), "fetch",
                        "--quiet", "origin"], check=True, stdin=subprocess.DEVNULL)
    child.stdin.write(chunk)
    child.stdin.flush()
child.stdin.close()
sys.exit(child.wait())
'''
# Runs the program as a process of its own, with the fakes run_case patches into the module,
# so that a process the program starts in the background has them too.
MERGE_PROGRAM_IN_A_PROCESS_OF_ITS_OWN = r'''import importlib.util, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("merge_lane_pull_request_merge", sys.argv[1])
program = importlib.util.module_from_spec(spec)
spec.loader.exec_module(program)
directory = Path(os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"])
program.common.run_all_test_suites.DEFAULT_RECORDED_INPUTS_DIRECTORY = (
    directory / "home" / ".cache" / "nedsnodes-test-suite-recorded-inputs")
program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM = directory / "bin" / "go-ahead.py"
sys.exit(program.main(sys.argv[2:], wait=lambda seconds: None))
'''
FAKE_GO_AHEAD = r'''#!/usr/bin/env python3
import json, os, sys
directory = os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"]
with open(os.path.join(directory, "go-ahead-calls.log"), "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "gh_token": os.environ.get("GH_TOKEN")}) + "\n")
answer = json.load(open(os.path.join(directory, "go-ahead-answer.json")))
sys.stdout.write(answer[0])
sys.exit(answer[1])
'''
GO_AHEAD_COUNT_ONLY = ("12 open pull requests that are not drafts wait for merge-lane-2 to review "
                       "or merge them. ... The count is over 10, the most at which merge-lane-2's "
                       "queue is quiet, so no agent-seat holding mutant-test tasks is released; "
                       "fake go-ahead\n", 3)
RUNNER_PASSED_SUMMARY ="SUMMARY: 1 passed, 0 failed, 1 total; fake runner"
RUNNER_FAILED = ("PASS scripts/some-test.py (1s)\n"
                 "FAIL scripts/broken-test.py exit 1 (2s)\n"
                 "\n1 failed:\n"
                 "FAIL scripts/broken-test.py exit 1 — log /logs/broken-test.py.log\n"
                 "SUMMARY: 1 passed, 1 failed, 2 total; fake runner\n")
TELL_AUTHOR_AND_USER = "Tell the pull request's author, and the user, this message as printed"
RUNNER_COULD_NOT_RUN = "run-all-test-suites.py: git cannot resolve the COMMIT given\n"

failures = []
GIT_ENVIRONMENT = dict(os.environ)
GIT_IDENTITY = ["-c", "user.name=merge-lane-test", "-c", "user.email=test@example.invalid"]


# The merge program's instructions to tell the user a STOP message, written out whole here
# so that a change to the program's wording fails a case.
TELL_THE_USER_WITH_THE_GIT_ERROR = ("tell the user this message as printed, from its STOP "
                                    "line, which quotes git's error, through this line.")
TELL_THE_USER_WITH_THE_GH_ERROR = ("tell the user this message as printed, from its STOP line, "
                                   "which quotes gh's error, through this line.")
TELL_THE_USER_WITH_THE_ERROR = ("tell the user this message as printed, from its STOP line, "
                                "which quotes the error, through this line.")
TELL_THE_USER_WITH_BOTH_GH_ERRORS = ("tell the user this message as printed, from its STOP line, "
                                     "which quotes gh's error, through this line, and the error "
                                     "the deletion command printed.")
RERUN_ONCE_THEN = "Run this again once; if it fails the same way, "


def git(*arguments, cwd=None):
    subprocess.run(["git", *GIT_IDENTITY, *arguments], cwd=cwd, env=GIT_ENVIRONMENT,
                   check=True, capture_output=True, stdin=subprocess.DEVNULL)


def origin_with_one_commit(scratch, extra_files=None):
    """Return a bare origin repository whose main has one commit, holding extra_files too."""
    origin = scratch / "origin.git"
    seed = scratch / "origin-seed"
    git("init", "-q", "-b", "main", str(seed))
    (seed / "README").write_text("seed\n")
    (seed / "scripts").mkdir()
    (seed / "scripts" / "run-all-test-suites.py").write_text(FAKE_RUNNER)
    for relative, body in (extra_files or {}).items():
        (seed / relative).write_text(body)
    git("add", "README", "scripts", cwd=seed)
    git("commit", "-q", "-m", "seed", cwd=seed)
    git("clone", "-q", "--bare", str(seed), str(origin))
    return origin


def git_output(checkout, *arguments, check=True):
    """Return what git prints in checkout, stripped; "" when it fails and check is False."""
    completed = subprocess.run(["git", "-C", str(checkout), *arguments], capture_output=True,
                               text=True, env=GIT_ENVIRONMENT, stdin=subprocess.DEVNULL)
    if completed.returncode != 0 and check:
        raise RuntimeError(f"git {arguments} failed: {completed.stderr}")
    return completed.stdout.strip() if completed.returncode == 0 else ""


def git_path(checkout, name):
    """Return the path of name in checkout's git directory."""
    return checkout / git_output(checkout, "rev-parse", "--git-path", name)


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + detail.replace("\n", "\n      "))


def default_routes(open_pull_requests, edit_exit=0, merge_exit=0):
    return {
        "view-branches": {"stdout": json.dumps({"headRefName": BRANCH, "baseRefName": "main"})},
        "pr list": {"stdout": json.dumps(open_pull_requests)},
        "pr edit": {"exit": edit_exit, "stderr": "" if edit_exit == 0 else "edit refused\n"},
        "pr merge": {"exit": merge_exit},
        "view-state": {"stdout": '{"state":"MERGED","mc":"MERGE_COMMIT","base":"main"}\n'},
    }


STACKED_AND_NOT = [{"number": 20, "baseRefName": BRANCH},
                   {"number": 21, "baseRefName": "main"},
                   {"number": 22, "baseRefName": "some-other-topic"}]


def run_case(scratch, name, gate_answers, routes, token=TOKEN, review_tools_state="at-main",
             review_worktrees_state="none", git_killed_on_worktree_remove=None,
             git_fails_after_merge_on=None, git_killed_before_the_merge_on=None,
             runner_answer=None, head_test_run_test_logs=(),
             origin_files=None, before_the_program_runs=None,
             merge_commit_new_to_the_clone=False,
             another_fetch_races_the_after_merge_fetch=False,
             go_ahead_answer=GO_AHEAD_COUNT_ONLY, in_a_process_of_its_own=False,
             extra_arguments=(), merge_queue=None, first_wait_appends_to_merge_queue=()):
    """Run main() once; return (exit code, output, gh calls, gate calls, waits).

    Each "MERGE_COMMIT" in routes becomes origin's commit, and each "ORIGIN"
    the path of origin.
    git_killed_on_worktree_remove: None, or the text a git worktree remove
    command must hold for the fake git to kill itself; "" kills on every one.
    git_fails_after_merge_on: None, or (text, "kill" or "exit 1"): once the
    merge has run, a git command holding text is killed by SIGKILL or exits 1.
    git_killed_before_the_merge_on: None, or the text a git command run before
    the merge must hold for the fake git to kill itself.
    runner_answer: None, for a fake runner that passes, or (output, exit code);
    a negative exit code -N makes the fake runner kill itself with signal N.
    head_test_run_test_logs: (file name, contents) pairs, each written as a head
    test run's test log under outputs/hr/pr10/log-store; contents None makes a
    directory there instead, and bytes are written as they are. Each "MERGED"
    in a file name or a text becomes a commit made in the review tools clone
    with the tree of origin's commit, as pr10-merged has when main has not
    moved since the head test run; its hash is in the case's merged-commit file.
    origin_files: path -> body, added to origin's one commit.
    before_the_program_runs: None, or a function given the case's directory, called last
    before main() runs.
    merge_commit_new_to_the_clone: the merge commit is a new commit the clone lacks, which
    a "pr merge" route with origin_main_to can make origin's main.
    another_fetch_races_the_after_merge_fetch: as merge_commit_new_to_the_clone, and the
    clone's upload-pack is COMPETING_FETCH_UPLOAD_PACK.
    go_ahead_answer: (output, exit code) of the fake go-ahead program.
    in_a_process_of_its_own: the program runs as a process of its own, through
    MERGE_PROGRAM_IN_A_PROCESS_OF_ITS_OWN, its output going to the case's merge-program.out,
    and the waits are not listed.
    extra_arguments: given to the program after the directory options.
    merge_queue: None, or (lines, line number, line): the lines are written to the case's
    merge-queue.txt, and the program is given that file, the line number and the line.
    first_wait_appends_to_merge_queue: lines appended to merge-queue.txt at the program's first
    wait, whether between gate runs or between merge tries.

    review_tools_state: "at-main", "behind-main" (origin/main moved on after the
    clone, by a commit that adds new-on-main.txt), "no-origin" (the clone's
    origin is gone) or "no-gate".
    review_worktrees_state: "none", "both" (pr10-head and pr10-merged are
    worktrees, pr10-merged with an untracked file), "merged-only" (pr10-merged
    is a worktree, pr10-head is not there) or "head-not-a-worktree" (pr10-head
    is a plain directory, pr10-merged a worktree).
    """
    directory = scratch / name
    directory.mkdir()
    bin_directory = directory / "bin"
    bin_directory.mkdir()
    (bin_directory / "gh").write_text(FAKE_GH)
    (bin_directory / "gh").chmod(0o755)
    (bin_directory / "go-ahead.py").write_text(FAKE_GO_AHEAD)
    (directory / "go-ahead-answer.json").write_text(json.dumps(list(go_ahead_answer)))
    if git_killed_on_worktree_remove is not None:
        (bin_directory / "git").write_text(
            '#!/bin/bash\ncase " $* " in *" worktree remove "*'
            f'{git_killed_on_worktree_remove}*) kill -9 $$;; esac\n'
            f'exec {shutil.which("git")} "$@"\n')
        (bin_directory / "git").chmod(0o755)
    if git_fails_after_merge_on is not None:
        text, failure = git_fails_after_merge_on
        (bin_directory / "git").write_text(
            '#!/bin/bash\n'
            f'if [ -e "{directory}/merge-ran" ]; then case " $* " in *"{text}"*) '
            f'{"kill -9 $$" if failure == "kill" else "echo fake git failed >&2; exit 1"};; '
            'esac; fi\n'
            f'exec {shutil.which("git")} "$@"\n')
        (bin_directory / "git").chmod(0o755)
    if git_killed_before_the_merge_on is not None:
        (bin_directory / "git").write_text(
            '#!/bin/bash\n'
            f'if [ ! -e "{directory}/merge-ran" ]; then case " $* " in '
            f'*"{git_killed_before_the_merge_on}"*) kill -9 $$;; esac; fi\n'
            f'exec {shutil.which("git")} "$@"\n')
        (bin_directory / "git").chmod(0o755)
    origin = origin_with_one_commit(directory, origin_files)
    review_tools = directory / "review-tools"
    git("clone", "-q", str(origin), str(review_tools))
    git("checkout", "-q", "--detach", "origin/main", cwd=review_tools)
    if merge_commit_new_to_the_clone or another_fetch_races_the_after_merge_fetch:
        seed = directory / "origin-seed"
        git("commit", "-q", "--allow-empty", "-m", "Merge pull request #10", cwd=seed)
        # Not under refs/heads, so the fetch before the gate does not bring it into the clone.
        git("push", "-q", str(origin), "HEAD:refs/merge-test/merge-commit", cwd=seed)
    if another_fetch_races_the_after_merge_fetch:
        upload_pack = directory / "competing-fetch-upload-pack"
        upload_pack.write_text(COMPETING_FETCH_UPLOAD_PACK)
        upload_pack.chmod(0o755)
        git("config", "remote.origin.uploadpack", str(upload_pack), cwd=review_tools)
    if review_tools_state != "no-gate":
        (review_tools / "scripts").mkdir(parents=True, exist_ok=True)
        (review_tools / "scripts" / "merge-gate.sh").write_text(FAKE_GATE)
    if review_tools_state == "behind-main":
        seed = directory / "origin-seed"
        (seed / "README").write_text("moved on\n")
        (seed / "new-on-main.txt").write_text("new\n")
        git("add", "README", "new-on-main.txt", cwd=seed)
        git("commit", "-q", "-m", "main moves on", cwd=seed)
        git("push", "-q", str(origin), "main", cwd=seed)
    review_worktrees = directory / "review-worktrees"
    if review_worktrees_state == "both":
        git("worktree", "add", "-q", "--detach", str(review_worktrees / "pr10-head"),
            cwd=review_tools)
    if review_worktrees_state == "head-not-a-worktree":
        (review_worktrees / "pr10-head").mkdir(parents=True)
        (review_worktrees / "pr10-head" / "README").write_text("not a worktree\n")
    if review_worktrees_state != "none":
        git("worktree", "add", "-q", "--detach", str(review_worktrees / "pr10-merged"),
            cwd=review_tools)
        (review_worktrees / "pr10-merged" / "left-by-a-test-run.txt").write_text("untracked\n")
    if head_test_run_test_logs:
        merged = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(review_tools), "commit-tree", "HEAD^{tree}",
             "-p", "HEAD", "-m", "Merge commit into HEAD"],
            capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
        (directory / "merged-commit").write_text(merged)
        machine_directory = (directory / "outputs" / "hr" / "pr10" / "log-store"
                             / "pull-request-head-test-runs" / "ned-box")
        machine_directory.mkdir(parents=True)
        for file_name, contents in head_test_run_test_logs:
            test_log = machine_directory / file_name.replace("MERGED", merged)
            if contents is None:
                test_log.mkdir()
            elif isinstance(contents, bytes):
                test_log.write_bytes(contents)
            else:
                test_log.write_text(contents.replace("MERGED", merged))
    if review_tools_state == "no-origin":
        shutil.rmtree(origin)
    for number, (output, exit_code) in enumerate(gate_answers, start=1):
        (directory / f"gate-{number}.out").write_text(output)
        (directory / f"gate-{number}.exit").write_text(str(exit_code))
    (directory / "gate-last.out").write_text(gate_answers[-1][0])
    (directory / "gate-last.exit").write_text(str(gate_answers[-1][1]))
    merge_commit = subprocess.run(["git", "-C", str(directory / "origin-seed"), "rev-parse",
                                   "HEAD"], capture_output=True, text=True, env=GIT_ENVIRONMENT,
                                  check=True).stdout.strip()
    (directory / "gh-routes.json").write_text(
        json.dumps(routes).replace("MERGE_COMMIT", merge_commit).replace("ORIGIN", str(origin)))
    if runner_answer is not None:
        (directory / "runner.out").write_text(runner_answer[0])
        (directory / "runner.exit").write_text(str(runner_answer[1]))
    home = directory / "home"
    (home / ".config" / "nedsnodes").mkdir(parents=True)
    if token is not None:
        (home / ".config" / "nedsnodes" / "ned-review-merge.token").write_text(token + "\n")

    waits = []
    merge_queue_file = directory / "merge-queue.txt"
    merge_queue_arguments = []
    if merge_queue is not None:
        queue_lines, line_number, line = merge_queue
        merge_queue_file.write_text("".join(text + "\n" for text in queue_lines))
        merge_queue_arguments = ["--merge-queue-file", str(merge_queue_file),
                                 "--merge-queue-line-number", str(line_number),
                                 "--merge-queue-line", line]

    def wait(seconds):
        if not waits and first_wait_appends_to_merge_queue:
            with open(merge_queue_file, "ab") as queue:
                queue.writelines(text if isinstance(text, bytes) else (text + "\n").encode()
                                 for text in first_wait_appends_to_merge_queue)
        waits.append(seconds)
    saved_path, saved_home = os.environ["PATH"], os.environ.get("HOME")
    os.environ["PATH"] = f"{bin_directory}{os.pathsep}{saved_path}"
    os.environ["HOME"] = str(home)
    # The runner fixed this path from the real HOME when it was imported.
    runner = program.common.run_all_test_suites
    saved_default = runner.DEFAULT_RECORDED_INPUTS_DIRECTORY
    saved_go_ahead = program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM
    program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM = bin_directory / "go-ahead.py"
    runner.DEFAULT_RECORDED_INPUTS_DIRECTORY = default_recorded_inputs_directory(directory)
    os.environ["MERGE_LANE_MERGE_TEST_DIRECTORY"] = str(directory)
    output = io.StringIO()
    if before_the_program_runs is not None:
        before_the_program_runs(directory)
    argv = [PULL_REQUEST, HEAD, *extra_arguments, "--review-tools-worktree-at-main",
            str(review_tools), "--merge-lane-review-worktrees-directory", str(review_worktrees),
            "--merge-lane-worktrees-and-outputs-directory", str(directory / "outputs"),
            *merge_queue_arguments]
    try:
        if in_a_process_of_its_own:
            exit_code = merge_program_process_run(directory, argv)
            output.write((directory / "merge-program.out").read_text())
        else:
            with contextlib.redirect_stdout(output):
                exit_code = program.main(argv, wait=wait)
    finally:
        runner.DEFAULT_RECORDED_INPUTS_DIRECTORY = saved_default
        program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM = saved_go_ahead
        os.environ["PATH"] = saved_path
        if saved_home is None:
            del os.environ["HOME"]
        else:
            os.environ["HOME"] = saved_home
    gh_log = directory / "gh-calls.log"
    gh_calls = ([json.loads(line) for line in gh_log.read_text().splitlines()]
                if gh_log.exists() else [])
    gate_log = directory / "gate-calls.log"
    gate_calls = gate_log.read_text().splitlines() if gate_log.exists() else []
    return exit_code, output.getvalue(), gh_calls, gate_calls, waits


def merge_program_process_run(directory, argv, output_name="merge-program.out"):
    """Run the program as a process of its own, in run_case's environment; return its exit
    code, its output in directory/output_name."""
    wrapper = directory / "bin" / "merge-program-in-a-process-of-its-own.py"
    wrapper.write_text(MERGE_PROGRAM_IN_A_PROCESS_OF_ITS_OWN)
    with open(directory / output_name, "w") as output:
        return subprocess.run([sys.executable, str(wrapper), str(PROGRAM.resolve()), *argv],
                              stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                              env=dict(os.environ), timeout=120).returncode


def head_test_run_record(commit, exit_code, started="2026-11-07T21:07:48Z"):
    """A record in the shape pull-request-head-test-run.py writes, without the runner's output."""
    lines = [f'head: commit {commit} ("Merge commit into HEAD")',
             "selecting since: commit 0123456789ab, the merge base",
             f"runner exit code: {exit_code}",
             f"pull-request-head-test-run exit code: {exit_code}"]
    return "\n".join([f"pull-request-head-test-run: ned-box, started {started}, a record of "
                      f"{len(lines) + 1} lines", *lines]) + "\n"


def merged_commit(scratch, name):
    return (scratch / name / "merged-commit").read_text()


def tree_of(scratch, name, commit):
    return subprocess.run(["git", "-C", str(scratch / name / "review-tools"), "rev-parse",
                           f"{commit}^{{tree}}"], capture_output=True, text=True,
                          env=GIT_ENVIRONMENT, check=True).stdout.strip()


def registered_worktrees(review_tools):
    listing = subprocess.run(["git", "-C", str(review_tools), "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True)
    return [line.split(" ", 1)[1] for line in listing.stdout.splitlines()
            if line.startswith("worktree ")]


def argvs(gh_calls):
    return [call["argv"] for call in gh_calls]


def printed_in_order(output, *lines):
    """True when output holds every line, each after the one before; False, never an
    exception, when one is missing, so its check prints FAIL and later cases still run."""
    start = 0
    for line in lines:
        start = output.find(line, start)
        if start == -1:
            return False
        start += len(line)
    return True


def default_recorded_inputs_directory(directory):
    """The runner's default recorded-inputs directory while run_case runs a case in directory."""
    return directory / "home" / ".cache" / "nedsnodes-test-suite-recorded-inputs"


def index_of(calls, prefix):
    for index, argv in enumerate(calls):
        if argv[:len(prefix)] == prefix:
            return index
    return None


def go_ahead_calls_of(scratch, name):
    log = scratch / name / "go-ahead-calls.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def runner_calls(scratch, name):
    log = scratch / name / "runner-calls.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def origin_commit(scratch, name):
    return subprocess.run(["git", "-C", str(scratch / name / "origin-seed"), "rev-parse", "HEAD"],
                          capture_output=True, text=True, env=GIT_ENVIRONMENT,
                          check=True).stdout.strip()


RECORDED_SUITE = "scripts/recorded-test.py"
STALE_SUITE = "scripts/recorded-stale-test.py"


def recording_in_store(store, directory, suite, blob):
    """Write a passing recording of suite, which read only itself with the given blob, under
    store's directory for origin's root commit; return its path."""
    runner = program.common.run_all_test_suites
    root = subprocess.run(["git", "-C", str(directory / "origin-seed"), "rev-list",
                           "--max-parents=0", "HEAD"], capture_output=True, text=True,
                          env=GIT_ENVIRONMENT, check=True).stdout.split()[0]
    recording = {
        "format": runner.RECORDED_INPUTS_FORMAT_VERSION, "suite": suite, "exit": 0,
        "seconds": 1.0, "skipped_cases": 0, "skipped_cases_this_machine_cannot_run": 0,
        "reads": {suite: blob}, "looked_for": {}, "lists": {},
        "git_commands_on_the_checkout": [], "git_calls_run_from_the_checkout": [],
        "files_fingerprint": "unused without git calls"}
    path = (runner.suite_recordings_directory(store / root[:16], suite)
            / (runner.recording_inputs_key(recording) + ".json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording))
    return path


def blob_of(directory, suite):
    return subprocess.run(["git", "-C", str(directory / "origin-seed"), "rev-parse",
                           f"HEAD:{suite}"], capture_output=True, text=True,
                          env=GIT_ENVIRONMENT, check=True).stdout.strip()


def failed_suites_record_file(directory):
    return (directory / "home" / ".local" / "state" / "nedsnodes"
            / "failed-after-merge-test-suites-on-main.json")


def failed_suites_record_written(directory, suite="scripts/broken-test.py", tests=None):
    record = failed_suites_record_file(directory)
    record.parent.mkdir(parents=True, exist_ok=True)
    seed_head = subprocess.run(["git", "-C", str(directory / "origin-seed"), "rev-parse", "HEAD"],
                               capture_output=True, text=True, env=GIT_ENVIRONMENT,
                               check=True).stdout.strip()
    record.write_text(json.dumps({suite: {"failed_tests": {test: {
        "commit": seed_head, "last_failed_commit": seed_head, "pull_request": "9",
        "log": "/logs/old.log", "failed_at": "2026-11-20T17:18:00Z",
        "repair_task_agent_seat": "author-seat", "repair_task_id": 3}
        for test in (tests or [suite])}}}))


def junit_of_broken_suite(failing, passing, skipped=(), ran_to_the_end=True):
    cases = ("".join(f'<testcase name="{name}"><failure message="x"/></testcase>' for name in failing)
             + "".join(f'<testcase name="{name}"/>' for name in passing)
             + "".join(f'<testcase name="{name}"><skipped/></testcase>' for name in skipped))
    return (f'<testsuites><testsuite name="scripts/broken-test.py" judged="true" '
            f'ran_to_the_end="{str(ran_to_the_end).lower()}">{cases}</testsuite></testsuites>')


def recorded_tests_with_task(tests, failing, passing, task_text='{"status": "pending"}',
                             rerun=False, skipped=(), ran_to_the_end=True):
    def prepare(directory):
        task_list = author_seat_made(directory)
        failed_suites_record_written(directory, tests=tests)
        (task_list / "3.json").write_text(task_text)
        name = "runner-rerun" if rerun else "runner"
        (directory / f"{name}.junit").write_text(
            junit_of_broken_suite(failing, passing, skipped, ran_to_the_end))
        if rerun:
            (directory / "runner-rerun.out").write_text(RUNNER_FAILED)
            (directory / "runner-rerun.exit").write_text("1")
    return prepare


def tasks_of_author(directory):
    return sorted((directory / "home" / ".claude" / "tasks" / "nedsnodes-author-seat-tasks").glob("*.json"))


def failed_suites_record_of(directory):
    return json.loads(failed_suites_record_file(directory).read_text())


def suite_selection_main_commit_file(directory):
    return (directory / "home" / ".local" / "state" / "nedsnodes"
            / "merge-lane-after-merge-test-run-suite-selection-main-commit.txt")


def suite_selection_main_commit_of(directory):
    path = suite_selection_main_commit_file(directory)
    return path.read_text().strip() if path.is_file() else None


def suite_selection_main_commit_written(text):
    """A before_the_program_runs that writes text to the file, makes a directory there when
    text is None, and writes nothing when text is "". In text, "PARENT" becomes the merge
    commit's parent, origin's first commit, and "UNRELATED" a commit with no parent in the
    review tools clone."""
    def prepare(directory):
        if text == "":
            return
        path = suite_selection_main_commit_file(directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            path.mkdir()
            return
        review_tools = directory / "review-tools"
        unrelated = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(review_tools), "commit-tree", "HEAD^{tree}",
             "-m", "unrelated"], capture_output=True, text=True, env=GIT_ENVIRONMENT,
            check=True).stdout.strip()
        parent = git_output(directory / "origin-seed", "rev-parse", "HEAD~1")
        path.write_text(text.replace("PARENT", parent).replace("UNRELATED", unrelated))
    return prepare


def suite_selection_main_commit_cases(scratch):
    routes = default_routes([])
    routes["pr merge"] = {"origin_main_to": "MERGE_COMMIT", "origin": "ORIGIN"}

    def case(name, written, before_the_program_runs=None, **options):
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], routes, merge_commit_new_to_the_clone=True,
            before_the_program_runs=(before_the_program_runs
                                     or suite_selection_main_commit_written(written)),
            **options)
        directory = scratch / name
        return (exit_code, output, runner_calls(scratch, name),
                git_output(directory / "origin-seed", "rev-parse", "HEAD~1"),
                origin_commit(scratch, name), suite_selection_main_commit_of(directory))

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-at-parent", "PARENT\n")
    path = suite_selection_main_commit_file(scratch / "no-test-failing-at-parent")
    check("after-merge test run selects since the recorded suite selection main commit, and "
          "then records the merge commit in its place",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and f"selecting the nn-test-suites whose recorded inputs changed since {parent[:12]}, "
              f"the suite selection main commit" in output
          and "since the head commit" not in output
          and recorded == merge_commit
          and f"recorded the merge commit {merge_commit[:12]} in {path}, so the next after-merge test run selects "
              f"the suites whose recorded inputs changed since it" in output,
          f"exit {exit_code}\n{output}\n{calls}\n{recorded}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-at-parent-and-head-test-run-passed", "PARENT\n",
        head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))])
    merged = merged_commit(scratch, "no-test-failing-at-parent-and-head-test-run-passed")
    check("with both a recorded suite selection main commit and a passing head test run, the after-merge test run compares with both, so "
          "a suite runs only when both comparisons select it",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:4] == ["--only-suites-whose-recorded-inputs-changed-since", parent,
                                       "--only-suites-whose-recorded-inputs-changed-since", merged]
          and f"changed both since {parent[:12]}, the suite selection main commit, and since "
              f"{merged[:12]}, the commit the head test run "
              f"passed on, so a suite runs only when both comparisons select it" in output
          and f"inputs changed since {parent[:12]} and since {merged[:12]}" in output
          and recorded == merge_commit,
          f"exit {exit_code}\n{output}\n{calls}\n{recorded}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-at-parent-and-runner-compares-with-one-commit", "PARENT\n",
        head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))],
        origin_files={"scripts/run-all-test-suites.py": FAKE_RUNNER.replace(
            "# def suites_selected_since_every_commit(\n", "")})
    merged = merged_commit(scratch, "no-test-failing-at-parent-and-runner-compares-with-one-commit")
    check("when the test runner at the merge commit predates comparing with several commits, "
          "which would keep only the last commit given, the after-merge test run compares with "
          "the first commit alone and says so",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and calls[0]["argv"].count("--only-suites-whose-recorded-inputs-changed-since") == 1
          and f"comparing with {parent[:12]} alone after all: the test runner at the merge "
              f"commit predates comparing with several commits, and would keep only the last "
              f"one given, {merged[:12]}" in output,
          f"exit {exit_code}\n{output}\n{calls}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-at-parent-and-runner-takes-the-merge-commits-first-parent", "PARENT\n",
        head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))])
    check("the after-merge test run gives the merge commit's first parent to "
          f"{EVERY_SUITE_RUNS_ONLY_WHEN}, so only the merged pull request's own change to the "
          "test runner, a guard hook or the settings runs every suite, and says so",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][4:6] == [EVERY_SUITE_RUNS_ONLY_WHEN, f"{merge_commit}^1"]
          and f"the after-merge test run of the merge commit {merge_commit[:12]} runs every "
              f"nn-test-suite only when this pull request's own change, the merge commit against "
              f"its first parent, adds, changes, renames or deletes "
              f"scripts/run-all-test-suites.py, a file under .claude/guard-hooks/ or "
              f".claude/settings.json; otherwise it runs only the suites the test runner selects "
              f"by their recorded inputs against {parent[:12]} and "
              f"{merged_commit(scratch, 'no-test-failing-at-parent-and-runner-takes-the-merge-commits-first-parent')[:12]}, "
              f"a suite with no recording included, even where another pull request merged "
              f"before this one changed one of those files. Nothing to do: " in output,
          f"exit {exit_code}\n{output}\n{calls}")

    name = "no-test-failing-at-parent-and-runner-predates-the-every-suite-option"
    exit_code, output, calls, parent, merge_commit, recorded = case(
        name, "PARENT\n",
        head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))],
        origin_files={"scripts/run-all-test-suites.py": FAKE_RUNNER.replace(
            f'# and that it accepts "{EVERY_SUITE_RUNS_ONLY_WHEN}"\n', "")})
    check(f"when the test runner at the merge commit predates {EVERY_SUITE_RUNS_ONLY_WHEN}, "
          "the after-merge test run leaves the option out, which that runner would refuse, and "
          "says that such a change since the first commit runs every suite",
          exit_code == 0 and len(calls) == 1
          and EVERY_SUITE_RUNS_ONLY_WHEN not in calls[0]["argv"]
          and calls[0]["argv"][:4] == ["--only-suites-whose-recorded-inputs-changed-since", parent,
                                       "--only-suites-whose-recorded-inputs-changed-since",
                                       merged_commit(scratch, name)]
          and f"not giving {EVERY_SUITE_RUNS_ONLY_WHEN}: the test runner at the merge commit "
              f"{merge_commit[:12]} predates it, so a change since {parent[:12]} to "
              f"scripts/run-all-test-suites.py, a file under .claude/guard-hooks/ or "
              f".claude/settings.json, another pull request's included, runs every "
              f"nn-test-suite. Nothing to do: " in output,
          f"exit {exit_code}\n{output}\n{calls}")

    # The merge commit's runner exists but cannot be read, as when its permissions deny reading.
    real_read_text = Path.read_text

    def runner_unreadable(path, *args, **kwargs):
        if path.name == "run-all-test-suites.py":
            raise PermissionError(13, "Permission denied", str(path))
        return real_read_text(path, *args, **kwargs)

    Path.read_text = runner_unreadable
    try:
        exit_code, output, calls, parent, merge_commit, recorded = case(
            "no-test-failing-at-parent-and-runner-unreadable", "PARENT\n",
            head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))])
    finally:
        Path.read_text = real_read_text
    merged = merged_commit(scratch, "no-test-failing-at-parent-and-runner-unreadable")
    check("when the test runner at the merge commit cannot be read, the after-merge test run "
          "compares with the first commit alone and says why, since an older runner would keep "
          "only the last commit given, instead of stopping in a traceback",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and calls[0]["argv"].count("--only-suites-whose-recorded-inputs-changed-since") == 1
          and f"comparing with {parent[:12]} alone after all: the test runner at the merge "
              f"commit, " in output
          and "could not be read to see whether it compares with several commits" in output
          and "Permission denied" in output
          and f"keep only the last one given, {merged[:12]}" in output,
          f"exit {exit_code}\n{output}\n{calls}")

    Path.read_text = runner_unreadable
    try:
        exit_code, output, calls, parent, merge_commit, recorded = case(
            "no-test-failing-at-parent-and-one-comparison-commit-runner-unreadable", "PARENT\n",
            head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 1))])
    finally:
        Path.read_text = real_read_text
    check("with one comparison commit, a test runner at the merge commit that cannot be read is "
          "left to the run, with no fallback to the first commit, which is already the only one",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and calls[0]["argv"].count("--only-suites-whose-recorded-inputs-changed-since") == 1
          and "alone after all" not in output,
          f"exit {exit_code}\n{output}\n{calls}")

    # The merge commit's runner is not a regular file, such as a path resolving to a pipe, whose
    # read would block; is_file is the check, so the injection makes it say no and records any
    # read.
    real_is_file = Path.is_file
    runner_reads = []

    def runner_not_a_regular_file(path):
        if path.name == "run-all-test-suites.py" and "merge-commit-on-main-worktree" in str(path):
            return False
        return real_is_file(path)

    def runner_read_recorded(path, *args, **kwargs):
        if path.name == "run-all-test-suites.py" and "merge-commit-on-main-worktree" in str(path):
            runner_reads.append(str(path))
        return real_read_text(path, *args, **kwargs)

    Path.is_file = runner_not_a_regular_file
    Path.read_text = runner_read_recorded
    try:
        exit_code, output, calls, parent, merge_commit, recorded = case(
            "no-test-failing-at-parent-and-runner-not-a-regular-file", "PARENT\n",
            head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))])
    finally:
        Path.is_file = real_is_file
        Path.read_text = real_read_text
    check("when the test runner at the merge commit is not a regular file, the after-merge test "
          "run never reads it, not even to see whether it takes the CPU-priority flag, so a pipe "
          "cannot block the merge program, and leaves it to the run without that flag",
          exit_code == 0 and len(calls) == 1 and runner_reads == []
          and "--merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight"
              not in calls[0]["argv"],
          f"exit {exit_code}\n{output}\n{calls}\n{runner_reads}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-at-parent-and-head-test-run-failed", "PARENT\n",
        head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 1))])
    check("with a recorded suite selection main commit "
          "but no passing head test run, the after-merge test run compares with that commit "
          "alone, never with the nn-head-commit, on which no test run passed, and says why",
          exit_code == 0 and len(calls) == 1
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and calls[0]["argv"].count("--only-suites-whose-recorded-inputs-changed-since") == 1
          and "not also since a commit a head test run passed on, because no readable head test "
              "run record under " in output,
          f"exit {exit_code}\n{output}\n{calls}")

    for name, runner_answer, why in (
            ("no-test-failing-kept-after-a-failed-run", (RUNNER_FAILED, 1), "failed"),
            ("no-test-failing-kept-after-a-run-with-no-summary",
             ("PASS scripts/some-test.py (1s)\n", 0), "printed no SUMMARY line"),
            ("no-test-failing-kept-after-a-killed-run", ("PASS scripts/some-test.py (1s)\n", -9),
             "was killed")):
        exit_code, output, calls, parent, merge_commit, recorded = case(
            name, "PARENT\n", runner_answer=runner_answer)
        check(f"an after-merge test run that {why} exits 3 and leaves the recorded commit as it "
              f"was, so the next run still compares with the commit before the break",
              exit_code == 3 and recorded == parent
              and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since",
                                           parent],
              f"exit {exit_code}\n{output}\n{recorded}")

    for name, written, why in (
            ("no-test-failing-file-missing", "", "does not exist"),
            ("no-test-failing-file-malformed", "not a commit\n",
             "does not hold one commit hash of 40 characters. The next merge the program "
             "exits 0 after replaces it"),
            ("no-test-failing-file-names-an-unknown-commit", "b" * 40 + "\n",
             f"git could not say whether {'b' * 12}, which "),
            ("no-test-failing-file-names-a-commit-not-an-ancestor", "UNRELATED\n",
             "is not an ancestor of ")):
        exit_code, output, calls, parent, merge_commit, recorded = case(name, written)
        check(f"{name.replace('-', ' ')}: the after-merge test run selects since the head commit, "
              f"as before, prints why, and records the merge commit once the program is to exit "
              f"0",
              exit_code == 0 and len(calls) == 1
              and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since",
                                           HEAD]
              and "no suite selection main commit is used: " in output
              and why in output
              and f"changed since the head commit {HEAD[:12]}, which selects more suites" in output
              and recorded == merge_commit,
              f"exit {exit_code}\n{output}\n{calls}\n{recorded}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-file-a-directory", None)
    path = suite_selection_main_commit_file(scratch / "no-test-failing-file-a-directory")
    check("a record that cannot be read or written: the after-merge test run selects since the "
          "head commit, says why, and exits 3 with a STOP saying the merge commit was not recorded",
          exit_code == 3 and calls[0]["argv"][:2] == [
              "--only-suites-whose-recorded-inputs-changed-since", HEAD]
          and f"{path} could not be read: " in output
          and f"STOP: merged, and nothing in main's test run stops the program exiting 0, but "
              f"{merge_commit[:12]} "
              f"was not recorded in {path}: " in output
          and f"{path} could not be read back (" in output
          and f"Otherwise, {TELL_THE_USER_WITH_THE_ERROR}" in output,
          f"exit {exit_code}\n{output}\n{calls}")

    def former_file_written(directory):
        former = suite_selection_main_commit_file(directory).with_name(
            "newest-main-commit-whose-after-merge-test-run-left-no-test-failing.txt")
        former.parent.mkdir(parents=True, exist_ok=True)
        former.write_text(git_output(directory / "origin-seed", "rev-parse", "HEAD~1") + "\n")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "suite-selection-main-commit-former-file-renamed", "",
        before_the_program_runs=former_file_written)
    path = suite_selection_main_commit_file(
        scratch / "suite-selection-main-commit-former-file-renamed")
    former = path.with_name("newest-main-commit-whose-after-merge-test-run-left-no-test-failing.txt")
    check("a record under its former file name alone is renamed, the after-merge test run "
          "selects since the commit it holds, and the merge commit is recorded under the new name",
          exit_code == 0 and f"renamed {former} to {path}" in output and not former.exists()
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", parent]
          and recorded == merge_commit,
          f"exit {exit_code}\n{output}\n{calls}\n{recorded}")

    real_replace = os.replace

    def replace_failing_for_the_former_file(source, destination, *arguments, **options):
        if Path(source).name == former.name:
            raise OSError(30, "Read-only file system")
        return real_replace(source, destination, *arguments, **options)

    os.replace = replace_failing_for_the_former_file
    try:
        exit_code, output, calls, parent, merge_commit, recorded = case(
            "suite-selection-main-commit-former-file-not-renamed", "",
            before_the_program_runs=former_file_written)
    finally:
        os.replace = real_replace
    path = suite_selection_main_commit_file(
        scratch / "suite-selection-main-commit-former-file-not-renamed")
    former = path.with_name(former.name)
    check("a record under its former file name that cannot be renamed: the program says so, "
          "selects since the head commit, and records the merge commit under the new name",
          exit_code == 0 and f"{former} was not renamed to {path}: [Errno 30] Read-only file "
                             f"system. Nothing to do: " in output
          and former.exists()
          and calls[0]["argv"][:2] == ["--only-suites-whose-recorded-inputs-changed-since", HEAD]
          and recorded == merge_commit,
          f"exit {exit_code}\n{output}\n{calls}\n{recorded}")

    real_write_text = Path.write_text

    def write_text_failing_part_way_in_the_record_directory(self, data, *arguments, **options):
        # Only the program's own writes fail; the case's setup writes the record first.
        if (sys._getframe(1).f_globals is vars(program)
                and self.parent.name == "nedsnodes" and self.name.startswith(
                "merge-lane-after-merge-test-run-suite-selection-main-commit")):
            with open(self, "w", encoding="utf-8") as opened:
                opened.write(data[:5])
            raise OSError(28, "No space left on device")
        return real_write_text(self, data, *arguments, **options)

    Path.write_text = write_text_failing_part_way_in_the_record_directory
    try:
        for name, written in (("no-test-failing-write-fails-part-way-over-a-record", "PARENT\n"),
                              ("no-test-failing-write-fails-part-way-with-no-record", "")):
            exit_code, output, calls, parent, merge_commit, recorded = case(name, written)
            directory = scratch / name
            path = suite_selection_main_commit_file(directory)
            left_over = sorted(item.name for item in path.parent.iterdir()) if path.parent.is_dir() else []
            if written:
                held = (f"{path} still holds {parent[:12]}, the commit it held before, so the next "
                        f"after-merge test run compares with that older commit")
                expected_record, expected_left_over = parent, [path.name, f"{path.name}.lock"]
            else:
                held = (f"{path} does not exist, so the next after-merge test run compares with its "
                        f"pull request's head commit")
                expected_record, expected_left_over = None, [f"{path.name}.lock"]
            check(f"{name.replace('-', ' ')}: a write of the record that fails after opening its "
                  f"file leaves the record as it was, and the STOP says what it holds and which "
                  f"commit the next after-merge test run compares with",
                  exit_code == 3 and recorded == expected_record
                  and left_over == expected_left_over
                  and f"STOP: merged, and nothing in main's test run stops the program exiting "
                      f"0, but "
                      f"{merge_commit[:12]} was not recorded in {path}: [Errno 28] No space left "
                      f"on device" in output
                  and held in output,
                  f"exit {exit_code}\n{output}\n{recorded}\n{left_over}")
    finally:
        Path.write_text = real_write_text

    real_replace, real_unlink = os.replace, Path.unlink

    def is_the_programs_temporary_record(path):
        name = Path(path).name
        return (sys._getframe(2).f_globals is vars(program) and name.startswith(
            "merge-lane-after-merge-test-run-suite-selection-main-commit")
            and name.endswith(".tmp"))

    def replace_failing_for_the_record(source, destination, *arguments, **options):
        if is_the_programs_temporary_record(source):
            raise OSError(30, "Read-only file system")
        return real_replace(source, destination, *arguments, **options)

    def unlink_failing_for_the_record(self, *arguments, **options):
        if is_the_programs_temporary_record(self):
            raise OSError(16, "Device or resource busy")
        return real_unlink(self, *arguments, **options)

    # The space makes the quoted and the unquoted rm differ, so the case sees an unquoted one.
    spaced = "no-test-failing-replace-and-cleanup-both-fail with a space"
    os.replace, Path.unlink = replace_failing_for_the_record, unlink_failing_for_the_record
    try:
        exit_code, output, calls, parent, merge_commit, recorded = case(spaced, "PARENT\n")
    finally:
        os.replace, Path.unlink = real_replace, real_unlink
    path = suite_selection_main_commit_file(scratch / spaced)
    temporaries = sorted(item.name for item in path.parent.glob(f"{path.name}.*.tmp"))
    # Matched whole, since a TMPDIR holding the instruction's words would put them in other lines.
    rm_instruction = ("delete the temporary file: rm "
                      + shlex.quote(str(path.parent / temporaries[0])) if temporaries else None)
    rm_lines = [line for line in output.splitlines()
                if rm_instruction and line.endswith(rm_instruction)]
    check("a record whose rename and cleanup both fail: the STOP names the temporary file left "
          "behind and the cleanup's error, and the record keeps its commit",
          exit_code == 3 and recorded == parent and len(temporaries) == 1
          and f"The temporary file {path.parent / temporaries[0]} could not be removed either: "
              f"[Errno 16] Device or resource busy." in output
          and f"was not recorded in {path}: [Errno 30] Read-only file system" in output
          and len(rm_lines) == 1,
          f"exit {exit_code}\n{output}\n{temporaries}")

    into_another_branch = default_routes([])
    into_another_branch["pr merge"] = {"origin_main_to": "MERGE_COMMIT", "origin": "ORIGIN"}
    into_another_branch["view-state"] = {
        "stdout": '{"state":"MERGED","mc":"MERGE_COMMIT","base":"stacked-topic-branch"}\n'}
    write_the_newest_main_commit = suite_selection_main_commit_written("PARENT\n")

    failed_suites_as_written = []

    def both_records_written(directory):
        write_the_newest_main_commit(directory)
        failed_suites_record_written(directory)
        failed_suites_as_written.append(failed_suites_record_of(directory))

    exit_code, output, _, _, _ = run_case(
        scratch, "no-test-failing-merged-into-another-branch", [(GATE_PASSED, 0)],
        into_another_branch, merge_commit_new_to_the_clone=True,
        before_the_program_runs=both_records_written)
    directory = scratch / "no-test-failing-merged-into-another-branch"
    parent = git_output(directory / "origin-seed", "rev-parse", "HEAD~1")
    check("a pull request merged into a branch other than main leaves both records main alone "
          "owns as they were, the suite selection main commit and main's failed suites, and "
          "says why",
          exit_code == 0 and suite_selection_main_commit_of(directory) == parent
          and [failed_suites_record_of(directory)] == failed_suites_as_written
          and "merged into 'stacked-topic-branch', not main" in output
          and f"the failed suites record, {failed_suites_record_file(directory)}, was "
              f"left as it was: pull request " in output
          and "testing 'stacked-topic-branch' at the merge commit " in output
          and "testing main at the merge commit" not in output,
          f"exit {exit_code}\n{output}\n{failed_suites_record_of(directory)}")

    def recorded_failure_only(directory):
        failed_suites_record_written(directory)
        failed_suites_as_written.append(failed_suites_record_of(directory))

    def recorded_at_commit(commit_of, tests=None):
        def prepare(directory):
            failed_suites_record_written(directory, tests=tests)
            record = failed_suites_record_of(directory)
            commit = commit_of(directory)
            for fields in record["scripts/broken-test.py"]["failed_tests"].values():
                fields["commit"] = commit
            failed_suites_record_file(directory).write_text(json.dumps(record))
            failed_suites_as_written.append(record)
            if tests:
                (directory / "runner.junit").write_text(junit_of_broken_suite(tests, []))
        return prepare

    left_main = {}

    def commit_the_branch_does_not_hold(directory):
        # A child of the commit the branch was cut from, so the merge commit does not descend
        # from it, and their merge base is where the branch left main.
        cut_from = git_output(directory / "review-tools", "rev-parse", "HEAD")
        commit = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(directory / "review-tools"), "commit-tree",
             "HEAD^{tree}", "-p", cut_from, "-m", "main begins failing after the branch was cut"],
            capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
        left_main[directory.name] = (cut_from, commit)
        return commit

    def commit_the_branch_holds_only_through_its_second_parent(directory):
        # Main's first-failing commit merged the branch's cut-from commit in as its second
        # parent, so their merge base is that commit, which main's tip never was; main's own
        # first-parent history never meets the branch's, so no commit can be named.
        tools = directory / "review-tools"
        cut_from = git_output(tools, "rev-parse", "HEAD")

        def commit_tree(*parents, message):
            arguments = []
            for parent in parents:
                arguments += ["-p", parent]
            return subprocess.run(
                ["git", *GIT_IDENTITY, "-C", str(tools), "commit-tree", "HEAD^{tree}", *arguments,
                 "-m", message],
                capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()

        mains_tip = commit_tree(message="main's history, apart from the branch's")
        return commit_tree(mains_tip, cut_from, message="main merges the branch's base in")

    def blob_not_commit(directory):
        # rev-list lists nothing for a blob, which without ^{commit} read as "the branch holds it".
        return subprocess.run(
            ["git", "-C", str(directory / "review-tools"), "hash-object", "-w", "--stdin"],
            input="not a commit\n", capture_output=True, text=True, env=GIT_ENVIRONMENT,
            check=True).stdout.strip()

    def recorded_by_a_later_commit_and_earliest_failed_at_one_the_branch_holds(directory):
        # Main's later commit recorded the test first, and a run of the commit the branch was cut
        # from, finishing later, found it failing too.
        failed_suites_record_written(directory)
        record = failed_suites_record_of(directory)
        cut_from = git_output(directory / "review-tools", "rev-parse", "HEAD")
        later = subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(directory / "review-tools"), "commit-tree",
             "HEAD^{tree}", "-p", cut_from, "-m", "main's later commit"],
            capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
        for fields in record["scripts/broken-test.py"]["failed_tests"].values():
            fields.update(commit=later, earliest_failed_commit=cut_from, last_failed_commit=later)
        failed_suites_record_file(directory).write_text(json.dumps(record))
        failed_suites_as_written.append(record)

    def one_recorded_and_one_new_case(directory):
        failed_suites_record_written(directory, tests=["case recorded"])
        failed_suites_as_written.append(failed_suites_record_of(directory))
        (directory / "runner.junit").write_text(
            junit_of_broken_suite(["case recorded", "case new"], []))

    for name, runner_output, expected_exit, expected_lines, unexpected in (
            ("failed-into-another-branch-only-what-main-fails", RUNNER_FAILED, 0,
             ["the test run of 'stacked-topic-branch' at ",
              "failed only tests already on the failed suites record"],
             ["STOP", "main may be broken"]),
            ("failed-into-another-branch-recorded-later-but-earliest-failed-commit-held",
             RUNNER_FAILED, 0,
             ["the test run of 'stacked-topic-branch' at ",
              "failed only tests already on the failed suites record"],
             ["STOP", "main may be broken"]),
            ("failed-into-another-branch-what-main-does-not-fail",
             RUNNER_FAILED.replace("broken-test.py", "new-broken-test.py"), 3,
             ["STOP: merged, but the test run of 'stacked-topic-branch' at ",
              "failed tests that are not main's failures",
              "No repair task was opened: pull request 10 merged into 'stacked-topic-branch', "
              "not main", TELL_AUTHOR_AND_USER],
             ["main may be broken", "Ask the user: \"Main fails"]),
            ("failed-into-another-branch-cut-before-main-began-failing", RUNNER_FAILED, 3,
             ["STOP: merged, but the test run of 'stacked-topic-branch' at ",
              "failed tests that are not main's failures", TELL_AUTHOR_AND_USER,
              "is on the failed suites record, ",
              ", which keeps the earliest main commit known to fail it, ",
              ". 'stacked-topic-branch' does not hold that commit, so this program counts the "
              "failure as 'stacked-topic-branch''s own. It may still be main's: when two of "
              "main's after-merge test runs overlap, the run of an earlier commit that fails "
              "it too may not have finished yet.\n",
              "If that test passes there, 'stacked-topic-branch' broke it: the author fixes it on "
              "'stacked-topic-branch'.\n",
              "If scripts/broken-test.py is not in that commit, main gained it after "
              "'stacked-topic-branch' left, so this check cannot say whose failure it is: say so "
              "when you tell the author and the user."],
             ["main may be broken", "git could not say"]),
            ("failed-into-another-branch-main-took-the-cut-from-commit-in-by-a-merge",
             RUNNER_FAILED, 3,
             ["STOP: merged, but the test run of 'stacked-topic-branch' at ",
              "failed tests that are not main's failures", TELL_AUTHOR_AND_USER],
             ["main may be broken", "git could not say", "Before the author fixes it, run ",
              "left main's history"]),
            ("failed-into-another-branch-recorded-suite-new-case", RUNNER_FAILED, 3,
             ["STOP: merged, but the test run of 'stacked-topic-branch' at ",
              "failed tests that are not main's failures", TELL_AUTHOR_AND_USER],
             ["main may be broken", "nothing is needed",
              "which keeps the earliest main commit known to fail it"]),
            ("failed-into-another-branch-first-failing-commit-unknown", RUNNER_FAILED, 3,
             ["STOP: pull request 10 merged into 'stacked-topic-branch', but git could not say "
              "whether 'stacked-topic-branch' holds ffffffffffff, the earliest main commit known "
              "to fail scripts/broken-test.py: case a, so this program counts the failure of every "
              "test first failed there as 'stacked-topic-branch''s own, not main's; the STOP this "
              "program prints last lists those failures among the ones that are not main's. "
              "`git rev-list --first-parent --parents "
              "ffffffffffffffffffffffffffffffffffffffff^{commit} ^",
              TELL_AUTHOR_AND_USER],
             ["main may be broken", "nothing is needed"]),
            ("failed-into-another-branch-first-failing-commit-is-a-blob", RUNNER_FAILED, 3,
             ["STOP: pull request 10 merged into 'stacked-topic-branch', but git could not say "
              "whether 'stacked-topic-branch' holds ",
              "failed tests that are not main's failures", TELL_AUTHOR_AND_USER],
             ["main may be broken", "nothing is needed"])):
        prepare = {
            "failed-into-another-branch-cut-before-main-began-failing":
                recorded_at_commit(commit_the_branch_does_not_hold),
            "failed-into-another-branch-main-took-the-cut-from-commit-in-by-a-merge":
                recorded_at_commit(commit_the_branch_holds_only_through_its_second_parent),
            "failed-into-another-branch-recorded-later-but-earliest-failed-commit-held":
                recorded_by_a_later_commit_and_earliest_failed_at_one_the_branch_holds,
            "failed-into-another-branch-recorded-suite-new-case": one_recorded_and_one_new_case,
            "failed-into-another-branch-first-failing-commit-unknown":
                # Two tests first failed at one commit: one git fault, one STOP.
                recorded_at_commit(lambda directory: "f" * 40, tests=["case a", "case b"]),
            "failed-into-another-branch-first-failing-commit-is-a-blob":
                recorded_at_commit(blob_not_commit),
        }.get(name, recorded_failure_only)
        failed_suites_as_written.clear()
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], into_another_branch,
            merge_commit_new_to_the_clone=True, runner_answer=(runner_output, 1),
            before_the_program_runs=prepare)
        directory = scratch / name
        check(f"{name.replace('-', ' ')}: a failed after-merge test run of a merge into a branch "
              f"other than main is judged against the failed suites record, which it "
              f"leaves as it was, opens no repair task, and names the branch, not main",
              exit_code == expected_exit
              and [failed_suites_record_of(directory)] == failed_suites_as_written
              and not (directory / "home" / ".claude" / "tasks").exists()
              and all(line in output for line in expected_lines)
              and not any(line in output for line in unexpected)
              and output.count("git could not say") == (
                  1 if name.endswith(("first-failing-commit-unknown",
                                      "first-failing-commit-is-a-blob")) else 0)
              and (name not in left_main
                   or "Before the author fixes it, run scripts/broken-test.py in a worktree at "
                      f"{left_main[name][0]}, the commit where 'stacked-topic-branch' left "
                      f"main's history before {left_main[name][1][:12]}.\n" in output),
              f"exit {exit_code}\n{output}")

    def record_unreadable(directory):
        record = failed_suites_record_file(directory)
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text("not json")

    def no_junit(directory):
        recorded_failure_only(directory)
        (directory / "runner-writes-no-junit").write_text("")

    def suite_cut_short(directory):
        recorded_failure_only(directory)
        (directory / "runner.junit").write_text(
            junit_of_broken_suite(["scripts/broken-test.py"], [], ran_to_the_end=False))

    for name, prepare, expected in (
            ("failed-into-another-branch-record-unreadable", record_unreadable,
             "could not be read, so every failed test of this run is taken as failing on "
             "'stacked-topic-branch' alone"),
            ("failed-into-another-branch-junit-missing", no_junit,
             "STOP: merged into 'stacked-topic-branch', but this test run's failed tests could "
             "not be named"),
            ("failed-into-another-branch-suite-cut-short", suite_cut_short,
             "STOP: merged into 'stacked-topic-branch', but scripts/broken-test.py did not run "
             "to the end")):
        failed_suites_as_written.clear()
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], into_another_branch,
            merge_commit_new_to_the_clone=True, runner_answer=(RUNNER_FAILED, 1),
            before_the_program_runs=prepare)
        check(f"{name.replace('-', ' ')}: a merge into a branch other than main whose failed "
              f"tests cannot be judged against the failed suites record is a STOP "
              f"that names the branch",
              exit_code == 3 and expected in output and "main may be broken" not in output,
              f"exit {exit_code}\n{output}")

    exit_code, output, calls, parent, merge_commit, recorded = case(
        "no-test-failing-record-not-usable-and-run-prints-no-summary", "c" * 40 + "\n",
        runner_answer=("PASS scripts/some-test.py (1s)\n", 0))
    check("an after-merge test run that cannot use the record and prints no SUMMARY line prints "
          "the recovery command with the baseline the run used, not a check of the record again",
          exit_code == 3 and calls
          and f"run: python3 scripts/run-all-test-suites.py "
              f"--only-suites-whose-recorded-inputs-changed-since {calls[0]['argv'][1]} "
              f"{EVERY_SUITE_RUNS_ONLY_WHEN} {merge_commit}^1\n" in output
          and "if git merge-base --is-ancestor" not in output,
          f"exit {exit_code}\n{output}")


def author_seat_made(directory):
    task_list = directory / "home" / ".claude" / "tasks" / "nedsnodes-author-seat-tasks"
    task_list.mkdir(parents=True)
    (directory / "home" / "agents" / "author-seat").mkdir(parents=True)
    return task_list


def before_the_merge_queue_stop_line(output):
    """The output up to the line an exit 3 or 4 prints last, on the merge queue stop file."""
    return output.split("merge queue stopped: ", 1)[0]


def merge_program_lock_and_merge_queue_stop_file_cases(scratch):
    stop_file_name = "merge-queue-stopped.txt"
    exit_code, output, _, _, _ = run_case(
        scratch, "passes-leaves-no-stop-file", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT))
    outputs = scratch / "passes-leaves-no-stop-file" / "outputs"
    check("a merge that exits 0 writes no merge queue stop file, and leaves the lock file",
          exit_code == 0 and not (outputs / stop_file_name).exists()
          and (outputs / "merge-program.lock").is_file(),
          f"exit {exit_code}\n{output}")

    exit_code, output, _, _, _ = run_case(
        scratch, "exit-3-stops-the-merge-queue", [(GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), review_worktrees_state="head-not-a-worktree")
    stop_file = scratch / "exit-3-stops-the-merge-queue" / "outputs" / stop_file_name
    stop_text = stop_file.read_text() if stop_file.is_file() else ""
    check("a merge that exits 3 writes the merge queue stop file, naming the pull request and "
          "the exit code, and says so",
          exit_code == 3 and stop_text.startswith(f"pull request {PULL_REQUEST}'s merge program "
                                                  f"exited 3, ")
          and f"merge queue stopped: {stop_file} says: " in output,
          f"exit {exit_code}\n{stop_text}\n{output}")

    def stop_file_unwritable(directory):
        # A link into a missing directory reads as no stop file, yet cannot be written.
        (directory / "outputs").mkdir(parents=True, exist_ok=True)
        (directory / "outputs" / stop_file_name).symlink_to(directory / "missing" / "stop")
    exit_code, output, _, _, _ = run_case(
        scratch, "stop-file-unwritable", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        review_worktrees_state="head-not-a-worktree", before_the_program_runs=stop_file_unwritable)
    check("a stop file that cannot be written is reported with what to do, and the exit code "
          "stays 3",
          exit_code == 3 and "so the merge queue does not stop for this outcome" in output
          and "if you are merge-lane-2, append a HOLD- line" in output,
          f"exit {exit_code}\n{output}")

    def outputs_is_a_file(directory):
        (directory / "outputs").write_text("not a directory\n")
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "lock-unopenable", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        before_the_program_runs=outputs_is_a_file)
    check("a lock file that cannot be opened stops the program before the gate, exit 2",
          exit_code == 2 and output.startswith("STOP: not merged: could not open ")
          and gate_calls == [] and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
          f"exit {exit_code}\n{output}")

    released = []

    def lock_held_briefly(directory):
        outputs = directory / "outputs"
        outputs.mkdir(parents=True, exist_ok=True)
        holder = open(outputs / program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME, "a")
        fcntl.flock(holder, fcntl.LOCK_EX)

        def release():
            time.sleep(1)
            released.append(time.monotonic())
            fcntl.flock(holder, fcntl.LOCK_UN)
            holder.close()
        threading.Thread(target=release, daemon=True).start()
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "lock-held", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        before_the_program_runs=lock_held_briefly)
    check("while another run holds the lock, the program says it waits, and runs the gate only "
          "once the lock is released",
          exit_code == 0 and released and "another run of this program is merging or testing "
                                           "main" in output and len(gate_calls) == 1,
          f"exit {exit_code} released {released}\n{output}")

    def lock_held_then_stop_file_written(directory):
        outputs = directory / "outputs"
        outputs.mkdir(parents=True, exist_ok=True)
        holder = open(outputs / program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME, "a")
        fcntl.flock(holder, fcntl.LOCK_EX)

        def stop_then_release():
            time.sleep(1)
            (outputs / stop_file_name).write_text("pull request 9's merge program exited 3, x\n")
            fcntl.flock(holder, fcntl.LOCK_UN)
            holder.close()
        threading.Thread(target=stop_then_release, daemon=True).start()
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "lock-held-then-stop-file", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        before_the_program_runs=lock_held_then_stop_file_written)
    check("a run that waited for the lock while its holder wrote the stop file merges nothing "
          "and exits 2, quoting the stop file",
          exit_code == 2 and "STOP: not merged: the merge queue is stopped, because " in output
          and "pull request 9's merge program exited 3, x" in output and gate_calls == []
          and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
          f"exit {exit_code}\n{output}")

    def stop_file_unreadable(directory):
        (directory / "outputs" / stop_file_name).mkdir(parents=True)
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "stop-file-unreadable", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        before_the_program_runs=stop_file_unreadable)
    check("a stop file that exists but cannot be read stops the run before the gate, exit 2",
          exit_code == 2 and "it exists but could not be read: " in output and gate_calls == []
          and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
          f"exit {exit_code}\n{output}")

    def stop_file_present(directory):
        (directory / "outputs").mkdir(parents=True, exist_ok=True)
        (directory / "outputs" / stop_file_name).write_text("stopped by hand\n")
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "stop-file-present", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        before_the_program_runs=stop_file_present)
    check("a stop file present before the run starts stops it before the gate, exit 2",
          exit_code == 2 and "because " in output and "stopped by hand" in output
          and gate_calls == [] and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
          f"exit {exit_code}\n{output}")
    queue_program = Path(program.__file__).resolve().with_name(
        "merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py")
    outputs = scratch / "stop-file-present" / "outputs"
    specification = importlib.util.spec_from_file_location("merge_queue_program", queue_program)
    queue = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(queue)

    def printed_start_command():
        return shlex.split(next(line for line in output.splitlines() if "run: python3 " in line)
                           .split("run: ", 1)[1])
    check("with an outputs directory other than the default, no runnable command is printed: it "
          "says to run the queue program's merge-batch-start with the two directories that started "
          "the merge batch, naming the outputs directory, and names no stopped notice",
          "run: python3 " not in output and f"python3 {shlex.quote(str(queue_program))} "
          f"merge-batch-start with the two directories that started the merge batch" in output
          and shlex.quote(str(outputs)) in output and "stopped notice says" not in output, output)
    saved_default = program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY
    program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY = (
        scratch / "stop-file-present-default-outputs" / "outputs")
    try:
        exit_code, output, _, _, _ = run_case(
            scratch, "stop-file-present-default-outputs", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), before_the_program_runs=stop_file_present)
    finally:
        program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY = saved_default
    words = printed_start_command()
    parsed = queue.parse_arguments(words[2:])
    check("a stop file no merge queue run wrote, so with no stopped notice, sends merge-lane-2 "
          "to merge-batch-start, whose STOPPED line covers that case, and names no notice",
          words[1] == str(queue_program) and parsed.subcommand == "merge-batch-start"
          and queue_program.is_file() and "stopped notice says" not in output,
          output)
    check("with the default outputs directory, the printed command names neither directory, and the "
          "queue program takes it with both defaults",
          words[1:] == [str(queue_program), "merge-batch-start"]
          and parsed.merge_program_outputs_directory == saved_default
          and parsed.merge_batches_directory == queue.DEFAULT_MERGE_BATCHES_DIRECTORY, str(words))


def background_run_record_once_ended(record_file):
    """Return the record once its run has ended, or the last one read after 60 seconds."""
    deadline = time.monotonic() + 60
    while True:
        record = program.after_merge_test_run_in_background_record_read(record_file)
        if not record["still_going"] or time.monotonic() > deadline:
            return record
        time.sleep(0.05)


def lock_free(lock_path):
    with open(lock_path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def after_merge_test_run_in_background_cases(scratch):
    name = "two-merge-programs-at-once"
    directory = scratch / name
    record_file = directory / "records" / "1-pr10.json"
    hold = directory / "runner-holds-in-pr10-merge-commit-on-main-worktree"

    def runner_held(directory):
        (directory / "records").mkdir()
        hold.write_text("")
    exit_code, output, _, gate_calls, _ = run_case(
        scratch, name, [(GATE_PASSED, 0)], default_routes([]), in_a_process_of_its_own=True,
        extra_arguments=["--after-merge-test-run-in-background-record-file", str(record_file)],
        before_the_program_runs=runner_held)
    record = program.after_merge_test_run_in_background_record_read(record_file)
    outputs = directory / "outputs"
    check("with a record file, the merge program exits 5 once merged, while its after-merge "
          "test run goes on, and has freed merge-program.lock",
          exit_code == program.EXIT_MERGED_AND_AFTER_MERGE_TEST_RUN_GOES_ON_IN_BACKGROUND
          and "goes on in the background as process" in output and record["still_going"]
          and "exit_code" not in record and record["pull_request"] == 10
          and record["output_file"] == str(record_file.with_suffix(".out"))
          and lock_free(outputs / program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME),
          f"exit {exit_code} {record}\n{output}")

    # A second real merge program merges another pull request while the first one's run goes on,
    # after main has moved, so it checks out origin/main where the first run's worktree is.
    seed = directory / "origin-seed"
    git("commit", "-q", "--allow-empty", "-m", "main moves on", cwd=seed)
    git("push", "-q", str(directory / "origin.git"), "HEAD:main", cwd=seed)
    (directory / "gate-last.out").write_text(
        GATE_PASSED.replace("#10", "#11").replace("gh pr merge 10", "gh pr merge 11"))
    saved = dict(os.environ)
    os.environ.update(PATH=f"{directory / 'bin'}{os.pathsep}{saved['PATH']}",
                      HOME=str(directory / "home"), MERGE_LANE_MERGE_TEST_DIRECTORY=str(directory))
    try:
        second_exit = merge_program_process_run(
            directory, ["11", HEAD, "--review-tools-worktree-at-main",
                        str(directory / "review-tools"), "--merge-lane-review-worktrees-directory",
                        str(directory / "review-worktrees"),
                        "--merge-lane-worktrees-and-outputs-directory", str(outputs)],
            output_name="second-merge-program.out")
    finally:
        os.environ.clear()
        os.environ.update(saved)
    second_output = (directory / "second-merge-program.out").read_text()
    first_still_going = program.after_merge_test_run_in_background_record_read(record_file)
    check("a second merge program merges and tests main while the first one's after-merge test "
          "run, whose record is outside the directory a merge program waits on, is still going",
          second_exit == 0 and RUNNER_PASSED_SUMMARY in second_output
          and "checked out origin/main in " in second_output
          and len((directory / "gate-calls.log").read_text().splitlines()) == 2
          and first_still_going["still_going"] and hold.exists(),
          f"exit {second_exit} {first_still_going}\n{second_output}")

    hold.unlink()
    record = background_run_record_once_ended(record_file)
    run_output = record_file.with_suffix(".out").read_text()
    check("the first run, once let go, ends, writes the merge program's exit code 0 to its record "
          "and all it printed to its output file, and removes its worktree",
          record.get("exit_code") == 0 and RUNNER_PASSED_SUMMARY in run_output
          and "removed the worktree" in run_output
          and not (directory / "review-worktrees" / "pr10-merge-commit-on-main-worktree").exists(),
          f"{record}\n{run_output}")
    check("the run in the background runs the go-ahead program, the fake one the case gave",
          len(go_ahead_calls_of(scratch, name)) == 2 and GO_AHEAD_COUNT_ONLY[0] in run_output,
          go_ahead_calls_of(scratch, name))

    name = "background-run-fails"
    directory = scratch / name
    record_file = directory / "records" / "1-pr10.json"
    exit_code, output, _, _, _ = run_case(
        scratch, name, [(GATE_PASSED, 0)], default_routes([]), runner_answer=(RUNNER_FAILED, 1),
        in_a_process_of_its_own=True,
        extra_arguments=["--after-merge-test-run-in-background-record-file", str(record_file)],
        before_the_program_runs=lambda directory: (directory / "records").mkdir())
    record = background_run_record_once_ended(record_file)
    run_output = record_file.with_suffix(".out").read_text()
    stop_file = directory / "outputs" / program.MERGE_QUEUE_STOP_FILE_NAME
    check("a failed run in the background records exit 3, then writes the stop file",
          exit_code == 5 and record.get("exit_code") == 3
          and "FAIL scripts/broken-test.py" in run_output and stop_file.is_file()
          and stop_file.read_text().startswith("pull request 10's merge program exited 3, "),
          f"exit {exit_code} {record}\n{output}\n{run_output}")

    for name, what_failed, before in (
            ("background-output-file-unopenable", "its output file",
             lambda directory: None),
            ("background-record-unwritable", "its record",
             lambda directory: (directory / "records" / "1-pr10.json").mkdir(parents=True))):
        directory = scratch / name
        record_file = directory / "records" / "1-pr10.json"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes([]), in_a_process_of_its_own=True,
            extra_arguments=["--after-merge-test-run-in-background-record-file", str(record_file)],
            before_the_program_runs=before)
        check(f"when {what_failed} cannot be written, the merge program says so, runs the "
              f"after-merge test run itself, and exits 3 though it passed, writing the stop file",
              exit_code == 3 and f"could not be started in the background: {what_failed}" in output
              and RUNNER_PASSED_SUMMARY in output
              and (directory / "outputs" / program.MERGE_QUEUE_STOP_FILE_NAME).exists()
              and len(runner_calls(scratch, name)) == 1,
              f"exit {exit_code}\n{output}")

    name = "background-exit-code-unwritable"
    directory = scratch / name
    records = directory / "records"
    record_file = records / "1-pr10.json"
    hold = directory / "runner-holds-in-pr10-merge-commit-on-main-worktree"

    def records_made_and_runner_held(directory):
        records.mkdir()
        hold.write_text("")
    exit_code, output, _, _, _ = run_case(
        scratch, name, [(GATE_PASSED, 0)], default_routes([]), in_a_process_of_its_own=True,
        extra_arguments=["--after-merge-test-run-in-background-record-file", str(record_file)],
        before_the_program_runs=records_made_and_runner_held)
    records.chmod(0o500)
    try:
        hold.unlink()
        record = background_run_record_once_ended(record_file)
    finally:
        records.chmod(0o700)
    run_output = record_file.with_suffix(".out").read_text()
    check("a run whose exit code cannot be written says so, and its record reads as ended with "
          "no exit code",
          exit_code == 5 and not record["still_going"] and "exit_code" not in record
          and "STOP: this after-merge test run's exit code, 0, could not be written" in run_output,
          f"{record}\n{run_output}")


def background_runs_waited_for_without_the_option_cases(scratch):
    """A run in the background still going, then the merge program run without the option."""
    def run_still_going_then(end):
        seen = {}

        def before(directory):
            outputs = directory / "outputs"
            records = outputs / program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME
            records.mkdir(parents=True)
            record_file = records / "1-pr9.json"
            holder = open(record_file.with_suffix(".out"), "w")
            fcntl.flock(holder, fcntl.LOCK_EX)
            record_file.write_text(json.dumps({
                "pull_request": 9, "merge_commit": "9" * 40, "process_id": 4242,
                "output_file": str(record_file.with_suffix(".out"))}))

            def ended():
                time.sleep(1)
                seen["lock held"] = not lock_free(outputs / program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME)
                seen["gate not run"] = not (directory / "gate-calls.log").exists()
                end(record_file, outputs)
                fcntl.flock(holder, fcntl.LOCK_UN)
                holder.close()
            threading.Thread(target=ended, daemon=True).start()
        return before, seen

    def exit_code_recorded(code):
        def end(record_file, outputs):
            record = json.loads(record_file.read_text())
            record_file.write_text(json.dumps({**record, "exit_code": code}))
        return end

    def moved_into_handled(record_file, outputs):
        (record_file.parent / "handled").mkdir()
        os.replace(record_file, record_file.parent / "handled" / record_file.name)

    def passed_and_stop_file_written(record_file, outputs):
        exit_code_recorded(0)(record_file, outputs)
        (outputs / program.MERGE_QUEUE_STOP_FILE_NAME).write_text("stopped by a run\n")

    for name, end, merges, says in (
            ("waits-for-a-background-run-that-passes", exit_code_recorded(0), True, ""),
            ("waits-for-a-background-run-that-fails", exit_code_recorded(3), False,
             "after-merge test run in the background, of " + "9" * 40 + ", process 4242, "
             "exited 3, so main may be failing; its record is "),
            ("waits-for-a-background-run-killed", lambda *_: None, False,
             "ended with no exit code recorded, as when it is killed, so main may be failing; "
             "its record is "),
            ("waits-for-a-background-run-whose-record-is-handled-meanwhile", moved_into_handled,
             True, ""),
            ("waits-for-a-background-run-that-writes-the-stop-file",
             passed_and_stop_file_written, False, "stopped by a run")):
        before, seen = run_still_going_then(end)
        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            before_the_program_runs=before)
        waited = (seen.get("lock held") and seen.get("gate not run")
                  and "waiting, holding " in output and "1-pr9.json" in output)
        if merges:
            check(f"{name}: run without the option, the merge program waits, holding "
                  f"merge-program.lock, for the run in the background, then merges",
                  waited and exit_code == 0 and len(gate_calls) == 1,
                  f"exit {exit_code} {seen}\n{output}")
        else:
            check(f"{name}: run without the option, the merge program waits, holding "
                  f"merge-program.lock, for the run in the background, then merges nothing "
                  f"and exits 2, saying why",
                  waited and exit_code == 2 and any(
                      line.startswith("STOP: not merged: ") and says in line
                      and ("its record is " not in says or "1-pr9.out" in line)
                      for line in output.splitlines())
                  and gate_calls == [] and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
                  f"exit {exit_code} {seen}\n{output}")

    def record_unreadable(directory):
        records = (directory / "outputs"
                   / program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME)
        records.mkdir(parents=True)
        (records / "1-pr9.json").write_text("not a record\n")
    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "background-run-record-unreadable", [(GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), before_the_program_runs=record_unreadable)
    check("a record of a run in the background that cannot be read makes the merge program "
          "merge nothing and exit 2, naming the record",
          exit_code == 2 and "1-pr9.json of an after-merge test run in the background could "
                             "not be read" in output
          and gate_calls == [] and index_of(argvs(gh_calls), ["pr", "merge"]) is None,
          f"exit {exit_code}\n{output}")


def failed_suites_kept_in_view_cases(scratch):
    broken_on_origin = {"scripts/broken-test.py": "raise SystemExit(1)\n"}
    saved_author = program.merged_branch_last_commit_author_name_read
    program.merged_branch_last_commit_author_name_read = lambda *_: "author-seat"
    try:
        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-new", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=author_seat_made)
        directory = scratch / "failed-suite-new"
        task_files = list((directory / "home" / ".claude" / "tasks"
                           / "nedsnodes-author-seat-tasks").glob("*.json"))
        task = json.loads(task_files[0].read_text()) if len(task_files) == 1 else {}
        record = failed_suites_record_of(directory)
        check("a newly failed suite joins the record and gets one repair task on its author's list",
              exit_code == 3 and list(record) == ["scripts/broken-test.py"]
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"]["log"]
              == "/logs/broken-test.py.log"
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"][
                  "repair_task_agent_seat"] == "author-seat"
              and "scripts/broken-test.py" in task.get("description", "")
              and f"Repair task #{task.get('id')} is on author-seat's task list" in output
              and not suite_selection_main_commit_file(directory).exists(),
              f"exit {exit_code}\n{output}\n{record}\n{task}")

        def recorded_with_author(directory):
            task_list = author_seat_made(directory)
            failed_suites_record_written(directory)
            (task_list / "3.json").write_text('{"status": "pending"}')

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-known", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_with_author)
        directory = scratch / "failed-suite-known"
        check("a merge that fails only a recorded suite exits 0, with a notice and no second task, "
              "and moves the suite selection main commit forward to its merge commit",
              exit_code == 0 and "STOP" not in output
              and suite_selection_main_commit_of(directory)
              == origin_commit(scratch, "failed-suite-known")
              and "failed only tests already on the failed suites record" in output
              and failed_suites_record_of(directory)["scripts/broken-test.py"]["failed_tests"][
                  "scripts/broken-test.py"]["repair_task_id"] == 3
              and [path.name for path in tasks_of_author(directory)] == ["3.json"],
              f"exit {exit_code}\n{output}")

        def recorded_and_rerun(rerun_output, rerun_exit):
            def prepare(directory):
                task_list = author_seat_made(directory)
                (task_list / "3.json").write_text('{"status": "pending"}')
                failed_suites_record_written(directory)
                (directory / "runner-rerun.out").write_text(rerun_output)
                (directory / "runner-rerun.exit").write_text(str(rerun_exit))
            return prepare

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-rerun-passes", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun(
                "PASS scripts/broken-test.py (1s)\nSUMMARY: 1 passed, 0 failed, 1 total\n", 0))
        calls = runner_calls(scratch, "failed-suite-rerun-passes")
        check("a recorded suite the selective run left out is run by name, and leaves the record "
              "when it passes",
              exit_code == 0 and failed_suites_record_of(scratch / "failed-suite-rerun-passes") == {}
              and len(calls) == 2 and "--only-suites-named" in calls[1]["argv"]
              and "scripts/broken-test.py" in calls[1]["argv"]
              and "--leave-recorded-inputs-and-failure-history-unchanged" in calls[1]["argv"]
              and "scripts/broken-test.py left the failed suites record: it passed" in output
              and suite_selection_main_commit_of(
                  scratch / "failed-suite-rerun-passes")
              == origin_commit(scratch, "failed-suite-rerun-passes"),
              f"exit {exit_code}\n{output}\n{calls}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-rerun-fails", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun(
                "FAIL scripts/broken-test.py exit 1 (1s)\nSUMMARY: 0 passed, 1 failed, 1 total\n", 1))
        check("a recorded suite that fails its rerun stays on the record, and the merge exits 0 "
              "and moves the suite selection main commit forward to its merge commit",
              exit_code == 0 and "scripts/broken-test.py" in failed_suites_record_of(
                  scratch / "failed-suite-rerun-fails")
              and suite_selection_main_commit_of(scratch / "failed-suite-rerun-fails")
              == origin_commit(scratch, "failed-suite-rerun-fails")
              and "FAILED TEST SUITES ON MAIN" in output, f"exit {exit_code}\n{output}")

        def suite_selection_main_commit_holding_a_child_of_the_merge_commit(directory):
            review_tools = directory / "review-tools"
            child = subprocess.run(
                ["git", *GIT_IDENTITY, "-C", str(review_tools), "commit-tree", "HEAD^{tree}",
                 "-p", "HEAD", "-m", "a later merge into main"],
                capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
            path = suite_selection_main_commit_file(directory)
            path.parent.mkdir(parents=True)
            path.write_text(child + "\n")
            (directory / "child-commit").write_text(child)

        name = "suite-selection-main-commit-newer-than-the-merge"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes([]),
            before_the_program_runs=suite_selection_main_commit_holding_a_child_of_the_merge_commit)
        child = (scratch / name / "child-commit").read_text()
        check("a passing after-merge test run of a commit older than the recorded suite selection "
              "main commit exits 0 and leaves the newer commit there, never moving it back",
              exit_code == 0 and suite_selection_main_commit_of(scratch / name) == child
              and "the suite selection main commit moves only forward. Nothing to do." in output,
              f"exit {exit_code}\n{output}")

        name = "suite-selection-main-commit-kept-when-a-step-before-the-run-fails"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes([]),
            review_worktrees_state="both", git_killed_on_worktree_remove="pr10-head")
        check("a passing after-merge test run after a review worktree could not be removed exits "
              "3 and records no suite selection main commit, since the program does not exit 0",
              exit_code == 3 and RUNNER_PASSED_SUMMARY in output
              and not suite_selection_main_commit_file(scratch / name).exists(),
              f"exit {exit_code}\n{output}")

        name = "suite-selection-main-commit-kept-when-a-step-after-the-run-fails"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes([]),
            git_killed_on_worktree_remove="pr10-merge-commit-on-main-worktree")
        check("a passing after-merge test run whose worktree cannot be removed afterwards exits 3 "
              "and records no suite selection main commit, since the program does not exit 0",
              exit_code == 3 and RUNNER_PASSED_SUMMARY in output
              and not suite_selection_main_commit_file(scratch / name).exists(),
              f"exit {exit_code}\n{output}")

        def known_failure_and_unwritable_record(directory):
            recorded_with_author(directory)
            suite_selection_main_commit_file(directory).mkdir(parents=True)

        name = "failed-suite-known-and-suite-selection-main-commit-not-written"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1),
            before_the_program_runs=known_failure_and_unwritable_record)
        check("a merge that fails only a recorded suite, whose suite selection main commit cannot "
              "be written, exits 3 with that STOP as its closing message, neither saying main may "
              "be broken nor saying to go on",
              exit_code == 3 and "STOP: merged, and nothing in main's test run stops the "
                                 "program exiting 0, but " in output
              and "may be broken" not in output and "Go on with the next merge" not in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-rerun-could-not-run", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun(
                "PASS scripts/broken-test.py (1s)\nrunner could not finish\n", 2))
        check("a rerun with no verdict exits 3, and keeps the suite even if a PASS line was printed",
              exit_code == 3 and "could not all be run again" in output
              and "scripts/broken-test.py" in failed_suites_record_of(
                  scratch / "failed-suite-rerun-could-not-run"),
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-deleted", [(GATE_PASSED, 0)], default_routes([]),
            before_the_program_runs=failed_suites_record_written)
        calls = runner_calls(scratch, "failed-suite-deleted")
        check("a recorded suite git no longer lists leaves the record without a rerun",
              exit_code == 0 and failed_suites_record_of(scratch / "failed-suite-deleted") == {}
              and len(calls) == 1
              and "left the failed suites record: git no longer lists it" in output,
              f"exit {exit_code}\n{output}\n{calls}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-ls-files-fails", [(GATE_PASSED, 0)], default_routes([]),
            git_fails_after_merge_on=(" ls-files -- scripts/broken-test.py", "exit 1"),
            before_the_program_runs=failed_suites_record_written)
        check("a git failure listing the recorded suites exits 3 and keeps them",
              exit_code == 3 and "the recorded failed suites were not run again" in output
              and "fake git failed" in output
              and "scripts/broken-test.py" in failed_suites_record_of(
                  scratch / "failed-suite-ls-files-fails"), f"exit {exit_code}\n{output}")

        def unreadable(directory):
            record = failed_suites_record_file(directory)
            record.parent.mkdir(parents=True)
            record.write_text("not json")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-record-unreadable", [(GATE_PASSED, 0)], default_routes([]),
            before_the_program_runs=unreadable)
        check("an unreadable record exits 3, naming the file, and leaves it as it was; the "
              "passing test run records no suite selection main commit, since the program "
              "exits 3 and the "
              "record could not say whether main still fails a test",
              exit_code == 3 and "the failed suites record was not updated: could not read" in output
              and failed_suites_record_file(
                  scratch / "failed-suite-record-unreadable").read_text() == "not json"
              and not suite_selection_main_commit_file(
                  scratch / "failed-suite-record-unreadable").exists(),
              f"exit {exit_code}\n{output}")

        def lock_blocked(directory):
            record = failed_suites_record_file(directory)
            record.parent.mkdir(parents=True)
            record.with_name(record.name + ".lock").mkdir()

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-record-not-written", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=lock_blocked)
        check("a record that cannot be written exits 3, and says so",
              exit_code == 3 and "the failed suites record was not updated: could not write" in output,
              f"exit {exit_code}\n{output}")

        def null_commit_recorded(directory):
            failed_suites_record_written(directory)
            record = failed_suites_record_of(directory)
            record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"]["commit"] = None
            failed_suites_record_file(directory).write_text(json.dumps(record))

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-record-null-commit", [(GATE_PASSED, 0)], default_routes([]),
            before_the_program_runs=null_commit_recorded)
        check("a record whose commit is null is unusable: the merge exits 3 and says so",
              exit_code == 3 and "the failed suites record was not updated: could not read" in output
              and "Traceback" not in output, f"exit {exit_code}\n{output}")

        for name, problem_line in (
                ("records-not-written",
                 f"{program.common.run_all_test_suites.RUN_CASE_TIMES_SUITE_RESOURCES_JUNIT_XML_OR_FAILURE_HISTORY_NOT_WRITTEN_LINE_PREFIX}: disk full\n"),
                ("readings-stopped",
                 f"{program.common.run_all_test_suites.MACHINE_CPU_AND_MEMORY_READINGS_STOPPED_BEFORE_RUN_END_LINE_PREFIX} before "
                 f"the run ended: boom\n"),
                ("not-run", "NOT RUN scripts/unjudged-test.py no slot — log /logs/unjudged.log\n")):
            exit_code, output, _, _, _ = run_case(
                scratch, f"failed-suite-known-and-{name}", [(GATE_PASSED, 0)], default_routes([]),
                runner_answer=(problem_line + RUNNER_FAILED, 1),
                before_the_program_runs=recorded_with_author)
            check(f"a recorded failure with another problem in the run ({name}) is a STOP",
                  exit_code == 3 and "STOP: merged, but the test run of main" in output
                  and "failed only tests already" not in output
                  and "Tell the pull request's author, and the user" in output,
                  f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-new-and-not-run", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=("NOT RUN scripts/unjudged-test.py no slot — log /logs/unjudged.log\n"
                           + RUNNER_FAILED, 1), before_the_program_runs=author_seat_made)
        check("a new failure with no verdict on the rest of the run (not-run) still tells the "
              "author and the user",
              exit_code == 3 and "nothing needs sending" not in output
              and "covers only the newly failed tests" in output
              and "Tell the pull request's author, and the user" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-new-and-cut-short", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=("FAIL scripts/broken-test.py exit 1 (2s)\n"
                           f"{program.common.run_all_test_suites.NOT_RUN_TO_THE_END_LINE_PREFIX}"
                           " — stopped by SIGTERM.\n", 1), before_the_program_runs=author_seat_made)
        check("a run cut short before its junit.xml is a STOP that sends its failed suites to the "
              "author and the user, and never says nothing needs sending",
              exit_code == 3 and "nothing needs sending" not in output
              and "failed tests could not be named" in output
              and "Tell the pull request's author, and the user" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-new-and-not-run-no-task", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=("NOT RUN scripts/unjudged-test.py no slot — log /logs/unjudged.log\n"
                           + RUNNER_FAILED, 1))
        check("a new failure with a suite not run and no task tells the author and asks the user",
              exit_code == 3 and "Tell the pull request's author, and the user" in output
              and "Ask the user:" in output, f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-rerun-fail-and-not-run", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun(
                "FAIL scripts/broken-test.py exit 1 (1s)\n"
                "NOT RUN scripts/other-test.py no slot (0s)\n"
                "SUMMARY: 0 passed, 1 failed, 1 not run, 2 total\n", 1))
        check("a rerun that fails one suite and leaves another not run exits 3, not a known failure",
              exit_code == 3 and "could not all be run again" in output
              and "scripts/broken-test.py" in failed_suites_record_of(
                  scratch / "failed-suite-rerun-fail-and-not-run"),
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "test-new-in-recorded-suite", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                ["case a"], ["case a", "case b"], []))
        directory = scratch / "test-new-in-recorded-suite"
        tests = failed_suites_record_of(directory)["scripts/broken-test.py"]["failed_tests"]
        new_tasks = [path for path in tasks_of_author(directory) if path.name != "3.json"]
        check("a new test failing in a recorded suite is a STOP with one repair task for it",
              exit_code == 3 and sorted(tests) == ["case a", "case b"] and len(new_tasks) == 1
              and tests["case b"]["repair_task_id"] != 3 and tests["case a"]["repair_task_id"] == 3
              and "case b" in json.loads(new_tasks[0].read_text())["description"]
              and "case a" not in json.loads(new_tasks[0].read_text())["description"]
              and "failed only tests already" not in output, f"exit {exit_code}\n{output}\n{tests}")

        exit_code, output, _, _, _ = run_case(
            scratch, "test-passes-another-stays", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                ["case a", "case b"], ["case b"], ["case a"]))
        tests = failed_suites_record_of(scratch / "test-passes-another-stays")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a recorded test that passes leaves the record while another stays, and the merge "
              "exits 0",
              exit_code == 0 and list(tests) == ["case b"]
              and "scripts/broken-test.py: case a left the failed suites record: it passed" in output,
              f"exit {exit_code}\n{output}\n{tests}")

        exit_code, output, _, _, _ = run_case(
            scratch, "test-not-reached-stays", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                ["case a", "case b"], ["case b"], []))
        tests = failed_suites_record_of(scratch / "test-not-reached-stays")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a recorded test the failing suite did not reach stays on the record",
              exit_code == 0 and sorted(tests) == ["case a", "case b"],
              f"exit {exit_code}\n{output}\n{tests}")

        for name, task_text in (("completed", '{"status": "completed"}'), ("unreadable", "not json")):
            exit_code, output, _, _, _ = run_case(
                scratch, f"task-{name}-test-still-fails", [(GATE_PASSED, 0)], default_routes([]),
                runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                    ["case a"], ["case a"], [], task_text=task_text))
            directory = scratch / f"task-{name}-test-still-fails"
            tests = failed_suites_record_of(directory)["scripts/broken-test.py"]["failed_tests"]
            new_tasks = [path for path in tasks_of_author(directory) if path.name != "3.json"]
            check(f"a {name} repair task with its test still failing gets one new task, noted on "
                  "the record",
                  exit_code == 0 and len(new_tasks) == 1
                  and str(tests["case a"]["repair_task_id"]) == new_tasks[0].stem
                  and "because its earlier repair task is closed" in output,
                  f"exit {exit_code}\n{output}\n{tests}")

        def completed_task_and_no_checkout(directory):
            recorded_tests_with_task(["case a"], ["case a"], [],
                                     task_text='{"status": "completed"}')(directory)
            shutil.rmtree(directory / "home" / "agents" / "author-seat")

        exit_code, output, _, _, _ = run_case(
            scratch, "task-completed-none-can-open", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=completed_task_and_no_checkout)
        tests = failed_suites_record_of(scratch / "task-completed-none-can-open")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a completed repair task that cannot be replaced is a STOP that asks the user",
              exit_code == 3 and "no new one could be opened" in output and "Ask the user:" in output
              and tests["case a"]["repair_task_id"] == 3, f"exit {exit_code}\n{output}\n{tests}")

        def recorded_and_rerun_by_test(directory):
            recorded_tests_with_task(["case a"], ["case b"], ["case a"], rerun=True)(directory)

        exit_code, output, _, _, _ = run_case(
            scratch, "rerun-compares-by-test", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun_by_test)
        tests = failed_suites_record_of(scratch / "rerun-compares-by-test")[
            "scripts/broken-test.py"]["failed_tests"]
        calls = runner_calls(scratch, "rerun-compares-by-test")
        check("a rerun runs the whole recorded suite and compares by test name, and a new failure "
              "in it is a STOP",
              exit_code == 3 and list(tests) == ["case b"] and len(calls) == 2
              and "--only-suites-named" in calls[1]["argv"]
              and "the rerun of the recorded failed suites failed tests not on the record" in output,
              f"exit {exit_code}\n{output}\n{tests}")

        exit_code, output, _, _, _ = run_case(
            scratch, "names-sharing-a-start", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                ["--failures-only: prints X"],
                ["--failures-only: prints X", "--failures-only: prints Y"], []))
        tests = failed_suites_record_of(scratch / "names-sharing-a-start")[
            "scripts/broken-test.py"]["failed_tests"]
        check("two failing tests whose names share the text before their first ': ' are two "
              "tests, so the second is a new failure and a STOP",
              exit_code == 3 and sorted(tests) == ["--failures-only: prints X",
                                                   "--failures-only: prints Y"]
              and "failed only tests already" not in output, f"exit {exit_code}\n{output}\n{tests}")

        exit_code, output, _, _, _ = run_case(
            scratch, "known-failure-suite-cut-short", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=recorded_tests_with_task(
                ["case a"], ["case a"], [], ran_to_the_end=False))
        check("a known failure in a suite that did not run to the end is a STOP, not a known "
              "failure",
              exit_code == 3 and "STOP: merged, but scripts/broken-test.py did not run to the end"
              in output and "failed only tests already" not in output
              and "nothing needs sending" not in output, f"exit {exit_code}\n{output}")

        def partial_rerun_with_a_new_failure(directory):
            recorded_tests_with_task(["case a"], ["case a", "case b"], [], rerun=True)(directory)
            (directory / "runner-rerun.out").write_text(
                "FAIL scripts/broken-test.py exit 1 (1s)\n"
                "NOT RUN scripts/other-test.py no slot (0s)\n"
                "SUMMARY: 0 passed, 1 failed, 1 not run, 2 total\n")

        exit_code, output, _, _, _ = run_case(
            scratch, "partial-rerun-keeps-finished-verdicts", [(GATE_PASSED, 0)],
            default_routes([]), origin_files=broken_on_origin,
            before_the_program_runs=partial_rerun_with_a_new_failure)
        tests = failed_suites_record_of(scratch / "partial-rerun-keeps-finished-verdicts")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a partial rerun keeps the verdicts of the suites that finished: a new failing test "
              "in one is recorded and named, with a STOP that never says nothing needs sending",
              exit_code == 3 and sorted(tests) == ["case a", "case b"]
              and "could not all be run again" in output and "case b" in output
              and "nothing needs sending" not in output
              and "covers only the newly failed tests" in output,
              f"exit {exit_code}\n{output}\n{tests}")

        def new_failure_and_rerun_not_run(directory):
            recorded_tests_with_task(["case a"], [], [], rerun=True)(directory)
            (directory / "runner-rerun.out").write_text("NOT RUN scripts/broken-test.py no slot\n")
            (directory / "runner-rerun.exit").write_text("2")

        exit_code, output, _, _, _ = run_case(
            scratch, "new-failure-and-rerun-not-run", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED.replace("broken-test.py", "new-broken-test.py"), 1),
            origin_files=broken_on_origin, before_the_program_runs=new_failure_and_rerun_not_run)
        check("a new failure with a repair task, when the rerun exits 2 with NOT RUN, never says "
              "nothing needs sending",
              exit_code == 3 and "could not all be run again" in output
              and "nothing needs sending" not in output
              and "covers only the newly failed tests" in output, f"exit {exit_code}\n{output}")

        def new_failure_and_closed_task_not_replaced(directory):
            completed_task_and_no_checkout(directory)
            (directory / "runner.junit").write_text(junit_of_broken_suite(["case a", "case b"], []))

        saved_opened = program.repair_task_opened

        def opened_only_for_the_new_test(arguments, merge_commit, seat, failed_tests):
            if any("case b" in tests for tests in failed_tests.values()):
                return "author-seat", 7, None, None
            return None, None, "the author-seat has no checkout", None

        program.repair_task_opened = opened_only_for_the_new_test
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "new-failure-and-closed-task-not-replaced", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=new_failure_and_closed_task_not_replaced)
        finally:
            program.repair_task_opened = saved_opened
        check("a new failure with a repair task, when a closed task cannot be replaced, never "
              "says nothing needs sending",
              exit_code == 3 and "no new one could be opened" in output
              and "nothing needs sending" not in output
              and "covers only the newly failed tests" in output, f"exit {exit_code}\n{output}")

        def no_junit(directory):
            recorded_with_author(directory)
            (directory / "runner-writes-no-junit").write_text("")

        exit_code, output, _, _, _ = run_case(
            scratch, "junit-missing", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=no_junit)
        check("a run whose junit.xml is missing is a STOP, since its failed tests cannot be named",
              exit_code == 3 and "failed tests could not be named" in output
              and "does not exist" in output, f"exit {exit_code}\n{output}")

        def corrupt_junit(directory):
            recorded_with_author(directory)
            (directory / "runner.junit").write_text("not xml")

        exit_code, output, _, _, _ = run_case(
            scratch, "junit-corrupt", [(GATE_PASSED, 0)], default_routes([]),
            runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=corrupt_junit)
        check("a run whose junit.xml cannot be parsed is a STOP",
              exit_code == 3 and "failed tests could not be named" in output
              and "could not be read" in output, f"exit {exit_code}\n{output}")

        def corrupt_rerun_junit(directory):
            recorded_tests_with_task(["case a"], ["case a"], [], rerun=True)(directory)
            (directory / "runner-rerun.junit").write_text("not xml")

        exit_code, output, _, _, _ = run_case(
            scratch, "rerun-junit-corrupt", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=corrupt_rerun_junit)
        tests = failed_suites_record_of(scratch / "rerun-junit-corrupt")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a rerun whose junit.xml cannot be parsed is a STOP and keeps the recorded test",
              exit_code == 3 and "the rerun's failed tests could not be named" in output
              and list(tests) == ["case a"], f"exit {exit_code}\n{output}\n{tests}")

        saved_write = program.task_write.agent_seat_task_list_new_pending_task_write

        def task_write_fails(*_):
            raise OSError("disk full")

        program.task_write.agent_seat_task_list_new_pending_task_write = task_write_fails
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "failed-suite-task-not-written", [(GATE_PASSED, 0)], default_routes([]),
                runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=author_seat_made)
        finally:
            program.task_write.agent_seat_task_list_new_pending_task_write = saved_write
        record = failed_suites_record_of(scratch / "failed-suite-task-not-written")
        check("a repair task that cannot be written exits 3, tells the user, and keeps the suite",
              exit_code == 3 and "the repair task could not be written" in output
              and "disk full" in output and "Ask the user:" in output
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"][
                  "repair_task_id"] is None,
              f"exit {exit_code}\n{output}\n{record}")

        def task_write_reports_a_linked_task_then_fails(*_):
            raise program.task_write.AgentSeatTaskListNewPendingTaskWriteFailedAfterTaskLinkedError(
                7, OSError("disk full"))

        program.task_write.agent_seat_task_list_new_pending_task_write = (
            task_write_reports_a_linked_task_then_fails)
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "failed-suite-writer-reports-linked-task", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=author_seat_made)
        finally:
            program.task_write.agent_seat_task_list_new_pending_task_write = saved_write
        record = failed_suites_record_of(scratch / "failed-suite-writer-reports-linked-task")
        check("the task id the writer's linked-then-failed error carries is the one the record and "
              "the STOP name, with no task file read to find it",
              exit_code == 3
              and "STOP: merged, but the task writer wrote repair task #7 to" in output
              and "the repair task could not be written" not in output
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"][
                  "repair_task_id"] == 7,
              f"exit {exit_code}\n{output}\n{record}")

        saved_mark_write = program.task_write.agent_seat_task_list_high_water_mark_write

        def task_list_replaced_after_the_link(list_directory, value):
            Path(list_directory).rename(Path(list_directory).with_name("moved-away-tasks"))
            Path(list_directory).mkdir()
            raise OSError("the task list was replaced")

        program.task_write.agent_seat_task_list_high_water_mark_write = (
            task_list_replaced_after_the_link)
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "failed-suite-task-list-replaced-after-link", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=author_seat_made)
        finally:
            program.task_write.agent_seat_task_list_high_water_mark_write = saved_mark_write
        directory = scratch / "failed-suite-task-list-replaced-after-link"
        record = failed_suites_record_of(directory)
        check("a task list replaced between the link and the high-water mark write: the repair "
              "task is reported as not written, and the record names no task",
              exit_code == 3 and "the repair task could not be written" in output
              and "the task writer wrote repair task" not in output
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"][
                  "repair_task_id"] is None,
              f"exit {exit_code}\n{output}\n{record}")

        def mark_unwritable_after_the_task_is_linked(directory):
            # A directory at .highwatermark makes the writer's rename onto it raise after it has
            # linked the task file, however the writer names its partial file.
            (author_seat_made(directory) / ".highwatermark").mkdir()

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-task-written-then-writer-raised", [(GATE_PASSED, 0)],
            default_routes([]), runner_answer=(RUNNER_FAILED, 1),
            before_the_program_runs=mark_unwritable_after_the_task_is_linked)
        directory = scratch / "failed-suite-task-written-then-writer-raised"
        record = failed_suites_record_of(directory)
        check("a task writer that raises after linking the task: the record names that task, and "
              "the run ends in a STOP and exit 3 that names the task and the writer's failure",
              exit_code == 3
              and "STOP: merged, but the task writer wrote repair task #1 to" in output
              and "Task #1 stands on author-seat's task list. The failed suites record names it."
                  in output
              and "The failed suites record names that task" not in output
              and "the repair task could not be written" not in output
              and [path.name for path in tasks_of_author(directory)] == ["1.json"]
              and record["scripts/broken-test.py"]["failed_tests"]["scripts/broken-test.py"][
                  "repair_task_id"] == 1,
              f"exit {exit_code}\n{output}\n{record}\n{tasks_of_author(directory)}")

        def closed_task_and_mark_unwritable(directory):
            recorded_tests_with_task(["case a"], ["case a"], [],
                                     task_text='{"status": "completed"}')(directory)
            (directory / "home" / ".claude" / "tasks" / "nedsnodes-author-seat-tasks"
             / ".highwatermark").mkdir()

        exit_code, output, _, _, _ = run_case(
            scratch, "closed-task-reopened-then-writer-raised", [(GATE_PASSED, 0)],
            default_routes([]), runner_answer=(RUNNER_FAILED, 1),
            before_the_program_runs=closed_task_and_mark_unwritable)
        tests = failed_suites_record_of(scratch / "closed-task-reopened-then-writer-raised")[
            "scripts/broken-test.py"]["failed_tests"]
        check("a recorded test whose closed task is replaced, when the writer raises after linking "
              "the new task: the record names it, and the run is a STOP with exit 3, never "
              "saying nothing is needed",
              exit_code == 3 and tests["case a"]["repair_task_id"] == 4
              and "STOP: merged, but the task writer wrote repair task #4 to" in output
              and "nothing is needed for them here" not in output,
              f"exit {exit_code}\n{output}\n{tests}")

        saved_apply = program.failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock
        saves = []

        def second_save_fails(change):
            saves.append(change)
            if len(saves) == 2:
                raise program.failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable(
                    "disk full")
            return saved_apply(change)

        program.failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = second_save_fails
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "closed-task-reopened-then-second-save-failed", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=recorded_tests_with_task(
                    ["case a"], ["case a"], [], task_text='{"status": "completed"}'))
        finally:
            program.failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = saved_apply
        check("when the second save fails, its STOP names each test the record now holds with no "
              "repair task and says no later merge opens one",
              exit_code == 3 and len(saves) == 2
              and "The record now holds no repair task for these tests, and no later merge opens "
                  "one for them" in output
              and "scripts/broken-test.py: case a (task #4 on author-seat's task list)" in output,
              f"exit {exit_code}\n{output}")

        saves.clear()

        def second_save_fails_on_its_write(change):
            saves.append(change)
            if len(saves) == 2:
                change(program.failed_suites_record.failed_after_merge_test_suites_on_main_record_read())
                raise program.failed_suites_record.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable(
                    "No space left on device")
            return saved_apply(change)

        program.failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = second_save_fails_on_its_write
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "closed-task-reopened-then-writer-raised-then-second-save-write-failed",
                [(GATE_PASSED, 0)], default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=closed_task_and_mark_unwritable)
        finally:
            program.failed_suites_record.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = saved_apply
        tests = failed_suites_record_of(
            scratch / "closed-task-reopened-then-writer-raised-then-second-save-write-failed")[
            "scripts/broken-test.py"]["failed_tests"]
        check("when the writer raises after linking and the second save then fails on its write, "
              "the writer's STOP says the record does not name the task, as the record shows",
              exit_code == 3 and len(saves) == 2 and tests["case a"]["repair_task_id"] is None
              and "STOP: merged, but the task writer wrote repair task #4 to" in output
              and "The failed suites record does not name it" in output
              and "The failed suites record names it." not in output,
              f"exit {exit_code}\n{output}\n{tests}")

        def one_test_taken_off_between_the_saves(arguments, merge_commit, seat, failed_tests):
            opened = saved_opened(arguments, merge_commit, seat, failed_tests)
            record_path = program.failed_suites_record.failed_suites_record_file()
            record = json.loads(record_path.read_text())
            del record["scripts/broken-test.py"]["failed_tests"]["case a"]
            record_path.write_text(json.dumps(record))
            return opened

        program.repair_task_opened = one_test_taken_off_between_the_saves
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "one-task-two-tests-one-taken-off", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=recorded_tests_with_task(
                    ["case a", "case b"], ["case a", "case b"], [],
                    task_text='{"status": "completed"}'))
        finally:
            program.repair_task_opened = saved_opened
        tests = failed_suites_record_of(scratch / "one-task-two-tests-one-taken-off")[
            "scripts/broken-test.py"]["failed_tests"]
        check("when another run takes one of a task's two tests off the record between the saves, "
              "a note says the task stays open for the other test, and the run asks nothing",
              exit_code == 0 and tests["case b"]["repair_task_id"] == 4
              and "Another merge's test run took scripts/broken-test.py: case a off the failed "
                  "suites record after this run saved the record" in output
              and "Task #4 stays open, because the record ties it to other tests." in output
              and "Complete task #4" not in output and "STOP" not in output,
              f"exit {exit_code}\n{output}\n{tests}")

        known_failure_runs_that_are_not_only_known_failures = (
            ("exit-2", "FAIL scripts/broken-test.py exit 1 (2s)\nSUMMARY: 0 passed, 1 failed, "
                       "1 total; fake runner\n", 2, False),
            ("no-summary", "FAIL scripts/broken-test.py exit 1 (2s)\n", 1, False),
            ("record-not-written", RUNNER_FAILED, 1, True),
            ("no-fail-line", "PASS scripts/some-test.py (1s)\nSUMMARY: 1 passed, 0 failed, "
                             "1 total; fake runner\n", 1, False))
        for label, runner_output, runner_exit, blocked in known_failure_runs_that_are_not_only_known_failures:
            def recorded_known_failure(directory, blocked=blocked, label=label):
                task_list = author_seat_made(directory)
                failed_suites_record_written(directory)
                (task_list / "3.json").write_text('{"status": "pending"}')
                if label == "no-summary":
                    # A valid junit.xml, so the run fails only for its missing SUMMARY line.
                    (directory / "runner.junit").write_text(
                        junit_of_broken_suite(["scripts/broken-test.py"], []))
                if blocked:
                    record = failed_suites_record_file(directory)
                    record.with_name(record.name + ".lock").mkdir()

            exit_code, output, _, _, _ = run_case(
                scratch, f"known-failure-{label}", [(GATE_PASSED, 0)], default_routes([]),
                runner_answer=(runner_output, runner_exit),
                before_the_program_runs=recorded_known_failure)
            check(f"a run failing a recorded suite that is not only known failures ({label}) "
                  f"exits 3 with a STOP, never saying nothing is needed",
                  exit_code == 3 and "STOP" in output
                  and "nothing is needed for them here" not in output
                  and (label != "no-summary" or "failed tests could not be named" not in output),
                  f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-rerun-cut-short", [(GATE_PASSED, 0)], default_routes([]),
            origin_files=broken_on_origin, before_the_program_runs=recorded_and_rerun(
                "FAIL scripts/broken-test.py exit 1 (1s)\n"
                "run-all-test-suites.py: not run to the end — the run passed its run time limit\n",
                1))
        check("a rerun that exits 1 with no SUMMARY gave no verdict: exit 3, and the suite stays",
              exit_code == 3 and "could not all be run again" in output
              and "scripts/broken-test.py" in failed_suites_record_of(
                  scratch / "failed-suite-rerun-cut-short"),
              f"exit {exit_code}\n{output}")

        def task_list_without_checkout(directory):
            (directory / "home" / ".claude" / "tasks" / "nedsnodes-author-seat-tasks").mkdir(
                parents=True)

        exit_code, output, _, _, _ = run_case(
            scratch, "failed-suite-author-without-checkout", [(GATE_PASSED, 0)],
            default_routes([]), runner_answer=(RUNNER_FAILED, 1),
            before_the_program_runs=task_list_without_checkout)
        check("an author with a task list but no checkout gets no repair task, and the STOP asks "
              "the user",
              exit_code == 3 and tasks_of_author(scratch / "failed-suite-author-without-checkout") == []
              and "no task list or no checkout" in output and "Ask the user:" in output,
              f"exit {exit_code}\n{output}")

        record_module = program.failed_suites_record
        saved_apply = record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock

        def record_write_fails_at(failing_call):
            calls = []

            def apply(change):
                calls.append(change)
                if len(calls) == failing_call:
                    # As when os.replace fails: the change has run, but nothing is saved.
                    change(record_module.failed_after_merge_test_suites_on_main_record_read())
                    raise record_module.FailedAfterMergeTestSuitesOnMainRecordFileUnreadableOrUnwritable(
                        "could not write the record: disk full")
                return saved_apply(change)
            return apply

        for failing_call, label in ((1, "first"), (2, "second")):
            record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = (
                record_write_fails_at(failing_call))
            try:
                exit_code, output, _, _, _ = run_case(
                    scratch, f"failed-suite-record-write-{label}-fails", [(GATE_PASSED, 0)],
                    default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                    before_the_program_runs=author_seat_made)
            finally:
                record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = saved_apply
            directory = scratch / f"failed-suite-record-write-{label}-fails"
            if failing_call == 1:
                check("a record write that fails opens no repair task, so the next merge that "
                      "fails the suite opens the only one",
                      exit_code == 3 and tasks_of_author(directory) == []
                      and "No repair task was opened: the failed suites record could not be "
                          "written" in output, f"exit {exit_code}\n{output}")
            else:
                fields = failed_suites_record_of(directory)["scripts/broken-test.py"][
                    "failed_tests"]["scripts/broken-test.py"]
                check("a repair task the record cannot name is a STOP, and the record holds no "
                      "task id, so no later merge opens it again",
                      exit_code == 3 and len(tasks_of_author(directory)) == 1
                      and fields["repair_task_id"] is None
                      and "does not name the repair tasks just opened" in output,
                      f"exit {exit_code}\n{output}\n{fields}")

        record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = (
            record_write_fails_at(2))
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, "task-completed-second-save-fails", [(GATE_PASSED, 0)],
                default_routes([]), runner_answer=(RUNNER_FAILED, 1),
                before_the_program_runs=recorded_tests_with_task(
                    ["case a"], ["case a"], [], task_text='{"status": "completed"}'))
        finally:
            record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = saved_apply
        directory = scratch / "task-completed-second-save-fails"
        fields = failed_suites_record_of(directory)["scripts/broken-test.py"]["failed_tests"][
            "case a"]
        new_tasks = [path for path in tasks_of_author(directory) if path.name != "3.json"]
        check("a test reopened under a closed repair task whose new task the record cannot name "
              "keeps no task id, so the next merge does not open a second task beside it",
              exit_code == 3 and len(new_tasks) == 1 and fields["repair_task_id"] is None
              and "does not name the repair tasks just opened" in output,
              f"exit {exit_code}\n{output}\n{fields}")

        def another_run_records_it_anew_before_the_second_save():
            calls = []

            def apply(change):
                calls.append(change)
                if len(calls) == 2:
                    def recorded_anew(suites):
                        fields = suites["scripts/broken-test.py"]["failed_tests"]["case a"]
                        fields.update(commit="0" * 40, failed_at="2026-11-25T23:59:59Z",
                                      pull_request="77")
                    saved_apply(recorded_anew)
                return saved_apply(change)
            return apply

        for name, task_text in (("new", None), ("reopened", '{"status": "completed"}')):
            record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = (
                another_run_records_it_anew_before_the_second_save())
            directory_name = f"{name}-test-recorded-anew-before-second-save"

            def prepare(directory, task_text=task_text):
                if task_text is None:
                    author_seat_made(directory)
                    (directory / "runner.junit").write_text(
                        junit_of_broken_suite(["case a"], []))
                else:
                    recorded_tests_with_task(["case a"], ["case a"], [],
                                             task_text=task_text)(directory)
            try:
                exit_code, output, _, _, _ = run_case(
                    scratch, directory_name, [(GATE_PASSED, 0)], default_routes([]),
                    runner_answer=(RUNNER_FAILED, 1), before_the_program_runs=prepare)
            finally:
                record_module.failed_after_merge_test_suites_on_main_record_change_apply_under_lock = saved_apply
            fields = failed_suites_record_of(scratch / directory_name)["scripts/broken-test.py"][
                "failed_tests"]["case a"]
            check(f"a {name} test another run records anew between this run's two saves keeps "
                  f"that run's entry, and the task this run opened is a STOP",
                  exit_code == 3 and fields["pull_request"] == "77"
                  and fields["repair_task_id"] is None
                  and "recorded scripts/broken-test.py: case a anew on the failed suites record"
                      in output
                  and "is not needed" in output,
                  f"exit {exit_code}\n{output}\n{fields}")
    finally:
        program.merged_branch_last_commit_author_name_read = saved_author

    author_repository = scratch / "author-repository"
    author_repository.mkdir()
    git("init", "-q", "-b", "main", cwd=author_repository)
    git("-c", "user.name=main-author", "-c", "user.email=m@example.invalid", "commit", "-q",
        "--allow-empty", "-m", "base", cwd=author_repository)
    git("checkout", "-q", "-b", "topic", cwd=author_repository)
    git("commit", "-q", "--author=branch-author <b@example.invalid>",
        "--allow-empty", "-m", "work", cwd=author_repository)
    git("checkout", "-q", "main", cwd=author_repository)
    git("-c", "user.name=main-author", "-c", "user.email=m@example.invalid", "commit", "-q",
        "--allow-empty", "-m", "moved", cwd=author_repository)
    git("-c", "user.name=github", "-c", "user.email=g@example.invalid", "merge", "-q",
        "--no-ff", "-m", "Merge", "topic", cwd=author_repository)
    check("the author is the merged branch's last commit's, not the merge commit's",
          program.merged_branch_last_commit_author_name_read(author_repository, "HEAD", GIT_ENVIRONMENT) == "branch-author")
    check("a commit with no second parent has no branch author",
          program.merged_branch_last_commit_author_name_read(author_repository, "HEAD~1", GIT_ENVIRONMENT) is None)

    older, newer = (subprocess.run(["git", "-C", str(author_repository), "rev-parse", name],
                                   capture_output=True, text=True, env=GIT_ENVIRONMENT,
                                   check=True).stdout.strip() for name in ("HEAD~1", "HEAD"))
    runs = iter(range(1000))

    def kept_in_view_directly(last_failed_commit, tested_commit, junit,
                              test="scripts/x-test.py", first_recorded=None, earliest=None):
        run = next(runs)
        home = scratch / f"direct-home-{run}"
        log_dir = scratch / f"direct-logs-{run}"
        log_dir.mkdir()
        (log_dir / "junit.xml").write_text(junit)
        saved_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            record = (home / ".local" / "state" / "nedsnodes"
                      / "failed-after-merge-test-suites-on-main.json")
            record.parent.mkdir(parents=True)
            fields = {
                "commit": first_recorded or (
                    older if last_failed_commit != "0" * 40 else last_failed_commit),
                "last_failed_commit": last_failed_commit, "pull_request": "9", "log": None,
                "failed_at": "2026-11-20T17:18:00Z", "repair_task_agent_seat": None,
                "repair_task_id": None}
            if earliest is not None:
                fields["earliest_failed_commit"] = earliest
            record.write_text(json.dumps({"scripts/x-test.py": {"failed_tests": {test: fields}}}))
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                kept = program.failed_suites_kept_in_view(
                    argparse.Namespace(pull_request="10"), tested_commit, author_repository,
                    log_dir, GIT_ENVIRONMENT,
                    ["FAIL scripts/x-test.py exit 1 — log /logs/x.log"])
            return kept["complete"], json.loads(record.read_text()), printed.getvalue()
        finally:
            if saved_home is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = saved_home

    def x_suite(cases, ran_to_the_end=True):
        return (f'<testsuites><testsuite name="scripts/x-test.py" judged="true" '
                f'ran_to_the_end="{str(ran_to_the_end).lower()}">{cases}</testsuite></testsuites>')

    passed = x_suite('<testcase name="scripts/x-test.py"/>')
    worked, left, output = kept_in_view_directly(newer, older, passed)
    check("a pass at an older commit keeps a test a newer run saw fail",
          worked and "scripts/x-test.py" in left and "left the failed suites record" not in output,
          f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(older, newer, passed)
    check("a pass at a descendant of the commit the test last failed at removes it",
          worked and left == {} and "left the failed suites record: it passed" in output,
          f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly("0" * 40, newer, passed)
    check("a commit git cannot judge keeps the test and is a STOP",
          not worked and "scripts/x-test.py" in left
          and "STOP: merged, but scripts/x-test.py stays" in output
          and f"whether the commit it last failed at, {'0' * 40}, is an ancestor of the merge "
              f"commit, {newer}: " in output and "earliest commit" not in output, f"{worked} {left}\n{output}")

    still_failing = x_suite('<testcase name="scripts/x-test.py"><failure message="x"/></testcase>')
    worked, left, _ = kept_in_view_directly(older, newer, still_failing)
    refreshed = left["scripts/x-test.py"]["failed_tests"]["scripts/x-test.py"]
    worked_after, left_after, output = kept_in_view_directly(
        refreshed["last_failed_commit"], older, passed)
    check("runs finishing out of order, A, C, B: a known failure at C records C, so a later "
          "pass at the older B keeps the test",
          worked and refreshed["last_failed_commit"] == newer and refreshed["commit"] == older
          and worked_after and "scripts/x-test.py" in left_after,
          f"{left}\n{left_after}\n{output}")

    worked, left, output = kept_in_view_directly(newer, older, still_failing,
                                                 first_recorded=newer, earliest=newer)
    lowered = left["scripts/x-test.py"]["failed_tests"]["scripts/x-test.py"]
    check("runs finishing out of order: a failure the newer commit's run recorded first, which "
          "the older commit's run then fails too, keeps the older commit as the earliest main "
          "commit failing it, and the newer as the commit that recorded it",
          worked and lowered["earliest_failed_commit"] == older and lowered["commit"] == newer
          and lowered["last_failed_commit"] == newer, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(newer, newer, still_failing,
                                                 first_recorded=newer, earliest=older)
    check("a failure at a commit later than the earliest one known leaves the earliest as it was",
          worked and left["scripts/x-test.py"]["failed_tests"]["scripts/x-test.py"][
              "earliest_failed_commit"] == older, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(newer, older, still_failing,
                                                 first_recorded=newer, earliest="0" * 40)
    check("an earliest commit git cannot judge is left as it was and is a STOP that names it, not "
          "the commit the test last failed at",
          not worked and left["scripts/x-test.py"]["failed_tests"]["scripts/x-test.py"][
              "earliest_failed_commit"] == "0" * 40
          and "STOP: merged, but scripts/x-test.py stays" in output
          and f"whether the merge commit, {older}, is an ancestor of the earliest commit it is known "
              f"to fail at, {'0' * 40}: " in output
          and "it last failed at" not in output, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly("0" * 40, newer, still_failing,
                                                 first_recorded="0" * 40, earliest="1" * 40)
    check("when git can judge neither the last nor the earliest commit, one STOP names both",
          not worked and output.count("STOP: merged, but scripts/x-test.py stays") == 1
          and f"it last failed at, {'0' * 40}, " in output
          and f"it is known to fail at, {'1' * 40}: " in output, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(older, newer, still_failing)
    check("a record written before earliest_failed_commit existed is read with it taken as the "
          "test's commit, and written back with it",
          worked and left["scripts/x-test.py"]["failed_tests"]["scripts/x-test.py"][
              "earliest_failed_commit"] == older, f"{worked} {left}\n{output}")

    def newest_passing_written_directly(held, merge_commit, hold_the_lock_for=0.0,
                                        git_returncode=None):
        run = next(runs)
        home = scratch / f"suite-selection-main-commit-home-{run}"
        saved_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            path = program.after_merge_test_run_suite_selection_main_commit_file()
            path.parent.mkdir(parents=True)
            if held is not None:
                path.write_text(held + "\n")

            def git(*arguments):
                if git_returncode is not None:
                    return subprocess.CompletedProcess(["git", *arguments], git_returncode, "",
                                                       "fatal: git was killed\n")
                return subprocess.run(["git", "-C", str(author_repository), *arguments],
                                      capture_output=True, text=True, env=GIT_ENVIRONMENT,
                                      stdin=subprocess.DEVNULL)

            printed = io.StringIO()
            waited = None
            with contextlib.redirect_stdout(printed):
                if hold_the_lock_for:
                    with open(path.with_name(path.name + ".lock"), "a") as lock:
                        fcntl.flock(lock, fcntl.LOCK_EX)
                        writer = threading.Thread(
                            target=program.after_merge_test_run_suite_selection_main_commit_written,
                            args=(merge_commit, git))
                        writer.start()
                        time.sleep(hold_the_lock_for)
                        waited = path.read_text().strip() == (held or "")
                    writer.join()
                    written = True
                else:
                    written = program.after_merge_test_run_suite_selection_main_commit_written(
                        merge_commit, git)
            return written, path.read_text().strip(), printed.getvalue(), waited
        finally:
            if saved_home is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = saved_home

    written, held, output, _ = newest_passing_written_directly(newer, older)
    check("an older commit's after-merge test run that finishes after a newer one's leaves the "
          "newer commit in the suite selection main commit record, and says so",
          written and held == newer
          and f"the merge commit {older[:12]} was not recorded in " in output
          and "the suite selection main commit moves only forward. Nothing to do." in output,
          f"{written} {held}\n{output}")
    written, held, output, _ = newest_passing_written_directly(older, newer)
    check("a newer commit's after-merge test run moves the suite selection main commit record forward",
          written and held == newer and f"recorded the merge commit {newer[:12]}" in output,
          f"{written} {held}\n{output}")
    written, held, output, _ = newest_passing_written_directly("0" * 40, older)
    check("a commit git cannot place in the suite selection main commit record is replaced, since no run "
          "uses it", written and held == older, f"{written} {held}\n{output}")
    written, held, output, _ = newest_passing_written_directly(newer, older, git_returncode=-15)
    check("a git failure while comparing the merge commit with the record is printed with "
          "git's error and what the program did with the record",
          written and held == older
          and f"git could not say whether {older[:12]} is an ancestor of {newer[:12]}" in output
          and "fatal: git was killed" in output
          and f"The program replaces the record with {older[:12]}" in output,
          f"{written} {held}\n{output}")
    written, held, output, _ = newest_passing_written_directly(older, newer, git_returncode=1)
    check("exit 1 from git merge-base --is-ancestor means not an ancestor, so the record moves "
          "forward with no git error printed",
          written and held == newer and "git could not say" not in output,
          f"{written} {held}\n{output}")
    _, held, output, waited = newest_passing_written_directly(older, newer, hold_the_lock_for=0.3)
    check("the suite selection main commit record is read and written under its lock, so a run that finishes "
          "while another holds it waits, then writes",
          waited and held == newer, f"{waited} {held}\n{output}")

    other_case = x_suite('<testcase name="case b"/>')
    worked, left, output = kept_in_view_directly(older, newer, other_case, test="case a")
    check("a recorded test its suite, run to the end at a later commit, no longer reports leaves "
          "the record, and its name is printed",
          worked and left == {}
          and "scripts/x-test.py: case a left the failed suites record: its suite ran to the end "
              "and reported nothing for it" in output, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(older, newer, still_failing, test="case a")
    check("a recorded test stays when its suite, at a later commit, failed before its first "
          "case line, and the suite's own failure is recorded beside it",
          worked and set(left["scripts/x-test.py"]["failed_tests"]) == {"case a", "scripts/x-test.py"}
          and left["scripts/x-test.py"]["failed_tests"]["case a"]["pull_request"] == "9"
          and "left the failed suites record" not in output, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"><failure message="x"/></testcase>'),
        test="case a")
    check("a recorded test stays unchanged when its suite, at a later commit, failed another "
          "case and stopped before this one with no traceback, as a shell suite under set -e does",
          worked and left.get("scripts/x-test.py", {}).get("failed_tests", {}).get("case a") == {
              "commit": older, "earliest_failed_commit": older, "last_failed_commit": older,
              "pull_request": "9", "log": None,
              "failed_at": "2026-11-20T17:18:00Z", "repair_task_agent_seat": None,
              "repair_task_id": None}
          and "left the failed suites record" not in output, f"{worked} {left}\n{output}")
    worked, left, output = kept_in_view_directly(newer, newer, other_case, test="case a")
    check("a recorded test not reported at the commit where it last failed stays",
          worked and "case a" in left["scripts/x-test.py"]["failed_tests"], f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"/>', ran_to_the_end=False), test="case a")
    check("a suite that did not run to the end clears no recorded test, and is a STOP",
          not worked and "case a" in left["scripts/x-test.py"]["failed_tests"]
          and "STOP: merged, but scripts/x-test.py did not run to the end" in output,
          f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"/><testcase name="case a: no Mac">'
                              '<skipped/></testcase>'), test="case a")
    check("a recorded test that is skipped stays on the record",
          worked and "case a" in left["scripts/x-test.py"]["failed_tests"], f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"/><testcase name="group: no systemd-tmpfiles">'
                              '<skipped/></testcase>'), test="case a")
    check("a recorded test that leaves while its suite skipped other cases is printed with those "
          "SKIP lines, since one of them may cover it",
          worked and left == {} and "printed SKIP lines naming other cases (group: no "
          "systemd-tmpfiles)" in output, f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case a"/>'), test="scripts/x-test.py")
    check("a test named for its suite, recorded when the suite failed with no case line, leaves "
          "once the suite runs to the end with case lines",
          worked and left == {} and "reported nothing for it" in output, f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"><failure message="x"/></testcase>'),
        test="scripts/x-test.py exit")
    check("a recorded failure after the last case line stays while the suite fails another case, "
          "which it may have stopped at",
          {"scripts/x-test.py exit", "case b"}
          <= set(left.get("scripts/x-test.py", {}).get("failed_tests", {})),
          f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        older, newer, x_suite('<testcase name="case b"/>'), test="scripts/x-test.py exit")
    check("a recorded failure after the last case line leaves once the suite passes every case",
          worked and left == {} and "reported nothing for it" in output, f"{left}\n{output}")
    worked, left, output = kept_in_view_directly(
        "0" * 40, newer, x_suite('<testcase name="scripts/x-test.py"><failure message="x"/>'
                                 '</testcase><testcase name="case n"><failure message="x"/>'
                                 '</testcase>'))
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        stop = program.after_merge_test_run_closing_message_printed_returning_whether_stop(
            argparse.Namespace(pull_request="10"), newer, 1, ["SUMMARY: 0 passed, 1 failed"], True,
            {"complete": worked, "new_tests": {"scripts/x-test.py": {"case n": None}},
             "seat": "author-seat", "task_id": 7, "why_none": None}, worked, "by hand", "main")
    check("a new failure with a repair task, when git cannot judge a recorded commit, never says "
          "nothing needs sending",
          not worked and stop and "STOP: merged, but scripts/x-test.py stays" in output
          and "nothing needs sending" not in printed.getvalue()
          and "covers only the newly failed tests" in printed.getvalue(),
          f"{output}\n{printed.getvalue()}")
    junit_file = scratch / "not-judged-junit.xml"
    junit_file.write_text('<testsuites><testsuite name="scripts/x-test.py" judged="false" '
                          'ran_to_the_end="false"><testcase name="scripts/x-test.py">'
                          '<failure message="x"/></testcase></testsuite></testsuites>')
    verdicts, error = program.common.run_all_test_suites.run_verdicts_by_suite([], junit_file)
    check("a suite NOT RUN or stopped by the run gives no verdict, not even a failure",
          verdicts == {} and error is None, f"{verdicts} {error}")


def gh_reads_and_writes_failing_with_a_gateway_error_cases(scratch):
    gateway_errors = ({"exit": 1, "stdout": "[cut", "stderr": "HTTP 504: 504 Gateway Timeout (https://api.github.com/graphql)\n"},
                      {"exit": 1, "stdout": "[cut", "stderr": "gh: Bad Gateway (HTTP 502)\n"})
    not_found = {"exit": 1, "stderr": "gh: Branch not found (HTTP 404)\n"}
    branch_on_github = {"stdout": json.dumps({"name": BRANCH})}
    merge_failed = {"exit": 1, "stderr": "non-200 OK status code: 502 Bad Gateway\n"}

    def calls_of(gh_calls, *prefix):
        return [argv for argv in argvs(gh_calls) if argv[:len(prefix)] == list(prefix)]

    for number, error in enumerate(gateway_errors):
        for route, what, answers, other_routes, command, expected in (
                ("view-branches", "the pull request's branch", lambda routes: [error, routes["view-branches"]], {},
                 ["pr", "view"], 3),
                ("pr list", "the open pull requests", lambda routes: [error, routes["pr list"]], {},
                 ["pr", "list"], 2),
                ("view-state", "the state after the merge", lambda routes: [error, routes["view-state"]], {},
                 ["pr", "view"], 3),
                ("api-read-branch", "the merged branch", lambda routes: [error, not_found],
                 {"pr merge": merge_failed}, ["api"], 2),
                ("api-read-branch", "the merged branch after its delete failed",
                 lambda routes: [branch_on_github, error, not_found],
                 {"pr merge": merge_failed, "api-delete-branch": {"exit": 1, "stderr": "HTTP 422\n"}}, ["api"], 4)):
            routes = {**default_routes(STACKED_AND_NOT), **other_routes}
            routes[route] = answers(routes)
            exit_code, output, gh_calls, _, _ = run_case(
                scratch, f"gateway-error-{number}-{what.replace(' ', '-')}", [(GATE_PASSED, 0)], routes)
            calls = calls_of(gh_calls, *command)
            check(f"a read of {what} that fails once with `{error['stderr'].strip()}` is run once more, "
                  f"and the program exits 0",
                  exit_code == 0 and len(calls) == expected and len(calls_of(gh_calls, "pr", "merge")) == 1
                  and "STOP" not in output, f"exit {exit_code}\n{output}\n{json.dumps(calls)}")

    for name, error, tries in (("twice with HTTP 504", gateway_errors[0]["stderr"], 2),
                               ("with HTTP 401", "HTTP 401: Bad credentials (https://api.github.com/graphql)\n", 1)):
        routes = default_routes(STACKED_AND_NOT)
        routes["pr list"] = {"exit": 1, "stderr": error}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, f"list-fails-{name.replace(' ', '-')}", [(GATE_PASSED, 0)], routes)
        check(f"an open pull request list that fails {name} is run {tries} time(s) in all and stops before the "
              f"merge, exit 2, quoting gh's error",
              exit_code == 2 and len(calls_of(gh_calls, "pr", "list")) == tries
              and not calls_of(gh_calls, "pr", "merge")
              and f"could not be found: {error}{RERUN_ONCE_THEN}{TELL_THE_USER_WITH_THE_GH_ERROR}" in output,
              f"exit {exit_code}\n{output}")

    for write, prefix, other_routes, code, message in (
            ("pr edit", ["pr", "edit"], {}, 2, "could not retarget pull request #20"),
            ("pr merge", ["pr", "merge"], {"view-state": {"stdout": '{"state":"OPEN","mc":null}\n'}}, 1,
             "STOP: not merged: pull request 10 is OPEN after the merge command ran"),
            ("api-delete-branch", ["api", f"repos/nedsnodes/nedsnodes/git/refs/heads/{BRANCH}"],
             {"pr merge": merge_failed, "api-read-branch": branch_on_github}, 3,
             f"STOP: merged, but the branch {BRANCH} is still on GitHub and could not be deleted")):
        routes = {**default_routes(STACKED_AND_NOT), **other_routes, write: gateway_errors[0]}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, f"write-gateway-error-{write.replace(' ', '-')}", [(GATE_PASSED, 0)], routes)
        check(f"a write, {write}, that fails with HTTP 504 is not run again, exit {code}",
              exit_code == code and len(calls_of(gh_calls, *prefix)) == 1 and message in output
              and gateway_errors[0]["stderr"].strip() in output, f"exit {exit_code}\n{output}")


QUEUED_LINE = f"10 {HEAD} 2026-11-25T10:00:00Z author-seat"
HOLD_LINE_APPENDED = f"HOLD-user-change {QUEUED_LINE}"
MERGE_QUEUE_LINE_CHANGED_STOP = ("\nNothing needs doing: the merge queue program reads the merge "
                                 "queue file again and chooses again.")


def merge_queue_line_cases(scratch):
    queued = (["# merge queue", QUEUED_LINE], 2, QUEUED_LINE)
    exit_code, output, gh_calls, _, _ = run_case(
        scratch, "merge-queue-line-unchanged", [(GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), merge_queue=queued)
    check("with the merge queue options, a pull request whose line is still its last line "
          "merges, exit 0",
          exit_code == 0 and ["pr", "merge"] in [argv[:2] for argv in argvs(gh_calls)],
          f"exit {exit_code}\n{output}")

    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "merge-queue-hold-appended-during-the-gate", [(GATE_UNKNOWN, 1), (GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), merge_queue=queued,
        first_wait_appends_to_merge_queue=[HOLD_LINE_APPENDED])
    calls = [argv[:2] for argv in argvs(gh_calls)]
    queue_file = scratch / "merge-queue-hold-appended-during-the-gate" / "merge-queue.txt"
    check("a HOLD- line appended while the gate is run again stops the program before the "
          "retarget: nothing is retargeted or merged, exit 6",
          exit_code == program.EXIT_NOT_MERGED_MERGE_QUEUE_LINE_CHANGED_OR_UNREADABLE == 6
          and len(gate_calls) == 2 and ["pr", "edit"] not in calls and ["pr", "merge"] not in calls
          and f"STOP: not merged: pull request 10's last line in {queue_file} is now line 3, "
              f"{HOLD_LINE_APPENDED!r}, not line 2, {QUEUED_LINE!r}, so a lane changed its "
              f"state, as with a HOLD- line, after the merge queue program chose it."
              + MERGE_QUEUE_LINE_CHANGED_STOP in output,
          f"exit {exit_code}\n{json.dumps(calls)}\n{output}")

    base_modified = {"exit": 1, "stderr": "GraphQL: Base branch was modified. Review and "
                                          "try the merge again. (mergePullRequest)\n"}
    routes = default_routes(STACKED_AND_NOT)
    routes["pr merge"] = [base_modified, {}]
    exit_code, output, gh_calls, _, _ = run_case(
        scratch, "merge-queue-hold-appended-during-a-merge-retry", [(GATE_PASSED, 0)], routes,
        merge_queue=queued, first_wait_appends_to_merge_queue=[HOLD_LINE_APPENDED])
    calls = argvs(gh_calls)
    edits = [argv for argv in calls if argv[:2] == ["pr", "edit"]]
    check("a HOLD- line appended while the program waits to try the merge again stops the "
          "next try and sets the retargeted pull request back onto the branch, exit 6",
          exit_code == 6 and [argv[:2] for argv in calls].count(["pr", "merge"]) == 1
          and edits == [["pr", "edit", "20", "--repo", "nedsnodes/nedsnodes", "--base", "main"],
                        ["pr", "edit", "20", "--repo", "nedsnodes/nedsnodes", "--base", BRANCH]]
          and f"set pull request #20 back onto {BRANCH}, since this merge did not happen" in output
          and MERGE_QUEUE_LINE_CHANGED_STOP in output and "merge exit" not in output,
          f"exit {exit_code}\n{json.dumps(calls)}\n{output}")

    routes = default_routes(STACKED_AND_NOT)
    routes["pr merge"] = [base_modified, {}]
    routes["pr edit"] = [{}, {"exit": 1, "stderr": "edit refused\n"}]
    exit_code, output, _, _, _ = run_case(
        scratch, "merge-queue-hold-and-set-back-fails", [(GATE_PASSED, 0)], routes,
        merge_queue=queued, first_wait_appends_to_merge_queue=[HOLD_LINE_APPENDED])
    check("a retargeted pull request that cannot be set back is printed with gh's error and the "
          "command to set it back by hand, exit 2, so the merge queue stops",
          exit_code == 2
          and f"STOP: could not set pull request #20 back onto {BRANCH}: edit refused" in output
          and f"Set it back by hand: gh pr edit 20 --repo nedsnodes/nedsnodes --base {BRANCH}\n"
              f"Then resume the merge queue as its STOPPED notice for pull request 10 says."
              in output and "Nothing needs doing" not in output, f"exit {exit_code}\n{output}")

    routes = default_routes(STACKED_AND_NOT)
    routes["pr merge"] = [base_modified, {}]
    exit_code, output, gh_calls, _, _ = run_case(
        scratch, "merge-queue-not-utf-8-after-the-retarget", [(GATE_PASSED, 0)], routes,
        merge_queue=queued, first_wait_appends_to_merge_queue=[b"\xff\n"])
    calls = argvs(gh_calls)
    edits = [argv for argv in calls if argv[:2] == ["pr", "edit"]]
    check("a merge queue file that is not UTF-8 when read after the retarget is unreadable: the "
          "retargeted pull request is set back onto the branch, exit 6",
          exit_code == 6 and [argv[:2] for argv in calls].count(["pr", "merge"]) == 1
          and edits == [["pr", "edit", "20", "--repo", "nedsnodes/nedsnodes", "--base", "main"],
                        ["pr", "edit", "20", "--repo", "nedsnodes/nedsnodes", "--base", BRANCH]]
          and "merge-queue.txt could not be read, so whether a lane held the pull request after "
              "the merge queue program chose it is unknown: " in output
          and "is not UTF-8" in output and MERGE_QUEUE_LINE_CHANGED_STOP in output,
          f"exit {exit_code}\n{json.dumps(calls)}\n{output}")

    exit_code, output, gh_calls, _, _ = run_case(
        scratch, "merge-queue-line-gone", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
        merge_queue=(["# merge queue", "DROPPED-other 11"], 2, QUEUED_LINE))
    check("a pull request with no line left in the merge queue file is not merged, exit 6",
          exit_code == 6 and ["pr", "merge"] not in [argv[:2] for argv in argvs(gh_calls)]
          and "pull request 10 no longer has a line in " in output
          and MERGE_QUEUE_LINE_CHANGED_STOP in output, f"exit {exit_code}\n{output}")

    def merge_queue_file_removed(directory):
        (directory / "merge-queue.txt").unlink()
    exit_code, output, gh_calls, _, _ = run_case(
        scratch, "merge-queue-file-unreadable", [(GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), merge_queue=queued,
        before_the_program_runs=merge_queue_file_removed)
    check("a merge queue file that cannot be read merges nothing, exit 6",
          exit_code == 6 and ["pr", "merge"] not in [argv[:2] for argv in argvs(gh_calls)]
          and "merge-queue.txt could not be read, so whether a lane held the pull request after "
              "the merge queue program chose it is unknown: [Errno 2] No such file or directory"
              in output and MERGE_QUEUE_LINE_CHANGED_STOP in output,
          f"exit {exit_code}\n{output}")

    exit_code, output, gh_calls, gate_calls, _ = run_case(
        scratch, "merge-queue-options-not-all-given", [(GATE_PASSED, 0)],
        default_routes(STACKED_AND_NOT), extra_arguments=("--merge-queue-line", QUEUED_LINE))
    check("merge queue options given without the others run nothing, exit 2",
          exit_code == 2 and gate_calls == [] and gh_calls == []
          and "STOP: not merged: --merge-queue-file, --merge-queue-line-number and "
              "--merge-queue-line are given together or not at all" in output,
          f"exit {exit_code}\n{output}")


def main():
    # Every other case runs a fake go-ahead program in its place.
    check("the go-ahead program the merge script runs after a merge is a file",
          program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM.is_file(),
          str(program.SURVIVING_MUTANT_TEST_PRS_GO_AHEAD_PROGRAM))
    # Resolved, because macOS's mkdtemp path is a symlink and the program resolves its paths.
    scratch = Path(tempfile.mkdtemp(prefix="merge-lane-merge-test-")).resolve()
    try:
        exit_code, output, gh_calls, gate_calls, waits = run_case(
            scratch, "stacked", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_worktrees_state="both")
        calls = argvs(gh_calls)
        edit_20 = index_of(calls, ["pr", "edit", "20"])
        merge = index_of(calls, ["pr", "merge"])
        check("a pull request based on the merged branch is retargeted to main before the merge",
              edit_20 is not None and merge is not None and edit_20 < merge
              and calls[edit_20] == ["pr", "edit", "20", "--repo", "nedsnodes/nedsnodes",
                                     "--base", "main"], json.dumps(calls))
        check("a pull request based on main is left alone",
              index_of(calls, ["pr", "edit", "21"]) is None, json.dumps(calls))
        check("a pull request based on another branch is left alone",
              index_of(calls, ["pr", "edit", "22"]) is None, json.dumps(calls))
        check("the merge runs exactly the command the gate printed",
              merge is not None and calls[merge] == EXPECTED_MERGE, json.dumps(calls))
        check("the gate that runs is --review-tools-worktree-at-main's, not the one beside the program",
              gate_calls == [f"{PULL_REQUEST} {HEAD}"], repr(gate_calls))
        check("every gh call carries the merge account's token, read from the gate's own file",
              gh_calls and all(call["gh_token"] == TOKEN for call in gh_calls),
              json.dumps(gh_calls))
        check("the retarget is printed with how to undo it",
              f"retargeted pull request #20 from {BRANCH} to main" in output
              and f"--base {BRANCH}" in output, output)
        check("a merged pull request exits 0 and prints its state after the merge",
              exit_code == 0 and '"state":"MERGED"' in output, f"exit {exit_code}\n{output}")
        review_worktrees = scratch / "stacked" / "review-worktrees"
        left = registered_worktrees(scratch / "stacked" / "review-tools")
        check("a merged pull request's two review worktrees are removed, an untracked file "
              "in one included, and each removal is printed",
              not (review_worktrees / "pr10-head").exists()
              and not (review_worktrees / "pr10-merged").exists()
              and not any("review-worktrees" in path for path in left)
              and f"removed the review worktree {review_worktrees / 'pr10-head'}" in output
              and f"removed the review worktree {review_worktrees / 'pr10-merged'}" in output,
              f"{left}\n{output}")

        go_ahead_calls = go_ahead_calls_of(scratch, "stacked")
        check("after a merge the go-ahead program runs once, with the merge account's token, "
              "and its output is printed after main's test run",
              go_ahead_calls == [{"argv": [], "gh_token": TOKEN}]
              and printed_in_order(output, RUNNER_PASSED_SUMMARY, GO_AHEAD_COUNT_ONLY[0])
              and "go-ahead.py exited" not in output,
              f"{go_ahead_calls}\n{output}")

        release = ("RELEASED reboot-test\n10 open pull requests ... reboot-test was sent this "
                   "message, and is recorded as released\n")
        exit_code, output, _, _, _ = run_case(
            scratch, "go-ahead-names-an-agent-seat", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), go_ahead_answer=(release, 0))
        check("a RELEASED the go-ahead program prints is printed whole, and the merge exits 0",
              exit_code == 0 and release in output, f"exit {exit_code}\n{output}")

        killed = (lambda directory: (directory / "bin" / "go-ahead.py").write_text(
            "import os\nos.kill(os.getpid(), 9)\n"))
        for name, answer, before, code in (
                ("go-ahead-could-not-tell", ("could not tell: gh failed\n", 2), None, 2),
                ("go-ahead-crashed", ("Traceback (most recent call last):\n", 1), None, 1),
                ("go-ahead-killed", ("", 0), killed, -9)):
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                go_ahead_answer=answer, before_the_program_runs=before)
            check(f"a go-ahead program that exits {code} is reported with what to do, and the "
                  f"merge still exits 0",
                  exit_code == 0 and answer[0] in output
                  and f"go-ahead.py exited {code}, so whether an agent-seat holding mutant-test "
                      f"tasks may open its pull requests was not decided; the merge is done all "
                      f"the same.\nFollow the instructions it printed above; when it printed "
                      f"none, run it once: python3 scripts/go-ahead.py" in output,
                  f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "merged-only",[(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_worktrees_state="merged-only")
        review_worktrees = scratch / "merged-only" / "review-worktrees"
        check("a review worktree that is not there is skipped, and the other is still removed",
              exit_code == 0 and not (review_worktrees / "pr10-merged").exists(),
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "review-worktree-not-removable", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), review_worktrees_state="head-not-a-worktree")
        review_tools = scratch / "review-worktree-not-removable" / "review-tools"
        not_removable = scratch / "review-worktree-not-removable" / "review-worktrees" / "pr10-head"
        check("a review worktree that git cannot remove exits 3 after the merge is reported, "
              "naming the worktree, git's error as text and the command to remove it",
              exit_code == 3 and index_of(argvs(gh_calls), ["pr", "merge"]) is not None
              and '"state":"MERGED"' in output
              and f"STOP: merged, but the review worktree {not_removable} was not removed"
              in output and "exited 128: fatal: " in output and "is not a working tree" in output
              and f"git -C {review_tools} worktree remove --force {not_removable}\n"
                  f"Otherwise, {TELL_THE_USER_WITH_THE_GIT_ERROR}" in output,
              f"exit {exit_code}\n{output}")
        check("the other review worktree is still removed when one cannot be",
              not (not_removable.parent / "pr10-merged").exists(), output)

        exit_code, output, _, _, _ = run_case(
            scratch, "git-killed", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_worktrees_state="both", git_killed_on_worktree_remove="")
        check("a git worktree remove killed by a signal exits 3 after the merge",
              exit_code == 3 and "STOP: merged, but the review worktree" in output
              and "exited -9: git printed no error\n" in output, f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "none-stacked", [(GATE_PASSED, 0)],
            default_routes([{"number": 21, "baseRefName": "main"}]))
        calls = argvs(gh_calls)
        check("with no stacked pull request nothing is retargeted and the merge runs",
              index_of(calls, ["pr", "edit"]) is None
              and index_of(calls, ["pr", "merge"]) is not None and exit_code == 0,
              f"exit {exit_code}\n{json.dumps(calls)}")
        check("with no stacked pull request the output says so",
              f"no open pull request is based on {BRANCH}" in output, output)

        exit_code, output, gh_calls, gate_calls, waits = run_case(
            scratch, "unknown-then-passes",
            [(GATE_UNKNOWN, 1), (GATE_UNKNOWN, 1), (GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT))
        check("the gate runs again, 5 seconds apart, while it reports UNKNOWN",
              len(gate_calls) == 3 and waits == [5, 5], f"{gate_calls} {waits}")
        check("a gate that passes after UNKNOWN goes on to merge",
              exit_code == 0 and index_of(argvs(gh_calls), ["pr", "merge"]) is not None,
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, waits = run_case(
            scratch, "unknown-always", [(GATE_UNKNOWN, 1)], default_routes(STACKED_AND_NOT))
        check("the gate runs at most 8 times while it reports UNKNOWN",
              len(gate_calls) == 8 and len(waits) == 7, f"{len(gate_calls)} {waits}")
        check("a gate still UNKNOWN after 8 runs stops with its exit code, touching nothing",
              exit_code == 1 and gh_calls == [], f"exit {exit_code}\n{json.dumps(gh_calls)}")

        exit_code, output, gh_calls, gate_calls, waits = run_case(
            scratch, "refused", [(GATE_REFUSED, 1)], default_routes(STACKED_AND_NOT))
        check("a refusal other than UNKNOWN is not retried",
              len(gate_calls) == 1 and waits == [], f"{gate_calls} {waits}")
        check("a refused gate retargets nothing and merges nothing",
              exit_code == 1 and gh_calls == [] and GATE_REFUSED.strip() in output,
              f"exit {exit_code}\n{output}\n{json.dumps(gh_calls)}")
        check("without a merge the go-ahead program does not run",
              go_ahead_calls_of(scratch, "refused") == [], output)

        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "could-not-run", [("GATE COULD NOT RUN: jq is not on PATH.\n", 2)],
            default_routes(STACKED_AND_NOT))
        check("a gate that could not run exits 2, touching nothing",
              exit_code == 2 and gh_calls == [], f"exit {exit_code}\n{output}")

        unexpected = GATE_PASSED.replace(" --match-head-commit " + HEAD, "")
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "unexpected-command", [(unexpected, 0)], default_routes(STACKED_AND_NOT))
        check("a merge command other than the expected one is refused, touching nothing",
              exit_code == 1 and gh_calls == [] and "STOP: not merged" in output
              and "Do not merge, by either command." in output,
              f"exit {exit_code}\n{output}\n{json.dumps(gh_calls)}")

        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "retarget-fails", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT, edit_exit=1))
        calls = argvs(gh_calls)
        check("a retarget that fails stops before the merge, exit 2",
              exit_code == 2 and index_of(calls, ["pr", "merge"]) is None,
              f"exit {exit_code}\n{json.dumps(calls)}")
        check("a failed retarget names the pull request and gh's error",
              "could not retarget pull request #20" in output and "edit refused" in output,
              output)

        routes = default_routes(STACKED_AND_NOT)
        routes["pr list"] = {"exit": 1, "stderr": "HTTP 502\n"}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "list-fails", [(GATE_PASSED, 0)], routes)
        calls = argvs(gh_calls)
        check("an open pull request list that fails stops before the merge, exit 2",
              exit_code == 2 and index_of(calls, ["pr", "merge"]) is None
              and f"could not be found: HTTP 502\n{RERUN_ONCE_THEN}"
                  f"{TELL_THE_USER_WITH_THE_GH_ERROR}" in output,
              f"exit {exit_code}\n{output}")

        gh_reads_and_writes_failing_with_a_gateway_error_cases(scratch)

        routes = default_routes(STACKED_AND_NOT, merge_exit=1)
        routes["view-state"] = {"stdout": '{"state":"OPEN","mc":null}\n'}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merge-fails", [(GATE_PASSED, 0)], routes, review_worktrees_state="both")
        check("a merge that fails, leaving the pull request open, exits 1",
              exit_code == 1 and "merge exit 1" in output
              and "STOP: not merged: pull request 10 is OPEN after the merge command ran; "
                  "the merge command exited 1" in output
              and runner_calls(scratch, "merge-fails") == [], f"exit {exit_code}\n{output}")
        review_worktrees = scratch / "merge-fails" / "review-worktrees"
        check("a merge that fails leaves the review worktrees in place",
              (review_worktrees / "pr10-head").is_dir()
              and (review_worktrees / "pr10-merged").is_dir(), output)

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = {"killed": True}
        routes["view-state"] = {"stdout": '{"state":"OPEN","mc":null}\n'}
        exit_code, output, _, _, _ = run_case(
            scratch, "merge-killed", [(GATE_PASSED, 0)], routes, review_worktrees_state="both")
        review_worktrees = scratch / "merge-killed" / "review-worktrees"
        check("a merge killed by a signal exits 1 and leaves the review worktrees in place",
              exit_code == 1 and (review_worktrees / "pr10-head").is_dir()
              and (review_worktrees / "pr10-merged").is_dir(), f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "reviewed-since-time-given", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            extra_arguments=["2026-10-09T21:00:00Z"])
        check("a third argument, the reviewed-since time the gate once took, exits 2 before the gate "
              "or gh runs, giving the form to use",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and output == "STOP: not merged: this program takes two arguments, the pull request number "
                            "and the nn-head-commit, and was also given 2026-10-09T21:00:00Z.\n"
                            "If that is a reviewed-since time, leave it out: merge-gate.sh works "
                            "reviewed-since out from the pull request's reviews.\n"
                            "Run it as: scripts/merge-lane-pull-request-merge-through-merge-gate-with-"
                            "stacked-pull-request-retarget.py <pull request number> <the nn-head-commit, "
                            "all 40 characters>\n",
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "no-token", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            token=None)
        check("an unreadable token file exits 2 before the gate or gh runs, quoting the "
              "operating system's error and saying to tell the user the message",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and "could not read the merge account's token at " in output
              and ": No such file or directory.\nTell the user this message as printed, from its "
                  "STOP line, which says why the token is unusable, through this line: only the "
                  "user can restore the token." in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "blank-token", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            token=" \t ")
        check("a token file holding only whitespace exits 2 before the gate or gh runs",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and "STOP: not merged" in output and "is empty" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "review-tools-behind-main", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), review_tools_state="behind-main")
        review_tools = scratch / "review-tools-behind-main" / "review-tools"
        main_now = origin_commit(scratch, "review-tools-behind-main")
        check("a review tools worktree behind origin/main that holds nothing of its own is "
              "checked out, detached, at origin/main before the gate, and the merge goes on",
              exit_code == 0 and git_output(review_tools, "rev-parse", "HEAD") == main_now
              and git_output(review_tools, "symbolic-ref", "-q", "HEAD", check=False) == ""
              and (review_tools / "new-on-main.txt").is_file()
              and (review_tools / "scripts" / "merge-gate.sh").is_file()
              and gate_calls == [f"{PULL_REQUEST} {HEAD}"]
              and index_of(argvs(gh_calls), ["pr", "merge"]) is not None
              and printed_in_order(output,
                                   f"checked out origin/main in {review_tools}, which was at ",
                                   "gate passed (#10)"),
              f"exit {exit_code}\n{output}")

        leave_it_alone = ("Leave {worktree} as it is: do not move, remove, discard, stash or "
                          "overwrite anything in it unless the user tells you to, because it may "
                          "be someone's unsaved work.")
        subagent = "If you are a subagent, ask the agent that dispatched you instead."
        own_work_to_the_user = (
            leave_it_alone + "\nTell the user that merges stop until that work is kept elsewhere "
            "and {worktree} is detached at origin/main or an older commit of main, with no "
            "change to a tracked file and no operation in progress; name the work, and ask how the user wants it kept and who "
            "does it. Once {worktree} is in that state, run this program again, which then checks "
            "out origin/main in it itself. " + subagent)
        files_in_the_way_to_the_user = (
            leave_it_alone + " Do not move or remove the files git lists, whatever git suggests "
            "above.\nTell the user that merges stop until the files git lists are gone from "
            "{worktree}; name them, and ask how the user wants them kept and who moves them. Once "
            "they are gone, run this program again. " + subagent)
        for name, arrange, own_work in (
                ("tracked change", lambda tools: (tools / "README").write_text("edited\n"),
                 "a tracked file is changed, such as README"),
                ("branch", lambda tools: git("checkout", "-q", "-b", "local-work", cwd=tools),
                 "the branch local-work is checked out"),
                ("commit of its own",
                 lambda tools: git("commit", "-q", "--allow-empty", "-m", "own", cwd=tools),
                 "is not an ancestor of origin/main, so it may hold commits main lacks"),
                ("cherry-pick in progress",
                 lambda tools: git_path(tools, "CHERRY_PICK_HEAD").write_text(
                     git_output(tools, "rev-parse", "HEAD") + "\n"),
                 "a cherry-pick is in progress")):
            case = "review-tools-behind-main-" + name.replace(" ", "-")
            head_before = []

            def arrange_and_remember(directory, arrange=arrange, head_before=head_before):
                tools = directory / "review-tools"
                arrange(tools)
                head_before.append(git_output(tools, "rev-parse", "HEAD"))

            exit_code, output, gh_calls, gate_calls, _ = run_case(
                scratch, case, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                review_tools_state="behind-main", before_the_program_runs=arrange_and_remember)
            review_tools = scratch / case / "review-tools"
            check(f"a review tools worktree behind origin/main that holds a {name} is left "
                  f"where it is, and the program stops before the gate, exit 2, saying what "
                  f"work it holds, to leave it alone and to tell the user",
                  exit_code == 2 and gate_calls == [] and gh_calls == []
                  and git_output(review_tools, "rev-parse", "HEAD") == head_before[0]
                  and ("and holds work of its own, so this program does not check out "
                       "origin/main in it: ") in output
                  and own_work in output
                  and output.rstrip().endswith(
                      own_work_to_the_user.format(worktree=review_tools)),
                  f"exit {exit_code}\n{output}")

        case = "review-tools-behind-main-checkout-fails"
        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, case, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_tools_state="behind-main",
            before_the_program_runs=lambda directory: (
                directory / "review-tools" / "new-on-main.txt").write_text("untracked\n"))
        review_tools = scratch / case / "review-tools"
        check("a review tools worktree whose checkout at origin/main git refuses over an "
              "untracked file main adds stops before the gate, exit 2, with git's whole error, "
              "which names the file, saying to leave the worktree alone and tell the user, the "
              "untracked file kept",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and f"could not check {review_tools} out at origin/main" in output
              and "would be overwritten by checkout:\n\tnew-on-main.txt" in output
              and (review_tools / "new-on-main.txt").read_text() == "untracked\n"
              and output.rstrip().endswith(
                  files_in_the_way_to_the_user.format(worktree=review_tools)),
              f"exit {exit_code}\n{output}")

        def ignored_file_main_adds(directory):
            tools = directory / "review-tools"
            (tools / "new-on-main.txt").write_text("ignored\n")
            exclude = git_path(tools, "info/exclude")
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a") as excluded:
                excluded.write("new-on-main.txt\n")

        case = "review-tools-behind-main-checkout-refuses-ignored-file"
        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, case, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_tools_state="behind-main", before_the_program_runs=ignored_file_main_adds)
        review_tools = scratch / case / "review-tools"
        check("a review tools worktree holding an ignored file at a path main adds is not "
              "checked out at origin/main over the file: the program stops before the gate, "
              "exit 2, with git's whole error, which names the file, the ignored file kept",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and "would be overwritten by checkout:\n\tnew-on-main.txt" in output
              and (review_tools / "new-on-main.txt").read_text() == "ignored\n"
              and output.rstrip().endswith(
                  files_in_the_way_to_the_user.format(worktree=review_tools)),
              f"exit {exit_code}\n{output}")

        case = "review-tools-behind-main-checkout-killed"
        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, case, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            review_tools_state="behind-main", git_killed_before_the_merge_on=" checkout ")
        review_tools = scratch / case / "review-tools"
        check("a review tools worktree whose checkout at origin/main fails otherwise, here "
              "killed by a signal, stops before the gate, exit 2, saying to run the program "
              "again once and then tell the user",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and f"could not check {review_tools} out at origin/main" in output
              and output.rstrip().endswith(
                  ": git printed no error\nRun this program again once; if it fails the same "
                  "way, " + TELL_THE_USER_WITH_THE_GIT_ERROR),
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "review-tools-fetch-fails", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), review_tools_state="no-origin")
        check("a review tools worktree that cannot fetch origin stops before the gate, exit 2",
              exit_code == 2 and gate_calls == [] and gh_calls == []
              and "could not fetch origin" in output
              and f"\n{RERUN_ONCE_THEN}{TELL_THE_USER_WITH_THE_GIT_ERROR}" in output,
              f"exit {exit_code}\n{output}")

        for failing, words, instruction in (
                (" fetch ", "main's cannot be told",
                 RERUN_ONCE_THEN + TELL_THE_USER_WITH_THE_GIT_ERROR),
                (" rev-parse ", "could not read HEAD and origin/main in",
                 "T" + TELL_THE_USER_WITH_THE_GIT_ERROR[1:])):
            exit_code, output, gh_calls, gate_calls, _ = run_case(
                scratch, f"review-tools{failing.replace(' ', '-')}killed", [(GATE_PASSED, 0)],
                default_routes(STACKED_AND_NOT), git_killed_before_the_merge_on=failing)
            check(f"a git{failing}in the review tools worktree killed by a signal stops before "
                  f"the gate, exit 2, saying git printed no error and to tell the user the "
                  f"message with the git error it quotes",
                  exit_code == 2 and gate_calls == [] and gh_calls == []
                  and words in output and f": git printed no error\n{instruction}" in output,
                  f"exit {exit_code}\n{output}")

        for failing, words in ((" symbolic-ref ", "could not read whether a branch is checked "
                                                  "out in "),
                               (" merge-base ", "could not read whether HEAD "),
                               (" status ", "could not read the changes to tracked files in "),
                               (" --git-path ", "could not read where git keeps its operation "
                                                "state in ")):
            exit_code, output, gh_calls, gate_calls, _ = run_case(
                scratch, f"review-tools-behind-main{failing.replace(' ', '-')}killed",
                [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                review_tools_state="behind-main", git_killed_before_the_merge_on=failing)
            check(f"a git{failing}that reads whether a review tools worktree behind origin/main "
                  f"holds work of its own, killed by a signal, stops before the gate, exit 2, "
                  f"saying git printed no error and to tell the user the message",
                  exit_code == 2 and gate_calls == [] and gh_calls == []
                  and words in output
                  and output.rstrip().endswith(
                      ": git printed no error\nT" + TELL_THE_USER_WITH_THE_GIT_ERROR[1:]),
                  f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, gate_calls, _ = run_case(
            scratch, "no-gate", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), review_tools_state="no-gate")
        check("a review tools worktree without merge-gate.sh stops before any run, exit 2",
              exit_code == 2 and gh_calls == [] and "merge-gate.sh is missing" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "gate-undocumented-exit", [("bash: something broke\n", 127)],
            default_routes(STACKED_AND_NOT))
        check("a gate exit outside 0, 1 and 2 is reported as could-not-run, exit 2",
              exit_code == 2 and gh_calls == [] and "exited 127" in output,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["view-branches"] = {"exit": 1, "stderr": "HTTP 503\n"}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "view-branches-fails", [(GATE_PASSED, 0)], routes)
        calls = argvs(gh_calls)
        check("a pull request whose branches cannot be read stops before the merge, exit 2",
              exit_code == 2 and index_of(calls, ["pr", "merge"]) is None
              and index_of(calls, ["pr", "edit"]) is None
              and "STOP: not merged: could not read pull request 10's branch" in output
              and f"could not be found: HTTP 503\n{RERUN_ONCE_THEN}"
                  f"{TELL_THE_USER_WITH_THE_GH_ERROR}" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "after-merge-passes", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT))
        merge_commit = origin_commit(scratch, "after-merge-passes")
        merge_commit_worktree = scratch / "after-merge-passes" / "review-worktrees" / "pr10-merge-commit-on-main-worktree"
        log_dir = (scratch / "after-merge-passes" / "outputs"
                   / f"pr10-after-merge-test-run-logs-{merge_commit[:12]}")
        calls = runner_calls(scratch, "after-merge-passes")
        check("with no head test run record, after the merge the runner in a worktree at the "
              "merge commit runs the suites whose recorded inputs changed since the reviewed "
              "head, its logs in the outputs directory, and says it fell back to the head",
              f"selecting the nn-test-suites whose recorded inputs changed since the head "
              f"commit {HEAD[:12]}, which selects more suites than the merge changed: no "
              f"readable head test run record under" in output
              and len(calls) == 1 and calls[0]["cwd"] == str(merge_commit_worktree)
              and calls[0]["argv"] == ["--only-suites-whose-recorded-inputs-changed-since", HEAD,
                                       EVERY_SUITE_RUNS_ONLY_WHEN, f"{merge_commit}^1",
                                       "--log-dir", str(log_dir)], json.dumps(calls))
        check("a passing after-merge test run prints its SUMMARY and log directory, removes "
              "its worktree and exits 0",
              exit_code == 0 and RUNNER_PASSED_SUMMARY in output
              and f"test-run-report.txt: {log_dir}" in output
              and "PASS scripts/some-test.py" not in output
              and f"removed the worktree {merge_commit_worktree}" in output
              and not merge_commit_worktree.exists()
              and not any("pr10-merge-commit-on-main-worktree" in path for path in registered_worktrees(
                  scratch / "after-merge-passes" / "review-tools")),
              f"exit {exit_code}\n{output}")

        name = "after-merge-runner-takes-the-merge-lane-flag"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={"scripts/run-all-test-suites.py":
                          FAKE_RUNNER + "# takes --merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight\n"})
        calls = runner_calls(scratch, name)
        check("when the runner at the merge commit takes --merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight, the "
              "after-merge test run is given it; the fake runner of the case above, which "
              "predates the flag, is not",
              exit_code == 0 and len(calls) == 1
              and calls[0]["argv"][:3] == ["--only-suites-whose-recorded-inputs-changed-since",
                                           HEAD, "--merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight"],
              f"exit {exit_code}\n{output}\n{json.dumps(calls)}")
        check("a runner that was not a regular file or could not be read is given no --merge-lane-after-merge-test-run-suites-skip-admission-cpu-threshold-and-run-at-higher-cpu-weight, so the "
              "test run that starts it reports why",
              program.merge_lane_after_merge_test_run_flag_arguments_or_empty_if_merge_commit_run_all_test_suites_lacks_the_flag(
                  None) == ())

        def head_test_run_recordings(directory):
            saved = directory / "outputs" / "hr" / "pr10" / "recorded-inputs"
            recording_in_store(saved, directory, RECORDED_SUITE,
                               blob_of(directory, RECORDED_SUITE))
            recording_in_store(saved, directory, STALE_SUITE, "0" * 40)

        name = "recordings-adopted"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
            before_the_program_runs=head_test_run_recordings)
        outputs = scratch / name / "outputs"
        store = outputs / "hr" / "store"
        saved = outputs / "hr" / "pr10" / "recorded-inputs"
        adopted = sorted(path.parent.name for path in store.glob("*/*/*.json"))
        adopted_line = (f"adopted 1 recordings into {store} from {saved}, where this pull "
                        f"request's head test runs saved their recordings; a recording is "
                        f"adopted only when its run passed and it matches the merge commit")
        check("before the after-merge test run starts, a recording the head test run saved "
              "under hr/pr10/recorded-inputs that matches the merge commit is adopted into "
              "hr/store, one that read another copy of its suite is not, and "
              "hr/pr10/recorded-inputs is removed",
              exit_code == 0
              and adopted == [RECORDED_SUITE.replace("/", "__")]
              and printed_in_order(output, adopted_line, "testing main at the merge commit")
              and not saved.exists(), f"exit {exit_code}\n{output}\n{adopted}")
        default = default_recorded_inputs_directory(scratch / name)
        in_default = sorted(path.parent.name for path in default.glob("*/*/*.json"))
        check("before the after-merge test run starts, and after hr/pr10/recorded-inputs is "
              "adopted, the recordings in hr/store that match the merge commit are adopted into "
              "the runner's default recorded-inputs directory, which the run selects by",
              in_default == [RECORDED_SUITE.replace("/", "__")]
              and printed_in_order(output, adopted_line,
                                   f"adopted 1 recordings into {default} from {store}, the "
                                   f"store merge-lane head test runs select by; a recording is adopted only when",
                                   "testing main at the merge commit"),
              f"{output}\n{in_default}")
        check("after the after-merge test run, recordings are adopted from the runner's "
              "default recorded-inputs directory too",
              printed_in_order(output, "testing main at the merge commit",
                               f"adopted 0 recordings into {store} from "
                               f"{default_recorded_inputs_directory(scratch / name)}, "
                               f"where the after-merge test run saved its recordings"), output)

        def after_merge_test_run_recording(directory):
            recording_in_store(default_recorded_inputs_directory(directory), directory,
                               RECORDED_SUITE, blob_of(directory, RECORDED_SUITE))

        name = "recordings-adopted-from-the-default-store"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={RECORDED_SUITE: "print('ok')\n"},
            before_the_program_runs=after_merge_test_run_recording)
        store = scratch / name / "outputs" / "hr" / "store"
        adopted = sorted(path.parent.name for path in store.glob("*/*/*.json"))
        check("after the after-merge test run, a recording in the runner's default "
              "recorded-inputs directory that matches the merge commit is adopted into hr/store",
              exit_code == 0 and adopted == [RECORDED_SUITE.replace("/", "__")]
              and printed_in_order(output, "testing main at the merge commit",
                                   f"adopted 1 recordings into {store} from "
                                   f"{default_recorded_inputs_directory(scratch / name)}, "
                                   f"where the after-merge test run saved its recordings"),
              f"exit {exit_code}\n{output}\n{adopted}")

        def stale_default_and_matching_store(directory):
            store = directory / "outputs" / "hr" / "store"
            recording_in_store(store, directory, RECORDED_SUITE, blob_of(directory, RECORDED_SUITE))
            recording_in_store(store, directory, STALE_SUITE, "0" * 40)
            recording_in_store(default_recorded_inputs_directory(directory), directory,
                               RECORDED_SUITE, "0" * 40)

        name = "recordings-adopted-into-the-default-store"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
            before_the_program_runs=stale_default_and_matching_store)
        default = default_recorded_inputs_directory(scratch / name)
        found = sorted((path.parent.name, json.loads(path.read_text())["reads"][RECORDED_SUITE])
                       for path in default.glob("*/*/*.json"))
        check("before the after-merge test run, the recording in hr/store that matches the "
              "merge commit is adopted into the runner's default recorded-inputs directory "
              "beside its outdated one, and a recording in hr/store that does not match is not "
              "adopted",
              exit_code == 0
              and found == sorted([(RECORDED_SUITE.replace("/", "__"), "0" * 40),
                                   (RECORDED_SUITE.replace("/", "__"),
                                    blob_of(scratch / name, RECORDED_SUITE))])
              and printed_in_order(output, f"adopted 1 recordings into {default} from ",
                                   "testing main at the merge commit"),
              f"exit {exit_code}\n{output}\n{found}")

        def default_cannot_be_written(directory):
            stale_default_and_matching_store(directory)
            for held in default_recorded_inputs_directory(directory).glob("**/"):
                held.chmod(0o555)

        name = "recordings-not-adopted-into-the-default-store"
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
                before_the_program_runs=default_cannot_be_written)
        finally:
            for held in default_recorded_inputs_directory(scratch / name).glob("**/"):
                held.chmod(0o755)
        default = default_recorded_inputs_directory(scratch / name)
        store = scratch / name / "outputs" / "hr" / "store"
        check("a recording from hr/store that cannot be saved into the runner's default "
              "recorded-inputs directory exits 3 with one STOP line, which names both "
              "directories and says the after-merge test run may run suites again, and the run "
              "still runs",
              exit_code == 3 and output.count("STOP:") == 1
              and printed_in_order(output,
                                   f"STOP: merged, but the recordings in {store}, the store "
                                   f"merge-lane head test runs select by, were not "
                                   f"adopted into {default}: ",
                                   f"So this after-merge test run selects the suites whose "
                                   f"recordings in {default} do not match the merge commit",
                                   "testing main at the merge commit", RUNNER_PASSED_SUMMARY)
              and len(runner_calls(scratch, name)) == 1, f"exit {exit_code}\n{output}")

        name = "recordings-not-adopted-git-killed"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={RECORDED_SUITE: "print('ok')\n"},
            git_fails_after_merge_on=(" ls-tree ", "kill"))
        stop_lines = [line for line in output.splitlines() if line.startswith("STOP:")]
        check("an adoption whose git ls-tree is killed by a signal exits 3 with STOP lines that "
              "carry the runner's first line, saying git printed no error, and none of the "
              "runner's own next steps",
              exit_code == 3 and len(stop_lines) == 3
              and all("were not adopted into" in line
                      and line.endswith("failed in "
                                        f"{scratch / name / 'review-worktrees' / 'pr10-merge-commit-on-main-worktree'}"
                                        ": git printed no error")
                      for line in stop_lines)
              and "run-all-test-suites.py command" not in output, f"exit {exit_code}\n{output}")

        def only_the_after_run_adoption_can_fail(directory):
            after_merge_test_run_recording(directory)
            (directory / "outputs" / "hr" / "store").mkdir(parents=True)
            (directory / "outputs" / "hr" / "store").chmod(0o555)

        name = "recordings-not-adopted-after-the-run"
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                origin_files={RECORDED_SUITE: "print('ok')\n"},
                before_the_program_runs=only_the_after_run_adoption_can_fail)
        finally:
            (scratch / name / "outputs" / "hr" / "store").chmod(0o755)
        store = scratch / name / "outputs" / "hr" / "store"
        saved = scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs"
        check("when the adoption before the after-merge test run succeeds and the run passes, "
              "a recording from the default recorded-inputs directory that cannot be saved into "
              "hr/store exits 3 with that adoption's STOP line alone, which does not say to remove "
              "the default directory",
              exit_code == 3 and output.count("STOP:") == 1
              and printed_in_order(output,
                                   f"adopted 0 recordings into {store} from {saved}, ",
                                   RUNNER_PASSED_SUMMARY,
                                   f"STOP: merged, but the recordings in "
                                   f"{default_recorded_inputs_directory(scratch / name)}, where "
                                   f"the after-merge test run saved its recordings, were not adopted "
                                   f"into {store}")
              and "then remove" not in output, f"exit {exit_code}\n{output}")

        def store_cannot_be_written(directory):
            head_test_run_recordings(directory)
            (directory / "outputs" / "hr" / "store").write_text("not a directory\n")

        name = "recordings-not-adopted"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
            before_the_program_runs=store_cannot_be_written)
        merge_commit_worktree = (scratch / name / "review-worktrees"
                                 / "pr10-merge-commit-on-main-worktree")
        saved = scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs"
        check("a recording that cannot be saved into hr/store exits 3, says the recordings "
              "were not adopted, removes hr/pr10/recorded-inputs, which no later merge reads, "
              "still runs the after-merge test run and removes the worktree",
              exit_code == 3
              and f"STOP: merged, but the recordings in {saved}, where this pull request's "
                  f"head test runs saved their recordings, were not adopted into "
                  f"{scratch / name / 'outputs' / 'hr' / 'store'}" in output
              and ("Nothing else waits on this adoption: the program goes on and exits 3, and "
                   "the next merge adopts its own recordings.\nIf the error names a cause you can "
                   "fix, fix it; nothing needs to be run again. Otherwise, "
                   + TELL_THE_USER_WITH_THE_ERROR)
              in output
              and f"remove {saved}" not in output
              and not saved.exists() and len(runner_calls(scratch, name)) == 1
              and not merge_commit_worktree.exists(), f"exit {exit_code}\n{output}")

        def store_cannot_be_written_nor_saved_apart_removed(directory):
            store_cannot_be_written(directory)
            for held in (directory / "outputs" / "hr" / "pr10" / "recorded-inputs").glob("*"):
                held.chmod(0o555)

        name = "recordings-not-adopted-and-saved-apart-not-removed"
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
                before_the_program_runs=store_cannot_be_written_nor_saved_apart_removed)
        finally:
            for held in (scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs").glob("*"):
                held.chmod(0o755)
        saved = scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs"
        check("after a failed adoption before the run, a hr/pr10/recorded-inputs that cannot "
              "be removed exits 3 with a STOP line naming it, after the adoption's own",
              exit_code == 3
              and printed_in_order(output, f"STOP: merged, but the recordings in {saved}, ",
                                   f"STOP: merged, but {saved}, which no run reads any more, "
                                   f"was not removed")
              and len(runner_calls(scratch, name)) == 1, f"exit {exit_code}\n{output}")

        def saved_apart_cannot_be_removed(directory):
            head_test_run_recordings(directory)
            for held in (directory / "outputs" / "hr" / "pr10" / "recorded-inputs").glob("*"):
                held.chmod(0o555)

        name = "recordings-saved-apart-not-removed"
        try:
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                origin_files={RECORDED_SUITE: "print('ok')\n", STALE_SUITE: "print('ok')\n"},
                before_the_program_runs=saved_apart_cannot_be_removed)
        finally:
            for held in (scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs").glob("*"):
                held.chmod(0o755)
        saved = scratch / name / "outputs" / "hr" / "pr10" / "recorded-inputs"
        check("a hr/pr10/recorded-inputs that cannot be removed after its recordings are "
              "adopted exits 3, naming it",
              exit_code == 3
              and f"STOP: merged, but {saved}, which no run reads any more, was not removed"
              in output and f"fix it and remove {saved}. Otherwise, "
                            f"{TELL_THE_USER_WITH_THE_ERROR}" in output
              and len(runner_calls(scratch, name)) == 1, f"exit {exit_code}\n{output}")

        name = "since-merged-main-not-moved"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            head_test_run_test_logs=[
                (f"{'0' * 40}.txt", head_test_run_record("0" * 40, 0, "2026-11-07T20:00:00Z")),
                ("MERGED.txt", head_test_run_record("MERGED", 0)),
                (f"{'f' * 40}.txt", head_test_run_record("f" * 40, 0, "2026-11-07T19:00:00Z"))])
        merged = merged_commit(scratch, name)
        calls = runner_calls(scratch, name)
        check("when main has not moved since the head test run and no suite selection main "
              "commit is recorded, the after-merge run "
              "selects since the head commit, by which alone the suites a head test run leaves "
              "out are judged, and since the pr10-merged commit of the passing record started "
              "last, whose tree is the merge commit's",
              exit_code == 0 and len(calls) == 1 and calls[0]["argv"][:4] == [
                  "--only-suites-whose-recorded-inputs-changed-since", HEAD,
                  "--only-suites-whose-recorded-inputs-changed-since", merged]
              and tree_of(scratch, name, merged)
              == tree_of(scratch, name, origin_commit(scratch, name))
              and f"selecting the nn-test-suites whose recorded inputs changed both since the "
                  f"head commit {HEAD[:12]}, by which alone the suites a head test run leaves "
                  f"out are judged, and since {merged[:12]}, the commit the head test run "
                  f"passed on: pull request 10's head merged with main as main was when that "
                  f"run started" in output
              and f"changed since {HEAD[:12]} and since {merged[:12]}" in output,
              f"exit {exit_code}\n{output}\n{json.dumps(calls)}")

        name = "since-merged-past-an-unreadable-test-log"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            head_test_run_test_logs=[(f"{'0' * 40}.txt", None),
                                     ("MERGED.txt", head_test_run_record("MERGED", 0))])
        merged = merged_commit(scratch, name)
        calls = runner_calls(scratch, name)
        check("a test log that cannot be read is passed over, and a passing record in a "
              "test log read after it is still used",
              exit_code == 0 and len(calls) == 1 and calls[0]["argv"][:4] == [
                  "--only-suites-whose-recorded-inputs-changed-since", HEAD,
                  "--only-suites-whose-recorded-inputs-changed-since", merged]
              and "could not be read, so it is not used" in output,
              f"exit {exit_code}\n{output}\n{json.dumps(calls)}")

        name = "since-head-when-the-head-tested-commit-cannot-be-read"
        exit_code, output, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            head_test_run_test_logs=[(f"{'e' * 40}.txt", head_test_run_record("e" * 40, 0))])
        calls = runner_calls(scratch, name)
        check("a passing head test run record whose commit git cannot read, as after git pruned "
              "it, is not passed to the runner, which would refuse it: the after-merge run "
              "selects since the head commit alone and says why",
              exit_code == 0 and len(calls) == 1 and calls[0]["argv"][:2] == [
                  "--only-suites-whose-recorded-inputs-changed-since", HEAD]
              and calls[0]["argv"].count("--only-suites-whose-recorded-inputs-changed-since") == 1
              and f"git cannot read {'e' * 12}, the commit the head test run passed on, in "
                  in output
              and f"changed since the head commit {HEAD[:12]}, which selects more suites "
                  f"than the merge changed" in output,
              f"exit {exit_code}\n{output}\n{json.dumps(calls)}")

        for name, test_logs, notice in (
                ("since-head-when-last-record-failed",
                 [("MERGED.txt", head_test_run_record("MERGED", 0)
                   + head_test_run_record("MERGED", 1, "2026-11-07T22:00:00Z"))],
                 "no readable head test run record under"),
                ("since-head-when-record-names-another-commit",
                 [("MERGED.txt", head_test_run_record("b" * 40, 0))],
                 "no readable head test run record under"),
                ("since-head-when-test-log-is-a-directory", [("MERGED.txt", None)],
                 "could not be read, so it is not used"),
                ("since-head-when-record-is-torn",
                 [("MERGED.txt", head_test_run_record("MERGED", 0).rsplit("\n", 2)[0] + "\n")],
                 "could not be read, so it is not used"),
                ("since-head-when-test-log-is-not-utf-8", [("MERGED.txt", b"\xff\n")],
                 "could not be read, so it is not used")):
            exit_code, output, _, _, _ = run_case(
                scratch, name, [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
                head_test_run_test_logs=test_logs)
            calls = runner_calls(scratch, name)
            check(f"{name.replace('-', ' ')}: the after-merge run selects since the head "
                  f"commit, as before, and prints that it fell back",
                  exit_code == 0 and len(calls) == 1 and calls[0]["argv"][:2] == [
                      "--only-suites-whose-recorded-inputs-changed-since", HEAD]
                  and notice in output
                  and f"changed since the head commit {HEAD[:12]}, which selects more suites "
                      f"than the merge changed" in output,
                  f"exit {exit_code}\n{output}\n{json.dumps(calls)}")

        exit_code, output, _, _, _ = run_case(
            scratch, "after-merge-fails", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            runner_answer=(RUNNER_FAILED, 1))
        merge_commit_worktree = scratch / "after-merge-fails" / "review-worktrees" / "pr10-merge-commit-on-main-worktree"
        check("a failing after-merge test run exits 3, naming each failed suite with its log, "
              "with its SUMMARY, and still removes its worktree",
              exit_code == 3
              and "FAIL scripts/broken-test.py exit 1 — log /logs/broken-test.py.log" in output
              and "SUMMARY: 1 passed, 1 failed" in output
              and "STOP: merged, but the test run of main at" in output and "exited 1" in output
              and ("No repair task was opened: the merged branch's author, unknown, has no task "
                   "list or no checkout on this machine. Nobody is assigned to fix main.\n"
                   "Ask the user: \"Main fails scripts/broken-test.py after pull request 10")
              in output
              and not merge_commit_worktree.exists(), f"exit {exit_code}\n{output}")

        merge_program_lock_and_merge_queue_stop_file_cases(scratch)
        after_merge_test_run_in_background_cases(scratch)
        background_runs_waited_for_without_the_option_cases(scratch)
        failed_suites_kept_in_view_cases(scratch)
        suite_selection_main_commit_cases(scratch)

        exit_code, output, _, _, _ = run_case(
            scratch, "after-merge-could-not-run", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), runner_answer=(RUNNER_COULD_NOT_RUN, 2))
        check("an after-merge test run with no SUMMARY line exits 3 and prints its whole output",
              exit_code == 3 and "printed no SUMMARY: line" in output
              and RUNNER_COULD_NOT_RUN.strip() in output and "exited 2" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "after-merge-exit-0-no-summary", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), runner_answer=("PASS scripts/some-test.py (1s)\n", 0))
        merge_commit_worktree = (scratch / "after-merge-exit-0-no-summary" / "review-worktrees"
                                 / "pr10-merge-commit-on-main-worktree")
        check("an after-merge test run that exits 0 with no SUMMARY line exits 3, says main's "
              "test run gave no verdict, and still removes its worktree",
              exit_code == 3 and "printed no SUMMARY: line" in output
              and "STOP: merged, but the test run of main at" in output
              and "gave no verdict" in output
              and "--only-suites-whose-recorded-inputs-changed-since" in output
              and not merge_commit_worktree.exists(), f"exit {exit_code}\n{output}")

        merge_502 = {"exit": 1, "stderr": "non-200 OK status code: 502 Bad Gateway\n"}
        branch_path = f"repos/nedsnodes/nedsnodes/branches/{BRANCH}"
        ref_path = f"repos/nedsnodes/nedsnodes/git/refs/heads/{BRANCH}"

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = {"stdout": json.dumps({"name": BRANCH})}
        routes["api-delete-branch"] = {}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merge-exits-1-but-merged", [(GATE_PASSED, 0)], routes,
            review_worktrees_state="both")
        calls = argvs(gh_calls)
        review_worktrees = scratch / "merge-exits-1-but-merged" / "review-worktrees"
        check("a merge command that exits 1 over a merged pull request reports its error and "
              "goes on: the branch it left is deleted, the review worktrees removed and main "
              "tested, exit 0",
              exit_code == 0 and "pull request 10 merged although the merge command exited 1: "
                                 "non-200 OK status code: 502 Bad Gateway" in output
              and ["api", branch_path] in calls and ["api", ref_path, "-X", "DELETE"] in calls
              and f"deleted the branch {BRANCH}" in output
              and not (review_worktrees / "pr10-head").exists()
              and not (review_worktrees / "pr10-merged").exists()
              and len(runner_calls(scratch, "merge-exits-1-but-merged")) == 1
              and RUNNER_PASSED_SUMMARY in output, f"exit {exit_code}\n{output}\n{calls}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = {"exit": 1, "stderr": "gh: Branch not found (HTTP 404)\n"}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merge-exits-1-branch-gone", [(GATE_PASSED, 0)], routes)
        check("a merge command that exits 1 over a merged pull request whose branch is gone "
              "deletes nothing and exits 0",
              exit_code == 0 and f"the branch {BRANCH} is gone from GitHub" in output
              and index_of(argvs(gh_calls), ["api", ref_path]) is None,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = {"stdout": json.dumps({"name": BRANCH})}
        routes["api-delete-branch"] = {"exit": 1, "stderr": "HTTP 422: Reference does not exist\n"}
        exit_code, output, _, _, _ = run_case(
            scratch, "merged-branch-not-deleted", [(GATE_PASSED, 0)], routes,
            review_worktrees_state="both")
        review_worktrees = scratch / "merged-branch-not-deleted" / "review-worktrees"
        check("a branch left by the merge that cannot be deleted exits 3 with gh's error and "
              "the command, and the review worktrees are still removed and main tested",
              exit_code == 3 and f"STOP: merged, but the branch {BRANCH} is still on GitHub "
                                 "and could not be deleted: HTTP 422" in output
              and f"Delete it: gh api -X DELETE {ref_path}\nIf that fails, "
                  f"{TELL_THE_USER_WITH_BOTH_GH_ERRORS}" in output
              and not (review_worktrees / "pr10-merged").exists()
              and len(runner_calls(scratch, "merged-branch-not-deleted")) == 1,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = [{"stdout": json.dumps({"name": BRANCH})},
                                     {"exit": 1, "stderr": "gh: Branch not found (HTTP 404)\n"}]
        routes["api-delete-branch"] = {"exit": 1,
                                       "stderr": "gh: Reference does not exist (HTTP 422)\n"}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merged-branch-gone-before-its-delete", [(GATE_PASSED, 0)], routes)
        branch_calls = [argv for argv in argvs(gh_calls) if argv[:1] == ["api"]]
        check("a branch that GitHub deletes between the program's read and its delete is "
              "found gone by a second read after the delete, and the program exits 0 "
              "without a STOP",
              exit_code == 0 and f"the branch {BRANCH} is gone from GitHub" in output
              and "STOP" not in output
              and branch_calls == [["api", branch_path],
                                   ["api", ref_path, "-X", "DELETE"],
                                   ["api", branch_path]]
              and len(runner_calls(scratch, "merged-branch-gone-before-its-delete")) == 1,
              f"exit {exit_code}\n{output}\n{json.dumps(branch_calls)}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = [{"stdout": json.dumps({"name": BRANCH})},
                                     {"exit": 1, "stderr": "gh: Bad Gateway (HTTP 502)\n"}]
        routes["api-delete-branch"] = {"exit": 1,
                                       "stderr": "gh: Reference does not exist (HTTP 422)\n"}
        exit_code, output, _, _, _ = run_case(
            scratch, "merged-branch-reread-fails", [(GATE_PASSED, 0)], routes)
        check("a failed delete whose second read fails other than with HTTP 404 exits 3, "
              "says whether the branch is gone could not be read, and quotes both errors",
              exit_code == 3
              and f"STOP: merged, but the branch {BRANCH} could not be deleted, and whether "
                  "it is gone from GitHub could not be read." in output
              and "The deletion's error: gh: Reference does not exist (HTTP 422)" in output
              and "The read's error: gh: Bad Gateway (HTTP 502)" in output
              and "is still on GitHub" not in output
              and f"If it is still there, delete it: gh api -X DELETE {ref_path}\n" in output
              and len(runner_calls(scratch, "merged-branch-reread-fails")) == 1,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["api-read-branch"] = {"exit": 1, "stderr": "HTTP 502\n"}
        exit_code, output, _, _, _ = run_case(
            scratch, "merged-branch-unread", [(GATE_PASSED, 0)], routes)
        check("a branch that cannot be read after a merge command that exited 1 over a merged "
              "pull request exits 3, and main is still tested",
              exit_code == 3 and f"whether the branch {BRANCH} is gone from GitHub could not "
                                 "be read: HTTP 502" in output
              and f"\nIf that fails, {TELL_THE_USER_WITH_BOTH_GH_ERRORS}" in output
              and len(runner_calls(scratch, "merged-branch-unread")) == 1,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["view-state"] = {"stdout": '{"state":"CLOSED","mc":null}\n'}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merge-exits-1-closed", [(GATE_PASSED, 0)], routes,
            review_worktrees_state="both")
        review_worktrees = scratch / "merge-exits-1-closed" / "review-worktrees"
        check("a merge command that exits 1 over a closed pull request exits 1 with its error, "
              "touching the branch and the review worktrees not at all",
              exit_code == 1 and "pull request 10 is CLOSED after the merge command ran; the "
                                 "merge command exited 1: non-200 OK status code: 502" in output
              and index_of(argvs(gh_calls), ["api"]) is None
              and (review_worktrees / "pr10-merged").is_dir()
              and runner_calls(scratch, "merge-exits-1-closed") == [],
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = merge_502
        routes["view-state"] = {"exit": 1, "stderr": "HTTP 503\n"}
        exit_code, output, gh_calls, _, _ = run_case(
            scratch, "merge-outcome-unknown", [(GATE_PASSED, 0)], routes,
            review_worktrees_state="both")
        review_worktrees = scratch / "merge-outcome-unknown" / "review-worktrees"
        check("a merge command that exits 1 when the state cannot be read exits 4, naming both "
              "errors and how to read the state, and does nothing after the merge",
              exit_code == 4 and "STOP: whether pull request 10 merged is unknown: the merge "
                                 "command exited 1: non-200 OK status code: 502" in output
              and "HTTP 503" in output and "gh pr view 10 --repo nedsnodes/nedsnodes" in output
              and index_of(argvs(gh_calls), ["api"]) is None
              and (review_worktrees / "pr10-merged").is_dir()
              and runner_calls(scratch, "merge-outcome-unknown") == [],
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["view-state"] = {"stdout": '{"state":"OPEN","mc":null}\n'}
        exit_code, output, _, _, _ = run_case(
            scratch, "merge-exits-0-but-open", [(GATE_PASSED, 0)], routes)
        check("a merge command that exits 0 while the pull request stays open exits 1",
              exit_code == 1 and "STOP: not merged: pull request 10 is OPEN" in output
              and runner_calls(scratch, "merge-exits-0-but-open") == [],
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["view-state"] = {"exit": 1, "stderr": "HTTP 502\n"}
        exit_code, output, _, _, _ = run_case(
            scratch, "merge-commit-unread", [(GATE_PASSED, 0)], routes)
        check("a merge commit that cannot be read after the merge exits 3 without a test run, "
              "saying how to run it by hand",
              exit_code == 3 and runner_calls(scratch, "merge-commit-unread") == []
              and "the merge commit could not be read" in output
              and f"--only-suites-whose-recorded-inputs-changed-since {HEAD}" in output,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["view-state"] = {"stdout": "not json\n"}
        exit_code, output, _, _, _ = run_case(
            scratch, "merge-commit-not-json", [(GATE_PASSED, 0)], routes)
        check("a pull request state that is not JSON exits 3 without a test run",
              exit_code == 3 and runner_calls(scratch, "merge-commit-not-json") == []
              and "the merge commit could not be read" in output, f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["view-state"] = {"stdout": json.dumps({"state": "MERGED", "mc": "b" * 40})}
        exit_code, output, _, _, _ = run_case(
            scratch, "merge-commit-unknown", [(GATE_PASSED, 0)], routes)
        check("a merge commit origin does not have exits 3 at the fetch without a test run, "
              "naming git's error",
              exit_code == 3 and runner_calls(scratch, "merge-commit-unknown") == []
              and "to get the merge commit " + "b" * 40 in output
              and "could not make the worktree" not in output
              and "fatal: " in output, f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = {"origin_main_to": "MERGE_COMMIT", "origin": "ORIGIN"}
        exit_code, output, _, _, _ = run_case(
            scratch, "fetch-raced-after-merge", [(GATE_PASSED, 0)], routes,
            another_fetch_races_the_after_merge_fetch=True)
        raced = scratch / "fetch-raced-after-merge"
        calls = runner_calls(scratch, "fetch-raced-after-merge")
        check("another fetch into the clone that moves origin/main while the after-merge fetch "
              "runs leaves the fetch, the worktree and the test run of the merge commit whole",
              (raced / "competing-fetch-ran").exists() and exit_code == 0
              and "could not fetch" not in output and RUNNER_PASSED_SUMMARY in output
              and len(calls) == 1 and calls[0]["cwd"].endswith(
                  "pr10-merge-commit-on-main-worktree"),
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = {"origin_main_to": "MERGE_COMMIT", "origin": "ORIGIN"}
        exit_code, output, _, _, _ = run_case(
            scratch, "fetch-head-kept-after-merge", [(GATE_PASSED, 0)], routes,
            merge_commit_new_to_the_clone=True)
        kept = scratch / "fetch-head-kept-after-merge"
        merge_commit = subprocess.run(
            ["git", "-C", str(kept / "origin-seed"), "rev-parse", "HEAD"], capture_output=True,
            text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
        fetch_head = subprocess.run(
            ["git", "-C", str(kept / "review-tools"), "rev-parse", "--git-path", "FETCH_HEAD"],
            capture_output=True, text=True, env=GIT_ENVIRONMENT, check=True).stdout.strip()
        fetch_head_text = (kept / "review-tools" / fetch_head).read_text()
        # The review program reads FETCH_HEAD after its own fetch in the same worktree, so an
        # after-merge fetch that wrote it could hand that program the merge commit.
        check("the after-merge fetch leaves the review tools worktree's FETCH_HEAD as the fetch "
              "before the gate wrote it",
              exit_code == 0 and RUNNER_PASSED_SUMMARY in output
              and merge_commit not in fetch_head_text and "branch 'main'" in fetch_head_text,
              f"exit {exit_code}\nFETCH_HEAD: {fetch_head_text}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = {"remove_directory": "ORIGIN"}
        exit_code, output, _, _, _ = run_case(
            scratch, "fetch-fails-after-merge", [(GATE_PASSED, 0)], routes)
        recorded_commit = "c" * 40

        def record_written(directory):
            path = suite_selection_main_commit_file(directory)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(recorded_commit + "\n")

        exit_code_recorded, output_recorded, _, _, _ = run_case(
            scratch, "fetch-fails-after-merge-with-a-record", [(GATE_PASSED, 0)], routes,
            before_the_program_runs=record_written)
        # The merge commit the recovery command's ancestor check names.
        merge_commit_text = output_recorded.partition(f"--is-ancestor {recorded_commit} ")[2].partition(";")[0]
        check("a fetch that fails after the merge, with a recorded commit: the recovery command "
              "compares with the recorded commit when it is an ancestor of the merge commit, as "
              "the after-merge test run would, and with the head commit otherwise",
              exit_code_recorded == 3
              and f"run: if git merge-base --is-ancestor {recorded_commit} " in output_recorded
              and f"; then python3 scripts/run-all-test-suites.py "
                  f"--only-suites-whose-recorded-inputs-changed-since {recorded_commit} "
                  f"{EVERY_SUITE_RUNS_ONLY_WHEN} {merge_commit_text}^1; else "
                  f"python3 scripts/run-all-test-suites.py "
                  f"--only-suites-whose-recorded-inputs-changed-since {HEAD} "
                  f"{EVERY_SUITE_RUNS_ONLY_WHEN} {merge_commit_text}^1; fi\n"
                  in output_recorded,
              f"exit {exit_code_recorded}\n{output_recorded}")

        name = "fetch-fails-after-merge-with-a-record-and-a-passing-head-test-run"
        exit_code_both, output_both, _, _, _ = run_case(
            scratch, name, [(GATE_PASSED, 0)], routes, before_the_program_runs=record_written,
            head_test_run_test_logs=[("MERGED.txt", head_test_run_record("MERGED", 0))])
        merged = merged_commit(scratch, name)
        # The merge commit the recovery command's ancestor check names.
        merge_commit_text = output_both.partition(f"--is-ancestor {recorded_commit} ")[2].partition(";")[0]
        check("a fetch that fails after the merge, with a recorded commit and a passing head "
              "test run: the recovery command compares with the first commit alone, since "
              "before the merge commit is fetched the program cannot tell whether git can read "
              "the head test run's commit or whether the runner there compares with several "
              "commits",
              exit_code_both == 3
              and f"run: if git merge-base --is-ancestor {recorded_commit} " in output_both
              and f"; then python3 scripts/run-all-test-suites.py "
                  f"--only-suites-whose-recorded-inputs-changed-since {recorded_commit} "
                  f"{EVERY_SUITE_RUNS_ONLY_WHEN} {merge_commit_text}^1; else "
                  f"python3 scripts/run-all-test-suites.py "
                  f"--only-suites-whose-recorded-inputs-changed-since {HEAD} "
                  f"{EVERY_SUITE_RUNS_ONLY_WHEN} {merge_commit_text}^1; fi\n"
                  in output_both
              and merged not in output_both,
              f"exit {exit_code_both}\n{output_both}")
        check("a fetch that fails after the merge exits 3 without a test run",
              exit_code == 3 and runner_calls(scratch, "fetch-fails-after-merge") == []
              and "could not fetch origin in " in output
              and "could not make the worktree" not in output
              and before_the_merge_queue_stop_line(output).endswith(
                  f"Otherwise, {TELL_THE_USER_WITH_THE_GIT_ERROR}\n"
                                  f"{GO_AHEAD_COUNT_ONLY[0]}"),
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "merge-commit-worktree-kept", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), git_killed_on_worktree_remove="pr10-merge-commit-on-main-worktree")
        merge_commit_worktree = (scratch / "merge-commit-worktree-kept" / "review-worktrees"
                                 / "pr10-merge-commit-on-main-worktree")
        check("an after-merge worktree that cannot be removed after a passing run exits 3, "
              "naming it and the command to remove it",
              exit_code == 3 and RUNNER_PASSED_SUMMARY in output
              and f"STOP: merged, but the worktree {merge_commit_worktree} was not removed" in output
              and f"worktree remove --force {merge_commit_worktree}" in output
              and "remove exited -9: git printed no error\n" in output
              and f"worktree remove --force {merge_commit_worktree}\nOtherwise, "
                  f"{TELL_THE_USER_WITH_THE_GIT_ERROR}" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "fetch-killed-after-merge", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), git_fails_after_merge_on=(" fetch ", "kill"))
        check("a fetch killed by a signal after the merge exits 3 without a test run",
              exit_code == 3 and runner_calls(scratch, "fetch-killed-after-merge") == []
              and "/review-tools to get the merge commit " in output
              and "could not make the worktree" not in output
              and ": git printed no error\n" in output,
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "worktree-add-killed", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT), git_fails_after_merge_on=(" worktree add ", "kill"))
        check("a git worktree add killed by a signal exits 3 without a test run",
              exit_code == 3 and runner_calls(scratch, "worktree-add-killed") == []
              and "STOP: merged, but main was not tested: git worktree add, run in "
                  f"{scratch / 'worktree-add-killed' / 'review-tools'}, could not make the "
                  f"worktree {scratch / 'worktree-add-killed' / 'review-worktrees'}"
                  "/pr10-merge-commit-on-main-worktree at the merge commit " in output
              and ": git printed no error\n" in output
              and before_the_merge_queue_stop_line(output).endswith(
                  f"Otherwise, {TELL_THE_USER_WITH_THE_GIT_ERROR}\n"
                                  f"{GO_AHEAD_COUNT_ONLY[0]}"),
              f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "runner-killed", [(GATE_PASSED, 0)], default_routes(STACKED_AND_NOT),
            runner_answer=("PASS scripts/some-test.py (1s)\n", -9))
        check("an after-merge test run killed by a signal exits 3",
              exit_code == 3 and "STOP: merged, but the test run of main at" in output
              and "exited -9" in output, f"exit {exit_code}\n{output}")

        exit_code, output, _, _, _ = run_case(
            scratch, "merge-commit-worktree-remove-exits-1", [(GATE_PASSED, 0)],
            default_routes(STACKED_AND_NOT),
            git_fails_after_merge_on=(" worktree remove ", "exit 1"))
        check("an after-merge worktree whose removal exits 1 exits 3, with git's error",
              exit_code == 3 and "was not removed: git worktree remove exited 1: fake git failed"
              in output, f"exit {exit_code}\n{output}")
        base_modified = {"exit": 1, "stderr": "GraphQL: Base branch was modified. Review and "
                                              "try the merge again. (mergePullRequest)\n"}
        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = [base_modified, {}]
        exit_code, output, gh_calls, _, waits = run_case(
            scratch, "merge-base-branch-modified-once", [(GATE_PASSED, 0)], routes)
        merges = [argv for argv in argvs(gh_calls) if argv[:2] == ["pr", "merge"]]
        check("a merge GitHub refuses once with \"Base branch was modified\" is run again 5 "
              "seconds later, the same command, and merges, exit 0",
              exit_code == 0 and merges == [EXPECTED_MERGE, EXPECTED_MERGE] and waits == [5]
              and "merge try 1 of 3: GitHub refused the merge because main moved during it; "
                  "this program runs the merge command again in 5 seconds\n" in output
              and "merge exit 0" in output,
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = base_modified
        routes["view-state"] = {"stdout": '{"state":"OPEN","mc":null}\n'}
        exit_code, output, gh_calls, _, waits = run_case(
            scratch, "merge-base-branch-modified-every-time", [(GATE_PASSED, 0)], routes)
        merges = [argv for argv in argvs(gh_calls) if argv[:2] == ["pr", "merge"]]
        check("a merge GitHub refuses with \"Base branch was modified\" every time is run 3 "
              "times, then reported as not merged with GitHub's error, exit 1",
              exit_code == 1 and len(merges) == 3 and waits == [5, 5]
              and "STOP: not merged: pull request 10 is OPEN after the merge command ran; the "
                  "merge command exited 1: GraphQL: Base branch was modified." in output
              and output.rstrip().endswith(
                  "GitHub refused the merge 3 times because main moved during it, as when other "
                  "merges run at the same time; GitHub's \"Review and try the merge again\" asks "
                  "for no new review.\nRun this program again once; if it is refused "
                  "this way again, tell the user that merges keep failing because main moves "
                  "during each one. If you are a subagent, report it to the agent that dispatched "
                  "you instead."),
              f"exit {exit_code}\n{output}")

        routes = default_routes(STACKED_AND_NOT)
        routes["pr merge"] = {"exit": 1, "stderr": "GraphQL: Pull request is not mergeable\n"}
        routes["view-state"] = {"stdout": '{"state":"OPEN","mc":null}\n'}
        exit_code, output, gh_calls, _, waits = run_case(
            scratch, "merge-refused-otherwise", [(GATE_PASSED, 0)], routes)
        merges = [argv for argv in argvs(gh_calls) if argv[:2] == ["pr", "merge"]]
        check("a merge GitHub refuses for any other reason is not run again, exit 1",
              exit_code == 1 and len(merges) == 1 and waits == [], f"exit {exit_code}\n{output}")
        merge_queue_line_cases(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        try:
            program.failed_suites_record.main(iter(["--help"]))
            help_exit = None
        except SystemExit as stop:
            help_exit = stop.code
    check("the failed suites record program reads arguments given as a one-shot iterator: "
          "--help prints help and exits 0",
          help_exit == 0 and "--print-merge-gate-notice" in printed.getvalue(),
          f"exit {help_exit}\n{printed.getvalue()}")

    if failures:
        print(f"\n{len(failures)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
