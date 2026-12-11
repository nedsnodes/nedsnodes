#!/usr/bin/env python3
"""Tests for pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py.

Each case runs the program in a scratch git repository with a fake `gh` first on PATH. The fake
answers from a routes file the case writes, keyed by its arguments joined with spaces, or by a
prefix of them when the key ends with "*"; a route that is a list answers its key's nth call with its nth entry,
and every later call with its last; it exits 1 on an unarranged call, and appends each
call's arguments to the calls file. A fake `git` beside it answers `git ls-remote` with FAKE_GIT_LS_REMOTE_STDOUT,
FAKE_GIT_LS_REMOTE_STDERR and FAKE_GIT_LS_REMOTE_EXIT, by default origin's branch at the head and branch the case's gh pr view route
names; FAKE_GIT_MERGE_TREE_EXIT makes `git merge-tree` fail with that exit code; it hands every other git command to the real git.

Run: python3 scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check-test.py
"""

import datetime
import fcntl
import importlib.util
import json
import os
import resource
import re
import shlex
import shutil
import signal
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

_stop_signal_driver_spec = importlib.util.spec_from_file_location(
    "stop_signal_sent_just_before_the_second_test_runner_output_read_driver__common",
    Path(__file__).resolve().with_name("stop_signal_sent_just_before_the_second_test_runner_output_read_driver__common.py"))
stop_signal_driver = importlib.util.module_from_spec(_stop_signal_driver_spec)
_stop_signal_driver_spec.loader.exec_module(stop_signal_driver)

PROGRAM = Path(__file__).with_name(
    "pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py")
NUMBER = 7
REVIEWS = f"api --paginate repos/{{owner}}/{{repo}}/pulls/{NUMBER}/reviews --jq .[]"
ISSUE_COMMENTS = f"api --paginate repos/{{owner}}/{{repo}}/issues/{NUMBER}/comments --jq .[]"
ROUND_RECORD_POST = f"api repos/{{owner}}/{{repo}}/issues/{NUMBER}/comments -f body="
PR_VIEW = f"pr view {NUMBER} --json url,headRefOid,headRefName,body,author"
BRANCH = "topic-branch-of-the-pull-request"
URL = f"https://github.com/o/r/pull/{NUMBER}"


def load_program():
    specification = importlib.util.spec_from_file_location("fix_round_program", PROGRAM)
    program = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(program)
    return program


ADVISOR_FIX_ROUND_INSTRUCTION = load_program().ADVISOR_FIX_ROUND_INSTRUCTION


def printed_commands(out, worktree):
    """Each command the brief prints, as an argv list. The brief starts every command with cd <worktree> &&, and a
    command runs to the end of its line, so the prose after it on that line is read as further arguments, up to
    a quote that is never closed."""
    commands = []
    for line in out.splitlines():
        for text in line.split(f"cd {shlex.quote(str(worktree))} && ")[1:]:
            lexer = shlex.shlex(text, posix=True, punctuation_chars="&")
            lexer.whitespace_split = True
            words = []
            try:
                words.extend(lexer)
            except ValueError:
                pass
            command = []
            for word in [*words, "&&"]:
                if word == "&&":
                    commands.append(command)
                    command = []
                else:
                    command.append(word)
    return [command for command in commands if command]


def runs_no_test_suites_of_its_own(out, worktree):
    """The worktree and answers paths are printed unquoted in prose, so only the program word of each printed
    command is read: a path holding spaces would otherwise split into words that name the suite runner."""
    def program_word(command):
        return command[1] if Path(command[0]).name.startswith("python") and len(command) > 1 else command[0]
    return ("Run the affected nn-test-suites" not in out
            and not any(Path(program_word(command)).parts[-2:] == ("scripts", "run-all-test-suites.py")
                        for command in printed_commands(out, worktree)))


def words_absent_from_whole_brief(out, program):
    """A search of the printed text for the checked words, with the checkout's unquoted path taken out; the path
    cases show it failing on a correct brief, since the brief's other printed paths can hold those words."""
    brief = out.replace(str(program.resolve().parents[1]), "<checkout>")
    return ("the advisor" not in brief and "run-all-test-suites.py" not in brief
            and "Run the affected nn-test-suites" not in brief)


CARRYING_OUT_USER_RULING_PARAGRAPH = (
    "When a finding asks you to change a file the instruction-file guard protects, and the fix only makes the "
    "file do what a ruling of the user's already says, the change is a user-approved-change: before each edit, "
    "write the ruling's words, quoted from the walk-minutes item or the agent-session where he gave it, with "
    "its time, into {marker}; and cite the ruling in the "
    "commit message. A change the guard's refusal lets through without a ruling, such as an obvious-error-fix, "
    "goes as that refusal says. Leave out any other change to such a file, go on with the other findings, and "
    "name that change in your report to the agent that dispatched you.")
MARKER_AT_PATH = ("the `.walk-approved` marker file {path}, where the instruction-file guard reads it for your "
                  "agent-session")
MARKER_FOUND_BY_HAND = (
    "the `.walk-approved` marker file at the root of the checkout your agent-session started in, "
    "which the instruction-file guard reads it from, not the topic-worktree's: the root git rev-parse --show-toplevel "
    "prints when run without the cd this brief puts before other commands")
STEP_5_START = ("5. Fill in the answers file {path}, which this program wrote with a line \"<n>. \" for each finding "
                "above: after each number, on the same line, open with what you did and go on with the detail: "
                "\"Fixed:\" and what you fixed, \"Does not hold:\" and why, \"Moved to pull request \" and the new pull "
                "request, for a change moved as step 3 says, or, for a fix-later finding only, \"Left for the "
                "follow-up:\" and why, which keeps it in merge-lane-2's follow-up after the merge; further lines of an "
                "entry may follow. Never commit it: ")

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
key = " ".join(sys.argv[1:])
with open(os.environ["FAKE_GH_CALLS"], "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\n")
routes = json.load(open(os.environ["FAKE_GH_ROUTES"]))
earlier_calls = sum(" ".join(json.loads(line)) == key for line in open(os.environ["FAKE_GH_CALLS"])) - 1
key = next((pattern for pattern in routes if pattern.endswith("*") and key.startswith(pattern[:-1])), key)
if key not in routes:
    sys.stderr.write("fake gh: unarranged call %r\n" % key)
    sys.exit(1)
route = routes[key]
if isinstance(route, list):
    route = route[min(earlier_calls, len(route) - 1)]
sys.stdout.write(route.get("stdout", ""))
sys.stderr.write(route.get("stderr", ""))
sys.exit(route.get("exit", 0))
'''

FAKE_GIT = r'''#!/bin/sh
for argument in "$@"; do
    if [ "$argument" = merge-tree ] && [ -n "$FAKE_GIT_MERGE_TREE_EXIT" ]; then
        printf 'fatal: the fake merge-tree failed\n' >&2
        exit "$FAKE_GIT_MERGE_TREE_EXIT"
    fi
    if [ "$argument" = ls-remote ]; then
        printf '%s\n' "$*" >> "$FAKE_GIT_LS_REMOTE_CALLS"
        printf '%s' "$FAKE_GIT_LS_REMOTE_STDOUT"
        printf '%s' "$FAKE_GIT_LS_REMOTE_STDERR" >&2
        exit "${FAKE_GIT_LS_REMOTE_EXIT:-0}"
    fi
done
exec REAL_GIT "$@"
'''

# Stands in for scripts/run-all-test-suites.py in every scratch repository's base commit. The suites that
# fail are those failing-suites.txt names in the checkout the fake sits in, so each commit decides its own;
# --only-suites-named narrows them. FAKE_RUNNER_EXIT makes it stop without a verdict. FAKE_RUNNER_NOT_RUN names
# the suites printed NOT RUN, space-separated, and FAKE_RUNNER_STOPPED prints the runner's "not run to the end" line, opening
# with FAKE_RUNNER_OPENER when set, as a runner from before the file-path opener does; the exit code stays the real
# runner's, 1 when a suite failed. FAKE_RUNNER_LOCK_FILE names a file the fake flocks as the real runner flocks its
# machine lock: held by another process, it exits 3 at once, or waits up to --wait-for-lock-seconds.
# FAKE_RUNNER_WAITS_TO_BE_STOPPED prints its own value and the fake's process id, then a line every 0.1 s, as a
# running runner prints, for far longer than a case runs, and keeps going once nothing reads its output. With
# FAKE_RUNNER_SILENT_SECONDS it first writes its process id and start time to the file
# FAKE_RUNNER_SILENT_STARTED names, then prints nothing more and ends after that many seconds, as a runner
# waiting for a suite or the machine's test lock.
FAKE_SUITE_RUNNER = r'''import fcntl, json, os, sys, time
from pathlib import Path
checkout = Path(__file__).resolve().parents[1]
arguments = sys.argv[1:]
if os.environ.get("FAKE_RUNNER_CALLS"):
    with open(os.environ["FAKE_RUNNER_CALLS"], "a") as calls:
        calls.write(json.dumps({"checkout": str(checkout), "arguments": arguments}) + "\n")
if os.environ.get("FAKE_RUNNER_LOCK_FILE"):
    lock = open(os.environ["FAKE_RUNNER_LOCK_FILE"], "a")
    wait = float(arguments[arguments.index("--wait-for-lock-seconds") + 1]) if "--wait-for-lock-seconds" in arguments else 0
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            Path(os.environ["FAKE_RUNNER_LOCK_CONTENDED_SIGNAL"]).touch()
            if time.monotonic() >= deadline:
                print("run-all-test-suites: not run \u2014 another run holds the lock", file=sys.stderr)
                sys.exit(3)
            time.sleep(0.05)
if os.environ.get("FAKE_RUNNER_WAITS_TO_BE_STOPPED"):
    if os.environ.get("FAKE_RUNNER_SILENT_SECONDS"):
        Path(os.environ["FAKE_RUNNER_SILENT_STARTED"]).write_text(f"{os.getpid()} {time.time()}")
    print(os.environ["FAKE_RUNNER_WAITS_TO_BE_STOPPED"], os.getpid(), flush=True)
    if os.environ.get("FAKE_RUNNER_SILENT_SECONDS"):
        time.sleep(float(os.environ["FAKE_RUNNER_SILENT_SECONDS"]))
        sys.exit(0)
    for _ in range(36000):
        time.sleep(0.1)
        try:
            print("fake suite runner still running", flush=True)
        except BrokenPipeError:
            pass
    sys.exit(0)
if os.environ.get("FAKE_RUNNER_EXIT"):
    print("scripts/run-all-test-suites.py: could not run")
    sys.exit(int(os.environ["FAKE_RUNNER_EXIT"]))
listed = checkout / "failing-suites.txt"
failing = listed.read_text().split() if listed.exists() else []
if "--only-suites-named" in arguments:
    failing = [suite for suite in failing if suite in arguments[arguments.index("--only-suites-named") + 1:]]
for suite in failing:
    print(f"FAIL {suite} exit 1 (0.1s)")
if os.environ.get("FAKE_RUNNER_STOPPED"):
    opener = os.environ.get("FAKE_RUNNER_OPENER", "scripts/run-all-test-suites.py")
    print(f"{opener}: not run to the end — stopped by SIGTERM.")
    sys.exit(1 if failing else 2)
print(f"{len(failing)} failed:")
for suite in failing:
    print(f"FAIL {suite} exit 1 \u2014 log /logs/{suite}.log")
not_run = os.environ.get("FAKE_RUNNER_NOT_RUN", "").split()
if not_run:
    print(f"{len(not_run)} not run; each line says why, and each log what to do:")
    for suite in not_run:
        print(f"NOT RUN {suite} did not start: bwrap failed — log /logs/{suite}.log")
print(f"SUMMARY: {len(failing)} failed")
sys.exit(1 if failing else 2 if not_run else 0)
'''

# Stands in for scripts/branch-conflict-check.py in every scratch repository's base commit. FAKE_CONFLICT_CHECK
# picks its report: unset or "clean" for no conflict, "replace" or "rebase" for a conflict with that answer,
# "fail" for a run that could not answer, "crash" for an uncaught exception, which Python ends with exit 1 and no
# verdict, "killed" for a run a signal ended before it printed anything, and "replace-then-exit-2" and
# "replace-then-killed" for a run that printed a replace answer and then failed. FAKE_CONFLICT_CHECK_CALLS records its arguments.
FAKE_CONFLICT_CHECK = r'''import json, os, sys
if os.environ.get("FAKE_CONFLICT_CHECK_CALLS"):
    with open(os.environ["FAKE_CONFLICT_CHECK_CALLS"], "a") as calls:
        calls.write(json.dumps(sys.argv[1:]) + "\n")
kind = os.environ.get("FAKE_CONFLICT_CHECK", "clean")
if kind == "clean":
    print("VERDICT: CLEAN -- abc does not conflict with origin/main. Nothing to do.")
    sys.exit(0)
if kind == "fail":
    print("UNFETCHED: git fetch origin failed; do not act on any conflict answer until a run succeeds.")
    sys.exit(2)
if kind == "crash":
    raise RuntimeError("the fake conflict check crashed")
if kind == "killed":
    import signal
    os.kill(os.getpid(), signal.SIGTERM)
print("VERDICT: CONFLICT -- abc conflicts with origin/main.")
print("ANSWER: %s -- the fake's answer." % kind)
print("Cut a new nn-topic-branch from current origin/main.", flush=True)
if kind == "replace-then-exit-2":
    sys.exit(2)
if kind == "replace-then-killed":
    import signal
    os.kill(os.getpid(), signal.SIGTERM)
sys.exit(1)
'''

# Stands in for scripts/agent-seat-worktree-create-with-owner-file.py in every scratch repository's base commit:
# it adds a worktree on the branch it is given beside the repository, under creator-worktrees, and prints its
# path. FAKE_CREATOR=fail makes it refuse as the creator does, and FAKE_CREATOR=killed has a signal end it
# before it prints anything; FAKE_CREATOR_CALLS records its arguments.
FAKE_WORKTREE_CREATOR = r'''import json, os, subprocess, sys
from pathlib import Path
if os.environ.get("FAKE_CREATOR_CALLS"):
    with open(os.environ["FAKE_CREATOR_CALLS"], "a") as calls:
        calls.write(json.dumps(sys.argv[1:]) + "\n")
if os.environ.get("FAKE_CREATOR") == "fail":
    sys.stderr.write("agent-seat-worktree-create-with-owner-file: REFUSED: the fake refuses.\n")
    sys.exit(2)
if os.environ.get("FAKE_CREATOR") == "killed":
    import signal
    os.kill(os.getpid(), signal.SIGTERM)
common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                        capture_output=True, text=True, check=True).stdout.strip()
path = Path(common).parent.parent / "creator-worktrees" / sys.argv[1]
subprocess.run(["git", "worktree", "add", "--quiet", str(path), sys.argv[1]], check=True)
print(path)
'''

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("     " + detail.replace("\n", "\n     "))


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], check=True,
                          capture_output=True, text=True).stdout.strip()


def commit_file(directory, name, text, message):
    (directory / name).write_text(text)
    git(directory, "add", name)
    git(directory, "commit", "-q", "-m", message)
    return git(directory, "rev-parse", "HEAD")


def scratch_repository(root):
    repository = root / "repository"
    repository.mkdir()
    git(repository, "init", "-q", "-b", BRANCH)
    git(repository, "config", "user.email", "test@example.invalid")
    git(repository, "config", "user.name", "test")
    (repository / ".gitignore").write_text(PROJECT_GITIGNORE.read_text())
    (repository / "scripts").mkdir()
    (repository / "scripts" / "run-all-test-suites.py").write_text(FAKE_SUITE_RUNNER)
    (repository / "scripts" / "branch-conflict-check.py").write_text(FAKE_CONFLICT_CHECK)
    (repository / "scripts" / "agent-seat-worktree-create-with-owner-file.py").write_text(FAKE_WORKTREE_CREATOR)
    git(repository, "add", ".gitignore", "scripts/run-all-test-suites.py", "scripts/branch-conflict-check.py",
        "scripts/agent-seat-worktree-create-with-owner-file.py")
    base = commit_file(repository, "base.txt", "base\n", "base")
    git(repository, "branch", "main-line")
    frozen_head = commit_file(repository, "hook.py", "one\n", "topic work")
    git(repository, "checkout", "-q", "main-line")
    main_tip = commit_file(repository, "main.txt", "main\n", "main work")
    git(repository, "update-ref", "refs/remotes/origin/main", main_tip)
    git(repository, "checkout", "-q", BRANCH)
    return repository, base, frozen_head


def review(state="CHANGES_REQUESTED", commit_id=None, login="ned-review-merge", review_id=11,
           body="REQUEST_CHANGES\n\n**Blocking: 2**\n\nBoth inline."):
    return {"id": review_id, "user": {"login": login}, "state": state, "commit_id": commit_id,
            "html_url": f"{URL}#pullrequestreview-{review_id}", "body": body}


def comment(path, body, line=12, comment_id=1):
    return {"id": comment_id, "path": path, "line": line, "body": body,
            "html_url": f"{URL}#discussion_r{comment_id}"}


BLOCKING_COMMENTS = [
    comment("hook.py", "**Blocks.** hook.py swallows the error.", comment_id=1),
    comment("hook.py", "A non-blocking note.", comment_id=2),
    comment("test.py", "**Blocks.** no case for the timeout.", line=None, comment_id=3),
]


def gh_calls(root):
    return [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]


def round_record(frozen_head, review_ids, comment_id=900, wording="every finding", settled_comment_ids=None):
    """An issue comment as GitHub returns it, holding the record --check posts when a round ends; wording "without a
    commit" is the record earlier versions posted only for a round with no commit, and settled_comment_ids, when
    given, are the findings the record names as settled."""
    settled = ("" if settled_comment_ids is None else
               f" Settled findings' comment ids: {' '.join(map(str, settled_comment_ids)) or 'none'}.")
    return {"id": comment_id, "html_url": f"{URL}#issuecomment-{comment_id}",
            "body": f"Fix-round answered {wording}: frozen-head {frozen_head}, reviews "
                    f"{' '.join(map(str, review_ids))}.{settled}\nSomething else on the next line."}


def lines(objects):
    return "".join(json.dumps(item) + "\n" for item in objects)


def routes_for(head, reviews, comments=BLOCKING_COMMENTS, review_id=11, author=None):
    """author is the pull request's author as gh pr view prints it, such as {"login": "ned-review-merge"}; None
    leaves the field out."""
    view = {"url": URL, "headRefOid": head, "headRefName": BRANCH}
    if author is not None:
        view["author"] = author
    return {
        PR_VIEW: {"stdout": json.dumps(view)},
        REVIEWS: {"stdout": lines(reviews)},
        ISSUE_COMMENTS: {"stdout": ""},
        ROUND_RECORD_POST + "*": {"stdout": "{}"},
        f"api --paginate repos/{{owner}}/{{repo}}/pulls/{NUMBER}/reviews/{review_id}/comments --jq .[]":
            {"stdout": lines(comments)},
    }


def origin_branch_line_of_pull_request_view_route(routes):
    """git ls-remote's line for the head and branch the gh pr view route names, or "" when it names none."""
    try:
        facts = json.loads(routes.get(PR_VIEW, {}).get("stdout", ""))
    except json.JSONDecodeError:
        return ""
    if not isinstance(facts, dict) or not facts.get("headRefOid") or not facts.get("headRefName"):
        return ""
    return f"{facts['headRefOid']}\trefs/heads/{facts['headRefName']}\n"


def program_command_and_environment(root, routes, arguments, path_has_gh, environment_extra, program):
    bin_directory = root / "bin"
    bin_directory.mkdir(exist_ok=True)
    (bin_directory / "gh").write_text(FAKE_GH)
    (bin_directory / "gh").chmod(0o755)
    (bin_directory / "git").write_text(FAKE_GIT.replace("REAL_GIT", shlex.quote(shutil.which("git"))))
    (bin_directory / "git").chmod(0o755)
    (root / "routes.json").write_text(json.dumps(routes))
    (root / "calls.jsonl").write_text("")
    (root / "ls-remote-calls.txt").write_text("")
    environment = dict(os.environ, FAKE_GH_ROUTES=str(root / "routes.json"),
                       FAKE_GH_CALLS=str(root / "calls.jsonl"),
                       FAKE_GIT_LS_REMOTE_CALLS=str(root / "ls-remote-calls.txt"),
                       FAKE_GIT_LS_REMOTE_STDOUT=origin_branch_line_of_pull_request_view_route(routes))
    git_only_directory = root / "git-only-bin"
    if not git_only_directory.exists():
        git_only_directory.mkdir()
        (git_only_directory / "git").symlink_to(shutil.which("git"))
    environment["PATH"] = (f"{bin_directory}{os.pathsep}{environment['PATH']}" if path_has_gh
                           else str(git_only_directory))
    environment.update(environment_extra or {})
    return [sys.executable, str(program), str(NUMBER), *arguments], environment


def run(root, repository, routes, *arguments, path_has_gh=True, environment_extra=None, program=PROGRAM):
    command, environment = program_command_and_environment(root, routes, arguments, path_has_gh,
                                                           environment_extra, program)
    completed = subprocess.run(command, cwd=repository, capture_output=True, text=True, env=environment,
                               timeout=120)
    return completed.returncode, completed.stdout, completed.stderr


def printed_commands_exit_codes(command_lines, printed_for, run_in):
    """Each command line's exit code, run in order by the shell with the directory printed_for replaced by run_in;
    recorded, not raised, so that a failing command fails its case and the other cases still run."""
    return [subprocess.run(line.replace(str(printed_for), str(run_in)), shell=True, capture_output=True).returncode
            for line in command_lines]


def run_printed_command(root, routes, text, line_start, directory=None):
    """Run the command a refusal or brief printed on the line of text that starts with line_start, its arguments
    taken from that line as an agent copying it would take them, in the directory its cd names, or else in
    directory; return run's result with the line, or None when no line starts so."""
    line = next((line for line in text.splitlines() if line.startswith(line_start)), None)
    if line is None:
        return None
    change_directory, _, command = line.rpartition(" && ")
    words = shlex.split(command)
    if words[:3] != ["python3", f"{PROGRAM.resolve()}", str(NUMBER)]:
        return None
    where = Path(change_directory.removeprefix("cd ")) if change_directory else directory
    return (*run(root, where, routes, *words[3:]), line)


WRITE_GUARD = Path(__file__).resolve().parents[1] / ".claude" / "guard-hooks" / "session-location-write-guard.py"
PROJECT_GITIGNORE = Path(__file__).resolve().parents[1] / ".gitignore"
ANSWERS_NAME = f"fix-round-answers-pull-request-{NUMBER}.md"


def run_write_guard(worktree, file_path, tool_name="Edit"):
    """Return the exit code of the project's write guard on an Edit or Write payload from a session in the worktree."""
    tool_input = ({"file_path": file_path, "old_string": "one", "new_string": "two"} if tool_name == "Edit"
                  else {"file_path": file_path, "content": "1. Fixed.\n"})
    payload = {"cwd": str(worktree), "tool_name": tool_name, "tool_input": tool_input}
    return subprocess.run([sys.executable, str(WRITE_GUARD)], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=60).returncode


def answers_file(root, text):
    path = root / "answers.md"
    path.write_text(text)
    return str(path)


# The flag the agent passes once the agent that dispatched it has checked the new shared names.
CONFIRMED = "--confirm-dispatching-agent-checked-new-shared-names"
HEADING = "New shared names: send these to the new-name-propose-and-check-fresh-agent subagent"
GOOD_ANSWERS = "1. Fixed: the error is raised,\n   and a case covers it.\n2. Fixed: added the timeout case.\n"


def case(name, body):
    with tempfile.TemporaryDirectory() as directory:
        # git prints resolved paths, and the Mac's temporary directory is behind the /var -> /private/var
        # symlink. Every case starts behind a symlink of its own, so ned-box meets the Mac's condition too.
        (Path(directory) / "real").mkdir()
        (Path(directory) / "behind-a-symlink").symlink_to(Path(directory) / "real")
        root = (Path(directory) / "behind-a-symlink").resolve()
        repository, base, frozen_head = scratch_repository(root)
        body(root, repository, base, frozen_head)


def brief_cases(root, repository, base, frozen_head):
    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]))
    check("brief: exit 0 for a changes-requested review of the current head", code == 0, err)
    check("brief: names the frozen-head", f"Frozen-head: {frozen_head}" in out, out)
    topic_git_directory = Path(git(repository, "rev-parse", "--absolute-git-dir"))
    check("brief: records the frozen-head in the topic-worktree's git directory, so the checkout-freshness check "
          "leaves the round's merge of origin/main out",
          frozen_head in load_program().frozen_heads_record.pull_request_fix_round_frozen_head_record_read_all(
              topic_git_directory), str(topic_git_directory))
    check("brief: the first changes-requested review's brief does not ask for the advisor",
          ADVISOR_FIX_ROUND_INSTRUCTION not in out, out)
    check("brief: carries both blocking findings word for word, in order, and not the note",
          out.index("hook.py swallows") < out.index("no case for the timeout")
          and "A non-blocking note" not in out and "1. hook.py:12" in out and "2. test.py (" in out, out)
    in_worktree = f"cd {repository} && "
    check("brief: step 5 names the answers file at the root of the pull request's topic-worktree, by its whole path",
          STEP_5_START.format(path=repository / ANSWERS_NAME) in out, out)
    check("brief: writes the answers file with a line \"<n>. \" per finding and nothing else",
          (repository / ANSWERS_NAME).read_text() == "1. \n2. \n", (repository / ANSWERS_NAME).read_text())
    code, check_out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]), "--check")
    check("check: the answers file as the brief wrote it, with no answer filled in, refuses with exit 1, naming "
          "each finding without an entry",
          code == 1 and "has no entry for finding 1, 2;" in err, err + check_out)
    check("brief: names no path in git's directory, where the write guard refuses the answers file",
          "/.git/" not in out, out)
    check("brief: the check command has no --answers, and starts in the topic-worktree",
          f"6. Run the check: {in_worktree}python3 {PROGRAM.resolve()} {NUMBER} --check\n" in out
          and "--answers" not in out, out)
    check("brief: names the conflict check and then the check command, and no test run of its own, since "
          "the check runs the suites",
          out.index(f"branch-conflict-check.py --pull-request {NUMBER}") < out.index(f"{NUMBER} --check")
          and runs_no_test_suites_of_its_own(out, repository)
          and "Before the push, the check runs the nn-test-suites" in out, out)
    check("brief: says what to do when the check refuses and when a step fails after the push",
          "git commit --amend is allowed before the push" in out
          and "do not push again or rewrite the branch" in out, out)
    check("brief: step 3 lets a change that fails review move to its own pull request, answered by naming it",
          "should not land with the rest, you may move that change to a pull request of its own" in out
          and "entry that starts \"Moved to pull request \"" in out
          and out.index("3. Change nothing else") < out.index("Moved to pull request")
          < out.index("4. Put every change")
          and "\"Moved to pull request \" and the new pull request, for a change moved as step 3 says" in out
          and f"{NUMBER} --move-change-to-own-pull-request-cut-new-topic-branch <new topic branch> [<path> ...]" in out
          and f"{NUMBER} --move-change-to-own-pull-request-finish --title <title> --body-file <description file>" in out
          and f"puts you back on {BRANCH}." in out
          and "only partly moved; do not stage or commit it: the finish step does both, and refuses when the new "
              "topic branch already holds a commit." in out
          and f"run: {in_worktree}python3 {PROGRAM.resolve()} {NUMBER} --move-change-to-own-pull-request-cut" in out
          and f"run: {in_worktree}python3 {PROGRAM.resolve()} {NUMBER} --move-change-to-own-pull-request-finish" in out
          and "git switch" not in out.split("3. Change nothing else")[1].split("4. Put every change")[0], out)
    # This test and the program it runs have the same parent processes, apart from the program's own.
    marker_path = load_program().instruction_file_guard_walk_approved_marker_file_path_for_nearest_claude_parent_process()
    paragraph = CARRYING_OUT_USER_RULING_PARAGRAPH.format(
        marker=MARKER_AT_PATH.format(path=marker_path) if marker_path else MARKER_FOUND_BY_HAND)
    check("brief: rule 2 says a fix that carries out a user ruling in a guarded-file is a user-approved-change",
          "\n   " + paragraph + "\n3. Change nothing else" in out
          and out.index("2. Check each finding") < out.index(paragraph), out)
    check("brief: a replace answer found during the round stops the subagent, which hands it back to the author",
          "If it reports VERDICT: CONFLICT with ANSWER: replace, stop and tell the agent that dispatched you what "
          f"it printed: that agent runs python3 {PROGRAM.resolve()} {NUMBER} again" in out
          and out.index("ANSWER: replace") < out.index("2. Check each finding")
          and "take none of steps 2 to 8" not in out, out)
    check("brief: a conflict defers to the conflict check's report",
          "If it reports VERDICT: CONFLICT with any other answer, do what its report says." in out
          and "merge origin/main as its report says" not in out and "--after-conflict-merge" not in out, out)
    check("brief: step 1 says when to merge origin/main, with the command, and that a conflict stops the "
          "round for the replace route, after the conflict check and before any change",
          "Then, if a finding can be fixed or tested only with what origin/main has and the branch lacks" in out
          and f"before changing anything: {in_worktree}git fetch origin && git merge --no-edit origin/main\n" in out
          and "Resolve nothing by hand and change nothing in the merge's commit" in out
          and f"If git stops on a conflict, run {in_worktree}git merge --abort, then stop" in out
          and f"runs python3 {PROGRAM.resolve()} {NUMBER} again, which prints the replace route." in out
          and "Merge nothing but origin/main." in out
          and out.index("If it reports VERDICT: CONFLICT with any other answer") < out.index("git merge --no-edit")
          < out.index("2. Check each finding"), out)
    check("brief: step 4 puts the one commit after the merge, and lets the merge alone be the fix",
          "4. Put every change in one commit on top of the branch as step 1 left it, after the merge when step 1 "
          "made one. If no finding holds, or the merge alone fixes every finding that holds, make no commit of "
          "your own." in out, out)
    check("brief: says what to do when the push itself fails, and numbers the steps after the check on",
          "7. When it passes with a commit not yet pushed" in out and "8. If anything fails after the push" in out
          and "9. " not in out and "step 7" not in out
          and "If the push itself fails, do not retry it by force or rewrite the branch: tell "
          "merge-lane-2 with SendMessage what git printed." in out, out)

    check("brief: tells the author to do what a final report holding new shared names asks, before what the cleanup paragraph calls for",
          f"as it does when it lists new shared names under the heading `{HEADING}`: do what that line says "
          "before anything the next paragraph calls for." in out
          and out.index("For the author: dispatch") < out.index(f"`{HEADING}`")
          < out.index("For the author, when the subagent has finished"), out)
    check("brief: tells the author to dispatch a fork without worktree isolation, to work in the topic-worktree",
          "subagent_type: \"fork\") with run_in_background: true and no isolation parameter at all" in out
          and f"own topic-worktree, {repository}." in out and "isolation: \"worktree\"" not in out, out)
    check("brief: the subagent works on the pull request's branch, every command starting in the topic-worktree",
          f"run in the pull request's topic-worktree {repository}, on its branch {BRANCH} at the frozen-head" in out
          and f"1. Before changing anything, run: {in_worktree}python3 scripts/branch-conflict-check.py" in out
          and f"push once, with: {in_worktree}git push origin HEAD:{BRANCH}" in out
          and "\n0. " not in out and "git switch" not in out, out)
    check("brief: has the author remove nothing by hand, and names the cleaner that removes the worktree",
          "remove nothing by hand. scripts/clean-worktrees.py removes" in out
          and "git worktree remove" not in out and "git branch -D" not in out, out)
    check("brief: the author's lines come before the subagent's rules of the round",
          out.index("For the author: dispatch") < out.index("For the author, when the subagent has finished")
          < out.index("For the subagent, the rules of the round") < out.index("1. Before changing anything"), out)

    spaced = root / "checkout with space"
    shutil.copytree(repository, spaced)
    (spaced / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    code, spaced_out, err = run(root, spaced, routes_for(frozen_head, [review(commit_id=frozen_head)]), "--check")
    check("check: reads the default answers file in a worktree whose path has a space",
          code == 0 and "Nothing pushed" in spaced_out, err + spaced_out)

    dollar_worktree = root / "dollar-worktree"
    git(repository, "branch", "topic$name", frozen_head)
    git(repository, "worktree", "add", "-q", str(dollar_worktree), "topic$name")
    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[PR_VIEW] = {"stdout": json.dumps({"url": URL, "headRefOid": frozen_head, "headRefName": "topic$name"})}
    code, dollar_out, err = run(root, repository, routes)
    check("brief: a branch name the shell would expand is shell-quoted in the push command",
          code == 0 and f"cd {dollar_worktree} && git push origin HEAD:'topic$name'" in dollar_out, err + dollar_out)
    git(repository, "worktree", "remove", "--force", str(dollar_worktree))

    outside = root / "not-a-checkout"
    outside.mkdir()
    code, out, err = run(root, outside, routes_for(frozen_head, [review(commit_id=frozen_head)]), "--check")
    check("check: outside a git worktree, with no --answers, refuses with exit 1, naming the worktree to use",
          code == 1 and "must run in the worktree or checkout of pull request 7's branch" in err
          and "Change to that worktree" in err and "--answers" not in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head),
                      review(state="COMMENTED", login="someone-else", review_id=12)]))
    check("brief: a later review by another account does not hide merge-lane-2's", code == 0, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head), review(state="PENDING", review_id=12)]))
    check("brief: an unsubmitted pending review by merge-lane-2's account is passed over", code == 0, err)

    code, out, err = run(root, repository, routes_for(frozen_head, [review(login="someone-else")]))
    check("brief: no review by merge-lane-2 refuses with exit 1",
          code == 1 and "no review by ned-review-merge" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head),
                      review(state="APPROVED", commit_id=frozen_head, review_id=12)]))
    check("brief: a later approval means no fix-round, exit 1",
          code == 1 and "is APPROVED, not CHANGES_REQUESTED" in err
          and "tell merge-lane-2 why not, with SendMessage" in err, err)

    reposted = dict(routes_for(frozen_head, [review(commit_id=frozen_head, body="Two blockers."),
                                             review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                                                    body="REQUEST_CHANGES\n\n**Blocking: 2**\n\nNow inline.")],
                               comments=[BLOCKING_COMMENTS[1]]),
                    **comments_route(12, [BLOCKING_COMMENTS[0], BLOCKING_COMMENTS[2]]))
    code, out, err = run(root, repository, reposted)
    check("brief: blockers re-posted in a later comment-only review of the same commit are read",
          code == 0 and "Blocking findings (2)" in out and "hook.py swallows the error" in out
          and "no case for the timeout" in out and f"Frozen-head: {frozen_head}" in out, err + out)
    check("brief: names the changes-requested review and the later one",
          f"{URL}#pullrequestreview-11 and {URL}#pullrequestreview-12" in out, out)

    miscounted = dict(reposted, **{REVIEWS: {"stdout": lines([
        review(commit_id=frozen_head, body="Two blockers."),
        review(state="COMMENTED", commit_id=frozen_head, review_id=12, body="REQUEST_CHANGES\n\n**Blocking: 3**\n")])}})
    code, out, err = run(root, repository, miscounted)
    check("brief: a later review's stated count is checked against its own marked comments",
          code == 1 and "says **Blocking: 3**" in err and "2 of its own inline comments" in err
          and "change nothing and push nothing" in err
          and f"naming its changes-requested review, {URL}#pullrequestreview-11" in err, err)

    added = dict(routes_for(frozen_head, [review(commit_id=frozen_head),
                                          review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                                                 body="REQUEST_CHANGES\n\n**Blocking: 1**\n\nOne more.")]),
                 **comments_route(12, [comment("run.py", "**Blocks.** run.py drops the exit code.",
                                               line=40, comment_id=4)]))
    code, out, err = run(root, repository, added)
    check("brief: a later review of the same commit that adds a blocker, with its own count, is read",
          code == 0 and "Blocking findings (3)" in out and "run.py drops the exit code" in out, err + out)

    duplicate = dict(routes_for(frozen_head, [review(commit_id=frozen_head),
                                              review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                                                     body="Re-posting one.")]),
                     **comments_route(12, [dict(BLOCKING_COMMENTS[0], id=5,
                                                html_url=f"{URL}#discussion_r5")]))
    code, out, err = run(root, repository, duplicate)
    check("brief: a blocker re-posted with the same path, line and body counts once",
          code == 0 and "Blocking findings (2)" in out
          and out.count("hook.py swallows the error") == 1, err + out)

    moved = dict(routes_for(frozen_head, [review(commit_id=frozen_head),
                                          review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                                                 body="Now inline.")],
                            comments=[BLOCKING_COMMENTS[1]]),
                 **comments_route(12, [BLOCKING_COMMENTS[0], BLOCKING_COMMENTS[2]]))
    code, out, err = run(root, repository, moved)
    check("brief: a changes-requested review's count with no marked comment is checked against the later ones",
          code == 0 and "Blocking findings (2)" in out, err + out)

    second_round = dict(routes_for(frozen_head, [review(commit_id=base, review_id=10),
                                                 review(commit_id=frozen_head, review_id=11)]),
                        **comments_route(10, [comment("old.py", "**Blocks.** an earlier round's finding.",
                                                      comment_id=9)]))
    code, out, err = run(root, repository, second_round)
    check("brief: with two changes-requested reviews of different commits, only the latest sets the round",
          code == 0 and f"Frozen-head: {frozen_head}" in out and "Blocking findings (2)" in out
          and "an earlier round's finding" not in out, err + out)
    check("brief: the second changes-requested review's brief does not ask for the advisor",
          code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)

    def earlier_rounds(count):
        return [review(commit_id=f"earlier-head-{review_id}", review_id=review_id)
                for review_id in range(11 - count, 11)]

    code, out, err = run(root, repository, routes_for(
        frozen_head, earlier_rounds(2) + [review(commit_id=frozen_head, review_id=11)]))
    check("brief: the third changes-requested review's brief asks for the advisor, word for word, before the findings",
          code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1
          and f"The round's reviews: {URL}#pullrequestreview-11\n\n{ADVISOR_FIX_ROUND_INSTRUCTION}\n\n" in out
          and out.index(f"The round's reviews: {URL}#pullrequestreview-11\n\n{ADVISOR_FIX_ROUND_INSTRUCTION}\n\n")
          < out.index("Blocking findings (2)") < out.index("For the subagent, the rules of the round"), err + out)
    code, out, err = run(root, repository, routes_for(
        frozen_head, earlier_rounds(2) + [review(commit_id=frozen_head, review_id=11),
                                          review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                                                 body="Noted.")]) | comments_route(12, []))
    check("brief: a comment-only review after the third changes-requested review keeps the advisor sentence",
          code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)
    for uncounted_state in ["COMMENTED", "DISMISSED"]:
        uncounted = review(state=uncounted_state, commit_id=base, review_id=8, body="Held for the user.")
        code, out, err = run(root, repository, routes_for(
            frozen_head, [review(commit_id=base, review_id=9), uncounted,
                          review(commit_id=frozen_head, review_id=11)]))
        check(f"brief: a {uncounted_state} review of an earlier commit does not make the second "
              "changes-requested review's brief ask for the advisor",
              code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)
        code, out, err = run(root, repository, routes_for(
            frozen_head, [review(commit_id=base, review_id=9), uncounted,
                          review(commit_id="earlier-head-10", review_id=10),
                          review(commit_id=frozen_head, review_id=11)]))
        check(f"brief: a {uncounted_state} review of an earlier commit leaves the advisor sentence "
              "on the third changes-requested review's brief",
              code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)
    code, out, err = run(root, repository, routes_for(
        frozen_head, earlier_rounds(3) + [review(commit_id=frozen_head, review_id=11)]))
    check("brief: the fourth changes-requested review's brief does not ask for the advisor",
          code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)
    code, out, err = run(root, repository, routes_for(
        frozen_head, earlier_rounds(2) + [review(commit_id=frozen_head, review_id=11)]),
        "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("check: the third round's check passes and prints no advisor sentence",
          code == 0 and "Nothing pushed" in out and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head),
                      review(state="COMMENTED", commit_id=base, review_id=12)]))
    check("brief: a later comment-only review of another commit means no fix-round, exit 1",
          code == 1 and f"is COMMENTED on commit {base}, not CHANGES_REQUESTED" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head),
                      review(state="COMMENTED", commit_id=frozen_head, review_id=12),
                      review(state="APPROVED", commit_id=frozen_head, review_id=13)]))
    check("brief: an approval after a comment-only review still means no fix-round, exit 1",
          code == 1 and "is APPROVED, not CHANGES_REQUESTED" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(state="COMMENTED", commit_id=frozen_head, body="Read the new comments.")]))
    check("brief: comment-only reviews with no changes-requested review mean no fix-round, exit 1",
          code == 1 and "is COMMENTED on commit" in err, err)

    # On a pull request ned-review-merge opened, GitHub takes its verdicts only as COMMENT reviews.
    merge_account_author = {"login": "ned-review-merge"}
    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(state="COMMENTED", commit_id=frozen_head)], author=merge_account_author))
    check("brief: merge-lane-2's COMMENT review opening with REQUEST_CHANGES, on a pull request ned-review-merge "
          "opened, briefs a fix-round from its blocking findings",
          code == 0 and "hook.py swallows the error" in out and "no case for the timeout" in out, err + out)

    for author, whose in (({"login": "another-seat-account"}, "another account opened"),
                          (None, "whose author GitHub does not name, as for a deleted account")):
        code, out, err = run(root, repository, routes_for(
            frozen_head, [review(state="COMMENTED", commit_id=frozen_head)], author=author))
        check(f"brief: merge-lane-2's only review, a COMMENT review opening with REQUEST_CHANGES, on a pull request "
              f"{whose}, is no round, exit 1",
              code == 1 and "is COMMENTED on commit" in err and "not CHANGES_REQUESTED" in err, err + out)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(state="COMMENTED", commit_id=frozen_head),
                      review(state="COMMENTED", commit_id=frozen_head, review_id=12,
                             body="APPROVE\n\nThe fix holds.")], author=merge_account_author))
    check("brief: a later COMMENT review opening with APPROVE closes that round, exit 1",
          code == 1 and "is COMMENTED on commit" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(state="APPROVED", commit_id=base, review_id=9, body="APPROVE\n\nFine."),
                      review(state="COMMENTED", commit_id=frozen_head)]))
    check("brief: a COMMENT review opening with REQUEST_CHANGES, after an APPROVED review, is no round on a pull "
          "request another account opened, exit 1",
          code == 1 and "is COMMENTED on commit" in err, err)

    without_state = review(commit_id=frozen_head, review_id=12)
    del without_state["state"]
    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head), without_state]))
    check("brief: a merge-lane-2 review without a state, whose verdict cannot be read, fails with exit 2 and "
          "briefs no round",
          code == 2 and out == "" and err.startswith("FAILED: GitHub returned a review by ned-review-merge without a "
                                                     "state, so its verdict cannot be read: "), err + out)

    code, out, err = run(root, repository, routes_for(base, [review(commit_id=frozen_head)]))
    check("brief: a head that moved past the reviewed commit refuses with exit 1, and with the topic-worktree "
          "elsewhere names no --check command",
          code == 1 and "already pushed" in err and "--check" not in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head)], comments=[BLOCKING_COMMENTS[1]]))
    check("brief: a review with no **Blocks.** comment refuses with exit 1",
          code == 1 and "none of its 1 inline comments" in err, err)

    for spelling in ["**Blocks.**", "**Blocks:**", "**Blocks**", "**Blocks** (fast-read hold)",
                     "**Blocks the merge.**", "  **Blocks.**"]:
        code, out, err = run(root, repository, routes_for(
            frozen_head, [review(commit_id=frozen_head, body="REQUEST_CHANGES\n\n**Blocking: 1**\n")],
            comments=[comment("hook.py", f"{spelling} the spelling under test.")]))
        check(f"brief: a comment starting {spelling!r} is a blocking finding",
              code == 0 and "Blocking findings (1)" in out and "the spelling under test" in out, err + out)

    mixed = [comment("a.py", "**Blocks.** first.", comment_id=21),
             comment("b.py", "**Blocks.** second.", comment_id=22),
             comment("c.py", "**Blocks** (cold-read-fast-read hold on the docstring) third.", comment_id=23),
             comment("d.py", "**Blocks** (cold-read-fast-read hold on the progress line) fourth.", comment_id=24),
             comment("e.py", "Non-blocking. A note.", comment_id=25)]
    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head, body="REQUEST_CHANGES\n\n**Blocking: 4**\n\nFour findings block.")],
        comments=mixed))
    check("brief: a review mixing **Blocks.** and **Blocks** (...) counts all four, as pull request 2145's did",
          code == 0 and "Blocking findings (4)" in out
          and all(word in out for word in ["first.", "second.", "third.", "fourth."])
          and "A note." not in out, err + out)

    for body in ["**Blocking** is not the mark.", "**Blockset** is not the mark.",
                 "**Blocks unclosed is not bold.", "Note: **Blocks.** in the middle is not the mark.",
                 "**Blocks\nacross a line** is not the mark."]:
        code, out, err = run(root, repository, routes_for(
            frozen_head, [review(commit_id=frozen_head, body="no count stated")],
            comments=[comment("hook.py", body)]))
        check(f"brief: a comment starting {body.splitlines()[0][:20]!r} is not a blocking finding",
              code == 1 and "none of its 1 inline comments starts with the bold word **Blocks**" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head, body="REQUEST_CHANGES\n\n**Blocking: 3**\n")]))
    check("brief: a stated blocking count that differs from the marked comments refuses",
          code == 1 and "says **Blocking: 3**" in err and "2 of its own inline comments" in err, err)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head, body="no count stated")]))
    check("brief: a body without a stated count is accepted", code == 0, err)

    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=None)]))
    check("brief: a review without a commit_id fails with exit 2",
          code == 2 and "carries no commit_id" in err, err)

    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[REVIEWS] = {"exit": 1, "stderr": "HTTP 502"}
    code, out, err = run(root, repository, routes)
    check("brief: a gh failure fails with exit 2 and gh's message",
          code == 2 and "HTTP 502" in err and "only the user can log gh in" in err
          and "Otherwise, tell the user this whole message" in err, err)

    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[REVIEWS] = {"stdout": "not json\n"}
    code, out, err = run(root, repository, routes)
    check("brief: gh output that is not JSON fails with exit 2",
          code == 2 and "not JSON" in err, err)

    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[PR_VIEW] = {"stdout": json.dumps({"url": URL})}
    code, out, err = run(root, repository, routes)
    check("brief: gh pr view without headRefOid or headRefName names the whole command and both fields, exit 2",
          code == 2 and f"gh {PR_VIEW} printed JSON in which these fields are missing or empty: "
          "headRefOid, headRefName. Run " in err
          and f"Run gh {PR_VIEW} yourself: if it now prints an object with all three fields filled in, "
          f"run python3 {PROGRAM.resolve()} {NUMBER} again.\n" in err
          and "This program stopped at the step named above." in err, err)

    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[PR_VIEW] = {"stdout": json.dumps({"url": URL, "headRefOid": frozen_head})}
    code, out, err = run(root, repository, routes)
    check("brief: gh pr view without headRefName names only that field, exit 2",
          code == 2 and "missing or empty: headRefName. Run " in err, err)

    for printed, expected in (("not json", f"gh {PR_VIEW} printed output that is not JSON; Python's JSON "
                                           "parser said: Expecting value"),
                              ("not json", "The output began: 'not json'"),
                              ("[1, 2]", "printed JSON that is not an object with named fields: [1, 2]")):
        routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
        routes[PR_VIEW] = {"stdout": printed}
        code, out, err = run(root, repository, routes)
        check(f"brief: gh pr view printing {printed!r} fails with exit 2, saying so",
              code == 2 and expected in err, err)

    code, out, err = run(root, repository, routes_for(frozen_head, []), path_has_gh=False)
    check("brief: gh that cannot start fails with exit 2",
          code == 2 and "could not start gh" in err, err)


FAKE_PS = r'''#!/usr/bin/env python3
import json, os, sys
processes = json.load(open(os.environ["FAKE_PS_PROCESSES"]))
process_id = sys.argv[sys.argv.index("-p") + 1]
if process_id not in processes:
    sys.exit(1)
print(processes[process_id])
'''

FAKE_LSOF = r'''#!/usr/bin/env python3
import os, sys
if os.environ.get("FAKE_LSOF_FAIL"):
    sys.exit(1)
if os.environ.get("FAKE_LSOF_SLEEP"):
    import time
    time.sleep(float(os.environ["FAKE_LSOF_SLEEP"]))
print("p" + sys.argv[sys.argv.index("-p") + 1])
print("fcwd")
print("n" + os.environ["FAKE_LSOF_CWD"])
'''


def fake_linux_process(proc_root, process_id, name, parent, cwd=None):
    directory = proc_root / str(process_id)
    directory.mkdir(parents=True)
    (directory / "comm").write_text(name + "\n")
    (directory / "stat").write_text(f"{process_id} ({name}) S {parent} 0 0\n")
    if cwd is not None:
        (directory / "cwd").symlink_to(cwd)


def walk_approved_marker_cases(root, agent_home, made, instruction_file_guard):
    program = load_program()
    find = program.instruction_file_guard_walk_approved_marker_file_path_for_nearest_claude_parent_process
    started_in = agent_home / "started-in"
    started_in.mkdir()
    expected = instruction_file_guard.marker_root({"cwd": str(started_in)}, str(made / "CLAUDE.md")) / ".walk-approved"
    proc_root = root / "fake-proc"
    fake_linux_process(proc_root, 200, "python3", 150)
    fake_linux_process(proc_root, 150, "claude", 1, cwd=started_in)
    fake_linux_process(proc_root, 300, "python3", 1)
    fake_linux_process(proc_root, 210, "python3", 160)
    fake_linux_process(proc_root, 160, "claude", 1, cwd=root)
    fake_linux_process(proc_root, 220, "python3", 170)
    fake_linux_process(proc_root, 170, "claude", 1, cwd=root / "gone")
    found = find(200, proc_root, "linux")
    check("walk-approved marker: on Linux, the marker file is at the root of the checkout the nearest claude "
          "process runs in, where the instruction-file guard reads it for that agent-session",
          found == expected == agent_home / ".walk-approved", f"{found} {expected}")
    check("walk-approved marker: with no claude process among the parents, there is no path",
          find(300, proc_root, "linux") is None)
    check("walk-approved marker: a claude process running outside any checkout gives no path",
          find(210, proc_root, "linux") is None)
    check("walk-approved marker: a claude process whose working directory cannot be read gives no path",
          find(220, proc_root, "linux") is None)

    bin_directory = root / "fake-process-tools"
    bin_directory.mkdir()
    for name, text in (("ps", FAKE_PS), ("lsof", FAKE_LSOF)):
        (bin_directory / name).write_text(text)
        (bin_directory / name).chmod(0o755)
    (root / "ps-processes.json").write_text(json.dumps({"400": "350 /usr/bin/python3", "350": "1 /opt/bin/claude",
                                                         "401": "351 /usr/bin/python3"}))
    saved = dict(os.environ)
    os.environ.update(PATH=f"{bin_directory}{os.pathsep}{os.environ['PATH']}",
                      FAKE_PS_PROCESSES=str(root / "ps-processes.json"), FAKE_LSOF_CWD=str(started_in))
    try:
        found_with_lsof = find(400, proc_root, "darwin")
        found_when_ps_fails = find(401, proc_root, "darwin")
        os.environ["FAKE_LSOF_SLEEP"] = "5"
        program.LSOF_TIMEOUT_SECONDS = 0.5
        found_when_lsof_times_out = find(400, proc_root, "darwin")
        os.environ["FAKE_LSOF_FAIL"] = "1"
        found_when_lsof_fails = find(400, proc_root, "darwin")
    finally:
        os.environ.clear()
        os.environ.update(saved)
    check("walk-approved marker: off Linux, lsof reads the claude process's working directory",
          found_with_lsof == expected, str(found_with_lsof))
    check("walk-approved marker: off Linux, a ps that cannot read a parent process gives no path",
          found_when_ps_fails is None, str(found_when_ps_fails))
    check("walk-approved marker: off Linux, an lsof that runs past its time limit gives no path",
          found_when_lsof_times_out is None, str(found_when_lsof_times_out))
    check("walk-approved marker: off Linux, an lsof that fails gives no path",
          found_when_lsof_fails is None, str(found_when_lsof_fails))

    check("walk-approved marker: rule 2 names the marker file by its path when it is known",
          program.fix_round_brief_guarded_file_change_carrying_out_user_ruling_paragraph_compose(expected)
          == "   " + CARRYING_OUT_USER_RULING_PARAGRAPH.format(marker=MARKER_AT_PATH.format(path=expected)))
    check("walk-approved marker: rule 2 says how to find the marker file when its path is not known",
          program.fix_round_brief_guarded_file_change_carrying_out_user_ruling_paragraph_compose(None)
          == "   " + CARRYING_OUT_USER_RULING_PARAGRAPH.format(marker=MARKER_FOUND_BY_HAND))


def stopped_round_cases(root, repository, made, frozen_head, dated_routes, submitted_seconds):
    """A fix-round subagent stopped in the topic-worktree made, at the frozen-head; dated_routes give the round's
    review a submitted_at of submitted_seconds."""
    answers = made / ANSWERS_NAME

    def write_answers(text, seconds_after_review):
        answers.write_text(text)
        os.utime(answers, (submitted_seconds + seconds_after_review, submitted_seconds + seconds_after_review))

    fix = commit_file(made, "hook.py", "fixed\n", "the round's fix")
    write_answers(GOOD_ANSWERS, 60)
    code, out, err = run(root, repository, dated_routes)
    check_line = f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER} --check"
    finish = f"Otherwise finish the round with this command, and do what it says:\n{check_line}\n"
    check("stopped round: an unpushed commit on the frozen-head with every answer written refuses the brief, "
          "exit 1, saying to finish the round with --check, and leaves the answers file as it was",
          code == 1 and out == ""
          and f"holds the unpushed commit {fix[:12]} on top of the frozen-head {frozen_head[:12]}, and its answers "
          f"file {answers} answers every finding of this round, so a fix-round subagent wrote every answer and its "
          "commit.\n"
          "If that subagent is still working there, wait for it to finish.\n" + finish in err
          and "keep those commits on a branch" not in err and answers.read_text() == GOOD_ANSWERS, err + out)
    code, check_out, check_err, line = run_printed_command(root, dated_routes, err, f"cd {made} && ") or (1, "", "", "")
    check("stopped round: the --check command that refusal names on a line of its own, run as printed where its cd "
          "goes, passes and says to push",
          line == check_line and code == 0 and "Not pushed yet" in check_out, line + check_out + check_err)

    for text, seconds_after_review, routes, why in (
            ("1. Fixed.\n", 60, dated_routes, "an answers file missing an entry"),
            (GOOD_ANSWERS, -60, dated_routes, "an answers file written before the review"),
            (GOOD_ANSWERS, 60, routes_for(frozen_head, [review(commit_id=frozen_head)]),
             "a review with no submitted_at")):
        write_answers(text, seconds_after_review)
        code, out, err = run(root, repository, routes)
        check(f"stopped round: an unpushed commit with {why} keeps the refusal that names both ways on",
              code == 1 and "holds commits that the frozen-head" in err and "wrote every answer" not in err
              and answers.read_text() == text, err + out)

    answers.write_bytes(b"1. \xff\n")
    os.utime(answers, (submitted_seconds + 60, submitted_seconds + 60))
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: an answers file that is not text fails the brief with exit 2, naming it",
          code == 2 and out == "" and f"could not read the answers file {answers}" in err, err + out)
    answers.unlink()
    answers.mkdir()
    os.utime(answers, (submitted_seconds + 60, submitted_seconds + 60))
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: an answers file that cannot be read fails the brief with exit 2, naming it",
          code == 2 and out == "" and f"could not read the answers file {answers}" in err, err + out)

    write_routes = dict(dated_routes)
    write_routes[PR_VIEW] = {"stdout": json.dumps({"url": URL, "headRefOid": fix, "headRefName": BRANCH})}
    answers.rmdir()
    write_answers(GOOD_ANSWERS, 60)
    code, out, err = run(root, repository, write_routes)
    sent = ("already pushed.\nIf the fix-round subagent sent merge-lane-2 the message --check prints, wait for "
            "merge-lane-2's review of the new head, and run this again if it requests changes.\n"
            "Otherwise run this command and send merge-lane-2 what it prints, with SendMessage:\n"
            f"{check_line}\n")
    check("stopped round: a pushed fix-round commit the topic-worktree is at refuses the brief, exit 1, naming "
          "the --check command that prints merge-lane-2's message",
          code == 1 and "already pushed" in err and sent in err, err + out)
    code, check_out, check_err, line = run_printed_command(root, write_routes, err, f"cd {made} && ") or (1, "", "", "")
    check("stopped round: that --check command, run as printed where its cd goes, prints the message for merge-lane-2",
          line == check_line and code == 0 and "Send merge-lane-2 this message with SendMessage" in check_out
          and f"New head {fix}" in check_out, check_out + check_err)

    git(made, "reset", "-q", "--hard", frozen_head)
    write_answers(GOOD_ANSWERS, 60)
    kept_directory = (Path(git(made, "rev-parse", "--path-format=absolute", "--git-common-dir"))
                      / "fix-round-answers-kept-copies" / f"pr-{NUMBER}-review-11")
    shutil.rmtree(kept_directory, ignore_errors=True)
    moved = kept_directory / f"{answers.stem}-moved-{answers.stat().st_mtime_ns}.md"
    move_line = f"mkdir -p {kept_directory} && test ! -e {moved} && mv {answers} {moved}"
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: no fix-round commit and every answer written refuses the brief, exit 1, saying to finish "
          "the round with --check or to move the answers file into the round's kept-copies directory, and leaves "
          "the answers file as it was",
          code == 1 and out == ""
          and f"is at the frozen-head {frozen_head[:12]} with no fix-round commit, and its answers file {answers} "
          "answers every finding of this round, so a fix-round subagent wrote every answer.\n"
          "If that subagent is still working there, wait for it to finish.\n"
          "If the answers describe fixes, which means the fix-round commit was reset away, or if you mean to start the "
          "round again: move the answers file into this round's kept-copies directory with this command, then run "
          "the command after it, whose brief names the moved copy for the next subagent to read:\n"
          f"{move_line}\n"
          f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER}\n"
          + finish in err
          and answers.read_text() == GOOD_ANSWERS, err + out)
    refusal = err
    code, check_out, check_err, line = run_printed_command(root, dated_routes, refusal, check_line) or (1, "", "", "")
    check("stopped round: with no fix-round commit, the --check command that refusal names, run as printed, prints "
          "the message for merge-lane-2",
          code == 0 and "Send merge-lane-2 this message with SendMessage" in check_out, check_out + check_err)
    move_codes = printed_commands_exit_codes([line for line in refusal.splitlines() if line.startswith("mkdir -p ")],
                                             made, made)
    code, out, err, line = run_printed_command(
        root, dated_routes, refusal, f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER}") or (1, "", "", "")
    check("stopped round: with no fix-round commit, the move command that refusal names, then its rerun, run as "
          "printed, print the brief, which names the moved copy holding every answer",
          move_codes == [0] and line == f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER}" and code == 0
          and answers.read_text() == "1. \n2. \n" and moved.read_text() == GOOD_ANSWERS
          and f"kept unchanged at {moved}" in out, f"{move_codes} {line}\n{err}{out}")
    repeat_codes = printed_commands_exit_codes([move_line], made, made)
    check("stopped round: the same move command run a second time, after the rerun wrote placeholders, fails and "
          "leaves the moved copy holding every answer",
          repeat_codes != [0] and moved.read_text() == GOOD_ANSWERS and answers.read_text() == "1. \n2. \n",
          f"{repeat_codes} {moved.read_text()!r}")
    shutil.rmtree(kept_directory, ignore_errors=True)
    write_answers(GOOD_ANSWERS, -60)
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: with no fix-round commit, an answers file written before the review is replaced by the brief",
          code == 0 and answers.read_text() == "1. \n2. \n", err + out)
    kept_copies = {path: path.read_text() for path in kept_directory.iterdir()}
    check("answers kept: the file the brief replaced is in a new copy that the brief names",
          list(kept_copies.values()) == [GOOD_ANSWERS] and f"kept unchanged at {next(iter(kept_copies))}" in out
          and "Read that copy, and copy into the new file each answer that still answers a finding below, under that "
              "finding's number. An answer that describes a fix answers its finding only when that fix is in the "
              "topic-worktree." in " ".join(out.split()), f"{kept_copies}\n{out}")
    partial = "1. Fixed the lookup.\n2. \n"
    write_answers(partial, 60)
    code, out, err = run(root, repository, dated_routes)
    new_copies = [path for path in kept_directory.iterdir() if path not in kept_copies]
    check("answers kept: a partly answered file written after the review is in a second copy, the first unchanged",
          code == 0 and answers.read_text() == "1. \n2. \n" and [path.read_text() for path in new_copies] == [partial]
          and all(path.read_text() == text for path, text in kept_copies.items()), err + out)
    check("answers kept: the brief names the earlier copy, then the copy it just made",
          len(new_copies) == 1
          and 0 <= out.find(f"kept unchanged at {next(iter(kept_copies))}")
          < out.find(f"kept unchanged at {new_copies[0]}"), out)
    first_review = json.loads(dated_routes[REVIEWS]["stdout"].splitlines()[0])
    second_part_routes = routes_for(frozen_head, [first_review, dict(first_review, id=12,
                                                                     html_url=f"{URL}#pullrequestreview-12")],
                                    review_id=12)
    second_part_routes.update({key: route for key, route in dated_routes.items() if "/reviews/11/" in key})
    copies_of_round = sorted(kept_directory.iterdir())
    write_answers(partial, 60)
    code, out, err = run(root, repository, second_part_routes)
    check("answers kept: a rerun after merge-lane-2 posts a second changes-requested review on the same frozen-head "
          "keeps the round's copies directory and names every copy made before it",
          code == 0 and len(list(kept_directory.iterdir())) == len(copies_of_round) + 1
          and all(f"kept unchanged at {path}" in out for path in copies_of_round), err + out)
    for path in set(kept_directory.iterdir()) - set(copies_of_round):
        path.unlink()
    other_review_directory = kept_directory.parent / f"pr-{NUMBER}-review-12"
    other_review_directory.mkdir()
    other_copy = other_review_directory / f"{Path(ANSWERS_NAME).stem}-saved-under-the-second-review.md"
    other_copy.write_text(partial)
    write_answers("1. \n2. \n", 60)
    code, out, err = run(root, repository, second_part_routes)
    check("answers kept: a copies directory named by another review on the same frozen-head, as an earlier version "
          "of this program named it by the round's second changes-requested review, is named in the brief",
          code == 0 and f"An earlier brief on this frozen-head kept a copy of the answers file under another review, "
                        f"at {other_copy}." in out, err + out)
    off_head_routes = dict(dated_routes, **{REVIEWS: {"stdout": lines([
        dict(first_review, id=12, commit_id="e" * 40, html_url=f"{URL}#pullrequestreview-12"), first_review])}})
    code, out, err = run(root, repository, off_head_routes)
    check("answers kept: a copies directory named by a review GitHub lists on another commit is not named",
          code == 0 and str(other_copy) not in out, err + out)
    second_round_routes = dict(second_part_routes,
                               **{ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [11])])}})
    write_answers("1. \n2. \n", 60)
    code, out, err = run(root, repository, second_round_routes)
    check("answers kept: a second round on the same frozen-head, after a round record names round 1's review, does "
          "not name the copies kept under round 1's review",
          code == 0 and copies_of_round and not any(str(path) in out for path in copies_of_round)
          and f"at {other_copy}." not in out, err + out)
    write_answers(partial, 60)
    before = answers.read_bytes()
    copies_of_round = sorted(kept_directory.iterdir())
    other_review_directory.chmod(0o300)
    try:
        code, out, err = run(root, repository, second_part_routes)
        unchanged = answers.read_bytes() == before
    finally:
        other_review_directory.chmod(0o755)
    check("answers kept: another review's copies directory that cannot be listed stops the brief with exit 2 before "
          "the answers file changes, and no new copy is made",
          code == 2 and unchanged and "could not list the kept copies" in err and str(other_review_directory) in err
          and sorted(kept_directory.iterdir()) == copies_of_round, err + out)
    shutil.rmtree(other_review_directory)
    copies_before = sorted(kept_directory.iterdir())
    write_answers(partial, 60)
    before = answers.read_bytes()
    kept_directory.chmod(0o300)
    try:
        code, out, err = run(root, repository, dated_routes)
        unchanged = answers.read_bytes() == before
    finally:
        kept_directory.chmod(0o755)
    check("answers kept: a copies directory that can be written but not listed stops the brief with exit 2 before "
          "the answers file changes, and no new copy is made",
          code == 2 and unchanged and "could not list the kept copies" in err
          and sorted(kept_directory.iterdir()) == copies_before, err + out)
    count = len(list(kept_directory.iterdir()))
    write_answers("1. \n\n2. \n", 60)
    code, out, err = run(root, repository, dated_routes)
    check("answers kept: a rerun that finds a blank file makes no copy and still names every copy of the round",
          code == 0 and len(list(kept_directory.iterdir())) == count == 2
          and all(f"kept unchanged at {path}" in out for path in kept_directory.iterdir()), err + out)
    shutil.rmtree(kept_directory)
    write_answers("1. \n\n2. \n", 60)
    code, out, err = run(root, repository, dated_routes)
    check("answers kept: a file holding only numbered lines and blank lines, with no copy kept, gets no line in the "
          "brief",
          code == 0 and not kept_directory.exists() and "kept unchanged at" not in out, err + out)
    kept_directory.write_text("a file where the directory of copies goes")
    write_answers(partial, 60)
    code, out, err = run(root, repository, dated_routes)
    check("answers kept: when no copy can be made, the brief fails with exit 2 and leaves the answers file as it was",
          code == 2 and out == "" and f"could not list the kept copies of the answers file in {kept_directory}" in err
          and answers.read_text() == partial, err + out)
    kept_directory.unlink()
    answers.unlink()
    answers.mkdir()
    os.utime(answers, (submitted_seconds - 60, submitted_seconds - 60))
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: an answers file the brief cannot write fails the brief with exit 2, naming it, with no brief",
          code == 2 and out == "" and f"could not write the answers file {answers}" in err, err + out)
    answers.rmdir()
    code, out, err = run(root, repository, dated_routes)
    check("stopped round: the brief replaces a file the stopped subagent left with a line per finding",
          code == 0 and answers.read_text() == "1. \n2. \n", err + out)
    unignoring = commit_file(made, ".gitignore", "", "a branch whose .gitignore does not name the answers file")
    unignoring_routes = routes_for(unignoring, [review(commit_id=unignoring)])
    run(root, repository, unignoring_routes)
    code, out, err = run(root, repository, unignoring_routes)
    check("stopped round: on a branch whose .gitignore does not name the answers file, the file the brief wrote "
          "does not stop the next brief",
          code == 0 and "untracked files" not in err and answers.read_text() == "1. \n2. \n", err + out)
    git(made, "reset", "-q", "--hard", frozen_head)


def other_reviewer_cases(root, repository, made, frozen_head):
    """A run given --reviewer-login for a reviewer other than merge-lane-2's prints commands that read that
    reviewer's round again."""
    other = "another-reviewer"
    routes = routes_for(frozen_head, [dict(review(commit_id=frozen_head, login=other),
                                           submitted_at="2026-11-11T12:00:00Z")])
    code, out, err = run(root, repository, routes, "--reviewer-login", other)
    check_line = f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER} --reviewer-login {other} --check"
    check("other reviewer: the brief's check command and rerun commands carry --reviewer-login",
          code == 0 and f"6. Run the check: {check_line}\n" in out
          and f"run python3 {PROGRAM.resolve()} {NUMBER} --reviewer-login {other} again" in out, err + out)
    (made / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    code, out, err = run(root, repository, routes, "--reviewer-login", other)
    rerun = f"cd {made} && python3 {PROGRAM.resolve()} {NUMBER} --reviewer-login {other}"
    check("other reviewer: the refusal for a stopped round names both commands with --reviewer-login",
          code == 1 and f"\n{rerun}\n" in err and f"\n{check_line}" in err, err + out)
    (made / ANSWERS_NAME).unlink()
    code, out, err, line = run_printed_command(root, routes, err, rerun) or (1, "", "", "")
    check("other reviewer: that rerun command, run as printed after the answers file is deleted, reads the other "
          "reviewer's round and prints the brief",
          line == rerun and code == 0 and "Fix-round brief for pull request" in out, line + err + out)
    code, out, err = run(root, repository, routes)
    check("other reviewer: the same run without --reviewer-login finds no review by merge-lane-2",
          code == 1 and "has no review by ned-review-merge" in err, err + out)


def topic_worktree_cases(root, repository, base, frozen_head):
    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    creator_calls = root / "creator-calls.jsonl"
    creator_calls.write_text("")
    calls = {"FAKE_CREATOR_CALLS": str(creator_calls)}
    git(repository, "checkout", "-q", "--detach")
    code, out, err = run(root, repository, routes, environment_extra=calls)
    made = root / "creator-worktrees" / BRANCH
    check("topic-worktree: with no worktree on the branch, the brief makes one with the worktree creator",
          code == 0 and creator_calls.read_text() == json.dumps([BRANCH]) + "\n"
          and git(made, "rev-parse", "HEAD") == frozen_head, err + out)
    check("topic-worktree: the brief names the worktree the creator made in its commands",
          f"6. Run the check: cd {made} && python3 {PROGRAM.resolve()} {NUMBER} --check\n" in out, out)
    creator_calls.write_text("")
    code, out, err = run(root, repository, routes, environment_extra=calls)
    check("topic-worktree: a later brief finds the worktree on the branch and makes none",
          code == 0 and creator_calls.read_text() == "" and f"cd {made} && " in out, err + out)

    agent_home = root / "agent-home"
    git(repository, "worktree", "add", "-q", "--detach", str(agent_home), frozen_head)
    check("topic-worktree: the write guard lets a fork whose working directory is a detached agent-home edit a "
          "tracked file in the topic-worktree", run_write_guard(agent_home, str(made / "hook.py")) == 0)
    check("topic-worktree: the write guard lets that fork Write the answers file at the path step 5 names",
          STEP_5_START.format(path=made / ANSWERS_NAME) in out
          and run_write_guard(agent_home, str(made / ANSWERS_NAME), tool_name="Write") == 0, out)
    instruction_file_guard_specification = importlib.util.spec_from_file_location(
        "instruction_file_guard", WRITE_GUARD.with_name("instruction-file-guard.py"))
    instruction_file_guard = importlib.util.module_from_spec(instruction_file_guard_specification)
    instruction_file_guard_specification.loader.exec_module(instruction_file_guard)
    check("topic-worktree: the instruction-file guard reads a fork's .walk-approved marker at the root of the "
          "checkout its agent-session started in, as rule 2 of the brief says, not the topic-worktree's",
          instruction_file_guard.marker_root({"cwd": str(agent_home)}, str(made / "CLAUDE.md")) == agent_home
          and (MARKER_AT_PATH.split("{path}")[0] in out or MARKER_FOUND_BY_HAND in out), out)
    walk_approved_marker_cases(root, agent_home, made, instruction_file_guard)
    (made / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    check_line = next((line for line in out.splitlines() if line.startswith("6. Run the check: ")), "")
    change_directory, _, command = check_line.removeprefix("6. Run the check: ").partition(" && ")
    printed_arguments = command.split(f"{PROGRAM.name} ", 1)[-1].split()[1:]
    code, check_out, err = run(root, Path(change_directory.removeprefix("cd ")), routes, *printed_arguments)
    check("topic-worktree: the printed check command, run where its cd goes, reads the answers file there",
          change_directory == f"cd {made}" and printed_arguments == ["--check"] and code == 0
          and "Nothing pushed" in check_out, check_line + check_out + err)
    code, out, err = run(root, agent_home, routes, "--check", "--answers", str(made / ANSWERS_NAME))
    check("topic-worktree: --check run outside the topic-worktree refuses with exit 1, naming the command to run there",
          code == 1 and f"runs only in pull request {NUMBER}'s topic-worktree" in err and "on a detached HEAD" in err
          and f"Run it there:\ncd {made} && python3 {PROGRAM.resolve()} {NUMBER} --check" in err, err)
    git(made, "add", "-A")
    check("topic-worktree: git add -A there leaves the answers file out of the commit",
          git(made, "diff", "--cached", "--name-only") == "" and git(made, "status", "--porcelain") == "",
          git(made, "status", "--porcelain", "--ignored"))

    code, out, err = run(root, repository, routes)
    check("topic-worktree: an ignored answers file an earlier round left does not stop the brief", code == 0, err)
    git(made, "add", "--force", ANSWERS_NAME)
    code, out, err = run(root, repository, routes)
    check("topic-worktree: a staged answers file, the only change, refuses the brief with exit 1, naming it and the "
          "command that unstages it",
          code == 1 and out == "" and ANSWERS_NAME in err and "uncommitted changes or untracked files" in err
          and f"git -C {made} reset --quiet -- {ANSWERS_NAME}" in err, err + out)
    git(made, "reset", "--quiet", "--", ANSWERS_NAME)
    (made / "stray.txt").write_text("stray\n")
    code, out, err = run(root, repository, routes)
    check("topic-worktree: an untracked file refuses the brief with exit 1, naming it and how to remove it",
          code == 1 and out == "" and "stray.txt" in err and "uncommitted changes or untracked files" in err
          and f"git -C {made} clean -d --force --exclude=/{ANSWERS_NAME}" in err
          and f"Then run this command again:\ncd {made} && python3 {PROGRAM.resolve()} {NUMBER}" in err, err + out)
    clean_line = next((line for line in err.splitlines() if " clean -d --force" in line), "")
    unstage_line = next((line for line in err.splitlines() if " reset --quiet -- " in line), "")
    unignored = root / "branch-whose-gitignore-lacks-the-answers-file"
    git(root, "init", "-q", str(unignored))
    (unignored / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    leftover = unignored / f"{Path(ANSWERS_NAME).stem}-killed.md"
    leftover.write_text("1. \n")
    codes = printed_commands_exit_codes((unstage_line, clean_line), made, unignored)
    check("topic-worktree: the printed unstage and clean commands, on a branch whose .gitignore does not name the "
          "answers file and where it is not staged, succeed, keep the answers file and remove a temporary file a "
          "killed brief run left",
          codes == [0, 0] and (unignored / ANSWERS_NAME).read_text() == GOOD_ANSWERS and not leftover.exists(),
          unstage_line + "\n" + clean_line)
    restore_line = next((line for line in err.splitlines() if " restore --staged --worktree" in line), "")
    staged = root / "branch-whose-answers-file-git-add-staged"
    git(root, "init", "-q", str(staged))
    (staged / "hook.py").write_text("committed\n")
    git(staged, "add", "hook.py")
    git(staged, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    (staged / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    (staged / "hook.py").write_text("changed\n")
    git(staged, "add", "-A")
    codes = printed_commands_exit_codes((restore_line, unstage_line, clean_line), made, staged)
    check("topic-worktree: the three printed commands, run in order where git add -A staged the answers file beside "
          "another change, keep the answers file unstaged and undo the other change",
          codes == [0, 0, 0] and (staged / ANSWERS_NAME).exists() and (staged / ANSWERS_NAME).read_text() == GOOD_ANSWERS
          and (staged / "hook.py").read_text() == "committed\n"
          and git(staged, "diff", "--cached", "--name-only") == "",
          restore_line + "\n" + unstage_line + "\n" + clean_line)
    edited = root / "branch-whose-answers-file-was-staged-then-edited"
    git(root, "init", "-q", str(edited))
    (edited / "hook.py").write_text("committed\n")
    git(edited, "add", "hook.py")
    git(edited, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    (edited / ANSWERS_NAME).write_text("1. \n2. \n")
    git(edited, "add", "-A")
    (edited / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    codes = printed_commands_exit_codes((restore_line, unstage_line, clean_line), made, edited)
    check("topic-worktree: the three printed commands, run where git add -A staged the answers file and it was "
          "edited after, succeed and leave it unstaged with its edits",
          codes == [0, 0, 0] and (edited / ANSWERS_NAME).read_text() == GOOD_ANSWERS and git(edited, "diff", "--cached", "--name-only") == "",
          unstage_line)
    tracked = root / "branch-whose-head-tracks-the-answers-file"
    git(root, "init", "-q", str(tracked))
    (tracked / ANSWERS_NAME).write_text("1. \n2. \n")
    git(tracked, "add", ANSWERS_NAME)
    git(tracked, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    (tracked / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    git(tracked, "add", "-A")
    codes = printed_commands_exit_codes((unstage_line,), made, tracked)
    check("topic-worktree: the printed unstage command, where HEAD tracks the answers file, unstages it without "
          "staging its deletion and keeps its edits",
          codes == [0] and (tracked / ANSWERS_NAME).read_text() == GOOD_ANSWERS and git(tracked, "diff", "--cached", "--name-only") == "",
          unstage_line)
    (made / "stray.txt").unlink()
    (made / "hook.py").write_text("changed\n")
    code, out, err = run(root, repository, routes)
    check("topic-worktree: an uncommitted change refuses the brief with exit 1, naming the file",
          code == 1 and out == "" and "hook.py" in err, err + out)
    git(made, "checkout", "-q", "--", "hook.py")

    git(made, "reset", "-q", "--hard", base)
    code, out, err = run(root, repository, routes)
    check("topic-worktree: a worktree behind the frozen-head refuses with exit 1, naming the fast-forward",
          code == 1 and out == "" and "behind the frozen-head" in err
          and f"git -C {made} merge --ff-only {frozen_head}" in err, err + out)
    git(made, "merge", "-q", "--ff-only", frozen_head)
    commit_file(made, "unpushed.txt", "unpushed\n", "a fix-round commit never pushed")
    code, out, err = run(root, repository, routes)
    check("topic-worktree: a worktree with a commit after the frozen-head refuses with exit 1, saying how to keep it",
          code == 1 and out == "" and "holds commits that the frozen-head" in err
          and f"reset --keep {frozen_head}" in err
          and f"finish the round instead with this command, and do what it says:\ncd {made} && python3 "
              f"{PROGRAM.resolve()} {NUMBER} --check\n" in err,
          err + out)
    git(made, "reset", "-q", "--hard", frozen_head)

    unknown = "e" * 40
    code, out, err = run(root, repository, routes_for(unknown, [review(commit_id=unknown)]))
    check("topic-worktree: a frozen-head this clone lacks is fetched, and a failed fetch fails with exit 2",
          code == 2 and out == "" and "fetch --quiet origin" in err, err + out)

    submitted = "2026-11-11T12:00:00Z"
    submitted_seconds = datetime.datetime.fromisoformat(submitted.replace("Z", "+00:00")).timestamp()
    dated_routes = routes_for(frozen_head, [dict(review(commit_id=frozen_head), submitted_at=submitted)])
    stopped_round_cases(root, repository, made, frozen_head, dated_routes, submitted_seconds)
    other_reviewer_cases(root, repository, made, frozen_head)
    (made / ANSWERS_NAME).write_text(GOOD_ANSWERS)
    os.utime(made / ANSWERS_NAME, (submitted_seconds - 60, submitted_seconds - 60))
    code, out, err = run(root, made, dated_routes, "--check")
    check("topic-worktree: --check refuses, exit 1, an answers file written before the round's review was submitted",
          code == 1 and "was last written before merge-lane-2 submitted the review" in err
          and f"{URL}#pullrequestreview-11" in err, err + out)
    os.utime(made / ANSWERS_NAME, (submitted_seconds + 60, submitted_seconds + 60))
    code, out, err = run(root, made, dated_routes, "--check")
    check("topic-worktree: --check takes an answers file written after the round's review was submitted",
          code == 0 and "Nothing pushed" in out, err + out)

    git(repository, "worktree", "remove", "--force", str(made))
    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CREATOR": "fail"})
    check("topic-worktree: a creator that fails fails the brief with exit 2, passing its message on, with no brief",
          code == 2 and out == "" and f"FAILED: no worktree of this clone has {BRANCH} checked out" in err
          and "the fake refuses" in err, err + out)
    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CREATOR": "killed"})
    check("topic-worktree: a creator a signal ends fails the brief with exit 2, naming the negative exit code",
          code == 2 and out == "" and "exited -15" in err, err + out)
    code, out, err = run(root, agent_home, routes, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("topic-worktree: --check with no worktree on the branch refuses, saying to run the brief program",
          code == 1 and f"No worktree of this clone has {BRANCH} checked out: run this command, which makes one and "
          f"prints the fix-round brief:\npython3 {PROGRAM.resolve()} {NUMBER}" in err, err)
    git(repository, "worktree", "remove", "--force", str(agent_home))
    git(repository, "checkout", "-q", BRANCH)


def check_cases(root, repository, base, frozen_head):
    reviews = [review(commit_id=frozen_head)]
    answers = answers_file(root, GOOD_ANSWERS)

    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers)
    check("check: no commit and GitHub at the frozen-head is 'nothing pushed', exit 0",
          code == 0 and "Nothing pushed" in out and "1. hook.py:12: Fixed: the error is raised, and a case "
          "covers it." in out, out + err)

    fix = commit_file(repository, "hook.py", "two\n", "fix")
    (repository / "other.txt").write_text("x\n")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers)
    check("check: one commit not yet pushed passes and says to push", code == 0
          and "Not pushed yet" in out and "Send merge-lane-2" not in out
          and f"Push once, with git push origin {fix}:{BRANCH}, then run this same command again" in out, out + err)
    check("check: a file the findings name is not listed", "  hook.py" not in out, out)

    code, out, err = run(root, repository, routes_for(fix, reviews), "--check", "--answers", answers)
    check("check: one pushed commit prints the message for merge-lane-2, counting the round's one commit",
          code == 0 and f"New head {fix}, the round's 1 commit on top of the frozen-head {frozen_head}." in out
          and "2. test.py: Fixed: added the timeout case." in out, out + err)

    code, out, err = run(root, repository, routes_for(base, reviews), "--check", "--answers", answers)
    check("check: GitHub's head that is neither the commit nor the frozen-head refuses",
          code == 1 and "neither the checked commit" in err, err)

    git(repository, "add", "other.txt")
    git(repository, "commit", "-q", "--amend", "--no-edit")
    amended = git(repository, "rev-parse", "HEAD")
    code, out, err = run(root, repository, routes_for(amended, reviews), "--check", "--answers", answers)
    check("check: a changed file no finding names is listed for the reviewer",
          code == 0 and "  other.txt" in out and "Files the fix commit changes that no finding names: other.txt" in out,
          out + err)

    second = commit_file(repository, "hook.py", "three\n", "second")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers)
    check("check: two commits refuse with exit 1, each named by its 12-character sha with one parent",
          code == 1 and "has 2 commits" in err and "squash them" in err
          and f"{amended[:12]} (1 parent), {second[:12]} (1 parent)" in err and "1 parents" not in err, err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers, "--after-conflict-merge")
    check("check: --after-conflict-merge is no longer accepted", code == 2
          and "--after-conflict-merge" in err, err)

    git(repository, "reset", "-q", "--hard", base)
    rewritten = commit_file(repository, "hook.py", "rewritten\n", "rewritten")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers)
    check("check: a commit that does not descend from the frozen-head refuses", code == 1
          and "does not have the frozen-head" in err, err)

    missing = "0" * 40
    code, out, err = run(root, repository, routes_for(missing, [review(commit_id=missing)]),
                         "--check", "--answers", answers)
    check("check: a frozen-head not in the checkout fails with exit 2", code == 2
          and "cat-file" in err, err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    for text, expected in (
            ("1. Fixed.\n", "no entry for finding 2"),
            ("1. Fixed.\n2. Fixed.\n3. Extra.\n", "an entry for finding 3, which does not exist"),
            ("1. Fixed.\n1. Again.\n2. Fixed.\n", "two entries for finding 1")):
        code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                             "--check", "--answers", answers_file(root, text))
        check(f"check: answers file refused: {expected}", code == 1 and expected in err, err)

    moved_answers = answers_file(root, "1. Fixed.\n2. Moved to pull request #41, which carries the timeout change.\n")
    moved_routes = routes_for(frozen_head, reviews)
    moved_routes["pr view 41 --json number"] = {"stdout": json.dumps({"number": 41})}
    moved_routes["pr diff 41"] = {"stdout": ""}
    code, out, err = run(root, repository, moved_routes, "--check", "--answers", moved_answers)
    check("check: an entry naming an existing new pull request counts as answered",
          code == 0 and "2. test.py: Moved to pull request #41" in out, out + err)
    moved_by_url = answers_file(root, "1. Fixed.\n2. Moved to pull request https://github.com/o/r/pull/41\n")
    moved_routes["pr view https://github.com/o/r/pull/41 --json number"] = {"stdout": json.dumps({"number": 41})}
    moved_routes["pr diff https://github.com/o/r/pull/41"] = {"stdout": ""}
    code, out, err = run(root, repository, moved_routes, "--check", "--answers", moved_by_url)
    check("check: an entry naming an existing new pull request by URL counts as answered",
          code == 0 and "Nothing pushed" in out, out + err)
    # Lower case, so that an entry whose writer did not copy the prefix exactly is still checked.
    moved_answers = answers_file(root, "1. Fixed.\n2. moved to pull request #41, which carries the timeout change.\n")
    missing_routes = routes_for(frozen_head, reviews)
    missing_routes["pr view 41 --json number"] = {
        "exit": 1, "stderr": "GraphQL: Could not resolve to a PullRequest with the number of 41. "
                             "(repository.pullRequest)\n"}
    code, out, err = run(root, repository, missing_routes, "--check", "--answers", moved_answers)
    check("check: an entry naming a pull request that does not exist refuses with exit 1, naming it",
          code == 1 and "entry 2" in err and "pull request 41" in err and "no such pull request" in err
          and "open it as CLAUDE.md says" in err and "correct it so that the entry starts" in err
          and "If the change did not move after all" in err and "carries it, or" in err
          and f"The check is: python3 {PROGRAM.resolve()} {NUMBER} --check --answers {moved_answers}" in err, out + err)
    failing_routes = routes_for(frozen_head, reviews)
    failing_routes["pr view 41 --json number"] = {"exit": 1, "stderr": "error connecting to api.github.com\n"}
    code, out, err = run(root, repository, failing_routes, "--check", "--answers", moved_answers)
    check("check: gh failing for another cause while checking a moved entry fails with exit 2",
          code == 2 and "error connecting" in err and "no such pull request" not in err, out + err)
    for text in ("Moved to pull request soon, once it is opened", "Moved to pull request #",
                 "Moved to pull request: #41"):
        prefix_only = answers_file(root, f"1. Fixed.\n2. {text}\n")
        code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                             "--check", "--answers", prefix_only)
        check(f"check: a moved entry with no pull request number or URL refuses with exit 1: {text!r}",
              code == 1 and "entry 2" in err and "no pull request number or URL follows" in err
              and "open it as CLAUDE.md says" in err and "If the change did not move after all" in err
              and f"The check is: python3 {PROGRAM.resolve()} {NUMBER} --check --answers {prefix_only}" in err,
              out + err)

    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", str(root / "no-such-file"))
    check("check: an unreadable answers file fails with exit 2", code == 2
          and "could not read the answers file" in err, err)

    default_answers = repository / ANSWERS_NAME
    default_answers.write_text(GOOD_ANSWERS)
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check")
    check("check: without --answers it reads the answers file at the checkout's root",
          code == 0 and "Nothing pushed" in out, out + err)
    check("check: the default answers file is not seen by git status",
          git(repository, "status", "--porcelain") == "", git(repository, "status", "--porcelain"))
    default_answers.unlink()
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check")
    check("check: a missing default answers file fails with exit 2, naming it",
          code == 2 and str(default_answers) in err, err)

    # A branch cut before .gitignore named the answers file: the fix commit picks it up with git add -A.
    git(repository, "reset", "-q", "--hard", frozen_head)
    (repository / ".gitignore").write_text("")
    git(repository, "commit", "-q", "-am", "frozen-head without the ignore line")
    unignored_head = git(repository, "rev-parse", "HEAD")
    unignored_reviews = [review(commit_id=unignored_head)]
    default_answers.write_text(GOOD_ANSWERS)
    (repository / "hook.py").write_text("fixed\n")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "fix with the answers file")
    code, out, err = run(root, repository, routes_for(unignored_head, unignored_reviews), "--check")
    check("check: a fix commit holding the answers file refuses with exit 1, naming the file",
          code == 1 and ANSWERS_NAME in err and "git rm --cached" in err, out + err)
    git(repository, "rm", "-q", "--cached", ANSWERS_NAME)
    git(repository, "commit", "-q", "--amend", "--no-edit")
    git(repository, "update-ref", "-d", "refs/remotes/origin/main")
    code, out, err = run(root, repository, routes_for(unignored_head, unignored_reviews), "--check")
    check("check: a round's commit whose new shared names git cannot list fails with exit 2, before any suite runs",
          code == 2 and "the new shared names the round's commit adds could not be listed: git rev-parse exited 128"
          in err and "Not pushed yet" not in out, out + err)
    git(repository, "update-ref", "refs/remotes/origin/main", "main-line")
    good_round = git(repository, "rev-parse", "HEAD")
    (repository / "broken.py").write_text("def incomplete(")
    git(repository, "add", "broken.py")
    git(repository, "commit", "-q", "--amend", "--no-edit")
    code, out, err = run(root, repository, routes_for(unignored_head, unignored_reviews), "--check")
    check("check: a round's commit holding a file that could not be searched for new shared names fails with exit 2, "
          "naming it",
          code == 2 and "the new shared names the round's commit adds could not be listed: Could not search broken.py:"
          in err and "Traceback" not in err and "Not pushed yet" not in out, out + err)
    git(repository, "reset", "-q", "--hard", good_round)
    code, out, err = run(root, repository, routes_for(unignored_head, unignored_reviews), "--check",
                         CONFIRMED)
    check("check: the same fix without the answers file passes", code == 0 and "Not pushed yet" in out,
          out + err)
    git(repository, "reset", "-q", "--hard", unignored_head)
    git(repository, "update-ref", "refs/remotes/origin/main", "main-line")
    (repository / "other-answers").mkdir()
    commit_file(repository, "other-answers/fix-round-answers-pull-request-1901.md", "1. x\n", "fix")
    code, out, err = run(root, repository, routes_for(unignored_head, unignored_reviews), "--check")
    check("check: any pull request's answers file in a subdirectory refuses",
          code == 1 and "other-answers/fix-round-answers-pull-request-1901.md" in err, out + err)

    git(repository, "reset", "-q", "--hard", unignored_head)
    held = commit_file(repository, "fix-round-answers-pull-request-1900.md", "1. x\n",
                       "frozen-head holding an answers file")
    git(repository, "rm", "-q", "fix-round-answers-pull-request-1900.md")
    git(repository, "commit", "-q", "-m", "fix that deletes the answers file")
    code, out, err = run(root, repository, routes_for(held, [review(commit_id=held)]), "--check")
    check("check: a fix commit that deletes an answers file the frozen-head holds passes",
          code == 0 and "Not pushed yet" in out, out + err)

    git(repository, "reset", "-q", "--hard", unignored_head)
    notes = commit_file(repository, "notes.md", "1. Fixed: the error is raised.\n2. Added the case.\n",
                        "frozen-head holding a notes file")
    git(repository, "mv", "notes.md", "fix-round-answers-pull-request-1898.md")
    git(repository, "commit", "-q", "-m", "fix that renames the notes file to an answers file")
    code, out, err = run(root, repository, routes_for(notes, [review(commit_id=notes)]), "--check")
    check("check: a fix commit that renames a file to an answers file refuses",
          code == 1 and "fix-round-answers-pull-request-1898.md" in err, out + err)
    default_answers.unlink()

    code, out, err = run(root, repository, routes_for(frozen_head, reviews),
                         "--check", "--answers", answers_file(root, GOOD_ANSWERS), "--commit", "no-such-ref")
    check("check: an unknown --commit fails with exit 2", code == 2 and "rev-parse" in err, err)
    del rewritten, second


def history_git_cannot_walk_case(root, repository, _base, frozen_head):
    middle = commit_file(repository, "hook.py", "two\n", "middle")
    last = commit_file(repository, "hook.py", "three\n", "last")
    # A missing commit between the frozen-head and the checked commit makes git merge-base --is-ancestor exit 128.
    (repository / ".git" / "objects" / middle[:2] / middle[2:]).unlink()
    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]),
                         "--check", "--answers", answers_file(root, GOOD_ANSWERS), "--commit", last)
    check("check: a history git cannot walk from the checked commit to the frozen-head fails with exit 2",
          code == 2 and "merge-base --is-ancestor" in err and "exited 128" in err, out + err)


def pull_request_2213_review(review_id, login, state, commit_id, body):
    return {"id": review_id, "user": {"login": login}, "state": state, "commit_id": commit_id,
            "html_url": f"{URL}#pullrequestreview-{review_id}", "body": body}


def pull_request_2213_comment(comment_id, path, body):
    # GitHub returns line and original_line as null for these comments, so the brief places them by path.
    return {"id": comment_id, "path": path, "line": None, "original_line": None, "body": body,
            "html_url": f"{URL}#discussion_r{comment_id}"}


def comments_route(review_id, comments):
    return {f"api --paginate repos/{{owner}}/{{repo}}/pulls/{NUMBER}/reviews/{review_id}/comments --jq .[]":
            {"stdout": lines(comments)}}


def merge_of_origin_main_cases(root, repository, base, frozen_head):
    """A merge of origin/main that git makes without a conflict is a fix-round, alone or with one commit after it;
    any other merge is refused. The scratch origin/main adds main.txt to base, and the frozen-head adds hook.py."""
    reviews = [review(commit_id=frozen_head)]
    answers = answers_file(root, GOOD_ANSWERS)

    # As in pull request 3164, main changed a function's signature, and the branch's lines do not conflict with it.
    git(repository, "checkout", "-q", "main-line")
    main_tip = commit_file(repository, "marks.py", "def new_marks(text, tokens, ranges, shown):\n    return shown\n",
                           "main adds an argument")
    git(repository, "update-ref", "refs/remotes/origin/main", main_tip)
    git(repository, "checkout", "-q", BRANCH)
    git(repository, "merge", "-q", "--no-edit", "origin/main")
    merge = git(repository, "rev-parse", "HEAD")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge of origin/main with no text conflict, alone and not pushed, passes, and the "
          "names main brought in are not listed", code == 0 and "Not pushed yet" in out
          and HEADING not in err and "marks.py" not in out + err and "main.txt" not in out + err, out + err)
    code, out, err = run(root, repository, routes_for(merge, reviews), "--check", "--answers", answers)
    check("merge check: a pushed merge of origin/main alone passes, and the message names the merge and "
          "main's commit", code == 0 and f"a merge {merge} of origin/main's {main_tip} that git makes without "
          "a conflict, as --check confirmed, and no other commit." in out, out + err)

    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers,
                         environment_extra={"FAKE_GIT_MERGE_TREE_EXIT": "128"})
    check("merge check: git merge-tree failing fails with exit 2, saying what git printed",
          code == 2 and "git merge-tree" in err and "the fake merge-tree failed" in err, out + err)

    fix = commit_file(repository, "hook.py", "new_marks(text, tokens, ranges, shown)\n", "pass shown")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge of origin/main and one fix commit, not pushed, passes",
          code == 0 and "Not pushed yet" in out, out + err)
    code, out, err = run(root, repository, routes_for(fix, reviews), "--check", "--answers", answers)
    check("merge check: a pushed merge and fix commit pass, naming both, and main's files are not listed as "
          "files no finding names", code == 0 and f"then one fix commit {fix}." in out
          and "main.txt" not in out and "marks.py" not in out, out + err)

    git(repository, "checkout", "-q", "main-line")
    main_tip = commit_file(repository, "later.txt", "later\n", "main moves on")
    git(repository, "update-ref", "refs/remotes/origin/main", main_tip)
    git(repository, "checkout", "-q", BRANCH)
    git(repository, "reset", "-q", "--hard", merge)
    git(repository, "merge", "-q", "--no-edit", "origin/main")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a second merge of origin/main after the first refuses", code == 1
          and "has 2 commits" in err and err.count("(2 parents)") == 2, err)
    git(repository, "reset", "-q", "--hard", fix)

    commit_file(repository, "hook.py", "five\n", "a third commit")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge and two commits refuse", code == 1 and "has 3 commits" in err
          and "a merge of origin/main that git makes without a conflict, alone or followed by one non-merge "
          "commit; either may be followed by one non-merge commit that changes only nn-architecture-overview "
          "pages." in err, err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    commit_file(repository, "hook.py", "early\n", "fix before the merge")
    git(repository, "merge", "-q", "--no-edit", "origin/main")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a commit before the merge refuses", code == 1 and "has 2 commits" in err
          and "(1 parent)" in err and "(2 parents)" in err, err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    git(repository, "merge", "-q", "--no-ff", "--no-commit", "origin/main")
    (repository / "hook.py").write_text("changed inside the merge\n")
    git(repository, "add", "hook.py")
    git(repository, "commit", "-q", "--no-edit")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge holding a change of its own refuses, saying how to move the change after it",
          code == 1 and "differs from the merge git makes" in err
          and f"git reset --hard {frozen_head} and git merge --no-edit {main_tip}" in err, err)

    # Without --binary, git diff saves a binary file's change as a "Binary files differ" line that git apply cannot
    # restore after the hard reset, so the printed steps would lose that change.
    saved = re.search(r"git diff (--binary [0-9a-f]+ HEAD) >", err)
    check("merge check: the printed command that saves the round's changes keeps binary changes",
          saved is not None, err)
    if saved:
        git(repository, "reset", "-q", "--hard", frozen_head)
        git(repository, "merge", "-q", "--no-ff", "--no-commit", "origin/main")
        (repository / "image.bin").write_bytes(bytes(range(256)))
        git(repository, "add", "image.bin")
        git(repository, "commit", "-q", "--no-edit")
        code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
        saved = re.search(r"git diff (--binary [0-9a-f]+ HEAD) >", err)
        patch = subprocess.run(["git", "diff", *saved.group(1).split()], cwd=repository, capture_output=True,
                               check=True).stdout
        git(repository, "reset", "-q", "--hard", frozen_head)
        git(repository, "merge", "-q", "--no-edit", main_tip)
        subprocess.run(["git", "apply"], cwd=repository, input=patch, capture_output=True, check=True)
        check("merge check: following the printed steps restores a binary file the merge held",
              (repository / "image.bin").read_bytes() == bytes(range(256)), err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    git(repository, "checkout", "-q", "-b", "elsewhere", base)
    stray = commit_file(repository, "stray.txt", "s\n", "not on main")
    git(repository, "checkout", "-q", BRANCH)
    git(repository, "merge", "-q", "--no-edit", stray)
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge of a commit not on origin/main refuses", code == 1
          and f"brings in {stray[:12]}, which is not on origin/main" in err, err)

    git(repository, "reset", "-q", "--hard", frozen_head)
    git(repository, "checkout", "-q", "main-line")
    main_tip = commit_file(repository, "hook.py", "main's own\n", "main adds hook.py too")
    git(repository, "update-ref", "refs/remotes/origin/main", main_tip)
    git(repository, "checkout", "-q", BRANCH)
    subprocess.run(["git", "-C", str(repository), "merge", "-q", "--no-edit", "origin/main"], capture_output=True)
    (repository / "hook.py").write_text("resolved by hand\n")
    git(repository, "add", "hook.py")
    git(repository, "commit", "-q", "--no-edit")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers)
    check("merge check: a merge of origin/main whose conflict was resolved by hand refuses, sending the pull "
          "request to the replace route", code == 1 and "has conflicts in hook.py, resolved by hand" in err
          and f"runs python3 {PROGRAM.resolve()} {NUMBER} again, which prints the replace route" in err, err)


def commissioned_reviewer_cases(root, repository, base, frozen_head):
    """Pull request 2213's reviews, ids, logins, states and order as GitHub returned them, bodies shortened.

    Round 0: the commissioned reviewer (mac-claude) posts its review as a COMMENT on the frozen-head,
    then merge-lane-2 requests changes on the same commit. Round 1: after the fix commit is pushed,
    the commissioned reviewer posts on it before merge-lane-2's next review. The scratch repository's
    commits stand in for the pull request's."""
    bash_guards = ("nn-systems/general-tools/bash-guards-verdict-changes-between-two-git-refs-on-"
                   "transcript-recorded-commands-check.py")
    reviewer_round_0 = pull_request_2213_review(
        5718075290, "mac-claude", "COMMENTED", frozen_head,
        "REQUEST_CHANGES\n\n**Verdict: one blocking finding.** In the bash-guards replay check, "
        "`include_subagents=True` is the only thing that keeps subagent transcripts in step 1.")
    merge_lane_round_0 = pull_request_2213_review(
        5718084175, "ned-review-merge", "CHANGES_REQUESTED", frozen_head,
        "Changes requested by merge-lane-2.\n\nBlocking, each in its own inline comment:\n"
        f"1. The reviewer's finding at `{bash_guards}:285`.\n2. Codex: the ripgrep prefilter.\n"
        "3. Codex: the grep fallback.\n4. merge-lane-2's fast-read hold.")
    reviewer_comments = [pull_request_2213_comment(
        4428022230, bash_guards, "**Blocks.** No test covers `include_subagents=True` here.")]
    merge_lane_comments = [
        pull_request_2213_comment(4428029719, "scripts/search-user-messages-in-transcripts.py",
                                  "**Blocks.** (Codex [P2]) The prefilter intersects the selected transcripts."),
        pull_request_2213_comment(4428029724,
                                  "scripts/claude_code_session_transcript_lookup_and_text_search__common.py",
                                  "**Blocks.** (Codex [P2]) The grep fallback replaces `\\d` with `[0-9]`."),
        pull_request_2213_comment(4428029732, "scripts/search-user-messages-in-transcripts.py",
                                  "**Blocks.** (merge-lane-2's fast-read hold) Reword the summary clause."),
    ]
    round_0 = {PR_VIEW: {"stdout": json.dumps({"url": URL, "headRefOid": frozen_head, "headRefName": BRANCH})},
               REVIEWS: {"stdout": lines([reviewer_round_0, merge_lane_round_0])},
               ISSUE_COMMENTS: {"stdout": ""}, ROUND_RECORD_POST + "*": {"stdout": "{}"},
               **comments_route(5718075290, reviewer_comments),
               **comments_route(5718084175, merge_lane_comments)}
    code, out, err = run(root, repository, round_0)
    check("2213: the brief reads the commissioned reviewer's **Blocks.** comment as well as merge-lane-2's",
          code == 0 and "Blocking findings (4)" in out and "include_subagents=True" in out
          and all(text in out for text in ["selected transcripts", "grep fallback", "summary clause"]), err + out)
    check("2213: the round is set by merge-lane-2's changes-requested review, not the earlier comment",
          f"Frozen-head: {frozen_head}" in out, out)
    check("2213: the brief names merge-lane-2's review, then the commissioned reviewer's, each once",
          f"The round's reviews: {URL}#pullrequestreview-5718084175 and {URL}#pullrequestreview-5718075290\n"
          in out, out)

    four_answers = answers_file(root, GOOD_ANSWERS + "3. Fixed.\n4. Fixed: reworded.\n")
    code, out, err = run(root, repository, round_0, "--check", "--answers", four_answers)
    check("2213: the check takes an answer to the commissioned reviewer's finding",
          code == 0 and "4 findings answered" in out and f"{bash_guards}: " in out, err + out)
    code, out, err = run(root, repository, round_0, "--check", "--answers", answers_file(root, GOOD_ANSWERS
                                                                                         + "3. Fixed.\n"))
    check("2213: the check refuses three answers to four findings",
          code == 1 and "no entry for finding 4" in err, err)

    fix = commit_file(repository, "hook.py", "fixed\n", "fix-round 0")
    reviewer_round_1 = pull_request_2213_review(
        5718557027, "mac-claude", "COMMENTED", fix,
        "REQUEST_CHANGES\n\nFix-round review of 258b1a01..e1effdcb.")
    after_push = dict(round_0, **{
        PR_VIEW: {"stdout": json.dumps({"url": URL, "headRefOid": fix, "headRefName": BRANCH})},
        REVIEWS: {"stdout": lines([reviewer_round_0, merge_lane_round_0, reviewer_round_1])},
        **comments_route(5718557027, [pull_request_2213_comment(
            4428404941, "scripts/claude_code_session_transcript_lookup_and_text_search__common.py",
            "**Blocks.** `\\w` is passed to ripgrep unchanged.")])})
    four_answers = answers_file(root, GOOD_ANSWERS + "3. Fixed.\n4. Fixed: reworded.\n")
    code, out, err = run(root, repository, after_push, "--check", "--answers", four_answers)
    check("2213: after the push, the commissioned reviewer's review of the new head is not part of the round",
          code == 0 and "4 findings answered" in out and f"New head {fix}" in out
          and "passed to ripgrep" not in out, err + out)
    git(repository, "reset", "-q", "--hard", frozen_head)

    reviewer_dismissed = dict(reviewer_round_0, state="DISMISSED")
    dismissed = dict(round_0, **{REVIEWS: {"stdout": lines([reviewer_dismissed, merge_lane_round_0])}})
    code, out, err = run(root, repository, dismissed)
    check("brief: a dismissed review of the frozen-head gives no blocking finding",
          code == 0 and "Blocking findings (3)" in out and "include_subagents" not in out, err + out)

    del base


def split_review_cases(root, repository, base, frozen_head):
    """Pull request 2131's reviews, ids, logins, states and order as GitHub returned them, bodies shortened.

    merge-lane-2 requested changes on an earlier head, then on the frozen-head it posted its review
    in two changes-requested parts, 14 s apart, after the commissioned reviewer's comment-only
    review; each part holds one **Blocks.** comment. base stands in for the earlier head."""
    grid = "nn-systems/cold-read/cold-read-grid.py"
    reviews = [
        review(review_id=5721655691, commit_id=base, body="merge-lane-2: the head test run failed again."),
        review(state="COMMENTED", review_id=5722014373, commit_id=frozen_head, login="mac-claude",
               body="REQUEST_CHANGES\n\nOne blocking finding: a docstring in another program is false."),
        review(review_id=5722016079, commit_id=frozen_head,
               body="merge-lane-2's graded review of head 68002364d.\n\n**Blocking (2, each a comment of "
                    "this review, because the reviewer's own comment sits outside the diff):**"),
        review(review_id=5722016646, commit_id=frozen_head,
               body="merge-lane-2's second part of its graded review of 68002364d: blocking finding 2."),
    ]
    routes = {**routes_for(frozen_head, reviews, comments=[], review_id=5722014373),
              **comments_route(5722016079, [comment(grid, "**Blocks.** At :841-843, a cell that hangs past "
                                                          "the time limit.", line=1, comment_id=1)]),
              **comments_route(5722016646, [comment(grid, "**Blocks.** In `scripts/sanity-check-adversarial-"
                                                          "prompts.py`, the docstring.", line=1, comment_id=2)])}
    code, out, err = run(root, repository, routes)
    check("2131: the brief reads the Blocks of both changes-requested parts of merge-lane-2's review of one head",
          code == 0 and "Blocking findings (2)" in out and "hangs past the time limit" in out
          and "sanity-check-adversarial-prompts.py" in out, err + out)
    check("2131: the brief names every review of the frozen-head, the latest changes-requested part first",
          f"The round's reviews: {URL}#pullrequestreview-5722016646 and {URL}#pullrequestreview-5722014373 "
          f"and {URL}#pullrequestreview-5722016079\n" in out, out)
    check("2131: two changes-requested reviews of one head are one round, so the second head's brief "
          "does not ask for the advisor", code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out, out)
    code, out, err = run(root, repository, routes, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("2131: the check takes answers to both parts' Blocks", code == 0 and "2 findings answered" in out,
          err + out)
    code, out, err = run(root, repository, routes, "--check", "--answers",
                         answers_file(root, "1. Fixed the time limit.\n"))
    check("2131: the check refuses an answers file with no entry for the first part's Block",
          code == 1 and "no entry for finding 2" in err, err)
    third_head = dict(routes, **{REVIEWS: {"stdout": lines(
        [review(review_id=5721600000, commit_id="earlier-head-5721600000"), *reviews])}})
    code, out, err = run(root, repository, third_head)
    check("2131: a review split in two on the third head reviewed asks for the advisor once",
          code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)


def rounds_on_one_head_cases(root, repository, base, frozen_head):
    """Two rounds on one frozen-head, and a review that re-posts an earlier one's Blocks.

    The re-post shape is pull request 2236's: merge-lane-2's graded review with no marked comment,
    then a second changes-requested review of the same head that re-posts its Block inline; ids,
    order and logins as GitHub returned them, the stated count written as this program reads it."""
    graded = review(review_id=5721453347, commit_id=frozen_head,
                    body="REQUEST_CHANGES\n\n**Blocking: 2**\n\nmerge-lane-2's graded review; the reviewer's inline Blocks.")
    reposted = review(review_id=5721459882, commit_id=frozen_head,
                      body="merge-lane-2 reposts the 2 blocking finding(s) of its review 5721453347 as "
                           "comments of this review.")
    routes = {**routes_for(frozen_head, [graded, reposted], comments=[BLOCKING_COMMENTS[1]],
                           review_id=5721453347),
              **comments_route(5721459882, [BLOCKING_COMMENTS[0], BLOCKING_COMMENTS[2]])}
    code, out, err = run(root, repository, routes)
    check("2236: an earlier changes-requested review's stated count is checked against the later review "
          "that re-posts its Blocks", code == 0 and "Blocking findings (2)" in out, err + out)

    commissioned = review(state="COMMENTED", review_id=20, commit_id=frozen_head, login="mac-claude",
                          body="REQUEST_CHANGES")
    grading = review(review_id=21, commit_id=frozen_head,
                     body="REQUEST_CHANGES\n\n**Blocking: 1**\n\nmerge-lane-2's graded review; the reviewer's inline Block.")
    graded = {**routes_for(frozen_head, [commissioned, grading], comments=[BLOCKING_COMMENTS[0]],
                           review_id=20), **comments_route(21, [])}
    code, out, err = run(root, repository, graded)
    check("a stated count in merge-lane-2's review with no marked comment of its own is checked against "
          "the Blocks of the commissioned reviewer's review posted before it",
          code == 0 and "Blocking findings (1)" in out and "hook.py swallows the error" in out, err + out)
    overstated = dict(graded, **{REVIEWS: {"stdout": lines([commissioned, dict(
        grading, body="REQUEST_CHANGES\n\n**Blocking: 2**\n\nmerge-lane-2's graded review.")])}})
    code, out, err = run(root, repository, overstated)
    check("a stated count that the round's other reviews' Blocks do not match is refused",
          code == 1 and "says **Blocking: 2**" in err
          and "1 of the inline comments of the round's other reviews" in err, err)

    first = review(review_id=21, commit_id=frozen_head, body="Round one.")
    second = review(review_id=22, commit_id=frozen_head, body="Round two: the finding still holds.")
    reviewer = review(state="COMMENTED", review_id=20, commit_id=frozen_head, login="mac-claude",
                      body="REQUEST_CHANGES")
    second_block = [comment("run.py", "**Blocks.** run.py still drops the exit code.", line=40, comment_id=31)]
    answered = {**routes_for(frozen_head, [review(review_id=19, commit_id="earlier-head-19"),
                                           reviewer, first, second],
                             comments=second_block, review_id=22),
                **comments_route(20, []), **comments_route(21, BLOCKING_COMMENTS),
                ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [20, 21])])}}
    code, out, err = run(root, repository, answered)
    check("a changes-requested review after a round answered without a commit on the same head "
          "briefs only its own Blocks",
          code == 0 and "Blocking findings (1)" in out and "still drops the exit code" in out
          and "hook.py swallows" not in out
          and f"The round's reviews: {URL}#pullrequestreview-22\n" in out, err + out)
    check("a round answered without a commit counts as a round, so the next one on the same head "
          "is the third and asks for the advisor", code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)
    older_wording = dict(answered, **{ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [20, 21],
                                                                                    wording="without a commit")])}})
    code, out, err = run(root, repository, older_wording)
    check("a record in the older wording, answered without a commit, still tells that round's reviews apart",
          code == 0 and "Blocking findings (1)" in out and "hook.py swallows" not in out, err + out)
    unanswered = dict(answered, **{ISSUE_COMMENTS: {"stdout": lines([round_record("f" * 40, [20, 21])])}})
    code, out, err = run(root, repository, unanswered)
    check("a record of a round on another head leaves both changes-requested reviews of this head in one round",
          code == 0 and "Blocking findings (3)" in out and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)

    one_round = routes_for(frozen_head, [reviewer, first], review_id=21) | comments_route(20, [])
    code, out, err = run(root, repository, one_round, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("check: a round with no commit records on the pull request which reviews it answered",
          code == 0 and "Send merge-lane-2 this message" in out and len(posts) == 1
          and posts[0][:3] == ["api", f"repos/{{owner}}/{{repo}}/issues/{NUMBER}/comments", "-f"]
          and posts[0][3].startswith(f"body=Fix-round answered every finding: frozen-head {frozen_head}, "
                                     "reviews 20 21. Settled findings' comment ids: 1 3.\n")
          and f"Posted by scripts/{PROGRAM.name} --check." in posts[0][3]
          and str(PROGRAM.resolve()) not in posts[0][3], err + out + json.dumps(posts))
    recorded = dict(one_round, **{ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [20, 21],
                                                                                 settled_comment_ids=[1, 3])])}})
    del recorded[ROUND_RECORD_POST + "*"]
    code, out, err = run(root, repository, recorded, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("check: run again after the record is posted, it prints the message and posts no second record",
          code == 0 and "Send merge-lane-2 this message" in out, err + out)
    stale = dict(one_round, **{ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [20, 21],
                                                                              settled_comment_ids=[1])])}})
    code, out, err = run(root, repository, stale, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("check: run again after an answer changed, it posts a corrected record naming the findings now settled",
          code == 0 and "Send merge-lane-2 this message" in out and len(posts) == 1
          and "reviews 20 21. Settled findings' comment ids: 1 3.\n" in posts[0][3], err + out + json.dumps(posts))
    in_force = round_record(frozen_head, [20, 21], settled_comment_ids=[1, 3])
    overlapping = dict(one_round, **{ISSUE_COMMENTS: [
        {"stdout": lines([in_force])},
        {"stdout": lines([in_force, round_record(frozen_head, [20, 21], comment_id=901, settled_comment_ids=[1])])}]})
    code, out, err = run(root, repository, overlapping, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("check: when an overlapping run posts a record settling other findings after this run read the records, "
          "this run reads them again before deciding and posts a corrected record",
          code == 0 and len(posts) == 1 and "reviews 20 21. Settled findings' comment ids: 1 3.\n" in posts[0][3],
          err + out + json.dumps(posts))
    dismissed = dict(one_round, **{ISSUE_COMMENTS: {"stdout": lines([round_record(frozen_head, [19, 20, 21],
                                                                                  settled_comment_ids=[1, 3])])}})
    code, out, err = run(root, repository, dismissed, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("check: run again after one of the recorded reviews dropped out of the round, it posts a corrected record "
          "naming the fewer reviews, which supersedes the earlier record",
          code == 0 and len(posts) == 1 and "reviews 20 21. Settled findings' comment ids: 1 3.\n" in posts[0][3],
          err + out + json.dumps(posts))
    failing = dict(one_round, **{ROUND_RECORD_POST + "*": {"exit": 1, "stderr": "HTTP 403"}})
    code, out, err = run(root, repository, failing, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("check: when the record cannot be posted, it fails with exit 2 and prints no message for merge-lane-2",
          code == 2 and "HTTP 403" in err and "Send merge-lane-2" not in out, err + out)
    fix = commit_file(repository, "hook.py", "fixed\n", "fix")
    code, out, err = run(root, repository, routes_for(fix, [reviewer, first], review_id=21) | comments_route(20, []),
                         "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("check: a round that pushed a commit records on the pull request which reviews it answered",
          code == 0 and f"New head {fix}" in out and len(posts) == 1
          and posts[0][3].startswith(f"body=Fix-round answered every finding: frozen-head {frozen_head}, "
                                     "reviews 20 21. Settled findings' comment ids: 1 3.\n"), err + out + json.dumps(posts))
    git(repository, "reset", "-q", "--hard", frozen_head)
    del base



PULL_REQUEST_2620_MAC_CLAUDE_REVIEW = {
    "id": 5779061216, "user": {"login": 'mac-claude'}, "state": 'COMMENTED',
    "commit_id": 'dc0950712c83b79f47fecd3a2d7cf750dcb99b79',
    "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#pullrequestreview-5779061216',
    "body": ('APPROVE\n'
            '\n'
            'Reviewed the whole PR at head dc0950712 (first round). Merge base e7ab8b286 is the same as `git merge-base origin/main HEAD`. Environment: Python 3.14.4 at /usr/bin/python3, on ned-box.\n'
            '\n'
            'I have two findings, both non-blocking in my judgment, posted inline: a mutant on the moved-comment read-back that survives (posting :267), and a moved comment whose text holds a `- `path:N`: ` line is read back as extra comments (posting :263). In both cases the subcommand either drops text or refuses with nothing on stdout. Neither touches the blocking count.\n'
            '\n'
            '**Verified against the repository**\n'
            '- **Blocking counting unchanged.**\n'
            "  - The fix-round's `marked()` uses `BLOCKING_MARKER_PATTERN.match` (`\\*\\*Blocks\\b[^*\\n]*\\*\\*`), so `**fix-next** `, `**fix-in-maintenance** ` and `**file-for-later** ` cannot match it.\n"
            '  - `with_finding_category_marks` still runs `fix_round.without_reposts` over the marked bodies, then counts with `fix_round.marked`. A duplicate gets the same mark, so it is still dropped.\n'
            "  - The test's REQUEST_CHANGES case still posts `**Blocking: 2**` with non-blocking comments now marked.\n"
            '  - The new case checks that no non-blocking mark matches `BLOCKING_MARKER_PATTERN`.\n'
            "- **Mark round trip.** I probed the head commit's functions directly:\n"
            '  - An inline comment and a moved comment whose path has spaces (`a b/c d.py`) and whose text has backticks, bold and a newline both read back with the right category and the full text.\n'
            '  - A path containing a colon reads back correctly.\n'
            '  - The one failure I found is the bullet-line case in finding 2.\n'
            '- **Subcommand.**\n'
            "  - It reads every page through `gh api --paginate --slurp` and flattens the pages. ned-box's gh is 2.102.0, which has `--slurp`.\n"
            '  - It leaves out replies (`in_reply_to_id`) and reads only `ned-review-merge` reviews.\n'
            '  - It prints a restated finding once; the key is (category, path, text).\n'
            '  - Refusals and failures go to stderr only (main :1061-1071), and the tests assert `out == ""`.\n'
            "- **Hook load.** The hook (`...user-prompt-submit-hook.py:52`) loads the follow-up program. That program's top level does not load the posting program: `load_script_beside_this_one(POSTING_PROGRAM_FILE_NAME)` runs only inside the subcommand function. Checked by reading.\n"
            "- **Read-back through the hook's parser.** It checks the block against the hook's request-line pattern, its finding-line pattern and 1..n numbering, so it is not a tautology. But argparse supplies an int and the text is flattened with `str.split()`, which splits on every character `splitlines` breaks on. So today only a path holding a line-break character could trip it. Its value is catching drift in the parser.\n"
            '- `#no_defect_fixed` is right: the change adds behaviour and fixes no defect on main.\n'
            '\n'
            '**Callers and readers** (each `git grep`ped at head):\n'
            "- `with_blocking_marks`: no callers remain. Its only caller, the posting program's main :408, now calls `with_finding_category_marks`.\n"
            "- Readers of merge-lane-2's inline comment bodies:\n"
            "  - The fix-round program's `blocking_findings` (:339-355) still works, by reading and by the round-trip test cases that call it.\n"
            '  - `scripts/merge-gate.sh:278` reads inline comments for timestamps and activity, not body marks. Still works, by reading.\n'
            '  - `scripts/pull-request-review-plan.py:835` counts inline comments per review. Still works, by reading.\n'
            '- The outside-the-diff body line format has the same text as before, and only the new reader parses it.\n'
            '- The new subcommand has no callers yet; per the description, the seat-brief sentence is held for the user.\n'
            '\n'
            '**Tests** (env -u GIT_*; PYTHONDONTWRITEBYTECODE=1 python3 -B). Both files fake gh, and every git push goes to a local origin under a mkdtemp; neither writes to nedsnodes-logs or a remote.\n'
            '- Head, `scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py`: exit 0, 71 PASS, 0 failed, no SKIP lines.\n'
            '- Head, `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step-test.py`: exit 0, 175 PASS, "PASSED: 0 failed", no SKIP lines.\n'
            '- Merge base, posting test: exit 1, 24 PASS, 2 FAIL, then an AttributeError traceback (`review_comment_opening_mark_for_finding_category` is missing) stops the file.\n'
            '  - The two failures are "posted ... each other comment opened with its category in bold" (the claim that non-blocking comments get a mark) and "a finding opening with a hand-written category mark exits 2" (the refusal claim).\n'
            '  - The no-blocking-match case and the round-trip case never ran at the base.\n'
            '- Merge base, follow-up test: exit 2, 17 PASS, 1 FAIL ("--help exits 0 and names every subcommand"; the subcommand exists). The file then stops on argparse\'s SystemExit(2) inside `test_print_block`, so no print-block case ran at the base. The evidence for those cases is mutation testing.\n'
            '\n'
            '**Mutation testing.** Each mutant ran in a detached worktree at head, with `__pycache__` cleared; `git diff HEAD` showed the one intended line, and `git status --porcelain --untracked-files=no` was empty after the restore.\n'
            "- M1, posting :279, base line put back (non-blocking comments posted unmarked): killed by the posting test's post-shape case and round-trip case.\n"
            "- M2, posting :250, condition set to `False` (the reader ignores non-blocking marks): killed by the posting test's hand-written-mark case and round trip, and by 3 follow-up print-block cases.\n"
            '- M3, posting :218, `if marked:` set to `if False:`: killed by the hand-written-category-mark refusal case.\n'
            '- M4, posting :267, continuation branch disabled: **SURVIVED** in both files. It is not equivalent; see finding 1.\n'
            "- M5, follow-up :965, dedupe removed: killed by the posting test's round trip (restated finding).\n"
            '- M6, follow-up :943, approving-review refusal disabled: killed by the "refuses when merge-lane-2 has no approving review" case.\n'
            '- M7, follow-up :932, replies kept: killed by the "reads only merge-lane-2\'s reviews, leaves out replies" case.\n'
            '- M8, follow-up :952, `continue` instead of the refusal: killed by both unmarked-comment refusal cases.\n'
            '- M9, follow-up :929, account filter set to `True`: killed by 3 cases.\n'
            '- M10, follow-up :977, read-back check disabled: killed by both read-back cases.\n'
            '- M11, follow-up :965, must-fix-now kept: killed by the round trip and the "only must-fix-now prints nothing" case.\n'
            '- M12, follow-up :939, moved comments not read: killed by the round trip and the moved-unmarked refusal case.\n'
            '\n'
            '**Questions (not findings):**\n'
            '- The dedupe key leaves out the line, so two different findings with identical text on one file collapse into one.\n'
            '- Non-blocking findings from earlier changes-requested reviews are printed even if a fix-round already settled them. The docstring says this, so it is a design choice for merge-lane-2.\n'
            '\n'
            '**Not checked:**\n'
            '- Live gh against GitHub. Every run used a fake gh, so the real field shapes of `pulls/N/comments` (`pull_request_review_id`, `in_reply_to_id`, `line`/`original_line`) come from the API contract, not from observed data. A dry run of the subcommand on an already-merged PR would make this checkable.\n'
            '- Multi-page pagination is not exercised by any test, only read.\n'
            '- Hook timing was not measured; I checked the load order by reading.\n'
            '- The full test run was not run; merge-lane-2 runs it.')}
PULL_REQUEST_2620_MAC_CLAUDE_COMMENTS = [
    {"id": 4475925026, "path": 'scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py', "line": None, "original_line": None,
     "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#discussion_r4475925026',
     "body": ('Surviving mutant: the line that joins a moved comment\'s continuation lines (`elif comments: comments[-1]["body"] += "\\n" + line`) has no test.\n'
              '\n'
              '- **Mutation:** I replaced it with `elif False: pass`. Both test files still pass: posting test exit 0, follow-up test exit 0.\n'
              '- **Why it survives:** the round-trip test\'s only moved comment is the one-line `scripts/other.py:8` "Outside.". Its two-line finding is on line 2, which is inside the diff, so it is never moved into the body.\n'
              '- **The mutant is not equivalent.** My probe at head reads a two-line moved comment back with its second line. Under the mutation, a fix-next, fix-in-maintenance or file-for-later comment on a line outside the diff whose text spans more than one line would come back as its first line only. The `#follow_up_request` block would then carry a truncated finding.\n'
              '\n'
              'A round-trip case with a multi-line comment on a line outside the diff would kill this mutant.')},
    {"id": 4475925031, "path": 'scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py', "line": None, "original_line": None,
     "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#discussion_r4475925031',
     "body": ('A comment moved into the review body is read back as several comments when a continuation line of its text has the moved-comment form `- `<path>:<line>`: ...`. Reviewers often cite other places in exactly that form.\n'
              '\n'
              '**Reproduced at head:** I ran `with_finding_category_marks` then `with_outside_comments_in_body` (with no commentable lines) on one fix-in-maintenance comment on `x.py:5`, with this text:\n'
              '\n'
              '```\n'
              'Same issue in two places:\n'
              '- `y.py:12`: here too\n'
              '- `z.py:3`: and here\n'
              '```\n'
              '\n'
              '`outside_the_diff_comments_read_back_from_review_body` returns three comments:\n'
              '- `x.py:5`, fix-in-maintenance, truncated to "Same issue in two places:"\n'
              '- `y.py:12`, with no mark\n'
              '- `z.py:3`, with no mark\n'
              '\n'
              '**Effect on the subcommand:**\n'
              '- Usually it refuses, naming a comment on `y.py:12` that merge-lane-2 never wrote. stdout stays empty, so no bad block is saved.\n'
              '- If such a continuation line itself starts with a category mark after the `: `, the subcommand prints an extra finding that merge-lane-2 never made.\n'
              '\n'
              "The moved-comment line format needs a delimiter that a comment's own text cannot reproduce, on the write side (`OUTSIDE_THE_DIFF_LINE_FORMAT`, :111) or the read side.")}]
PULL_REQUEST_2620_MERGE_LANE_2_REVIEW = {
    "id": 5779070233, "user": {"login": 'ned-review-merge'}, "state": 'CHANGES_REQUESTED',
    "commit_id": 'dc0950712c83b79f47fecd3a2d7cf750dcb99b79',
    "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#pullrequestreview-5779070233',
    "body": ('REQUEST_CHANGES\n'
            '\n'
            '**Blocking: 1**\n'
            '\n'
            'merge-lane-2 review of head dc0950712c83b79f47fecd3a2d7cf750dcb99b79 (round 1), full tier. An independent fresh Claude reviewer (mac-claude, review above) and the Codex review cell (gpt-6.1-sol, built-in review from merge base e7ab8b28) both reviewed it; merge-lane-2 graded their findings and added none of its own.\n'
            '\n'
            '**Checked**\n'
            '- Head test run on the merged tree 2ce6ced682f8: 59 passed, 0 failed.\n'
            '- mac-claude verified, against the repository, that blocking counting is unchanged (no category mark matches BLOCKING_MARKER_PATTERN; without_reposts and marked still applied), that the hook does not load the posting program, and that refusals go to stderr only; it ran 12 mutants, 11 killed.\n'
            '- Fast reads of the 7 changed messages (records under nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/, the 2026-11-04 and 2026-11-04-2 records of the ids in the review plan): no misreading, so no hold. Set aside as coming from reading a message apart from its output: every struggle with an unexpanded {placeholder}, and the whole read of the block-printing line (it is the block itself).\n'
            '\n'
            "**Blocking (1)**, inline at posting :263, raised by both Codex (P2) and mac-claude, reproduced by mac-claude at head: a comment moved into the review body whose text has a continuation line of the form `- `<path>:<line>`: ...` is read back as several comments. When those lines carry a category mark, the subcommand prints a block with a truncated finding and a finding merge-lane-2 never made, and reports success. Graded must-fix-now under question 2 of merge-lane-2's grading (a result someone relies on can be wrong while the code reports success; a constructed case is enough).\n"
            '\n'
            '**Non-blocking, sent as follow-ups after the merge**\n'
            "1. fix-next, posting :267: the continuation-join line's mutant survives (inline).\n"
            '2. Fast-read struggles: posting :220 "so leave it out of the body" ("it" can be read as the finding_category key); follow-up :920 "printed no list of pages" is opaque about what was expected; follow-up :944 "not final" does not say whether the review is still running or requested changes; follow-up :954 "the merge message" is not defined and "If they hold none" has two possible antecedents; follow-up :978 gives no next step when the read-back check fails.\n'
            '\n'
            '**Questions from mac-claude, for the author to answer**\n'
            '- The dedupe key leaves out the line, so two different findings with identical text on one file collapse into one. Intended?\n'
            '- Non-blocking findings of an earlier changes-requested review are printed even when a fix-round settled them (the docstring says so).\n'
            '\n'
            "For each finding you fix, say in the fix commit's message whether the finding is one case of a wider pattern; if it is, name the pattern. Fix the other cases in this pull request when they run the same test suites or a reviewer would check them the same way; list in the commit message any you leave for a follow-up pull request. After the merge, merge-lane-2 sends you that list, as it does non-blocking findings, and you open a follow-up pull request for them or tell merge-lane-2 why not.")}
PULL_REQUEST_2620_MERGE_LANE_2_COMMENTS = [
    {"id": 4475930572, "path": 'scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py', "line": None, "original_line": None,
     "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#discussion_r4475930572',
     "body": ('**Blocks** A comment moved into the review body is read back as several comments when a continuation line of its text has the moved-comment form `- `<path>:<line>`: ...` (reproduced by mac-claude at head, also Codex P2). When such a line carries a category mark after the `: `, `print-follow-up-request-block-from-merge-lane-2-reviews` prints a truncated finding plus one merge-lane-2 never made, and exits 0. Fix: make the read-back detect this, for example by having the posting program check that the moved comments read back exactly as posted and refuse otherwise, or by a line format the text cannot reproduce; add a round-trip case with such a continuation line.')},
    {"id": 4475930574, "path": 'scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py', "line": None, "original_line": None,
     "html_url": 'https://github.com/nedsnodes/nedsnodes/pull/2620#discussion_r4475930574',
     "body": ('The continuation-join line `elif comments: comments[-1]["body"] += "\\n" + line` has no test: replacing it with `elif False: pass` leaves both test files passing (mac-claude, mutant M4). A round-trip case with a multi-line comment on a line outside the diff would kill it.')}]


def moved_into_body_cases(root, repository, base, frozen_head):
    """merge-lane-2's review whose only Block the review poster moved into the body, being outside the diff,
    beside the commissioned reviewer's inline Block, which merge-lane-2 graded fix-later."""
    reviewer = review(state="COMMENTED", review_id=20, commit_id=frozen_head, login="mac-claude", body="REQUEST_CHANGES")
    grading_body = ("REQUEST_CHANGES\n\n**Blocking: 1**\n\nmerge-lane-2's graded review.\n\n"
                    "Comments on lines outside this pull request's diff:\n"
                    "- `setup.py:3`: **Blocks** setup.py drops the exit code.\n  Second line of the finding.\n"
                    "- `setup.py:9`: **fix-later** a note.")
    grading = review(review_id=21, commit_id=frozen_head, body=grading_body)
    routes = {**routes_for(frozen_head, [reviewer, grading],
                           comments=[comment("run.py", "**fix-later** the reviewer's finding.", line=40, comment_id=33)],
                           review_id=21),
              **comments_route(20, [comment("run.py", "**Blocks.** the reviewer's finding.", line=40, comment_id=31)])}
    code, out, err = run(root, repository, routes)
    grading_url = grading["html_url"]
    blocking_section = out.split("Blocking findings (1)")[1].split("Fix-later findings")[0]
    check("a Block merge-lane-2's review moved into its body is briefed with its whole text and the review's "
          "link, and the reviewer's Block it graded fix-later is briefed as a fix-later finding, beside the "
          "fix-later finding moved into the body",
          code == 0 and "Blocking findings (1)" in out
          and f"1. setup.py:3 ({grading_url})\n**Blocks** setup.py drops the exit code.\nSecond line of the finding." in out
          and "setup.py:9" not in blocking_section and "the reviewer's finding" not in blocking_section
          and "Fix-later findings to answer in this round too (2)" in out
          and f"2. run.py:40 ({URL}#discussion_r33)\n**fix-later** the reviewer's finding." in out
          and f"3. setup.py:9 ({grading_url})\n**fix-later** a note." in out,
          err + out)

    moved_fix_later = dict(routes, **{REVIEWS: {"stdout": lines([reviewer, dict(grading, body=grading_body.replace(
        "**Blocks** setup.py", "**fix-later** setup.py"))])}})
    code, out, err = run(root, repository, moved_fix_later)
    check("a moved comment that does not block leaves the brief to the stated count",
          code == 0 and "Blocking findings (1)" in out, err + out)

    # An ungraded round briefs every review's inline Blocks, so only the login check keeps another
    # account's moved-comment section out; logins on both sides of merge-lane-2's catch an ordering comparison.
    lane_ungraded = review(commit_id=frozen_head, body="REQUEST_CHANGES")
    for login in ("mac-claude", "zz-reviewer"):
        other = review(state="COMMENTED", review_id=20, commit_id=frozen_head, login=login,
                       body="REQUEST_CHANGES\n\nComments on lines outside this pull request's diff:\n"
                            "- `setup.py:3`: **Blocks** another account's moved finding.")
        code, out, err = run(root, repository, {**routes_for(frozen_head, [other, lane_ungraded]),
                                                **comments_route(20, [])})
        check(f"in an ungraded round, a Block in the moved-comment section of {login}'s review body is not briefed",
              code == 0 and "Blocking findings (2)" in out and "another account's moved finding" not in out, err + out)

    read_back = load_program().outside_the_diff_comments_read_back_from_review_body(
        "REQUEST_CHANGES\n- `quoted.py:1`: **Blocks** a line above the heading.\n"
        "Comments on lines outside this pull request's diff:\n- `setup.py:3`: **Blocks** the moved finding.")
    check("a line in the moved-comment form above the moved-comment heading is not read back as a moved comment",
          read_back == [{"path": "setup.py", "line": 3, "body": "**Blocks** the moved finding."}], repr(read_back))

    read_back = load_program().outside_the_diff_comments_read_back_from_review_body(
        "Comments on lines outside this pull request's diff:\n  an indented line before any moved comment\n"
        "- `setup.py:3`: **Blocks** the moved finding.\n  its continuation.\n\nA closing paragraph.")
    check("only an indented line after a moved comment continues it: an indented line before the first one, "
          "a blank line and an unindented paragraph after it are not read back",
          read_back == [{"path": "setup.py", "line": 3, "body": "**Blocks** the moved finding.\nits continuation."}],
          repr(read_back))
    del base


def stated_count_position_cases(root, repository, base, frozen_head):
    """Pull request 2620's round 1, its reviews and their comments as GitHub returned them, in order.

    mac-claude's COMMENTED review quotes "**Blocking: 2**" in a code span on its body's eleventh line;
    merge-lane-2's review, posted by merge-lane-pull-request-reviewer-review-post-and-read-back.py,
    states **Blocking: 1** on its third line and marks 1 inline comment. The scratch repository's
    frozen-head stands in for the pull request's commit."""
    reviewer = dict(PULL_REQUEST_2620_MAC_CLAUDE_REVIEW, commit_id=frozen_head)
    grading = dict(PULL_REQUEST_2620_MERGE_LANE_2_REVIEW, commit_id=frozen_head)
    routes = {PR_VIEW: {"stdout": json.dumps({"url": URL, "headRefOid": frozen_head, "headRefName": BRANCH})},
              REVIEWS: {"stdout": lines([reviewer, grading])},
              ISSUE_COMMENTS: {"stdout": ""}, ROUND_RECORD_POST + "*": {"stdout": "{}"},
              **comments_route(reviewer["id"], PULL_REQUEST_2620_MAC_CLAUDE_COMMENTS),
              **comments_route(grading["id"], PULL_REQUEST_2620_MERGE_LANE_2_COMMENTS)}
    code, out, err = run(root, repository, routes)
    check("2620: a Blocking count a reviewer quotes in a code span of its review's prose is not read, so "
          "merge-lane-2's stated count, which matches its own Blocks, briefs the round",
          code == 0 and "Blocking findings (1)" in out
          and "is read back as several comments when a continuation" in out
          and "Surviving mutant" not in out, err + out)

    reviewer_blocks = [comment("hook.py", "**Blocks** A finding merge-lane-2 graded fix-later.", comment_id=41)]
    # A login sorting after merge-lane-2's tells an ordering comparison of logins from an equality one.
    for login in ("mac-claude", "zz-reviewer"):
        counted_reviewer = dict(reviewer, body="REQUEST_CHANGES\n\n**Blocking: 3**\n\nThree blockers.",
                                user={"login": login})
        lane_only = dict(routes, **{REVIEWS: {"stdout": lines([counted_reviewer, grading])},
                                    **comments_route(reviewer["id"], reviewer_blocks)})
        code, out, err = run(root, repository, lane_only)
        check(f"a count where the review poster writes it, in {login}'s commissioned review, is not checked, "
              "and its Blocks do not block, since only merge-lane-2's review grades the round",
              code == 0 and "Blocking findings (1)" in out and "graded fix-later" not in out, err + out)

    for body in ["REQUEST_CHANGES\n\nThe reviewer's test posts `**Blocking: 2**`; one finding blocks.",
                 "REQUEST_CHANGES\n\n**Blocking: 2**, both inline.",
                 "**Blocking: 2**\n\nREQUEST_CHANGES",
                 "Changes requested.\n\n**Blocking: 2**\n\nBoth inline."]:
        prose = dict(routes, **{REVIEWS: {"stdout": lines([dict(grading, body=body)])}})
        code, out, err = run(root, repository, prose)
        check(f"a Blocking count away from the line the review poster writes is not read: {body[:40]!r}",
              code == 0 and "Blocking findings (1)" in out, err + out)
    del base


def gh_timeout_case():
    specification = importlib.util.spec_from_file_location("fix_round_program", PROGRAM)
    program = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(program)

    def time_out(*arguments, **options):
        raise subprocess.TimeoutExpired(arguments[0], options.get("timeout"))

    original_run = subprocess.run
    program.subprocess.run = time_out
    try:
        program.gh(["pr", "view", "7"])
        check("gh: a call that times out raises StepFailed", False, "no exception")
    except program.StepFailed as failure:
        check("gh: a call that times out raises StepFailed naming the limit",
              "did not finish within 60 s" in str(failure), str(failure))
    finally:
        program.subprocess.run = original_run

    def creator_times_out(command, *arguments, **options):
        if command[0] == sys.executable:
            raise subprocess.TimeoutExpired(command, options.get("timeout"))
        return original_run(command, *arguments, **options)

    with tempfile.TemporaryDirectory() as directory:
        git(Path(directory), "init", "-q")
        original_directory = os.getcwd()
        os.chdir(directory)
        program.subprocess.run = creator_times_out
        try:
            program.topic_worktree_made_by_creator(BRANCH)
            check("topic-worktree: a worktree creator that times out raises StepFailed", False, "no exception")
        except program.StepFailed as failure:
            check("topic-worktree: a worktree creator that times out raises StepFailed naming the limit and branch",
                  f"did not finish in 300 seconds and was stopped, so a topic-worktree for {BRANCH} may be half made"
                  in str(failure), str(failure))
        finally:
            program.subprocess.run = original_run
            os.chdir(original_directory)


NEW_BRANCH = "moved-change-topic-branch"
PARTLY_MAIN = "".join(f"line {n}\n" for n in range(1, 21))
PARTLY_FROZEN = PARTLY_MAIN.replace("line 2\n", "line 2 kept\n").replace("line 18\n", "line 18 moved\n")
PARTLY_KEPT_ONLY = PARTLY_MAIN.replace("line 2\n", "line 2 kept\n")
PARTLY_MOVED_ONLY = PARTLY_MAIN.replace("line 18\n", "line 18 moved\n")
ANSWERS_TEXT = "1. Fixed.\n2. Does not hold: moved.\n"
# Stands in for scripts/run-all-test-suites.py in the scratch repository.
FAKE_TESTS = 'import os, sys\nsys.exit(int(os.environ.get("FAKE_TESTS_EXIT", "0")))\n'
# A git that leaves a branch in place on git branch -D, so the program's check that the branch is gone can fail.
GIT_KEEPING_DELETED_BRANCH = r'''#!/usr/bin/env python3
import os, sys
if "branch" in sys.argv and "-D" in sys.argv:
    sys.exit(0)
os.execv(os.environ["REAL_GIT"], ["git", *sys.argv[1:]])
'''


def move_repository(root):
    """A repository with a bare origin; topic adds moved.py and changes two lines of partly.txt, and the round's
    pull request's branch undoes moved.py and the moved line, keeping the other."""
    origin = root / "origin.git"
    git(root, "init", "-q", "--bare", "-b", "main", str(origin))
    repository = root / "move-repository"
    repository.mkdir()
    git(repository, "init", "-q", "-b", "main")
    git(repository, "config", "user.email", "test@example.invalid")
    git(repository, "config", "user.name", "test")
    git(repository, "remote", "add", "origin", str(origin))
    # No .gitignore: a branch cut before .gitignore named the answers file shows it as untracked.
    (repository / "scripts").mkdir()
    (repository / "scripts" / "run-all-test-suites.py").write_text(FAKE_TESTS)
    (repository / "partly.txt").write_text(PARTLY_MAIN)
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "main")
    git(repository, "push", "-q", "origin", "main")
    git(repository, "fetch", "-q", "origin")
    git(repository, "switch", "-q", "-c", "topic")
    (repository / "moved.py").write_text("moved\n")
    (repository / "partly.txt").write_text(PARTLY_FROZEN)
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "topic work")
    frozen_head = git(repository, "rev-parse", "HEAD")
    git(repository, "switch", "-q", "-c", BRANCH)
    git(repository, "rm", "-q", "moved.py")
    (repository / "partly.txt").write_text(PARTLY_KEPT_ONLY)
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "fix-round: move the change out")
    (repository / ANSWERS_NAME).write_text(ANSWERS_TEXT)
    return repository, frozen_head


def move_routes(frozen_head, body, pull_request_create=None):
    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    routes[f"pr create --base main --head {NEW_BRANCH} --title Move it --body-file {body}"] = (
        pull_request_create or {"stdout": "https://github.com/o/r/pull/41\n"})
    return routes


def move_cases(root, _repository, _base, _frozen_head):
    repository, frozen_head = move_repository(root)
    answers = repository / ANSWERS_NAME
    body = root / "description.md"
    body.write_text("Moves the timeout change.\n")
    routes = move_routes(frozen_head, body)
    finish = ("--move-change-to-own-pull-request-finish", "--title", "Move it", "--body-file", str(body))

    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: refuses when no move is under way, exit 1", code == 1 and "No move is under way" in err, err)
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-finish", "--title", "Move it")
    check("move-finish: --title without --body-file is a usage error, exit 2",
          code == 2 and "needs --title and --body-file" in err, err)
    # A name that sorts before the answers file's, so only an exact match on the answers file's name lets it through.
    (repository / "a-stray.txt").write_text("stray\n")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: refuses a change outside the round's commit whose name sorts before the answers file's",
          code == 1 and "a-stray.txt" in err, out + err)
    (repository / "a-stray.txt").unlink()
    (repository / "stray.txt").write_text("stray\n")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: refuses a worktree with changes outside the round's commit, naming them",
          code == 1 and "stray.txt" in err and git(repository, "branch", "--show-current") == BRANCH, err)
    (repository / "stray.txt").unlink()
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "missing.py")
    check("move-start: refuses a path the frozen-head does not hold",
          code == 1 and f"frozen-head {frozen_head[:12]} has no file missing.py" in err, err)
    # topic, below, sorts after the branch move-start runs on; this branch sorts before it, and sits at the
    # frozen-head, so a move-start that let it through refuses for having no commit on top of the frozen-head.
    git(repository, "switch", "-q", "-c", "a-branch-that-sorts-first", frozen_head)
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: refuses on a branch whose name sorts before the branch it runs on",
          code == 1 and "but this worktree is on a-branch-that-sorts-first" in err, err)
    git(repository, "switch", "-q", "-")
    git(repository, "switch", "-q", "topic")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: refuses on any branch but the round's local branch",
          code == 1 and f"runs on the pull request's branch {BRANCH}, but this worktree is on topic" in err, err)
    git(repository, "switch", "-q", BRANCH)
    round_commit = git(repository, "rev-parse", "HEAD")
    git(repository, "reset", "-q", "--keep", frozen_head)
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: refuses before the round's commit exists", code == 1 and "no commit on top of the frozen-head" in err, err)
    git(repository, "reset", "-q", "--keep", round_commit)
    state_file = repository / ".git" / "fix-round-move-to-own-pull-request.json"
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch",
                         "bad..name", "moved.py")
    check("move-start: a switch git refuses fails with exit 2, leaving nothing recorded and the answers file in place",
          code == 2 and "bad..name" in err and answers.read_text() == ANSWERS_TEXT and not state_file.exists()
          and git(repository, "branch", "--show-current") == BRANCH, out + err)
    git(repository, "branch", NEW_BRANCH, "origin/main")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch",
                         NEW_BRANCH, "moved.py")
    check("move-start: refuses a new topic branch that already exists, leaving the answers file in place",
          code == 1 and f"A local branch {NEW_BRANCH} already exists" in err
          and answers.read_text() == ANSWERS_TEXT and not state_file.exists()
          and git(repository, "branch", "--show-current") == BRANCH, out + err)
    git(repository, "branch", "-q", "-D", NEW_BRANCH)
    # An ignored directory at a path origin/main newly tracks: without --no-overwrite-ignore,
    # git switch replaces its file with main's, and the only copy is lost.
    main_clone = root / "move-main-clone"
    git(root, "clone", "-q", str(root / "origin.git"), str(main_clone))
    (main_clone / "ignored-here").mkdir()
    (main_clone / "ignored-here" / "notes.txt").write_text("main's copy\n")
    git(main_clone, "add", "-A")
    git(main_clone, "-c", "user.email=test@example.invalid", "-c", "user.name=test",
        "commit", "-q", "-m", "main tracks a file the worktree ignores")
    git(main_clone, "push", "-q", "origin", "main")
    git(repository, "fetch", "-q", "origin")
    (repository / "ignored-here").mkdir()
    (repository / "ignored-here" / ".gitignore").write_text("*\n")
    (repository / "ignored-here" / "notes.txt").write_text("the only copy\n")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch",
                         NEW_BRANCH, "moved.py")
    check("move-start: a switch over an ignored file at a path origin/main tracks fails with exit 2, naming the "
          "file, leaving nothing recorded, and the file survives",
          code == 2 and "ignored-here/notes.txt" in err and not state_file.exists()
          and answers.read_text() == ANSWERS_TEXT
          and git(repository, "branch", "--show-current") == BRANCH
          and (repository / "ignored-here" / "notes.txt").read_text() == "the only copy\n", out + err)
    shutil.rmtree(repository / "ignored-here")
    # Put origin/main back, so the cases below see the main they were written for.
    git(main_clone, "push", "-q", "--force", "origin", "HEAD~1:main")
    git(repository, "fetch", "-q", "origin")

    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: switches to the new topic branch cut from origin/main, with the named file copied whole",
          code == 0 and git(repository, "branch", "--show-current") == NEW_BRANCH
          and f"copied from the frozen-head {frozen_head[:12]}." in out
          and git(repository, "merge-base", "HEAD", "origin/main") == git(repository, "rev-parse", "origin/main")
          and (repository / "moved.py").read_text() == "moved\n"
          and (repository / "partly.txt").read_text() == PARTLY_MAIN, out + err)
    check("move-start: sets the answers file aside, out of the new topic branch's worktree", not answers.exists(), err)
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", "another-branch")
    check("move-start: refuses a second move while one is under way", code == 1 and "already under way" in err, err)
    git(repository, "switch", "-q", "main")
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: refuses on any branch but the one --move-change-to-own-pull-request-cut-new-topic-branch made",
          code == 1 and f"runs on {NEW_BRANCH}, which --move-change-to-own-pull-request-cut-new-topic-branch made, but this worktree is on main" in err, err)
    git(repository, "switch", "-q", NEW_BRANCH)
    # main sorts before the new topic branch's name; this branch, at the same commit so the copied file stays staged,
    # sorts after it.
    git(repository, "switch", "-q", "-c", "z-branch-that-sorts-after-the-new-topic-branch")
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: refuses on a branch whose name sorts after the one it made",
          code == 1 and f"runs on {NEW_BRANCH}, which --move-change-to-own-pull-request-cut-new-topic-branch made, but "
                        "this worktree is on z-branch-that-sorts-after-the-new-topic-branch" in err, err)
    git(repository, "switch", "-q", NEW_BRANCH)
    (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)

    answers.write_text("a new answers file\n")
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: refuses while an answers file is in the worktree, and commits nothing",
          code == 1 and "would carry it" in err
          and git(repository, "rev-parse", "HEAD") == git(repository, "rev-parse", "origin/main"), err)
    answers.unlink()
    inside = repository / "description-inside.md"
    inside.write_text("inside\n")
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-finish", "--title", "Move it", "--body-file", str(inside))
    check("move-finish: refuses a description file inside the worktree", code == 1 and "inside this worktree" in err, err)
    inside.unlink()
    code, out, err = run(root, repository, routes, *finish, environment_extra={"FAKE_TESTS_EXIT": "3"})
    check("move-finish: a failing test command stops it before the commit",
          code == 1 and "exited 3" in err
          and git(repository, "rev-parse", "HEAD") == git(repository, "rev-parse", "origin/main"), err)
    check("move-finish: the test command selects since the branch's merge base with origin/main, as a commit",
          "--only-suites-whose-recorded-inputs-changed-since "
          + git(repository, "merge-base", "origin/main", "HEAD") + "\n" in err, err)
    check("move-finish: the test command takes no wait for the machine's test lock",
          "--wait-for-lock-seconds" not in err, err)

    code, out, err = run(root, repository, routes, *finish)
    pushed = git(repository, "ls-tree", "-r", "--name-only", f"origin/{NEW_BRANCH}").split("\n")
    check("move-finish: pushes the moved change alone, without the answers file",
          code == 0 and sorted(pushed) == sorted(["moved.py", "partly.txt", "scripts/run-all-test-suites.py"])
          and git(repository, "show", f"origin/{NEW_BRANCH}:partly.txt") + "\n" == PARTLY_MOVED_ONLY, out + err)
    check("move-finish: opens the pull request with the given title and description",
          ["pr", "create", "--base", "main", "--head", NEW_BRANCH, "--title", "Move it", "--body-file", str(body)]
          in gh_calls(root), str(gh_calls(root)))
    check("move-finish: switches back to the round's branch and restores the answers file",
          git(repository, "branch", "--show-current") == BRANCH and answers.read_text() == ANSWERS_TEXT, out + err)
    check("move-finish: deletes the new topic branch's local branch",
          git(repository, "branch", "--list", NEW_BRANCH) == "", git(repository, "branch"))
    check("move-finish: prints the entry that answers the finding",
          "Moved to pull request https://github.com/o/r/pull/41" in out, out)

    patch = git(repository, "diff", "origin/main", f"origin/{NEW_BRANCH}") + "\n"
    check_routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    check_routes["pr view 41 --json number"] = {"stdout": json.dumps({"number": 41})}
    check_routes["pr diff 41"] = {"stdout": patch}
    moved_entry = answers_file(root, "1. Fixed.\n2. Moved to pull request #41\n")
    code, out, err = run(root, repository, check_routes, "--check", "--answers", moved_entry)
    check("check: a moved change undone here passes, with a partly moved file's kept part still here",
          code == 0 and "PASS" in out, out + err)
    corrupt_routes = dict(check_routes)
    corrupt_routes["pr view 42 --json number"] = {"stdout": json.dumps({"number": 42})}
    corrupt_routes["pr diff 42"] = {"stdout": "diff --git a/moved.py b/moved.py\n--- a/moved.py\n+++ b/moved.py\n"
                                              "@@ -1,2 +1,2 @@\nnot a patch line\n"}
    corrupt_entry = answers_file(root, "1. Fixed.\n2. Moved to pull request #42\n")
    code, out, err = run(root, repository, corrupt_routes, "--check", "--answers", corrupt_entry)
    check("check: a moved pull request's patch git cannot parse fails with exit 2, not a pass",
          # git 2.56 names the patch file and line where git 2.53 says "line 5".
          code == 2 and "on pull request 42's patch: error: corrupt patch at " in err and "PASS" not in out, out + err)
    moved_entry = answers_file(root, "1. Fixed.\n2. Moved to pull request #41\n")
    for name, moved_kept_here, partly_text, expected in (
            ("a whole moved file", True, PARTLY_KEPT_ONLY, "moved.py"),
            ("a partly moved file's moved part", False, PARTLY_FROZEN, "partly.txt")):
        git(repository, "switch", "-q", "-c", f"not-undone-{expected}", frozen_head)
        if not moved_kept_here:
            git(repository, "rm", "-q", "moved.py")
        (repository / "partly.txt").write_text(partly_text)
        git(repository, "add", "-A")
        git(repository, "commit", "-q", "-m", "round that forgot to undo")
        forgot = git(repository, "rev-parse", "HEAD")
        # --check runs only on the pull request's branch, so the round's commit is named with --commit.
        git(repository, "switch", "-q", BRANCH)
        code, out, err = run(root, repository, check_routes, "--check", "--answers", moved_entry, "--commit", forgot)
        check(f"check: refuses, exit 1, when {name} is still here, naming the commit and the file",
              code == 1 and "would land twice" in err and expected in err
              and f"but {forgot[:12]} still holds" in err
              and ("partly.txt" not in err if expected == "moved.py" else "moved.py" not in err), out + err)

    # The second move needs an answers file to set aside, and the rounds above can leave none in the worktree.
    answers.write_text(ANSWERS_TEXT)
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", "second-moved-change-topic-branch")
    check("move-start: a second move in the same worktree sets the answers file aside again",
          code == 0 and not answers.exists()
          and (repository / ".git" / "fix-round-answers-set-aside" / ANSWERS_NAME).read_text() == ANSWERS_TEXT
          and git(repository, "branch", "--show-current") == "second-moved-change-topic-branch", out + err)
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: refuses a new topic branch that holds no change", code == 1 and "nothing to move" in err, err)


def answers_write_failure_cases(root, repository, _base, frozen_head):
    specification = importlib.util.spec_from_file_location("fix_round_program", PROGRAM)
    program = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(program)
    directory = root / "write-failure"
    directory.mkdir()
    kept_directory = directory / "kept"
    answers = directory / "answers.md"

    def write_under_size_limit():
        limit = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (40, limit[1]))
        try:
            program.answers_file_with_one_line_per_finding_write(answers, 30, kept_directory)
            return None
        except program.StepFailed as error:
            return str(error)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, limit)

    text = "1. A long answer that is past the size limit.\n" * 40
    answers.write_text(text)
    error = write_under_size_limit()
    check("answers kept: a copy that fails part way leaves no partial copy, and the answers file is whole",
          error is not None and answers.read_text() == text and not list(kept_directory.iterdir())
          and sorted(path.name for path in directory.iterdir()) == ["answers.md", "kept"], str(error))
    small = "1. Short.\n"
    answers.write_text(small)
    error = write_under_size_limit()
    copies = list(kept_directory.iterdir())
    check("answers kept: a new answers file that fails part way leaves the old file whole, no temporary file, and an "
          "error naming the copy",
          error is not None and answers.read_text() == small and len(copies) == 1 and copies[0].suffix == ".md"
          and copies[0].read_text() == small and f"A copy of its text is in {copies[0]}." in error
          and sorted(path.name for path in directory.iterdir()) == ["answers.md", "kept"], str(error))
    made = []
    real_mkstemp = program.tempfile.mkstemp

    def recording_mkstemp(**arguments):
        made.append(arguments)
        return real_mkstemp(**arguments)

    program.tempfile.mkstemp = recording_mkstemp
    try:
        program.answers_file_with_one_line_per_finding_write(answers, 2, kept_directory)
    finally:
        program.tempfile.mkstemp = real_mkstemp
    check("answers kept: the write goes through a unique file named so the ignore line covers it, beside the answers",
          answers.read_text() == "1. \n2. \n"
          and {"prefix": "answers-", "suffix": ".md", "dir": directory} in made, str(made))

    taken_directory = directory / "taken"
    taken_directory.mkdir()
    taken = taken_directory / "answers-forced.md"
    taken.write_text("an earlier copy")
    answers.write_text("1. A later answer.\n")

    def mkstemp_drawing_a_taken_name(**_arguments):
        name = taken_directory / "answers-forced.incomplete"
        return os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY), str(name)

    program.tempfile.mkstemp = mkstemp_drawing_a_taken_name
    try:
        error = None
        try:
            program.answers_file_with_one_line_per_finding_write(answers, 1, taken_directory)
        except program.StepFailed as failure:
            error = str(failure)
    finally:
        program.tempfile.mkstemp = real_mkstemp
    check("answers kept: a copy that draws a name already taken fails, leaves the earlier copy and the answers file "
          "whole, and leaves no partial copy",
          error is not None and "could not write the answers file" in error
          and taken.read_text() == "an earlier copy" and answers.read_text() == "1. A later answer.\n"
          and [path.name for path in taken_directory.iterdir()] == ["answers-forced.md"], str(error))

    removed_worktree = root / "worktree-removed-after-a-copy"
    git(repository, "worktree", "add", "-q", "--detach", str(removed_worktree), frozen_head)
    surviving_directory = program.pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
        removed_worktree, NUMBER, 11
    )
    answers.write_text("1. An answer the worktree's removal must not delete.\n")
    surviving = program.answers_file_text_kept_in_new_copy(answers, surviving_directory)
    git(repository, "worktree", "remove", "--force", str(removed_worktree))
    check("answers kept: a copy outlives the removal of the linked worktree it was made for",
          surviving.read_text() == "1. An answer the worktree's removal must not delete.\n", str(surviving))
    surviving_directory.chmod(0)
    try:
        error = None
        try:
            program.answers_kept_copies_oldest_first(surviving_directory)
        except program.StepFailed as failure:
            error = str(failure)
    finally:
        surviving_directory.chmod(0o755)
    check("answers kept: a copies directory that cannot be listed fails instead of reading as empty",
          error is not None and "could not list the kept copies" in error, str(error))
    round_one = program.pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
        repository, NUMBER, 11)
    check("answers kept: two rounds on one frozen-head get two copies directories, and a rerun of a round its own",
          round_one != program.pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
              repository, NUMBER, 12)
          and round_one == program.pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
              repository, NUMBER, 11), str(round_one))
    overlap_directory = root / "overlapping-runs-copies"
    other_run_answers = root / "other-run-answers.md"
    other_run_answers.write_text("1. An answer the other run copied.\n")
    answers.write_text("1. \n")
    real_write = program.answers_file_with_one_line_per_finding_write

    def write_after_other_run_copied(path, finding_count, kept_copies_directory):
        # The other run lists, copies and writes between this run's listing and its write.
        program.answers_file_text_kept_in_new_copy(other_run_answers, kept_copies_directory)
        return real_write(path, finding_count, kept_copies_directory)

    program.answers_file_with_one_line_per_finding_write = write_after_other_run_copied
    try:
        named = program.fix_round_answers_file_placeholder_line_per_finding_write_and_earlier_files_kept_copies_list_oldest_first(answers, 1, overlap_directory)
    finally:
        program.answers_file_with_one_line_per_finding_write = real_write
    check("answers kept: a run that finds only placeholders still names the copy an overlapping run made after "
          "this run listed the directory",
          [path.read_text() for path in named] == ["1. An answer the other run copied.\n"], str(named))
    shutil.rmtree(overlap_directory)
    check("answers kept: a missing copies directory holds no copies",
          program.answers_kept_copies_oldest_first(root / "no-copies-directory") == [], "")
    shutil.rmtree(surviving_directory)


def move_failure_after_push_cases(root, _repository, _base, _frozen_head):
    for name, extra, create, expected in (
            ("the local branch survives git branch -D", True, None, "left the branch in place"),
            ("gh pr create fails", False, {"exit": 1, "stderr": "pull request create failed\n"}, "exited 1")):
        case_root = root / name.replace(" ", "-")
        case_root.mkdir()
        repository, frozen_head = move_repository(case_root)
        body = case_root / "description.md"
        body.write_text("Moves the timeout change.\n")
        routes = move_routes(frozen_head, body, create)
        run(case_root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
        (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)
        environment_extra = None
        if extra:
            wrapper_directory = case_root / "git-keeping-deleted-branch"
            wrapper_directory.mkdir()
            (wrapper_directory / "git").write_text(GIT_KEEPING_DELETED_BRANCH)
            (wrapper_directory / "git").chmod(0o755)
            environment_extra = {"REAL_GIT": shutil.which("git"),
                                 "PATH": f"{wrapper_directory}{os.pathsep}{case_root / 'bin'}{os.pathsep}{os.environ['PATH']}"}
        code, out, err = run(case_root, repository, routes, "--move-change-to-own-pull-request-finish", "--title", "Move it",
                             "--body-file", str(body), environment_extra=environment_extra)
        check(f"move-finish: when {name} after the push, exit 2 naming what failed and every step still to do",
              code == 2 and expected in err and f"committed on {NEW_BRANCH} as" in err
              and f"git switch {BRANCH}" in err and f"git branch -D {NEW_BRANCH}" in err
              and "Do these by hand" in err and "resumes at the push" not in err, out + err)


def move_push_failure_cases(root, _repository, _base, _frozen_head):
    repository, frozen_head = move_repository(root)
    answers = repository / ANSWERS_NAME
    body = root / "description.md"
    body.write_text("Moves the timeout change.\n")
    routes = move_routes(frozen_head, body)
    finish = ("--move-change-to-own-pull-request-finish", "--title", "Move it", "--body-file", str(body))
    run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)
    origin, hidden = root / "origin.git", root / "origin-hidden.git"
    origin.rename(hidden)
    code, out, err = run(root, repository, routes, *finish)
    commit = git(repository, "rev-parse", "HEAD")
    check("move-finish: a failed push exits 2, naming the commit made and the push still to do, never 'pushed'",
          code == 2 and f"committed on {NEW_BRANCH} as {commit[:12]}. Still to do" in err
          and f"push {NEW_BRANCH} with git push origin {NEW_BRANCH}" in err and "Do these by hand" in err
          and "resumes at the push" not in err
          and "is pushed" not in err and git(repository, "branch", "--show-current") == NEW_BRANCH, out + err)
    hidden.rename(origin)
    base = git(repository, "rev-parse", "origin/main")
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: a second run refuses the commit an earlier run made, naming the reset that undoes it",
          code == 1 and f"already holds commit {commit[:12]} beside" in err and f"git reset --soft {base}" in err
          and not git(repository, "ls-remote", "origin", NEW_BRANCH), out + err)
    git(repository, "commit", "-q", "--amend", "--no-edit", "--allow-empty")
    git(repository, "reset", "-q", "--soft", base)
    code, out, err = run(root, repository, routes, *finish)
    check("move-finish: after the reset the refusal names, even of an amended commit, a run tests, commits once and pushes",
          code == 0 and git(repository, "rev-list", "--count", f"origin/main..origin/{NEW_BRANCH}") == "1"
          and git(repository, "branch", "--show-current") == BRANCH and answers.read_text() == ANSWERS_TEXT
          and "Moved to pull request https://github.com/o/r/pull/41" in out, out + err)


def move_hand_commit_cases(root, _repository, _base, _frozen_head):
    repository, frozen_head = move_repository(root)
    body = root / "description.md"
    body.write_text("Moves the timeout change.\n")
    routes = move_routes(frozen_head, body)
    finish = ("--move-change-to-own-pull-request-finish", "--title", "Move it", "--body-file", str(body))
    code, out, err = run(root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    check("move-start: says to leave the hand-made part uncommitted for the finish step",
          code == 0 and "leave it uncommitted" in out, out + err)
    base = git(repository, "rev-parse", "origin/main")
    (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "committed by hand")
    code, out, err = run(root, repository, routes, *finish)
    pushed = git(repository, "ls-remote", "origin", NEW_BRANCH)
    check("move-finish: refuses a commit it did not make and test, pushing nothing",
          code == 1 and "already holds commit" in err and f"git reset --soft {base}" in err and not pushed, out + err)


PRE_PUSH_CHECKED_LINES = ("pre-push: starting the selective test run on /x, which can take up to 480 seconds.",
                          "pre-push: the selective test run passed. SUMMARY: 3 passed, 0 failed, 3 total")
PRE_PUSH_SKIP_LINE = ("pre-push: the selective test run ran past its time limit, so this push goes ahead without "
                      "the selective test run: topic.")
# Worded as scripts/git-client-side-hooks-pre-push-conflict-check.py words them; neither holds a phrase the
# selective test run's skip lines share.
PRE_PUSH_CONFLICT_CHECK_SKIP_LINE = ("pre-push: branch topic was not checked for conflicts with origin/main, because "
                                     "it had not finished when the 60-second time budget ran out, and was stopped.")
PRE_PUSH_REVERT_CHECK_SKIP_LINE = ("pre-push: branch topic was not checked for files set back to a version that "
                                   "origin/main has replaced, because it could not decide: no merge base.")


def move_with_pre_push_hook(case_root, hook_lines, pull_request_create=None):
    """Runs a whole move whose pre-push hook prints hook_lines on stderr and exits 0."""
    repository, frozen_head = move_repository(case_root)
    body = case_root / "description.md"
    body.write_text("Moves the timeout change.\n")
    routes = move_routes(frozen_head, body, pull_request_create)
    hooks = case_root / "hooks"
    hooks.mkdir()
    (hooks / "pre-push").write_text("#!/bin/sh\n" + "".join(f"echo '{line}' >&2\n" for line in hook_lines) + "exit 0\n")
    (hooks / "pre-push").chmod(0o755)
    git(repository, "config", "core.hooksPath", str(hooks))
    run(case_root, repository, routes, "--move-change-to-own-pull-request-cut-new-topic-branch", NEW_BRANCH, "moved.py")
    (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)
    return run(case_root, repository, routes, "--move-change-to-own-pull-request-finish", "--title", "Move it",
               "--body-file", str(body))


def move_pre_push_hook_output_cases(root, _repository, _base, _frozen_head):
    checked_root = root / "checked"
    checked_root.mkdir()
    code, out, err = move_with_pre_push_hook(checked_root, PRE_PUSH_CHECKED_LINES)
    check("move-finish: when the pre-push hook checks the push and prints its start and pass lines, exit 0 with "
          "the success line, naming the answers file the entry goes in, and the hook's lines labelled after it",
          code == 0 and "Moved to https://github.com/o/r/pull/41" in out
          and f"in the answers file, {(checked_root / 'move-repository').resolve() / ANSWERS_NAME}, with an entry" in out
          and "<n>. Moved to pull request https://github.com/o/r/pull/41" in out
          and "printed the lines below on stderr during the push" in out
          and all(line in out for line in PRE_PUSH_CHECKED_LINES), out + err)
    for name, lines in (("selective-run-skip", (PRE_PUSH_SKIP_LINE,)),
                        ("conflict-check-skip", (PRE_PUSH_CONFLICT_CHECK_SKIP_LINE, PRE_PUSH_CHECKED_LINES[1])),
                        ("revert-check-skip", (PRE_PUSH_REVERT_CHECK_SKIP_LINE,))):
        case_root = root / name
        case_root.mkdir()
        code, out, err = move_with_pre_push_hook(case_root, lines)
        check(f"move-finish ({name}): when the pre-push hook lets the push through after skipping a check, exit 0 "
              "with the success line and every line the hook printed, labelled, after it",
              code == 0 and "Moved to https://github.com/o/r/pull/41" in out
              and "printed the lines below on stderr during the push" in out
              and all(line in out for line in lines), out + err)
    lines_before_url_root = root / "lines-before-url"
    lines_before_url_root.mkdir()
    code, out, err = move_with_pre_push_hook(
        lines_before_url_root, (), {"stdout": "a line gh prints before the URL\nhttps://github.com/o/r/pull/41\n"})
    check("move-finish: when gh pr create prints lines before the pull request's URL, the success line names "
          "the URL, its last line",
          code == 0 and "Moved to https://github.com/o/r/pull/41;" in out, out + err)
    silent_root = root / "silent"
    silent_root.mkdir()
    code, out, err = move_with_pre_push_hook(silent_root, ())
    check("move-finish: when the pre-push hook prints nothing, exit 0 with the success line and no hook label",
          code == 0 and "Moved to https://github.com/o/r/pull/41" in out and "printed the lines below" not in out,
          out + err)
    failed_root = root / "skip-then-gh-fails"
    failed_root.mkdir()
    code, out, err = move_with_pre_push_hook(failed_root, (PRE_PUSH_CONFLICT_CHECK_SKIP_LINE,),
                                             {"exit": 1, "stderr": "pull request create failed\n"})
    check("move-finish: when the pre-push hook skips a check and gh pr create then fails, exit 2 with the hook's "
          "lines labelled in the failure report",
          code == 2 and "Do these by hand" in err and PRE_PUSH_CONFLICT_CHECK_SKIP_LINE in err
          and "printed the lines below on stderr during the push" in err, out + err)


def run_in_process_with_failing_subprocess(directory, command_prefix, failure, call):
    """Runs call() in directory with every subprocess.run whose command starts with command_prefix raising failure;
    returns what call() raised, or None."""
    original_run, original_directory = subprocess.run, os.getcwd()

    def failing_run(command, *arguments, **options):
        if list(command[:len(command_prefix)]) == command_prefix:
            raise failure(command, options)
        return original_run(command, *arguments, **options)

    subprocess.run = failing_run
    os.chdir(directory)
    try:
        call()
    except Exception as error:
        return error
    finally:
        subprocess.run = original_run
        os.chdir(original_directory)
    return None


def moved_change_git_apply_cannot_start_case(_root, repository, _base, frozen_head):
    program = load_program()
    program.gh = lambda arguments: "diff --git a/hook.py b/hook.py\n--- a/hook.py\n+++ b/hook.py\n"
    raised = run_in_process_with_failing_subprocess(
        repository, ["git", "apply"], lambda command, options: OSError("git apply could not start"),
        lambda: program.files_whose_moved_change_is_still_here("41", frozen_head))
    check("check: a git apply that cannot start raises StepFailed naming the command",
          isinstance(raised, program.StepFailed) and "did not run: git apply could not start" in str(raised),
          repr(raised))


def move_push_time_limit_case(root, _repository, _base, _frozen_head):
    repository, frozen_head = move_repository(root)
    body = root / "description.md"
    body.write_text("Moves the timeout change.\n")
    run(root, repository, move_routes(frozen_head, body), "--move-change-to-own-pull-request-cut-new-topic-branch",
        NEW_BRANCH, "moved.py")
    (repository / "partly.txt").write_text(PARTLY_MOVED_ONLY)
    program = load_program()
    program.push_time_limit_seconds = lambda: 5
    raised = run_in_process_with_failing_subprocess(
        repository, ["git", "push"], lambda command, options: subprocess.TimeoutExpired(command, options["timeout"]),
        lambda: program.move_finish(NUMBER, program.MERGE_LANE_2_REVIEWER_LOGIN, "Move it", str(body)))
    check("move-finish: a push past its time limit raises StepFailed naming the limit and the push still to do",
          isinstance(raised, program.StepFailed) and f"git push origin {NEW_BRANCH} ran past 5 seconds" in str(raised)
          and f"Still to do, in order: push {NEW_BRANCH}" in str(raised), repr(raised))


def runner_calls(root):
    path = root / "runner-calls.jsonl"
    calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    path.write_text("")
    return calls


FAKE_RUNNER_WAITING_LINE_START = "fake suite runner waiting to be stopped, process"


def process_is_running(process_id):
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    return True


def stop_signal_cases(root, repository, _base, frozen_head):
    (repository / "hook.py").write_text("hook\n")
    fix = commit_file(repository, "hook.py", "hook, fixed\n", "round")
    temporary_directory = root / "program-temporary-directory"
    temporary_directory.mkdir()
    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        command, environment = program_command_and_environment(
            root, routes_for(frozen_head, [review(commit_id=frozen_head)]),
            ["--check", "--answers", answers_file(root, GOOD_ANSWERS)], True,
            {"FAKE_RUNNER_WAITS_TO_BE_STOPPED": FAKE_RUNNER_WAITING_LINE_START,
             "TMPDIR": str(temporary_directory)}, PROGRAM)
        program = subprocess.Popen(command, cwd=repository, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, env=environment)
        # The program passes a runner line on only from inside the loop that stops the runner on a stop signal,
        # so a signal sent after the line arrives finds the runner started.
        out = ""
        for line in program.stdout:
            out += line
            if line.startswith(FAKE_RUNNER_WAITING_LINE_START):
                break
        runner = (int(out.split(FAKE_RUNNER_WAITING_LINE_START, 1)[1].split()[0])
                  if FAKE_RUNNER_WAITING_LINE_START in out else None)
        program.send_signal(stop_signal)
        code = program.wait(timeout=120)
        runner_left_running = runner is not None and process_is_running(runner)
        if runner_left_running:
            # It holds the program's stderr open, so communicate() would wait out its sleep.
            os.kill(runner, signal.SIGKILL)
        rest, err = program.communicate()
        out += rest
        worktrees = git(repository, "worktree", "list").splitlines()
        check(f"stop signal: {stop_signal.name} during the suites stops the suite runner, removes the scratch "
              f"worktree and its directory, and exits {128 + stop_signal}",
              runner is not None and not runner_left_running and code == 128 + stop_signal and fix[:12] in out
              and len(worktrees) == 1 and list(temporary_directory.iterdir()) == [],
              f"exit {code}, runner {runner} left running: {runner_left_running}, {worktrees}, "
              f"{list(temporary_directory.iterdir())}\n{out}{err}")



# Long enough that a program acting on the signal only when the runner ends is told apart from one acting at
# once, even on a loaded machine.
SILENT_RUNNER_SECONDS = 60


def stop_signal_before_blocking_read_cases(root, repository, _base, frozen_head):
    (repository / "hook.py").write_text("hook\n")
    commit_file(repository, "hook.py", "hook, fixed\n", "round")
    temporary_directory = root / "program-temporary-directory-before-blocking-read"
    temporary_directory.mkdir()
    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        runner_started = root / f"runner-started-{stop_signal.name}"
        command, environment = program_command_and_environment(
            root, routes_for(frozen_head, [review(commit_id=frozen_head)]),
            ["--check", "--answers", answers_file(root, GOOD_ANSWERS)], True,
            {"FAKE_RUNNER_WAITS_TO_BE_STOPPED": FAKE_RUNNER_WAITING_LINE_START,
             "FAKE_RUNNER_SILENT_SECONDS": str(SILENT_RUNNER_SECONDS),
             "FAKE_RUNNER_SILENT_STARTED": str(runner_started), "TMPDIR": str(temporary_directory)},
            PROGRAM)
        program = subprocess.Popen(stop_signal_driver.command(stop_signal, command), cwd=repository,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
        try:
            out, err = program.communicate(timeout=2 * SILENT_RUNNER_SECONDS)
        except subprocess.TimeoutExpired:
            program.kill()
            out, err = program.communicate()
        ended_at = time.time()
        runner, started_at = runner_started.read_text().split() if runner_started.exists() else ("0", "0")
        seconds = ended_at - float(started_at)
        runner_left_running = runner != "0" and process_is_running(int(runner))
        if runner_left_running:
            os.kill(int(runner), signal.SIGKILL)
        worktrees = git(repository, "worktree", "list").splitlines()
        check(f"stop signal: {stop_signal.name} landing just before a blocking read of the silent suite runner's "
              f"output stops the runner at once, removes the scratch worktree and its directory, and exits "
              f"{128 + stop_signal}",
              runner != "0" and not runner_left_running and program.returncode == 128 + stop_signal
              and seconds < SILENT_RUNNER_SECONDS / 3 and len(worktrees) == 1
              and list(temporary_directory.iterdir()) == [],
              f"exit {program.returncode} {seconds:.1f} s after the runner started, runner {runner} left running: "
              f"{runner_left_running}, {worktrees}, {list(temporary_directory.iterdir())}\n{out}{err}")

def suite_cases(root, repository, base, _frozen_head):
    """At the frozen-head a-test.py fails and b-test.py passes; c-test.py does not exist there. origin/main has
    moved past base, the branch's merge base with it."""
    for name in ("a-test.py", "b-test.py"):
        (repository / name).write_text("suite\n")
        git(repository, "add", name)
    frozen_head = commit_file(repository, "failing-suites.txt", "a-test.py\n", "frozen-head")
    reviews = [review(commit_id=frozen_head)]
    answers = answers_file(root, GOOD_ANSWERS)
    environment = {"FAKE_RUNNER_CALLS": str(root / "runner-calls.jsonl")}

    def check_with_head(head, extra=None):
        # The round's new file c-test.py is a new shared name, which the dispatching agent has checked.
        return run(root, repository, routes_for(head, reviews), "--check", "--answers", answers,
                   CONFIRMED, environment_extra=dict(environment, **(extra or {})))

    code, out, err = check_with_head(frozen_head)
    check("suites: a round with no commit runs no suite", code == 0 and runner_calls(root) == [], out + err)

    (repository / "c-test.py").write_text("suite\n")
    git(repository, "add", "c-test.py")
    broken = commit_file(repository, "failing-suites.txt", "a-test.py b-test.py c-test.py\n", "round breaks two")
    code, out, err = run(root, repository, routes_for(frozen_head, reviews), "--check", "--answers", answers,
                         environment_extra=environment)
    check("names: a round's commit adding a shared name no agent has checked refuses with exit 1, before any "
          "suite runs, naming it, the subagent's report heading and the command to run once it is checked",
          code == 1 and runner_calls(root) == [] and "  c-test.py (file-path)\n" in err
          and f"the heading `{HEADING}`" in err
          and f"Then run: the same check command again, with {CONFIRMED} added\n" in err
          and "Not pushed yet" not in out, out + err)
    check("names: a name the frozen-head already holds, though origin/main does not, is not listed",
          "failing-suites.txt" not in err and "a-test.py" not in err, err)
    code, out, err = check_with_head(frozen_head)
    calls = runner_calls(root)
    check("suites: a suite failing at the round's commit and passing at the frozen-head refuses, naming it, "
          "and a suite the frozen-head lacks counts as the round's",
          code == 1 and "so the round's change broke them: b-test.py, c-test.py." in err
          and f"at the round's commit {broken[:12]} and not at the frozen-head {frozen_head[:12]}, so the round's "
          "change broke them" in err
          and "These fail at the frozen-head too, so they are not the round's doing: a-test.py." in err
          and "Not pushed yet" not in out, out + err)
    check("suites: the round's commit runs the suites the ready command runs, selected since its merge base with "
          "origin/main, not since origin/main, and the frozen-head only its failing suites the frozen-head has, "
          "recording nothing, each in a scratch worktree",
          base != git(repository, "rev-parse", "origin/main")
          and [call["arguments"] for call in calls] == [
              ["--only-suites-whose-recorded-inputs-changed-since", base, "--wait-for-lock-seconds", "3600"],
              ["--leave-recorded-inputs-and-failure-history-unchanged", "--wait-for-lock-seconds", "3600",
               "--only-suites-named", "a-test.py", "b-test.py"]]
          and all(call["checkout"] != str(repository) for call in calls)
          and "FAIL b-test.py exit 1" in out, json.dumps(calls) + out)
    check("suites: the scratch worktrees are removed", len(git(repository, "worktree", "list").splitlines()) == 1,
          git(repository, "worktree", "list"))

    (repository / "failing-suites.txt").write_text("a-test.py\n")
    git(repository, "add", "failing-suites.txt")
    git(repository, "commit", "-q", "--amend", "--no-edit")
    fixed = git(repository, "rev-parse", "HEAD")
    code, out, err = check_with_head(frozen_head)
    check("suites: a suite failing at the frozen-head too passes the check, which names it before the push",
          code == 0 and "Not pushed yet" in out and "at the frozen-head too, so not because of this round; the "
          "message for merge-lane-2 will name them: a-test.py" in out and len(runner_calls(root)) == 2, out + err)

    lock_file = root / "machine-test-lock"
    contended = root / "machine-test-lock-contended"
    with open(lock_file, "a") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        check_ended = threading.Event()

        def release_once_the_runner_found_the_lock_held():
            while not contended.exists() and not check_ended.wait(0.05):
                pass
            fcntl.flock(held.fileno(), fcntl.LOCK_UN)

        releaser = threading.Thread(target=release_once_the_runner_found_the_lock_held)
        releaser.start()
        try:
            code, out, err = check_with_head(frozen_head, {"FAKE_RUNNER_LOCK_FILE": str(lock_file),
                                                           "FAKE_RUNNER_LOCK_CONTENDED_SIGNAL": str(contended)})
        finally:
            check_ended.set()
            releaser.join()
    check("suites: while another process holds the machine's test lock, the check's suite runs wait for it "
          "instead of exiting 3, and the check passes once it is released",
          contended.exists() and code == 0 and "Not pushed yet" in out
          and "another run holds the lock" not in out + err and len(runner_calls(root)) == 2, out + err)
    code, out, err = check_with_head(frozen_head, {"FAKE_RUNNER_NOT_RUN": "b-test.py c-test.py"})
    check("suites: suites NOT RUN beside a failure the frozen-head shares fail the check with exit 2, "
          "before any push, and the refusal quotes every NOT RUN line",
          code == 2 and f"run on {fixed[:12]}, did not judge every suite: it printed\n  NOT RUN b-test.py" in err
          and "\n  NOT RUN c-test.py did not start" in err
          and "Not pushed yet" not in out and len(git(repository, "worktree", "list").splitlines()) == 1,
          out + err)
    runner_calls(root)
    code, out, err = check_with_head(frozen_head, {"FAKE_RUNNER_STOPPED": "1"})
    check("suites: a run stopped before its end beside a failure the frozen-head shares fails the check "
          "with exit 2, before any push",
          code == 2 and "did not judge every suite: it printed\n  scripts/run-all-test-suites.py: not run to the end" in err
          and "Not pushed yet" not in out, out + err)
    check("suites: the refusal for a run stopped before its end names both openers a stopped runner prints",
          "'scripts/run-all-test-suites.py: not run to the end' or 'run-all-test-suites: not run to the end', "
          "tell merge-lane-2" in err, err)
    runner_calls(root)
    code, out, err = check_with_head(frozen_head, {"FAKE_RUNNER_STOPPED": "1",
                                                   "FAKE_RUNNER_OPENER": "run-all-test-suites"})
    check("suites: a run stopped before its end by a runner from before the file-path opener, as a frozen-head "
          "runs, fails the check with exit 2 too, before any push",
          code == 2 and "did not judge every suite: it printed\n  run-all-test-suites: not run to the end" in err
          and "Not pushed yet" not in out, out + err)
    runner_calls(root)
    code, out, err = run(root, repository, routes_for(fixed, reviews), "--check", "--answers", answers,
                         environment_extra=environment)
    check("suites: after the push the message for merge-lane-2 names that suite, and no suite runs, and the "
          "new shared names are not listed again",
          code == 0 and "nn-test-suites that fail at the frozen-head too, so not because of this round: "
          "a-test.py." in out and runner_calls(root) == [], out + err)
    code, out, err = run(root, repository, routes_for(fixed, [review(commit_id=fixed)]), "--check", "--answers",
                         answers, environment_extra=environment)
    check("suites: a later round on that pushed commit, now its frozen-head, with no commit of its own, names no "
          "suite from the earlier round's record",
          code == 0 and "Nothing pushed; the head stays the frozen-head" in out
          and "fail at the frozen-head too" not in out and runner_calls(root) == [], out + err)

    (repository / "other.txt").write_text("other\n")
    git(repository, "add", "other.txt")
    git(repository, "commit", "-q", "--amend", "--no-edit")
    unchecked = git(repository, "rev-parse", "HEAD")
    code, out, err = check_with_head(unchecked)
    check("suites: the suites recorded for one commit are not named for another",
          code == 0 and "fail at the frozen-head too" not in out, out + err)

    (repository / "failing-suites.txt").write_text("")
    git(repository, "add", "failing-suites.txt")
    git(repository, "commit", "-q", "--amend", "--no-edit")
    passing = git(repository, "rev-parse", "HEAD")
    code, out, err = check_with_head(frozen_head)
    calls = runner_calls(root)
    check("suites: when every suite passes at the round's commit, the frozen-head runs none",
          code == 0 and "Not pushed yet" in out and len(calls) == 1 and "fail at the frozen-head too" not in out,
          json.dumps(calls) + out + err)
    code, out, err = check_with_head(passing)
    check("suites: after the push, a round whose suites all passed names no suite",
          code == 0 and "fail at the frozen-head too" not in out, out + err)

    code, out, err = check_with_head(frozen_head, {"FAKE_RUNNER_EXIT": "2"})
    check("suites: a runner that stops without a verdict fails the check with exit 2, before any push",
          code == 2 and "ended with exit 2 and named no failing suite" in err and "Not pushed yet" not in out
          and len(git(repository, "worktree", "list").splitlines()) == 1, out + err)
    runner_calls(root)


DEMO_OVERVIEW = "docs/nedsnodes-wiki/nedsnodes-demo-architecture-overview.md"


def demo_overview_text(checked_against, extra=""):
    return (f"# Demo\n\n## Components\n\n- `nn-systems/demo/demo.py` runs the demo.\n{extra}\n"
            f"**Checked against:** commit [{checked_against}](https://github.com/nedsnodes/nedsnodes/commit/"
            f"{checked_against})\n")


def write_claim_check_report(report_directory, repository, revision, result="no must-fix claim remains"):
    blob = git(repository, "rev-parse", f"{revision}:{DEMO_OVERVIEW}")
    directory = report_directory / Path(DEMO_OVERVIEW).stem
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{blob}-20261114T000000Z.md").write_text(f"result: {result}\n\nclaims\n")


def architecture_overview_cases(root, repository, _base, _frozen_head):
    """PRs 3571 and 3591: the pull request changes the demo overview, and the round changes code it describes."""
    (repository / "nn-systems" / "demo").mkdir(parents=True)
    described = commit_file(repository, "nn-systems/demo/demo.py", "one\n", "demo code")
    (repository / "docs" / "nedsnodes-wiki").mkdir(parents=True)
    frozen_head = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(described), "demo overview")
    reviews = [review(commit_id=frozen_head)]
    answers = answers_file(root, GOOD_ANSWERS)
    report_directory = root / "claim-check-reports"
    write_claim_check_report(report_directory, repository, frozen_head)
    environment = {"FAKE_RUNNER_CALLS": str(root / "runner-calls.jsonl")}

    def check_round_at(head):
        return run(root, repository, routes_for(head, reviews), "--check", "--answers", answers, CONFIRMED,
                   "--overview-write-architecture-overview-claim-check-report-directory", str(report_directory),
                   environment_extra=environment)

    commit_file(repository, "hook.py", "fixed\n", "round changes no described code")
    code, out, err = check_round_at(frozen_head)
    check("overview: a round that changes no code an overview describes passes",
          code == 0 and "Not pushed yet" in out, out + err)
    runner_calls(root)

    git(repository, "reset", "-q", "--hard", frozen_head)
    fix = commit_file(repository, "nn-systems/demo/demo.py", "two\n", "round changes described code")
    code, out, err = check_round_at(frozen_head)
    check("overview: a round whose commit changes code the overview describes, while its **Checked against:** "
          "names an earlier commit, refuses with exit 1 before the suites and the push, naming the overview, the "
          "code and the claim check",
          code == 1 and "Not pushed yet" not in out and runner_calls(root) == []
          and f"{DEMO_OVERVIEW} names commit {described}, and later commits of the pull request change code the "
          "overview describes: nn-systems/demo/demo.py." in err
          and f"the overview describes at the round's commit {fix[:12]}. scripts/pull-request-review-plan.py" in err
          and "set each one's **Checked against:** line to name the fix commit's full id" in err
          and f"overview-write-architecture-overview-claim-check-by-fresh-agent.py --overview {DEMO_OVERVIEW}" in err
          and "so pushing it would cost a second push under review" in err, out + err)

    overview_commit = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(fix), "overview checked against the fix")
    code, out, err = check_round_at(frozen_head)
    check("overview: an overview commit naming the fix commit, with no claim-check report on its text, refuses "
          "with exit 1 naming where it looked",
          code == 1 and "no claim-check report on the overview's text at the round's commit" in err
          and f"commit {overview_commit[:12]} shows that no must-fix claim remains" in err
          and str(report_directory / Path(DEMO_OVERVIEW).stem) in err and runner_calls(root) == [], out + err)

    write_claim_check_report(report_directory, repository, overview_commit)
    code, out, err = check_round_at(frozen_head)
    check("overview: the fix commit and one overview-only commit naming it, with a clean claim-check report, pass "
          "and run the suites", code == 0 and "Not pushed yet" in out and len(runner_calls(root)) == 1, out + err)
    code, out, err = check_round_at(overview_commit)
    check("overview: after the push, the message for merge-lane-2 counts the round's two commits",
          code == 0 and f"New head {overview_commit}, the round's 2 commits on top of the frozen-head {frozen_head}."
          in out, out + err)

    commit_file(repository, "hook.py", "third\n", "a third commit")
    code, out, err = check_round_at(frozen_head)
    check("overview: a third commit after the overview commit refuses as a round of too many commits",
          code == 1 and "The round has 3 commits" in err, out + err)
    git(repository, "reset", "-q", "--hard", fix)
    (repository / DEMO_OVERVIEW).write_text(demo_overview_text(fix))
    commit_file(repository, "hook.py", "also\n", "overview and other code in the second commit")
    code, out, err = check_round_at(frozen_head)
    check("overview: a second commit that changes more than nn-architecture-overview pages refuses",
          code == 1 and "The round has 2 commits" in err and "changes only nn-architecture-overview pages" in err,
          out + err)

    # Item 67.2's fix-round entry: a merge of origin/main, its one fix commit, then the one overview commit.
    git(repository, "reset", "-q", "--hard", frozen_head)
    git(repository, "checkout", "-q", "-b", "overview-main-line", described)
    main_tip = commit_file(repository, "main.txt", "main\n", "main moves on")
    git(repository, "update-ref", "refs/remotes/origin/main", main_tip)
    git(repository, "checkout", "-q", BRANCH)
    git(repository, "reset", "-q", "--hard", frozen_head)
    git(repository, "merge", "-q", "--no-edit", "origin/main")
    merge = git(repository, "rev-parse", "HEAD")
    merge_fix = commit_file(repository, "nn-systems/demo/demo.py", "three\n", "round changes described code after the merge")
    merge_overview = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(merge_fix), "overview checked against that fix")
    write_claim_check_report(report_directory, repository, merge_overview)
    code, out, err = check_round_at(frozen_head)
    check("overview: a merge of origin/main, a fix commit and one overview-only commit naming it pass",
          code == 0 and "Not pushed yet" in out, out + err)
    code, out, err = check_round_at(merge_overview)
    check("overview: after the push, the message for merge-lane-2 names the merge, the fix commit and the overview commit",
          code == 0 and f"a merge {merge} of origin/main's {main_tip} that git makes without a conflict, as --check "
          f"confirmed, then one fix commit and one nn-architecture-overview commit, ending in {merge_overview}." in out,
          out + err)

    # A merge followed only by an overview-only commit: the message must not call the overview commit a fix commit,
    # since merge-lane-2's reviewer reads it to decide what to review.
    git(repository, "reset", "-q", "--hard", merge)
    merge_only_overview = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(merge), "overview checked against the merge")
    write_claim_check_report(report_directory, repository, merge_only_overview)
    code, out, err = check_round_at(merge_only_overview)
    check("overview: after the push, a merge and one overview-only commit are named as such, with no fix commit",
          code == 0 and f"as --check confirmed, then one nn-architecture-overview commit {merge_only_overview} and "
          "no fix commit." in out and "then one fix commit" not in out, out + err)


def architecture_overview_check_cannot_read_case(_root, repository, _base, frozen_head):
    program = load_program()

    def refuse(*_arguments):
        raise program.review_plan.ReviewPlanRefusal("git could not read changed files")

    program.review_plan.changed_file_statuses_and_paths = refuse
    original_directory = os.getcwd()
    os.chdir(repository)
    try:
        program.refuse_fix_round_commit_whose_architecture_overviews_the_review_plan_would_refuse(
            NUMBER, frozen_head, frozen_head, repository)
        raised = None
    except Exception as error:
        raised = error
    finally:
        os.chdir(original_directory)
    check("overview: a review plan check that cannot read the round's commit raises StepFailed naming it",
          isinstance(raised, program.StepFailed)
          and f"could not read the round's commit {frozen_head[:12]}: git could not read changed files" in str(raised),
          repr(raised))


def commit_tree(repository, tree_of, *parents, message="commit"):
    return git(repository, "commit-tree", f"{tree_of}^{{tree}}", *[argument for parent in parents for argument in ("-p", parent)],
               "-m", message)


def parent_and_child_whose_id_sorts_after_it(make_parent, make_child):
    """A fresh parent each attempt: a parent whose id sorts near the top would leave no child to sort after it,
    while each fresh pair succeeds half the time."""
    attempt = 0
    while True:
        parent = make_parent(attempt)
        child = make_child(parent, attempt)
        if child > parent:
            return parent, child
        attempt += 1


def parent_and_child_ordering_takes_a_fresh_parent_case(_root, _repository, _base, _frozen_head):
    made = iter([("f" * 40, "e" * 40), ("1" * 40, "2" * 40)])
    pairs = {}

    def make_parent(attempt):
        pairs[attempt] = next(made)
        return pairs[attempt][0]

    pair = parent_and_child_whose_id_sorts_after_it(make_parent, lambda _parent, attempt: pairs[attempt][1])
    check("round shape fixture: a parent whose id sorts above its child's is replaced, not kept",
          pair == ("1" * 40, "2" * 40), repr(pair))


def fix_commit_range_two_commit_round_cases(_root, repository, _base, _frozen_head):
    """The round of a fix commit and an overview-only commit, read from real history by fix_commit_range.

    Parent lists that sort before or after the expected list, without being it, tell an ordering comparison
    from an equality one."""
    program = load_program()
    (repository / "docs" / "nedsnodes-wiki").mkdir(parents=True)
    first_parent = commit_file(repository, DEMO_OVERVIEW, demo_overview_text("0" * 40), "the frozen-head's parent")
    grandparents = git(repository, "rev-list", "--parents", "-n", "1", first_parent).split()[1:]
    # The frozen-head's id must sort after its parent's, so that a merge whose first parent is that parent
    # sorts before [frozen_head].
    parent, frozen_head = parent_and_child_whose_id_sorts_after_it(
        lambda attempt: commit_tree(repository, first_parent, *grandparents, message=f"the frozen-head's parent {attempt}"),
        lambda parent, attempt: commit_tree(repository, parent, parent, message=f"frozen-head {attempt}"))
    git(repository, "reset", "-q", "--hard", frozen_head)
    fix = commit_file(repository, "hook.py", "fixed\n", "fix")
    overview = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(fix), "overview checked against the fix")

    def round_range(head):
        original_directory = os.getcwd()
        os.chdir(repository)
        try:
            return program.fix_commit_range(NUMBER, program.MERGE_LANE_2_REVIEWER_LOGIN, frozen_head,
                                            program.commits_since(frozen_head, head), "merge-lane-2")
        except program.Refused as refusal:
            return refusal
        finally:
            os.chdir(original_directory)

    result = round_range(overview)
    check("round shape: the fix commit and an overview-only commit give the overview commit as the round's last",
          result == (frozen_head, overview), repr(result))

    overview_merge = commit_tree(repository, overview, fix, frozen_head, message="overview commit made a merge")
    result = round_range(overview_merge)
    check("round shape: an overview-only second commit that is a merge whose first parent is the fix commit refuses",
          isinstance(result, program.Refused) and "The round has 2 commits" in str(result)
          and f"{overview_merge[:12]} (2 parents)" in str(result), repr(result))

    fix_merge = commit_tree(repository, frozen_head, parent, frozen_head, message="fix commit made a merge")
    git(repository, "checkout", "-q", "--detach", fix_merge)
    overview_after_merge = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(fix_merge), "overview after the merge")
    result = round_range(overview_after_merge)
    check("round shape: a first commit that is a merge whose parent list sorts before [frozen-head] refuses",
          parent < frozen_head and isinstance(result, program.Refused) and "The round has 2 commits" in str(result)
          and f"{fix_merge[:12]} (2 parents)" in str(result), repr(result))

    side = commit_tree(repository, parent, parent, message="a side commit the frozen-head lacks")
    fix_merge_after_frozen_head = commit_tree(repository, frozen_head, frozen_head, side,
                                              message="fix commit made a merge whose first parent is the frozen-head")
    git(repository, "checkout", "-q", "--detach", fix_merge_after_frozen_head)
    overview_after_frozen_head_merge = commit_file(repository, DEMO_OVERVIEW, demo_overview_text(fix_merge_after_frozen_head),
                                                   "overview after the merge")
    result = round_range(overview_after_frozen_head_merge)
    check("round shape: a first commit that is a merge whose first parent is the frozen-head, of a commit not on "
          "origin/main, refuses",
          isinstance(result, program.Refused)
          and f"The merge {fix_merge_after_frozen_head[:12]} brings in {side[:12]}, which is not on origin/main" in str(result),
          repr(result))


def pushed_head_read_from_origin_cases(root, repository, _base, frozen_head):
    """GitHub's headRefOid can still name the frozen-head for seconds after the push moved origin's branch."""
    reviews = [review(commit_id=frozen_head)]
    answers = answers_file(root, GOOD_ANSWERS)
    fix = commit_file(repository, "hook.py", "two\n", "fix")
    stale_github = routes_for(frozen_head, reviews)

    def check_with_origin(stdout, exit_code="0", stderr=""):
        return run(root, repository, stale_github, "--check", "--answers", answers, environment_extra={
            "FAKE_RUNNER_CALLS": str(root / "runner-calls.jsonl"), "FAKE_GIT_LS_REMOTE_STDOUT": stdout,
            "FAKE_GIT_LS_REMOTE_STDERR": stderr, "FAKE_GIT_LS_REMOTE_EXIT": exit_code})

    code, out, err = check_with_origin(f"{fix}\trefs/heads/{BRANCH}\n")
    check("pushed head: origin's branch at the round's commit while GitHub's head is still the frozen-head is "
          "pushed: the message for merge-lane-2, and no suite run",
          code == 0 and f"New head {fix}" in out and "Not pushed yet" not in out and runner_calls(root) == []
          and (root / "ls-remote-calls.txt").read_text() == f"-C . ls-remote origin refs/heads/{BRANCH}\n",
          out + err)

    code, out, err = check_with_origin(f"{fix}\trefs/heads/other/refs/heads/{BRANCH}\n")
    check("pushed head: origin without the pull request's branch, only one whose name ends the same, fails with "
          "exit 2, naming the branch",
          code == 2 and out == "" and f"found no branch {BRANCH} on origin" in err
          and f"\"The fix-round check of {URL} found no branch {BRANCH} on origin, so the round's commit is not "
          "pushed.\"" in err, err + out)

    code, out, err = check_with_origin("", exit_code="128", stderr="fatal: Could not read from remote repository.\n")
    check("pushed head: git ls-remote that fails fails the check with exit 2, passing git's message on",
          code == 2 and out == "" and f"git ls-remote origin refs/heads/{BRANCH} failed: fatal: Could not read "
          "from remote repository." in err, err + out)


def fix_later_cases(root, repository, base, frozen_head):
    """merge-lane-2's fix-later findings, nits included, posted beside its blocking findings, ride in the fix-round;
    its dropped findings do not."""
    nit = comment("nit.txt", " **fix-later, nit** nit.txt misspells the name.", line=20, comment_id=6)
    later = comment("later.txt", "**fix-later** later.txt reads the file twice.", line=5, comment_id=9)
    retired = comment("retired.txt", "**file-for-later** retired.txt could cache it.", line=7, comment_id=10)
    dropped = comment("dropped.txt", "**dropped** dropped.txt fails on a disk that never fills.", comment_id=11)
    retired_dropped = comment("dropped.txt", "**fix-in-maintenance, dropped** a drop in a review of retired grade names.",
                              comment_id=12)
    lane_comments = [*BLOCKING_COMMENTS, nit, dict(nit, id=7, html_url=f"{URL}#discussion_r7"), later, retired, dropped,
                     retired_dropped]
    moved_body = ("REQUEST_CHANGES\n\n**Blocking: 2**\n\nBoth inline.\n\n"
                  "Comments on lines outside this pull request's diff:\n- `moved.txt:3`: **fix-later** moved.txt is "
                  "outside the diff.")
    reviews = [review(commit_id=frozen_head, body=moved_body),
               review(state="COMMENTED", commit_id=frozen_head, login="mac-claude", review_id=12, body="COMMENT")]
    routes = dict(routes_for(frozen_head, reviews, comments=lane_comments),
                  **comments_route(12, [comment("other.txt", "**fix-later, nit** Not merge-lane-2's.",
                                                comment_id=8)]))
    code, out, err = run(root, repository, routes)
    check("fix-later: the brief lists merge-lane-2's fix-later findings once each, the nit, a retired grade name's "
          "mark and one moved into the review body included, numbered on from the blocking findings, and the stated "
          "count of 2 still passes beside them",
          code == 0 and "Blocking findings (2)" in out
          and "Fix-later findings to answer in this round too (4)" in out
          and f"3. nit.txt:20 ({URL}#discussion_r6)\n**fix-later, nit** nit.txt misspells the name." in out
          and f"4. later.txt:5 ({URL}#discussion_r9)\n**fix-later** later.txt reads the file twice." in out
          and f"5. retired.txt:7 ({URL}#discussion_r10)\n**file-for-later** retired.txt could cache it." in out
          and f"6. moved.txt:3 ({URL}#pullrequestreview-11)\n**fix-later** moved.txt is outside the diff." in out
          and out.count("misspells the name") == 1
          and out.index("2. test.py (") < out.index("Fix-later findings to answer"), err + out)
    check("fix-later: the brief leaves out merge-lane-2's dropped findings, the retired grade name's dropped mark "
          "included", "dropped.txt" not in out, out)
    check("fix-later: the brief leaves out a fix-later comment of another account's review",
          "Not merge-lane-2's" not in out, out)
    login_after = dict(routes, **{REVIEWS: {"stdout": lines([reviews[0], dict(reviews[1], user={"login": "zz-reviewer"})])}})
    code, after_out, err = run(root, repository, login_after)
    check("fix-later: the brief leaves out a fix-later comment of an account whose login sorts after merge-lane-2's",
          code == 0 and "Fix-later findings to answer in this round too (4)" in after_out
          and "Not merge-lane-2's" not in after_out, err + after_out)
    check("fix-later: step 3 leaves only other reviews' findings and dropped ones out of the round",
          "Findings of other reviews, and dropped findings, are not part of this round: merge-lane-2 sends the "
          "fix-later ones after the merge." in out, out)
    check("fix-later: step 2 says a nit needs no test",
          "with a test that fails without the fix; a nit needs no test." in out, out)

    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]))
    check("fix-later: a round with no fix-later finding prints no fix-later heading",
          code == 0 and "Fix-later findings to answer" not in out, err + out)

    code, out, err = run(root, repository, routes_for(
        frozen_head, [review(commit_id=frozen_head, body="One nit.")], comments=[nit]))
    check("fix-later: a changes-requested review whose only marked comment is a nit gives no brief, as with no "
          "blocking finding",
          code == 1 and "none of its 1 inline comments starts with the bold word **Blocks**" in err
          and "Fix-later findings to answer" not in out, err + out)

    code, out, err = run(root, repository, routes, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("fix-later: --check refuses answers with no entry for a fix-later finding",
          code == 1 and "no entry for finding 3, 4, 5, 6" in err
          and "the review has 2 blocking findings and 4 fix-later findings." in err, err + out)

    one_later = routes_for(frozen_head, [review(commit_id=frozen_head)], comments=[*BLOCKING_COMMENTS, nit])
    code, out, err = run(root, repository, one_later, "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("fix-later: --check names one fix-later finding in the singular",
          code == 1 and "the review has 2 blocking findings and 1 fix-later finding." in err, err + out)

    fix = commit_file(repository, "nit.txt", "the name\n", "fix the nit")
    code, out, err = run(root, repository, dict(one_later, **{PR_VIEW: {"stdout": json.dumps(
        {"url": URL, "headRefOid": fix, "headRefName": BRANCH})}}),
        "--check", "--answers", answers_file(root, GOOD_ANSWERS + "3. Fixed: spelt the name right.\n"))
    check("fix-later: --check passes with an answer to the fix-later finding, lists no file it names, and marks its "
          "line in the message for merge-lane-2",
          code == 0 and "3 findings answered" in out and "no finding names" not in out
          and "2. test.py: Fixed: added the timeout case.\n" in out
          and "3. nit.txt:20 (fix-later): Fixed: spelt the name right." in out, err + out)
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("fix-later: the round record names the comment ids of the findings the round settled",
          len(posts) == 1 and "Settled findings' comment ids: 1 3 6.\n" in posts[0][3], json.dumps(posts))
    pushed = dict(one_later, **{PR_VIEW: {"stdout": json.dumps({"url": URL, "headRefOid": fix, "headRefName": BRANCH})}})
    code, out, err = run(root, repository, pushed, "--check", "--answers", answers_file(
        root, GOOD_ANSWERS + "3. Left for the follow-up: the name is spelt the same in another file.\n"))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("fix-later: a fix-later finding left for the follow-up passes and is not named as settled, so it stays in "
          "merge-lane-2's follow-up after the merge",
          code == 0 and "3 findings answered" in out and len(posts) == 1
          and "Settled findings' comment ids: 1 3.\n" in posts[0][3], err + out + json.dumps(posts))
    code, out, err = run(root, repository, pushed, "--check", "--answers", answers_file(
        root, "1. Fixed: the error is raised.\n2. Added the timeout case.\n3. Fixed: spelt the name right.\n"))
    check("fix-later: --check refuses an entry that does not open with what the round did, naming the entry and "
          "the openings",
          code == 1 and "has entry 2, which does not open with one of" in err
          and '"Fixed", "Does not hold", "Moved to pull request", "Left for the follow-up"' in err, err + out)
    code, out, err = run(root, repository, pushed, "--check", "--answers", answers_file(
        root, "1. fixed: the error is raised.\n2. LEFT FOR THE FOLLOW-UP: later.\n3. Fixed: spelt the name right.\n"))
    check("fix-later: --check refuses a blocking finding left for the follow-up, reading the opening in any case",
          code == 1 and "leaves blocking finding 2 for the follow-up" in err, err + out)
    settled_record = dict(pushed, **{ISSUE_COMMENTS: {"stdout": lines([{
        "id": 901, "body": "Fix-round answered every finding: frozen-head " + frozen_head + ", reviews "
                           + "11. Settled findings' comment ids: 1 3 6.\n"}])}})
    code, out, err = run(root, repository, settled_record, "--check", "--answers", answers_file(
        root, GOOD_ANSWERS + "3. Left for the follow-up: the name is spelt the same in another file.\n"))
    posts = [call for call in gh_calls(root) if "-f" in call]
    check("fix-later: a rerun that turns a settled answer into one left for the follow-up posts a corrected record "
          "that no longer names that finding",
          code == 0 and len(posts) == 1 and "Settled findings' comment ids: 1 3.\n" in posts[0][3],
          err + out + json.dumps(posts))
    code, out, err = run(root, repository, pushed, "--check", "--answers", answers_file(
        root, GOOD_ANSWERS + "3. Fixed paths still fail elsewhere, so this waits.\n"))
    check("fix-later: --check refuses an entry whose first word is an opening without its delimiter",
          code == 1 and "has entry 3, which does not open with one of" in err, err + out)


REPLACED_NUMBER = 5
REPLACED_URL = f"https://github.com/o/r/pull/{REPLACED_NUMBER}"
REPLACED_FIRST_HEAD = "1" * 40
REPLACED_SECOND_HEAD = "2" * 40


def replaced_routes(head, replaced_head, replaced_reviews, replaced_comments=(), replaced_records=(),
                    description=f"Text.\n#replaces {REPLACED_URL}\n", replaced_author=None):
    """Routes for pull request NUMBER, whose description replaces pull request REPLACED_NUMBER, opened by
    replaced_author, such as {"login": "ned-review-merge"}, or with no author field when it is None."""
    routes = routes_for(head, [review(commit_id=head)])
    routes[PR_VIEW] = {"stdout": json.dumps({"url": URL, "headRefOid": head, "headRefName": BRANCH,
                                             "body": description})}
    replaced_view = {"url": REPLACED_URL, "headRefOid": replaced_head, "headRefName": "old-branch", "body": "Old."}
    if replaced_author is not None:
        replaced_view["author"] = replaced_author
    routes[f"pr view {REPLACED_NUMBER} --json url,headRefOid,headRefName,body,author"] = {"stdout": json.dumps(
        replaced_view)}
    routes[f"api --paginate repos/{{owner}}/{{repo}}/pulls/{REPLACED_NUMBER}/reviews --jq .[]"] = {
        "stdout": lines(replaced_reviews)}
    routes[f"api --paginate repos/{{owner}}/{{repo}}/issues/{REPLACED_NUMBER}/comments --jq .[]"] = {
        "stdout": lines(replaced_records)}
    for replaced_review in replaced_reviews:
        routes[f"api --paginate repos/{{owner}}/{{repo}}/pulls/{REPLACED_NUMBER}/reviews/{replaced_review['id']}"
               f"/comments --jq .[]"] = {"stdout": lines(replaced_comments if replaced_review["id"] == 52 else [])}
    return routes


def replaced_review(review_id, commit_id, state="CHANGES_REQUESTED"):
    return dict(review(state=state, commit_id=commit_id, review_id=review_id,
                       body="REQUEST_CHANGES\n\n**Blocking: 1**\n\nInline."),
                html_url=f"{REPLACED_URL}#pullrequestreview-{review_id}")


REPLACED_TWO_ROUNDS = [replaced_review(51, REPLACED_FIRST_HEAD), replaced_review(52, REPLACED_SECOND_HEAD)]
REPLACED_COMMENTS = [
    dict(comment("old.py", "**Blocks.** old.py loses the record.", line=30, comment_id=60),
         html_url=f"{REPLACED_URL}#discussion_r60"),
    dict(comment("old.txt", "**fix-later, nit** old.txt misspells it.", line=4, comment_id=61),
         html_url=f"{REPLACED_URL}#discussion_r61"),
]


def replaces_cases(root, repository, base, frozen_head):
    """A #replaces line carries the replaced pull request's round count, and its never-answered round's findings."""
    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS))
    carried = f", carried over from the replaced pull request's review {REPLACED_URL}#pullrequestreview-52"
    check("replaces: the replaced pull request's two rounds make this first round the third, which asks "
          "for the advisor", code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)
    check("replaces: the never-answered round's blocking finding follows this pull request's own, marked "
          "with the replaced pull request's review, and its fix-later finding follows as finding 4",
          "Blocking findings (3)" in out
          and f"3. old.py:30{carried} ({REPLACED_URL}#discussion_r60)\n**Blocks.** old.py loses the record." in out
          and "Fix-later findings to answer in this round too (1)" in out
          and f"4. old.txt:4{carried} ({REPLACED_URL}#discussion_r61)" in out
          and out.index("2. test.py (") < out.index("3. old.py:30"), err + out)

    comment_rounds = [replaced_review(51, REPLACED_FIRST_HEAD, state="COMMENTED"),
                      replaced_review(52, REPLACED_SECOND_HEAD, state="COMMENTED")]
    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, comment_rounds, REPLACED_COMMENTS,
        replaced_author={"login": "ned-review-merge"}))
    check("replaces: a replaced pull request merge-lane-2 opened, whose two rounds are COMMENT reviews that open "
          "with REQUEST_CHANGES, makes this first round the third, which asks for the advisor",
          code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1, err + out)
    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, comment_rounds, REPLACED_COMMENTS,
        replaced_author={"login": "another-seat-account"}))
    check("replaces: COMMENT reviews opening with REQUEST_CHANGES on a replaced pull request another account "
          "opened are no rounds, so this first round does not ask for the advisor",
          code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out and "Blocking findings (2)" in out, err + out)

    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS),
        "--check", "--answers", answers_file(root, GOOD_ANSWERS))
    check("replaces: --check wants an answer to each carried finding too",
          code == 1 and "no entry for finding 3, 4" in err
          and "the review has 3 blocking findings and 1 fix-later finding." in err, err + out)

    code, out, err = run(root, repository, replaced_routes(
        frozen_head, "3" * 40, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS))
    check("replaces: a replaced pull request whose head moved past its last round carries its rounds but "
          "no finding", code == 0 and out.count(ADVISOR_FIX_ROUND_INSTRUCTION) == 1 and "Blocking findings (2)" in out
          and "old.py" not in out, err + out)

    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS,
        replaced_records=[round_record(REPLACED_SECOND_HEAD, [52])]))
    check("replaces: a replaced round answered without a commit, as its round record says, carries no "
          "finding", code == 0 and "Blocking findings (2)" in out and "old.py" not in out, err + out)

    second_round = replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS)
    second_round[REVIEWS] = {"stdout": lines([review(review_id=10, commit_id="earlier-head-10"),
                                              review(commit_id=frozen_head)])}
    code, out, err = run(root, repository, second_round)
    check("replaces: once this pull request's first round was answered by a fix commit, its next round "
          "carries no finding but counts the replaced rounds",
          code == 0 and "Blocking findings (2)" in out and "old.py" not in out and "old.txt" not in out
          and ADVISOR_FIX_ROUND_INSTRUCTION not in out, err + out)

    recorded_round = replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS)
    recorded_round[REVIEWS] = {"stdout": lines([review(review_id=10, commit_id=frozen_head),
                                                review(commit_id=frozen_head)])}
    recorded_round[ISSUE_COMMENTS] = {"stdout": lines([round_record(frozen_head, [10])])}
    code, out, err = run(root, repository, recorded_round)
    check("replaces: once this pull request's first round was answered without a commit, as its round "
          "record says, its next round on the same head carries no finding",
          code == 0 and "Blocking findings (2)" in out and "old.py" not in out, err + out)

    restated_finding = comment("old.py", "**Blocks.** old.py loses the record.", line=30, comment_id=4)
    restated_nit = comment("old.txt", "**fix-later, nit** old.txt misspells it.", line=4, comment_id=5)
    restated = replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS)
    restated[REVIEWS] = {"stdout": lines([review(commit_id=frozen_head,
                                                 body="REQUEST_CHANGES\n\n**Blocking: 3**\n\nAll inline.")])}
    restated[f"api --paginate repos/{{owner}}/{{repo}}/pulls/{NUMBER}/reviews/11/comments --jq .[]"] = {
        "stdout": lines([*BLOCKING_COMMENTS, restated_finding, restated_nit])}
    code, out, err = run(root, repository, restated)
    check("replaces: a carried blocking finding and fix-later finding restated on this pull request are listed once, "
          "as this pull request's own",
          code == 0 and "Blocking findings (3)" in out and "Fix-later findings to answer in this round too (1)" in out
          and out.count("old.py loses the record.") == 1 and out.count("old.txt misspells it.") == 1
          and f"3. old.py:30 ({URL}#discussion_r4)" in out and f"4. old.txt:4 ({URL}#discussion_r5)" in out
          and "carried over" not in out, err + out)

    code, out, err = run(root, repository, replaced_routes(frozen_head, REPLACED_SECOND_HEAD, []))
    check("replaces: a replaced pull request merge-lane-2 never reviewed adds no round and no finding",
          code == 0 and ADVISOR_FIX_ROUND_INSTRUCTION not in out and "Blocking findings (2)" in out, err + out)

    routes = replaced_routes(frozen_head, REPLACED_SECOND_HEAD, [],
                             description=f"#replaces {REPLACED_URL}\n#replaces https://github.com/o/r/pull/4\n")
    other = {key.replace(f"/{REPLACED_NUMBER}/", "/4/").replace(f"pr view {REPLACED_NUMBER} ", "pr view 4 "): value
             for key, value in replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS,
                                               REPLACED_COMMENTS).items()
             if f"/{REPLACED_NUMBER}/" in key or key.startswith(f"pr view {REPLACED_NUMBER} ")}
    code, out, err = run(root, repository, {**routes, **other})
    check("replaces: a replaced pull request with no open round does not stop the next one's findings from "
          "being carried", code == 0 and "Blocking findings (3)" in out and "3. old.py:30" in out, err + out)

    def chain(middle_head, middle_reviews, middle_records=(), middle_comments=()):
        """Pull request NUMBER replaces 5, which replaces 4; 4's last round is open, with old.py's finding."""
        routes = replaced_routes(frozen_head, middle_head, middle_reviews, middle_comments,
                                 replaced_records=middle_records)
        routes[f"pr view {REPLACED_NUMBER} --json url,headRefOid,headRefName,body,author"] = {"stdout": json.dumps(
            {"url": REPLACED_URL, "headRefOid": middle_head, "headRefName": "old-branch",
             "body": "#replaces https://github.com/o/r/pull/4\n"})}
        oldest = {key.replace(f"/{REPLACED_NUMBER}/", "/4/").replace(f"pr view {REPLACED_NUMBER} ", "pr view 4 "):
                  value for key, value in replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS,
                                                          REPLACED_COMMENTS).items()
                  if f"/{REPLACED_NUMBER}/" in key or key.startswith(f"pr view {REPLACED_NUMBER} ")}
        return run(root, repository, {**routes, **oldest})

    middle_head = "6" * 40
    middle_finding = dict(comment("mid.py", "**Blocks.** mid.py drops the line.", line=8, comment_id=62),
                          html_url=f"{REPLACED_URL}#discussion_r62")
    code, out, err = chain(middle_head, [replaced_review(51, "5" * 40), replaced_review(52, middle_head)],
                           middle_comments=[middle_finding])
    check("replaces: when C replaces B and B replaces A, A's open round is not carried into C once B's first "
          "round was answered by a fix commit, while B's open second round is", code == 0
          and "Blocking findings (3)" in out and "3. mid.py:8" in out and "old.py" not in out, err + out)
    code, out, err = chain(middle_head, [replaced_review(53, middle_head)],
                           middle_records=[round_record(middle_head, [53])])
    check("replaces: A's open round is not carried into C once B's first round was answered without a "
          "commit, as its round record says", code == 0 and "Blocking findings (2)" in out
          and "old.py" not in out, err + out)
    code, out, err = chain(middle_head, [replaced_review(53, middle_head),
                                         replaced_review(54, middle_head, state="APPROVED")])
    check("replaces: A's open round is not carried into C once B was approved after its changes-requested "
          "round", code == 0 and "Blocking findings (2)" in out and "old.py" not in out, err + out)
    code, out, err = chain(middle_head, [replaced_review(52, middle_head)], middle_comments=[middle_finding])
    check("replaces: A's open round is still carried into C while B's first round is open, since B's answer "
          "never covered it", code == 0 and "Blocking findings (4)" in out and "mid.py:8" in out
          and "old.py:30" in out, err + out)
    code, out, err = chain(middle_head, [])
    check("replaces: A's open round is carried into C when merge-lane-2 never reviewed B",
          code == 0 and "Blocking findings (3)" in out and "3. old.py:30" in out, err + out)

    def as_pull_request(number, routes, body):
        """The REPLACED_NUMBER routes of routes, moved to pull request number, whose description is body."""
        moved = {key.replace(f"/{REPLACED_NUMBER}/", f"/{number}/")
                 .replace(f"pr view {REPLACED_NUMBER} ", f"pr view {number} "): value
                 for key, value in routes.items()
                 if f"/{REPLACED_NUMBER}/" in key or key.startswith(f"pr view {REPLACED_NUMBER} ")}
        view = f"pr view {number} --json url,headRefOid,headRefName,body,author"
        moved[view] = {"stdout": json.dumps({**json.loads(moved[view]["stdout"]), "body": body})}
        return moved

    routes = replaced_routes(frozen_head, middle_head, [replaced_review(53, middle_head)],
                             replaced_records=[round_record(middle_head, [53])])
    routes[f"pr view {REPLACED_NUMBER} --json url,headRefOid,headRefName,body,author"] = {"stdout": json.dumps(
        {"url": REPLACED_URL, "headRefOid": middle_head, "headRefName": "old-branch",
         "body": "#replaces https://github.com/o/r/pull/4\n"})}
    never_reviewed = as_pull_request(4, replaced_routes(frozen_head, REPLACED_SECOND_HEAD, []),
                                     "#replaces https://github.com/o/r/pull/3\n")
    oldest = as_pull_request(3, replaced_routes(frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS,
                                                REPLACED_COMMENTS), "Old.")
    code, out, err = run(root, repository, {**routes, **never_reviewed, **oldest})
    check("replaces: when D replaces C, C replaces B and B replaces A, A's open round is not carried into D "
          "once C's first round was answered, though merge-lane-2 never reviewed B",
          code == 0 and "Blocking findings (2)" in out and "old.py" not in out, err + out)

    code, out, err = run(root, repository, replaced_routes(
        frozen_head, REPLACED_SECOND_HEAD, REPLACED_TWO_ROUNDS, REPLACED_COMMENTS,
        description="#replaces pull request 5\n"))
    check("replaces: a #replaces line with no full link is refused, naming the line",
          code == 1 and err.startswith("REFUSED: pull request 7's description has the line `#replaces pull request 5`")
          and "#replaces https://github.com/o/r/pull/<the old pull request's number>" in err, err + out)


def conflict_check_cases(root, repository, _base, frozen_head):
    routes = routes_for(frozen_head, [review(commit_id=frozen_head)])
    calls = root / "conflict-check-calls.jsonl"
    code, out, err = run(root, repository, routes,
                         environment_extra={"FAKE_CONFLICT_CHECK_CALLS": str(calls)})
    check("conflict check: the brief runs the checkout's conflict check on this pull request",
          code == 0 and calls.exists()
          and [json.loads(line) for line in calls.read_text().splitlines()] == [["--pull-request", str(NUMBER)]],
          err + out)
    check("conflict check: no conflict prints the brief", "1. Before changing anything" in out, out)

    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": "replace"})
    check("conflict check: a replace answer prints the check's report and the replace steps, and exits 0",
          code == 0 and "ANSWER: replace -- the fake's answer." in out
          and "Cut a new nn-topic-branch from current origin/main." in out
          and f"No fix-round runs: pull request {NUMBER} conflicts with main" in out
          and "tell merge-lane-2 with SendMessage that this round stopped on a conflict with main" in out
          and f"Frozen-head: {frozen_head}" in out, err + out)
    check("conflict check: a replace answer prints none of the round's rules, dispatch or check command",
          "For the subagent" not in out and "For the author" not in out and "0. Make a local branch" not in out
          and "2. Check each finding" not in out and "--check" not in out
          and "hook.py swallows" not in out, out)

    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": "rebase"})
    check("conflict check: a conflict with another answer still prints the brief, whose step 1 handles it",
          code == 0 and "1. Before changing anything" in out and "No fix-round runs" not in out, err + out)

    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": "fail"})
    check("conflict check: a check that cannot answer fails with exit 2, its output quoted, and prints no brief",
          code == 2 and err.startswith("FAILED: ") and "exited 2, so whether this pull request conflicts with main "
          "is not known" in err and "UNFETCHED: git fetch origin failed" in err and out == "", err + out)

    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": "crash"})
    check("conflict check: a check that crashes with exit 1 and no conflict verdict fails with exit 2, "
          "its traceback quoted, and prints no brief",
          code == 2 and err.startswith("FAILED: ") and "exited 1, so whether this pull request conflicts with main "
          "is not known" in err and "RuntimeError: the fake conflict check crashed" in err and out == "", err + out)

    for kind, exit_text in (("replace-then-exit-2", "exited 2"), ("replace-then-killed", "exited -15")):
        code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": kind})
        check(f"conflict check: a check that prints a replace answer and then {exit_text} fails with exit 2 "
              "and prints neither the replace steps nor the brief",
              code == 2 and err.startswith("FAILED: ") and exit_text in err and "ANSWER: replace" in err
              and out == "", err + out)

    code, out, err = run(root, repository, routes, environment_extra={"FAKE_CONFLICT_CHECK": "killed"})
    check("conflict check: a check a signal ended fails with exit 2 and prints no brief",
          code == 2 and err.startswith("FAILED: ") and "exited -15" in err and out == "", err + out)

    outside = root / "not-a-git-checkout"
    outside.mkdir()
    code, out, err = run(root, outside, routes)
    check("conflict check: run outside a git checkout, it fails with exit 2 naming the missing checkout",
          code == 2 and err.startswith("FAILED: git found no checkout here to run the conflict check from")
          and out == "", err + out)

    (repository / "scripts" / "branch-conflict-check.py").unlink()
    code, out, err = run(root, repository, routes)
    check("conflict check: a checkout without the conflict check fails with exit 2 and prints no brief",
          code == 2 and err.startswith("FAILED: ") and out == "", err + out)
    git(repository, "checkout", "-q", "--", "scripts/branch-conflict-check.py")


def merge_lane_name_line_cases(root, repository, _base, frozen_head):
    """The brief and --check send the author's messages to the merge-lane the round's changes-requested review
    names on the line the posting program writes after the count, and to merge-lane-2 when it names none."""
    lane_1_review = review(commit_id=frozen_head, body=(
        "REQUEST_CHANGES\n\n**Blocking: 2**\n\n**Merge-lane: merge-lane-1**\n\nRound 1; merge-lane-2 merges."))
    routes = routes_for(frozen_head, [lane_1_review])
    code, out, err = run(root, repository, routes)
    check("merge-lane name line: a merge-lane-1 review's brief sends every message to merge-lane-1",
          code == 0 and "tell merge-lane-1 with SendMessage what failed" in out
          and "send that message to merge-lane-1 with SendMessage" in out
          and "tell merge-lane-1 with SendMessage what git printed" in out
          and "merge-lane-2 with SendMessage" not in out and "to merge-lane-2" not in out, err + out)
    check("merge-lane name line: the brief still says merge-lane-2 sends the fix-later findings after the merge",
          "merge-lane-2 sends the fix-later ones after the merge" in out, out)

    answers = answers_file(root, GOOD_ANSWERS)
    code, out, err = run(root, repository, routes, "--check", "--answers", answers)
    check("merge-lane name line: --check on a merge-lane-1 round prints the message for merge-lane-1",
          code == 0 and "Send merge-lane-1 this message with SendMessage:" in out
          and "merge-lane-2" not in out, err + out)

    for body in ["REQUEST_CHANGES\n\n**Blocking: 2**\n\nmerge-lane-1's review of round 1.",
                 "REQUEST_CHANGES\n\n**Blocking: 2**\n\nQuoted: **Merge-lane: merge-lane-1**",
                 "REQUEST_CHANGES\n\n**Blocking: 2**\n\n**Merge-lane: merge-lane-1** wrote this."]:
        code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head, body=body)]))
        check(f"merge-lane name line: a review with no name line where the posting program writes it is briefed, "
              f"its messages sent to merge-lane-2: {body[34:70]!r}",
              code == 0 and "send that message to merge-lane-2 with SendMessage" in out
              and "merge-lane-1 with SendMessage" not in out, err + out)

    program = load_program()
    lane_3_unmarked = review(commit_id=frozen_head, body=(
        "REQUEST_CHANGES\n\n**Blocking: 1**\n\n**Merge-lane: merge-lane-3**\n\nNo inline mark."))
    program.gh_json_lines = lambda arguments: [comment("old.txt", "Unmarked.")]
    try:
        program.blocking_findings(NUMBER, lane_3_unmarked, [lane_3_unmarked])
        refusal = ""
    except program.Refused as refused:
        refusal = str(refused)
    check("merge-lane name line: a refusal about a review's findings, such as a replaced pull request's carried "
          "review, tells the author to ask the merge-lane that review names",
          "Ask merge-lane-3 with SendMessage which findings block" in refusal
          and "merge-lane-2" not in refusal, refusal)


CHECKED_WORDS = "run-all-test-suites.py the advisor"


def suite_runner_line(command_prefix):
    return f"Run the nn-test-suites: {command_prefix}python3 scripts/run-all-test-suites.py --changed\n"


def checkout_path_with_apostrophe_case(root, repository, _base, frozen_head):
    # A copy, not a symlink: the program prints its own resolved path.
    checkout = root / f"it's {CHECKED_WORDS} checkout"
    for directory in ["scripts", "nn-systems", ".claude/guard-hooks"]:
        shutil.copytree(PROGRAM.resolve().parents[1] / directory, checkout / directory,
                        ignore=shutil.ignore_patterns("__pycache__"))
    copied_program = (checkout / "scripts" / PROGRAM.name).resolve()
    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]),
                         program=copied_program)
    check("checkout path: the brief run from a checkout whose path holds an apostrophe prints its check command "
          "with that path, read back as one argument",
          code == 0 and ["python3", str(copied_program), str(NUMBER), "--check"] in printed_commands(out, repository),
          err + out)
    check("checkout path: that brief runs no test suites of its own and does not ask for the advisor",
          runs_no_test_suites_of_its_own(out, repository) and ADVISOR_FIX_ROUND_INSTRUCTION not in out, out)
    check("checkout path: a search of the printed text for words fails on that correct brief",
          not words_absent_from_whole_brief(out, copied_program), out)
    in_worktree = f"cd {shlex.quote(str(repository))} && "
    for runner_command_prefix in [in_worktree, f"{in_worktree}git fetch origin && "]:
        check(f"checkout path: a brief line that runs the suite runner after {runner_command_prefix!r} is found",
              not runs_no_test_suites_of_its_own(out + suite_runner_line(runner_command_prefix), repository))
    check("checkout path: a brief line that runs the suite runner by its absolute path is found",
          not runs_no_test_suites_of_its_own(
              out + f"{in_worktree}python3 {shlex.quote(str(checkout / 'scripts' / 'run-all-test-suites.py'))}\n",
              repository))


def scratch_path_holding_checked_words_case(root, _repository, _base, _frozen_head):
    temporary_directory = root / f"{CHECKED_WORDS} TMPDIR"
    temporary_directory.mkdir()
    repository, _base, frozen_head = scratch_repository(temporary_directory)
    code, out, err = run(root, repository, routes_for(frozen_head, [review(commit_id=frozen_head)]),
                         environment_extra={"TMPDIR": str(temporary_directory)})
    check("scratch path: the brief of a topic-worktree under a TMPDIR whose path holds the searched words prints "
          "that path in its cd commands and its answers file's path",
          code == 0 and f"cd {shlex.quote(str(repository))} && " in out
          and str(repository / ANSWERS_NAME) in out, err + out)
    check("scratch path: that brief runs no test suites of its own and does not ask for the advisor",
          runs_no_test_suites_of_its_own(out, repository) and ADVISOR_FIX_ROUND_INSTRUCTION not in out, out)
    check("scratch path: a search of the printed text for words fails on that correct brief",
          not words_absent_from_whole_brief(out, PROGRAM), out)


gh_timeout_case()
case("checkout path with apostrophe", checkout_path_with_apostrophe_case)
case("scratch path holding checked words", scratch_path_holding_checked_words_case)
case("merge-lane name line", merge_lane_name_line_cases)
case("suites", suite_cases)
case("stop signal", stop_signal_cases)
case("stop signal before blocking read", stop_signal_before_blocking_read_cases)
case("architecture overview", architecture_overview_cases)
case("architecture overview check cannot read", architecture_overview_check_cannot_read_case)
case("fix commit range two-commit round", fix_commit_range_two_commit_round_cases)
case("parent and child ordering takes a fresh parent", parent_and_child_ordering_takes_a_fresh_parent_case)
case("fix-later", fix_later_cases)
case("move", move_cases)
case("move hand commit", move_hand_commit_cases)
case("move failure after push", move_failure_after_push_cases)
case("move push failure", move_push_failure_cases)
case("move pre-push hook output", move_pre_push_hook_output_cases)
case("brief", brief_cases)
case("topic-worktree", topic_worktree_cases)
case("conflict check", conflict_check_cases)
case("check", check_cases)
case("merge of origin/main", merge_of_origin_main_cases)
case("pushed head read from origin", pushed_head_read_from_origin_cases)
case("history git cannot walk", history_git_cannot_walk_case)
case("commissioned reviewer", commissioned_reviewer_cases)
case("split review", split_review_cases)
case("rounds on one head", rounds_on_one_head_cases)
case("stated count position", stated_count_position_cases)
case("moved into body", moved_into_body_cases)
case("replaces", replaces_cases)
case("answers write failure", answers_write_failure_cases)
case("move push time limit", move_push_time_limit_case)
case("moved change git apply cannot start", moved_change_git_apply_cannot_start_case)
print(f"{'FAILED' if failures else 'PASSED'}: {len(failures)} failed")
sys.exit(1 if failures else 0)
