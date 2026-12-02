#!/usr/bin/env python3
"""Tests for pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py.

Each case runs the program in a scratch clone of a scratch bare origin, with the follow-up request
saved by the program's own save_follow_up_request_and_clear_answers_when_its_findings_changed(), as the hook saves it.
next-step, start, open, record-finding-leave-out-reason and finish run in a second worktree of the clone, as the forked subagent
runs them; remove-topic-branches-and-worktrees runs in the clone, as the author runs it, and once in a worktree it removes. A fake gh first on PATH stands in for
GitHub; a pre-push hook in the clone injects a refused push.

Run: python3 scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step-test.py
"""

import contextlib
import importlib.util
import io
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).resolve().with_name(
    "pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py")
_program_spec = importlib.util.spec_from_file_location("follow_up_program", PROGRAM)
program = importlib.util.module_from_spec(_program_spec)
_program_spec.loader.exec_module(program)

NUMBER = 1964
BLOCK = (f"#follow_up_request pull request {NUMBER}\n"
         "1. Codex P2 (:519-520): keep the padding when rebuilding code spans.\n"
         "2. mac-claude (inline at :713): send every R through repeat_line.\n")
LINK = "https://github.com/nedsnodes/nedsnodes/pull/2001"
OPEN_LINK = "https://github.com/nedsnodes/nedsnodes/pull/2002"
ALREADY_OPEN = f'a pull request for branch "topic-one" into branch "main" already exists:\n{OPEN_LINK}'
TITLE = "Render code spans"
FOLLOWED_UP_LINK = f"https://github.com/nedsnodes/nedsnodes/pull/{NUMBER}"
FOLLOWED_UP = f"pull request [{TITLE}]({FOLLOWED_UP_LINK})"
FOLLOWED_UP_LINK_ALONE = f"pull request {FOLLOWED_UP_LINK}"
SUBAGENT_END = '"\nIf you are a subagent, pass that sentence to the agent that dispatched you instead.\n'
DESCRIPTION = "Keep code span padding\n\nKeeps the padding.\n\n#no_defect_fixed\n"
FAKE_GH = """#!/bin/sh
printf '%s\\036' "$*" >> "$FAKE_GH_LOG"
[ -n "$FAKE_GH_HANGS" ] && exec sleep 3600
[ -n "$FAKE_GH_KILLED" ] && kill -"$FAKE_GH_KILLED" $$
if [ "$1 $2" = "pr edit" ]; then
    [ -n "$FAKE_GH_EDIT_FAILS" ] && { echo "HTTP 502: edit" >&2; exit 1; }
    exit 0
fi
if [ "$1 $2" = "pr view" ]; then
    [ -n "$FAKE_GH_VIEW_FAILS" ] && { echo "HTTP 502: view" >&2; exit 1; }
    printf '%s\\n' "${FAKE_GH_TITLE-Render code spans}"
    exit 0
fi
if [ "$1" = "issue" ] || [ "$1" = "label" ]; then
    case "$1 $2" in
        "issue list") [ -n "$FAKE_GH_ISSUE_LIST_FAILS" ] && { echo "HTTP 502: issue list" >&2; exit 1; }
                      printf '%s' "${FAKE_GH_ISSUES-[]}" ;;
        "issue view") [ -n "$FAKE_GH_ISSUE_VIEW_OUTPUT" ] && { printf '%s' "$FAKE_GH_ISSUE_VIEW_OUTPUT"; exit 0; }
                      python3 -c 'import json, os, sys
stored = sys.argv[1]
body = (open(stored).read() if os.path.exists(stored) else os.environ.get("FAKE_GH_ISSUE_VIEW_BODY")
        or json.loads(os.environ.get("FAKE_GH_ISSUES", "[]"))[0]["body"])
print(json.dumps({"body": body}))' "$FAKE_GH_LOG.issue-body" ;;
        "issue edit") [ -n "$FAKE_GH_ISSUE_EDIT_FAILS" ] && { echo "HTTP 502: issue edit" >&2; exit 1; }
                      python3 -c 'import sys
arguments = sys.argv[2:]
open(sys.argv[1], "w").write(arguments[arguments.index("--body") + 1])' "$FAKE_GH_LOG.issue-body" "$@" ;;
        "issue comment") [ -n "$FAKE_GH_ISSUE_COMMENT_FAILS" ] && { echo "HTTP 502: issue comment" >&2; exit 1; } ;;
        "issue close") [ -n "$FAKE_GH_ISSUE_CLOSE_FAILS" ] && { echo "HTTP 502: issue close" >&2; exit 1; } ;;
    esac
    exit 0
fi
if [ "$1 $2" = "pr list" ]; then
    [ -n "$FAKE_GH_LIST_FAILS" ] && { echo "HTTP 502: list" >&2; exit 1; }
    printf '%s' "$FAKE_GH_LIST_OUTPUT"
    exit 0
fi
# A marker file path: the first pr create made while it is missing makes it and fails.
if [ -n "$FAKE_GH_CREATE_FAILS_FIRST" ] && [ ! -e "$FAKE_GH_CREATE_FAILS_FIRST" ]; then
    : > "$FAKE_GH_CREATE_FAILS_FIRST"
    echo "GraphQL: first try failed" >&2
    exit 1
fi
[ -n "$FAKE_GH_CREATE_FAILS_SILENTLY" ] && exit 1
if [ -n "$FAKE_GH_CREATE_ERROR" ]; then
    printf '%s\n' "$FAKE_GH_CREATE_ERROR" >&2
    exit 1
fi
if [ -n "$FAKE_GH_CREATE_FAILS" ]; then
    echo "GraphQL: something went wrong" >&2
    exit 1
fi
printf 'Creating pull request\\n%s\\n' "${FAKE_GH_CREATE_OUTPUT-https://github.com/nedsnodes/nedsnodes/pull/2001}"
"""

ISSUE_VIEW_CALL = "issue view 77 --repo nedsnodes/nedsnodes --json body"
ISSUE_LIST_CALL = ("issue list --repo nedsnodes/nedsnodes --label follow-up --state open --limit 1000 "
                   "--json number,title,body")
failures = []


def fails_line(subcommand, followed_up=FOLLOWED_UP, start="Pass"):
    """The start of the sentence for the user the FAILED frame's usual instructions hand the agent."""
    return (f'{start} this sentence to the user word for word: "{subcommand} fails with this error, so the '
            f'follow-up of {followed_up} is stopped until it is fixed: ')


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("     " + detail.replace("\n", "\n     "))


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], check=True,
                          capture_output=True, text=True).stdout.strip()


CONFIRMED = "--confirm-dispatching-agent-checked-new-shared-names"
NAME_CHECKED_SUBCOMMANDS = ("open-pull-request",)
FAKE_READY_FOR_REVIEW_MARK_PROGRAM = """import os, subprocess, sys
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write("mark ready " + " ".join(sys.argv[1:]) + "\\x1e")
if os.environ.get("FAKE_MARK_READY_RUNS"):
    subprocess.run(os.environ["FAKE_MARK_READY_RUNS"], shell=True, check=True, stdout=subprocess.DEVNULL)
if os.environ.get("FAKE_MARK_READY_REFUSES"):
    print("pull request ready for review: REFUSED: suite x failed", file=sys.stderr)
    sys.exit(1)
if os.environ.get("FAKE_MARK_READY_KILLED"):
    os.kill(os.getpid(), int(os.environ["FAKE_MARK_READY_KILLED"]))
print(os.environ.get("FAKE_MARK_READY_PRINTS", "pull request ready for review: running, in a scratch worktree of "
      "0123456789ab, scripts/run-all-test-suites.py\\nNOT SELECTED scripts/other-test.py\\nPASS scripts/suite-test.py (1.0s)\\n"
      "pull request ready for review: marked ready"))
print("pull request ready for review: the scratch worktree was not removed", file=sys.stderr)
"""
READY_PROGRAM_PATH = program.PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH


def ready_program_printed(number="2001"):
    """What open-pull-request prints of a fake ready-for-review program's run that exits 0."""
    return (f"What {READY_PROGRAM_PATH} {number} printed, without its test runner's output:\npull request ready for review: marked ready\n"
            "pull request ready for review: the scratch worktree was not removed\n")


HEADING = "New shared names: send these to the new-name-propose-and-check-fresh-agent subagent"


class Case:
    """A bare origin, the author's clone, a fake gh, and the subagent's worktree once made."""

    def __init__(self):
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="follow-up-program-test-")))
        self.origin = self.root / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.repository = self.root / "repository"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.repository)], check=True,
                       capture_output=True)
        git(self.repository, "config", "user.email", "test@example.invalid")
        git(self.repository, "config", "user.name", "test")
        git(self.repository, "config", "core.hooksPath", str(self.repository / ".git" / "hooks"))
        (self.repository / "base.txt").write_text("base\n")
        # As the repository's own .gitignore does, so the file a refused open-pull-request leaves is no change.
        (self.repository / ".gitignore").write_text(
            "/" + program.FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME + "\n")
        # Stands in for the worktree's own copy of the program that marks a pull request ready for review.
        fake_mark_ready = self.repository / program.PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH
        fake_mark_ready.parent.mkdir(parents=True)
        fake_mark_ready.write_text(FAKE_READY_FOR_REVIEW_MARK_PROGRAM)
        git(self.repository, "add", "base.txt", ".gitignore", program.PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH)
        git(self.repository, "commit", "-q", "-m", "base")
        git(self.repository, "push", "-q", "origin", "main")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "gh").write_text(FAKE_GH)
        (self.bin / "gh").chmod(0o755)
        self.gh_log = self.root / "gh.log"
        self.environment = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                            "FAKE_GH_LOG": str(self.gh_log)}
        self.worktree = None

    def save(self, text=BLOCK):
        [request] = program.parse_follow_up_request_blocks_from_message_text(text)
        return program.save_follow_up_request_and_clear_answers_when_its_findings_changed(request, str(self.repository))

    def subagent_worktree(self, name="subagent-worktree"):
        self.worktree = self.root / name
        git(self.repository, "worktree", "add", "-q", "--detach", str(self.worktree))
        return self.worktree

    def run(self, directory, *arguments, confirmed=True, **environment):
        """confirmed: pass the flag saying the dispatching agent checked the new shared names, as a subagent does
        once it has, to the subcommand that refuses without it."""
        if confirmed and arguments and arguments[0] in NAME_CHECKED_SUBCOMMANDS:
            arguments = (*arguments, CONFIRMED)
        completed = subprocess.run([sys.executable, str(PROGRAM), str(NUMBER), *map(str, arguments)],
                                   cwd=directory, capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, env={**self.environment, **environment})
        return completed.returncode, completed.stdout, completed.stderr

    def states(self):
        return self.repository / ".git" / program.PULL_REQUEST_FOLLOW_UP_REQUESTS_DIRECTORY_NAME

    def topic_branches(self):
        path = self.states() / f"pull-request-{NUMBER}-follow-up-topic-branches-and-worktrees.json"
        return json.loads(path.read_text()) if path.exists() else None

    def answers(self):
        path = self.states() / f"pull-request-{NUMBER}-follow-up-finding-answers.json"
        return json.loads(path.read_text()) if path.exists() else None

    def gh_calls(self):
        return self.gh_log.read_text().split("\x1e")[:-1] if self.gh_log.exists() else []

    def gh_pr_create_calls(self):
        return [call for call in self.gh_calls() if call.startswith("pr create ")]

    @contextlib.contextmanager
    def in_process(self, directory, **environment):
        """Run the program's own functions in directory, with this case's fake gh, as case.run runs the program."""
        saved_directory, saved_environment = os.getcwd(), dict(os.environ)
        os.chdir(directory)
        os.environ.update({"PATH": self.environment["PATH"], "FAKE_GH_LOG": str(self.gh_log), **environment})
        program.build_followed_up_pull_request_citation_with_title_and_link.cache_clear()
        try:
            yield
        finally:
            os.chdir(saved_directory)
            os.environ.clear()
            os.environ.update(saved_environment)
            program.build_followed_up_pull_request_citation_with_title_and_link.cache_clear()

    def commit_change(self, name="change.txt"):
        (self.worktree / name).write_text("change\n")
        git(self.worktree, "add", name)
        git(self.worktree, "commit", "-q", "-m", "change")

    def write_description(self, text=DESCRIPTION):
        path = self.worktree / program.FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME
        path.write_text(text)
        return path

    def close(self):
        for path in self.root.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                path.chmod(0o700)
        shutil.rmtree(self.root)


def test_help():
    completed = subprocess.run([sys.executable, str(PROGRAM), "--help"], capture_output=True, text=True)
    check("--help shows the pull request number as <number>, as the other texts do",
          "<number>" in completed.stdout, completed.stdout)
    check("--help exits 0 and names every subcommand",
          completed.returncode == 0 and all(name in completed.stdout for name in
                                            ("next-step", "start-topic-branch", "open-pull-request", "record-finding-leave-out-reason",
                                             "record-finding-as-waiting-for-user-ruling", "reopen-waiting-finding-with-user-ruling",
                                             "finish-and-print-merge-lane-2-message", "remove-topic-branches-and-worktrees",
                                             "print-follow-up-request-block-from-merge-lane-2-reviews",
                                             "record-finding-declined-but-still-wanted", program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND)),
          completed.stdout)
    for label, arguments, words in (
            ("no subcommand", (), "required: subcommand"),
            ("start-topic-branch without --finding-numbers", ("start-topic-branch", "topic"),
             "required: --finding-numbers"),
            ("record-finding-leave-out-reason without --reason", ("record-finding-leave-out-reason", "1"),
             "required: --reason"),
            ("record-finding-declined-but-still-wanted without --reason",
             ("record-finding-declined-but-still-wanted", "1"), "required: --reason"),
            (f"{program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND} without --author-agent-seat", (program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND,),
             "required: --author-agent-seat"),
            ("record-finding-as-waiting-for-user-ruling without --what-it-would-change",
             ("record-finding-as-waiting-for-user-ruling", "1"), "required: --what-it-would-change"),
            ("reopen-waiting-finding-with-user-ruling without --user-ruling",
             ("reopen-waiting-finding-with-user-ruling", "1"), "required: --user-ruling")):
        completed = subprocess.run([sys.executable, str(PROGRAM), str(NUMBER), *arguments],
                                   capture_output=True, text=True)
        check(f"{label} is refused by argparse with exit 2",
              completed.returncode == 2 and words in completed.stderr, completed.stderr)


def test_block_parsing():
    message = ("PR 1964 merged.\n" + BLOCK + "— merge-lane-2 on ned-box\n")
    [request] = program.parse_follow_up_request_blocks_from_message_text(message)
    check("a block ends at the first line that is not a numbered finding",
          request.number == NUMBER and request.text == BLOCK and request.finding_count == 2, request.text)
    check("text without the request line holds no block",
          program.parse_follow_up_request_blocks_from_message_text("1. a\n2. b\n") == [])
    closed_block = BLOCK.replace("#follow_up_request pull request", "#follow_up_request# pull request", 1)
    [closed] = program.parse_follow_up_request_blocks_from_message_text(closed_block)
    check("a request line in the closed form, `#follow_up_request# pull request <number>`, opens a block",
          closed.number == NUMBER and closed.finding_count == 2, closed.text)
    [ended] = program.parse_follow_up_request_blocks_from_message_text(BLOCK + "thanks\n3. a numbered line after\n")
    check("a numbered line after the block's end is not a finding", ended.text == BLOCK, ended.text)
    for label, text in (("no findings", f"#follow_up_request pull request {NUMBER}\nthanks\n"),
                        ("numbering that skips", f"#follow_up_request pull request {NUMBER}\n1. a\n3. b\n"),
                        ("numbering that starts at 2", f"#follow_up_request pull request {NUMBER}\n2. a\n"),
                        ("a repeated number", f"#follow_up_request pull request {NUMBER}\n1. a\n1. b\n")):
        try:
            program.parse_follow_up_request_blocks_from_message_text(text)
        except ValueError as error:
            check(f"a block with {label} is refused, naming the pull request", str(NUMBER) in str(error), str(error))
        else:
            check(f"a block with {label} is refused, naming the pull request", False)
    try:
        program.parse_follow_up_request_blocks_from_message_text(f"#follow_up_request pull request {NUMBER}\n1) a\n")
    except ValueError as error:
        check("a block numbered 1) is refused, showing the 1. form", "numbered `1.`, `2.`, `3.`" in str(error), str(error))
    else:
        check("a block numbered 1) is refused, showing the 1. form", False)
    variant = "#follow_up_request PR 2369: open a pull request that fixes these, or tell merge-lane-2 why not."
    for label, text in (("written as merge-lane-2 wrote it for pull request 2369", "1. a\n2. b\n" + variant + "\n"),
                        ("with a trailing colon", f"#follow_up_request pull request {NUMBER}:\n1. a\n")):
        try:
            program.parse_follow_up_request_blocks_from_message_text(text)
        except ValueError as error:
            check(f"a request line {label} is refused, quoting the line and the form",
                  next(line for line in text.splitlines() if line.startswith("#follow_up_request")) in str(error)
                  and "pull request <number>` alone on its line" in str(error), str(error))
        else:
            check(f"a request line {label} is refused, quoting the line and the form", False)
    check("a #follow_up_request inside a sentence is not a request line",
          program.parse_follow_up_request_blocks_from_message_text("Use the #follow_up_request line.\n") == [])
    for name, character in (("U+0085", "\u0085"), ("U+2028", "\u2028"), ("U+2029", "\u2029")):
        quoting = (f"#follow_up_request pull request {NUMBER}\n"
                   f"1. fix-later: under LC_ALL=C bash prints `$'{character}'` as literal text.\n"
                   "2. fix-later: a second finding.\n")
        [request] = program.parse_follow_up_request_blocks_from_message_text(quoting + "thanks\n")
        check(f"a finding quoting {name} stays one whole finding, and every finding after it is counted",
              request.text == quoting and request.finding_count == 2, repr(request.text))
    [crlf] = program.parse_follow_up_request_blocks_from_message_text(BLOCK.replace("\n", "\r\n"))
    check("a block whose lines end in CRLF is read as with LF", crlf.text == BLOCK, repr(crlf.text))


def test_brief_text():
    [request] = program.parse_follow_up_request_blocks_from_message_text(BLOCK)
    brief = program.build_follow_up_request_forked_subagent_brief(request)
    command = f"python3 {program.PROGRAM} {NUMBER}"
    check("the brief quotes the findings word for word", BLOCK in brief, brief)
    check("the brief names the program once", brief.count(program.PROGRAM) == 1, brief)
    for line in (f'Each "Program:" below means: run {command} followed by the words after it.',
                 'Dispatch one subagent with the Agent tool: subagent_type "fork", isolation "worktree", '
                 'run_in_background true. Give it this whole text unchanged; it skips the lines under "For you, the author".',
                 "When it has ended, do what the lines that end its report say for the agent that dispatched it, if it has such lines, then Program: remove-topic-branches-and-worktrees"):
        check(f"the brief holds: {line}", line in brief, brief)
    check("the brief ends with the subagent's one line, after a blank line, and what to do when a command refuses "
          "or fails",
          brief.endswith("\n\nFor the subagent, in your own worktree: Program: next-step. Do what it prints, then run "
                         "Program: next-step again, until it prints \"Done\".\nIf a command refuses or fails, do what "
                         "it prints."), brief)
    words = len(brief.replace(BLOCK.rstrip("\n"), "").split())
    check("the brief, findings aside, is at most 120 words", words <= 120, str(words))


def test_no_saved_block():
    case = Case()
    try:
        for arguments in (("next-step",), ("start-topic-branch", "topic", "--finding-numbers", "1"), ("open-pull-request", "--handled-finding-numbers", "1"),
                          ("record-finding-leave-out-reason", "1", "--reason", "x"), ("finish-and-print-merge-lane-2-message",)):
            code, out, err = case.run(case.repository, *arguments)
            check(f"{arguments[0]} with no saved block refuses with exit 1, handing the agent the sentence for the user",
                  code == 1 and out == "" and err.startswith(
                      f"REFUSED: No follow-up request from merge-lane-2 is saved for pull request {NUMBER}")
                  and err.endswith("\nIf the message has that line, the hook did not save the block: follow up the "
                                   "message's findings by hand, as CLAUDE.md says, and pass this sentence to the user "
                                   "word for word: \"The follow-up request hook did not save merge-lane-2's findings "
                                   f"for {FOLLOWED_UP}." + SUBAGENT_END), err)
        check("start with no saved block records nothing", case.topic_branches() is None)
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("remove-topic-branches-and-worktrees with nothing recorded removes nothing and exits 0",
              code == 0 and "No topic branch is recorded" in out, out + err)
    finally:
        case.close()


def test_start():
    case = Case()
    try:
        case.save()
        worktree = case.subagent_worktree()
        git(case.repository, "commit", "-q", "--allow-empty", "-m", "newer main")
        git(case.repository, "push", "-q", "origin", "main")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-one", "--finding-numbers", "1")
        check("start exits 0 and says the branch is made and recorded",
              code == 0 and "On topic branch topic-one, made from origin/main and recorded" in out, err)
        check("start switches the worktree to the new branch",
              git(worktree, "branch", "--show-current") == "topic-one")
        check("start fetches origin first, so the branch is made from the newest origin/main",
              git(worktree, "rev-parse", "HEAD") == git(case.origin, "rev-parse", "main"))
        check("start records the branch and the worktree's path",
              case.topic_branches() == [{"branch": "topic-one", "worktree": str(worktree)}],
              str(case.topic_branches()))
        check("start records the findings the branch takes on",
              case.answers() == {"started": {"1": "topic-one"}}, str(case.answers()))
        code, out, err = case.run(worktree, "start-topic-branch", "topic-two", "--finding-numbers", "2,1")
        check("a second topic branch is recorded too, and takes over a finding it names",
              code == 0 and [record["branch"] for record in case.topic_branches()] == ["topic-one", "topic-two"]
              and case.answers() == {"started": {"1": "topic-two", "2": "topic-two"}},
              err + str(case.topic_branches()) + str(case.answers()))
        origin_url = git(worktree, "remote", "get-url", "origin")
        git(worktree, "remote", "set-url", "origin", str(case.root / "missing.git"))
        code, out, err = case.run(worktree, "start-topic-branch", "topic-three", "--finding-numbers", "1")
        check("a fetch that fails is FAILED with exit 2, telling the agent to tell the user, and records no branch",
              code == 2 and err.startswith("FAILED: git fetch origin") and "again once" not in err
              and "start-topic-branch stopped there; what it did before the failure stays done.\n"
                  + fails_line("start-topic-branch") + "git fetch origin in " in err and err.endswith(SUBAGENT_END)
              and [record["branch"] for record in case.topic_branches()] == ["topic-one", "topic-two"], err)
        git(worktree, "remote", "set-url", "origin", origin_url)
        code, out, err = case.run(worktree, "start-topic-branch", "topic-one", "--finding-numbers", "1")
        check("a branch that already exists is FAILED with exit 2, telling the agent to choose another name, "
              "not to run it again",
              code == 2 and "a branch named 'topic-one' already exists" in err
              and "If git says the branch already exists or is not a valid branch name, run python3 "
                  f"{program.PROGRAM} {NUMBER} start-topic-branch <another topic-branch> --finding-numbers "
                  "<n>[,<n>...]\n" in err
              and "again once" not in err
              and err.endswith(fails_line("start-topic-branch", start="Otherwise pass")
                               + f"git switch --no-overwrite-ignore -c topic-one origin/main in {worktree} failed (exit 128: fatal: a branch "
                                 "named 'topic-one' already exists)" + SUBAGENT_END)
              and git(worktree, "branch", "--show-current") == "topic-two"
              and [record["branch"] for record in case.topic_branches()] == ["topic-one", "topic-two"]
              and case.answers() == {"started": {"1": "topic-two", "2": "topic-two"}}, err)
        (worktree / "base.txt").write_text("changed\n")
        (worktree / "untracked.txt").write_text("untracked\n")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-dirty", "--finding-numbers", "1")
        check("start refuses a worktree with uncommitted changes to tracked files with exit 1, naming each, "
              "before making or recording a branch",
              code == 1 and err == f"REFUSED: {worktree} has uncommitted changes to tracked files, so no topic "
                                   "branch was made:\n M base.txt\nCommit or remove them, then run the same "
                                   "start-topic-branch command again.\n"
              and git(worktree, "branch", "--show-current") == "topic-two"
              and [record["branch"] for record in case.topic_branches()] == ["topic-one", "topic-two"]
              and case.answers() == {"started": {"1": "topic-two", "2": "topic-two"}}, err)
        git(worktree, "checkout", "--", "base.txt")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-untracked", "--finding-numbers", "1")
        check("start goes on in a worktree whose only change is an untracked file",
              code == 0 and git(worktree, "branch", "--show-current") == "topic-untracked", err)
        (worktree / "untracked.txt").unlink()
        # An ignored directory at a path main newly tracks: without --no-overwrite-ignore,
        # git switch replaces its file with main's, and the only copy is lost.
        (case.repository / "ignored-here").mkdir()
        (case.repository / "ignored-here" / "notes.txt").write_text("main's copy\n")
        git(case.repository, "add", "ignored-here/notes.txt")
        git(case.repository, "commit", "-q", "-m", "main tracks a file the worktree ignores")
        git(case.repository, "push", "-q", "origin", "main")
        (worktree / "ignored-here").mkdir()
        (worktree / "ignored-here" / ".gitignore").write_text("*\n")
        (worktree / "ignored-here" / "notes.txt").write_text("the only copy\n")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-ignored", "--finding-numbers", "1")
        check("start over an ignored file at a path main tracks is FAILED with exit 2, naming the file, "
              "records no branch, and the file survives",
              code == 2 and err.startswith("FAILED: ") and "ignored-here/notes.txt" in err
              and git(worktree, "branch", "--show-current") == "topic-untracked"
              and len(case.topic_branches()) == 3
              and (worktree / "ignored-here" / "notes.txt").read_text() == "the only copy\n", err)
        shutil.rmtree(worktree / "ignored-here")
        case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "fixed")
        for label, findings, words in (
                ("a finding that does not exist", "3", "so there is no finding 3, and no topic branch was made.\n"),
                ("a finding that already has an answer", "1,2",
                 "Finding 2 of pull request 1964's follow-up request already has an answer, so no topic branch was "
                 "made:\n2. Left out: fixed\nEach finding takes one answer: run the same command again without that "
                 "finding.\n"),
                ("findings that already have an answer", "2,2", "without that finding.\n")):
            code, out, err = case.run(worktree, "start-topic-branch", "topic-four", "--finding-numbers", findings)
            check(f"start refuses {label} with exit 1, before making or recording a branch",
                  code == 1 and words in err and "topic-four" not in git(worktree, "branch")
                  and len(case.topic_branches()) == 3, err)
        case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed too")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-four", "--finding-numbers", "1,2")
        check("start names several answered findings in the plural",
              code == 1 and "without those findings.\n" in err, err)
    finally:
        case.close()


def started(case, branch="topic-one", findings="1"):
    case.save()
    worktree = case.subagent_worktree()
    code, _, err = case.run(worktree, "start-topic-branch", branch, "--finding-numbers", findings)
    assert code == 0, err
    return worktree


def test_open_refusals():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1,x")
        check("open refuses finding numbers it cannot read, naming the pull request number as <number>",
              code == 2 and f"{PROGRAM.name} <number> open-pull-request: error: argument --handled-finding-numbers: "
                            "'1,x' is not finding numbers separated by commas, such as 1,3, so nothing was done.\n"
                            "Run the same command again with arguments in the form the usage above shows.\n" in err, err)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "0")
        check("open refuses finding 0", code == 1 and "so there is no finding 0, and" in err, err)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1,3")
        check("open refuses a finding that does not exist",
              code == 1 and "merge-lane-2 sent 2 findings for pull request 1964, numbered 1 to 2, so there "
                            "is no finding 3, and open-pull-request pushed nothing." in err, err)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("open refuses when the title and description file is missing",
              code == 1 and err == f"REFUSED: {worktree / program.FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME} "
                                   "does not exist, so open-pull-request pushed nothing.\n"
                                   "Write it at the root of your worktree: the pull request's title on the first line, "
                                   "a blank line, then the description.\n"
                                   "Do not commit it: it is never part of the pull request.\n"
                                   "Then run the same open-pull-request command again.\n", err)
        for label, text in (("no blank second line", "Title\nDescription\n#no_defect_fixed\n"),
                            ("no title", "\n\n#no_defect_fixed\n"),
                            ("no description", "Title\n\n")):
            case.write_description(text)
            code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
            check(f"open refuses a title and description file with {label}",
                  code == 1 and "is not the pull request's title on the first line, a blank line, then the "
                                "description, so open-pull-request pushed nothing.\nWrite it in that form.\n"
                                "Do not commit it: it is never part of the pull request.\n"
                                "Then run the same open-pull-request command again.\n" in err, err)
        case.write_description("Title\n\nA description without a defect line.\n")
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("open refuses a description without a defect line",
              code == 1 and "has no line beginning \"#root_cause\", \"#root_cause_not_fixed\" or "
                            "\"#no_defect_fixed\", so open-pull-request pushed nothing" in err
              and "\nAdd a line for each defect the pull request fixes, or one line if it fixes none, starting "
                  "each line with its hashtag:\n" in err
              and "\nIf the root cause stays, or none was found: #root_cause_not_fixed, then the cause, or that "
                  "none was found, and the reason, then, on the same line, #follow_up and the full "
                  "https://github.com/ link of the open issue or pull request that will fix the cause or look "
                  "for it.\n" in err, err)
        # One path sorts before the recorded worktree's and one after, so only an exact match of paths refuses both.
        for name in ("another-worktree", "unrecorded-worktree"):
            unrecorded = case.subagent_worktree(name)
            case.write_description()
            code, out, err = case.run(unrecorded, "open-pull-request", "--handled-finding-numbers", "1")
            check(f"open refuses in a worktree start-topic-branch recorded no branch for ({name})",
                  code == 1 and f"REFUSED: start-topic-branch recorded no topic branch in {unrecorded} for pull "
                                "request 1964's follow-up, so open-pull-request has no branch to push, and pushed "
                                f"nothing.\nRun python3 {program.PROGRAM} {NUMBER} start-topic-branch <topic-branch> "
                                "--finding-numbers <n>[,<n>...] in this worktree" in err, err)
        case.worktree = worktree
        check("no refusal pushed or called gh",
              case.gh_calls() == [] and "topic-one" not in git(case.origin, "branch"), str(case.gh_calls()))
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "already fixed")
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1,2")
        check("open refuses a finding that already has an answer, quoting the answer",
              code == 1 and "Finding 2 of pull request 1964's follow-up request already has an answer, so "
                            "open-pull-request pushed nothing:\n2. Left out: already fixed\nEach finding takes one answer: run "
                            "the same command again without that finding.\n" in err
              and "If that leaves no finding" not in err, err)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "3,4")
        check("open names several findings that do not exist in the plural",
              code == 1 and "so there are no findings 3 and 4, and" in err, err)
        case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "also fixed")
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1,2")
        check("open names several answered findings in the plural",
              code == 1 and "Findings 1 and 2 of pull request 1964's follow-up request already have an answer" in err
              and "without those findings.\nIf that leaves no finding, do not open this branch's pull request: "
                  "other answers already cover what it handles. Go on with the next topic, and leave the branch: "
                  "remove-topic-branches-and-worktrees shows its commits to the author, who decides "
                  "whether to keep them.\n" in err, err)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1,x")
        check("open refuses finding numbers that are not numbers", code == 2 and "such as 1,3" in err, err)
        code, out, err = case.run(worktree, "open-pull-request")
        check("open without --handled-finding-numbers refuses when the branch's findings all have an answer",
              code == 1 and err == "REFUSED: start-topic-branch recorded no finding without an answer for topic branch "
                                   "topic-one of pull request 1964's follow-up, so open-pull-request pushed nothing.\n"
                                   "If the pull request handles findings, run the same command again with "
                                   "--handled-finding-numbers <n>[,<n>...] naming them.\n"
                                   f"Otherwise run python3 {program.PROGRAM} {NUMBER} next-step and do what it prints.\n",
              err)
    finally:
        case.close()


def test_open():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("open exits 0 and says what it opened and what is left",
              code == 0 and f"Opened {LINK} for finding 1 of pull request 1964's follow-up request, and "
                            "recorded it.\nFinding 2 has no answer yet.\n" in out, out + err)
        check("open pushes the branch to origin", git(case.origin, "rev-parse", "topic-one")
              == git(worktree, "rev-parse", "HEAD"))
        check("open sets the branch's upstream", git(worktree, "rev-parse", "--abbrev-ref", "@{upstream}")
              == "origin/topic-one")
        calls = case.gh_calls()
        check("open creates the pull request from the file, its description ending with the follow-up request line",
              calls == ["pr create --draft --base main --head topic-one --title Keep code span padding "
                        "--body Keeps the padding.\n\n#no_defect_fixed\n\n#follow_up_request pull request 1964\n",
                        "mark ready 2001", ISSUE_LIST_CALL],
              str(calls))
        check("open records the link against the finding",
              case.answers() == {"started": {"1": "topic-one"}, "answers": {"1": {"link": LINK, "branch": "topic-one"}}}, str(case.answers()))
        check("open removes the title and description file once the pull request is recorded", not description.exists())
        code, out, err = case.run(worktree, "start-topic-branch", "topic-two", "--finding-numbers", "2")
        case.commit_change("second.txt")
        code, out, err = case.run(worktree, "open-pull-request")
        check("the next topic branch's open cannot take the last pull request's title and description",
              code == 1 and "does not exist, so open-pull-request pushed nothing." in err
              and len(case.gh_pr_create_calls()) == 1, err)
        git(worktree, "switch", "-q", "-c", "unrecorded")
        case.commit_change("unrecorded.txt")
        case.write_description("Title\n\n- **Root cause:** the old label still counts.\n")
        for label, checked_out in (("a branch start-topic-branch did not record", "unrecorded"),
                                   ("a detached HEAD", "no branch")):
            if checked_out == "no branch":
                git(worktree, "switch", "-q", "--detach", "unrecorded")
            commits = git(worktree, "log", "--oneline", "origin/main..HEAD")
            code, out, err = case.run(worktree, "open-pull-request")
            check(f"open refuses {label}, listing HEAD's commits and the recorded topic branches",
                  code == 1 and out == "" and err == f"REFUSED: this worktree has {checked_out} checked out, which "
                  "start-topic-branch did not record for pull request 1964's follow-up, so open-pull-request pushed "
                  "nothing.\nHEAD holds these commits that are not on origin/main:\n"
                  f"{commits}\n"
                  "Switch to the topic branch whose pull request you are opening, one of topic-one and topic-two, "
                  "with git switch <topic-branch>, and run the same open-pull-request command again.\n"
                  and len(commits.splitlines()) == 2 and "unrecorded" not in git(case.origin, "branch")
                  and len(case.gh_pr_create_calls()) == 1, err)
        git(worktree, "switch", "-q", "topic-two")
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_OUTPUT=f"see {OPEN_LINK}\n{LINK}")
        check("open without --handled-finding-numbers handles the findings start-topic-branch recorded for the branch",
              "for finding 2 of pull request 1964's follow-up request" in out
              and case.answers()["answers"]["2"]["branch"] == "topic-two", out + err)
        check("open records the last link gh pr create prints",
              case.answers()["answers"]["2"]["link"] == LINK, str(case.answers()))
        check("open of the last finding says every finding has an answer",
              code == 0 and f"Every finding has an answer: run python3 {program.PROGRAM} {NUMBER} finish-and-print-merge-lane-2-message" in out, out + err)
        check("open accepts the merge gate's old defect label, and pushes the checked-out topic branch",
              git(case.origin, "rev-parse", "topic-two") == git(worktree, "rev-parse", "topic-two")
              and "unrecorded" not in git(case.origin, "branch")
              and case.gh_pr_create_calls()[-1].startswith("pr create --draft --base main --head topic-two "),
              str(case.gh_calls()))
    finally:
        case.close()


def test_build_pull_request_description_ending_with_follow_up_request_line():
    holding = "Answers it.\n\n#follow_up_request pull request 1964 \n#no_defect_fixed\n"
    check("a description already holding the follow-up request line on a line of its own is kept as written",
          program.build_pull_request_description_ending_with_follow_up_request_line(holding, 1964) == holding)
    closed = "Answers it.\n\n#follow_up_request# pull request 1964\n#no_defect_fixed#\n"
    check("a description already holding the follow-up request line with the hashtag's closing # is kept as written",
          program.build_pull_request_description_ending_with_follow_up_request_line(closed, 1964) == closed)
    naming_inline = "From merge-lane-2's `#follow_up_request pull request 1964`.\n\n#no_defect_fixed"
    check("a description naming the request only inside a sentence gets the line at its end",
          program.build_pull_request_description_ending_with_follow_up_request_line(naming_inline, 1964)
          == naming_inline + "\n\n#follow_up_request pull request 1964\n")
    other = "Answers it.\n\n#follow_up_request pull request 1963\n#no_defect_fixed\n"
    check("a description holding another pull request's follow-up request line gets this one's at its end",
          program.build_pull_request_description_ending_with_follow_up_request_line(other, 1964)
          == other + "\n#follow_up_request pull request 1964\n")


def test_new_shared_names_wait_for_the_dispatching_agent():
    case = Case()
    try:
        worktree = started(case, findings="1,2")
        case.commit_change("new-tool.txt")
        description = case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", confirmed=False)
        check("open refuses a file no agent has checked with exit 1, naming it, the subagent's report heading and the "
              "command to run once it is checked, leaves out the topic branch's name, and pushes and opens nothing",
              code == 1 and "REFUSED: open-pull-request pushed nothing, because" in err
              and "  new-tool.txt (file-path)\n" in err and "(branch)" not in err
              and f"the heading `{HEADING}`" in err
              and "Make each rename in a commit on the topic branch. Then run: "
                  f"the same open-pull-request command again, with {CONFIRMED} added\n" in err
              and "rename-topic-branch" not in err
              and "topic-one" not in git(case.origin, "branch", "--list") and case.gh_pr_create_calls() == []
              and description.exists(), err)
        code, out, err = case.run(worktree, "rename-topic-branch", "topic-renamed")
        check("there is no rename-topic-branch subcommand", code == 2 and "invalid choice" in err, err)
        git(worktree, "update-ref", "-d", "refs/remotes/origin/main")
        code, out, err = case.run(worktree, "open-pull-request", confirmed=False)
        check("open fails with exit 2 when git cannot list the new shared names, and pushes nothing",
              code == 2 and "FAILED: the new shared names of the topic branch could not be listed, so "
                            "open-pull-request pushed nothing: git rev-parse exited 128" in err
              and "topic-one" not in git(case.origin, "branch", "--list") and case.gh_pr_create_calls() == [], err)
        git(worktree, "fetch", "-q", "origin")
        (worktree / "broken.py").write_text("def incomplete(")
        git(worktree, "add", "broken.py")
        git(worktree, "commit", "-q", "-m", "a Python file that does not parse")
        code, out, err = case.run(worktree, "open-pull-request", confirmed=False)
        check("open fails with exit 2, naming a file that could not be searched for new shared names, and pushes nothing",
              code == 2 and "FAILED: the new shared names of the topic branch could not be listed, so "
                            "open-pull-request pushed nothing: Could not search broken.py:" in err
              and "Traceback" not in err
              and "topic-one" not in git(case.origin, "branch", "--list") and case.gh_pr_create_calls() == [], err)
        git(worktree, "reset", "-q", "--hard", "origin/main")
        (worktree / "base.txt").write_text("changed\n")
        git(worktree, "commit", "-q", "-am", "change a file main has")
        code, out, err = case.run(worktree, "open-pull-request", confirmed=False)
        check("open goes on without the flag when the topic branch adds no new shared name, though origin has no "
              "branch of its name",
              code == 0 and f"Opened {LINK} for findings 1 and 2" in out, out + err)
    finally:
        case.close()


def test_open_pushes_the_checked_out_recorded_branch_not_the_last():
    case = Case()
    try:
        worktree = started(case, "topic-one", "1")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-two", "--finding-numbers", "2")
        assert code == 0, err
        git(worktree, "switch", "-q", "topic-one")
        case.commit_change()
        case.write_description()
        code, out, err = case.run(worktree, "open-pull-request")
        check("open pushes the checked-out recorded topic branch, not the last one recorded",
              code == 0 and git(case.origin, "for-each-ref", "--format=%(objectname)", "refs/heads/topic-one")
              == git(worktree, "rev-parse", "topic-one") and "topic-two" not in git(case.origin, "branch")
              and case.gh_pr_create_calls()[-1].startswith("pr create --draft --base main --head topic-one "),
              out + err)
        check("open by default handles the findings recorded for the checked-out branch",
              "for finding 1 of pull request 1964's follow-up request" in out
              and case.answers()["answers"] == {"1": {"link": LINK, "branch": "topic-one"}}, str(case.answers()))
    finally:
        case.close()


def test_open_failures():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        hook = case.repository / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/bin/sh\necho 'pre-push: suite x fails' >&2\nexit 1\n")
        hook.chmod(0o755)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("a refused push is FAILED with exit 2, git's output and what to do after the hook refuses",
              code == 2 and err.startswith("FAILED: git push -u origin topic-one exited 1, so no pull request was opened. git's "
                                         "output:\npre-push: suite x fails")
              and "If git's output shows the pre-push hook refusing the push, do what it says, commit "
                  "the fix, and run the same open-pull-request command again." in err
              and err.endswith("the fix, and run the same open-pull-request command again.\n"
                               "Otherwise pass this sentence to the user word for word: \"git push of topic-one "
                               f"fails, so the follow-up of {FOLLOWED_UP} is stopped until it works." + SUBAGENT_END)
              and "again once" not in err, err)
        check("a refused push calls gh only for the title of the sentence for the user, records nothing and keeps "
              "the file",
              case.gh_calls() == [f"pr view {NUMBER} --repo nedsnodes/nedsnodes --json title --jq .title"]
              and "answers" not in case.answers() and description.exists(), str(case.gh_calls()))
        hook.write_text("#!/bin/sh\nsleep 5\n")
        original_time_limit = program.push_time_limit_seconds
        program.push_time_limit_seconds = lambda environment: 0.5
        try:
            with case.in_process(worktree):
                program.open_pull_request(NUMBER, [1], confirm_dispatching_agent_checked_new_shared_names=True)
        except program.StepFailed as error:
            check("a push that does not finish in time is a StepFailed with the usual instructions",
                  str(error) == "git push -u origin topic-one failed (did not finish within 0.5 s), so no pull request was opened."
                  and error.instructions is None, repr(error.instructions))
        else:
            check("a push that does not finish in time is a StepFailed with the usual instructions", False)
        finally:
            program.push_time_limit_seconds = original_time_limit
        original_run_git = program.git_output.run_git

        def push_times_out(directory, arguments, **options):
            if arguments[0] == "push":
                pushes.append(options["timeout_seconds"])
                raise program.git_output.GitCommandFailed(
                    arguments, directory, None, f"did not finish within {options['timeout_seconds']} s")
            return original_run_git(directory, arguments, **options)
        pushes = []
        program.git_output.run_git = push_times_out
        try:
            with case.in_process(worktree, **{program.pre_push_conflict_check.TIME_BUDGET_ENVIRONMENT_VARIABLE: "7.5"}), \
                    contextlib.redirect_stderr(io.StringIO()) as stderr:
                code = program.main([str(NUMBER), "open-pull-request", "--handled-finding-numbers", "1", CONFIRMED])
        finally:
            program.git_output.run_git = original_run_git
        check("a push that times out is given the conflict check's budget from the environment plus 120 s, rounded up to whole "
              "seconds, and hands the agent the sentence for the user, not a run again",
              code == 2 and pushes == [128] and stderr.getvalue() ==
              "FAILED: git push -u origin topic-one failed (did not finish within 128 s), so no pull request was opened.\n"
              "open-pull-request stopped there; what it did before the failure stays done.\n"
              + fails_line("open-pull-request") + "git push -u origin topic-one failed (did not finish within 128 s), so "
              "no pull request was opened." + SUBAGENT_END,
              f"{code} {pushes} {stderr.getvalue()!r}")

        def push_cannot_start(directory, arguments, **options):
            if arguments[0] == "push":
                raise program.git_output.GitCommandFailed(arguments, directory, None, "could not start git: injected")
            return original_run_git(directory, arguments, **options)
        program.git_output.run_git = push_cannot_start
        try:
            with case.in_process(worktree):
                program.open_pull_request(NUMBER, [1], confirm_dispatching_agent_checked_new_shared_names=True)
        except program.StepFailed as error:
            check("a push that cannot start is a StepFailed with the usual instructions",
                  "could not start git: injected" in str(error) and error.instructions is None, str(error))
        else:
            check("a push that cannot start is a StepFailed with the usual instructions", False)
        finally:
            program.git_output.run_git = original_run_git
        hook.unlink()

        def run_counting_pr_creates(**environment):
            before = len(case.gh_pr_create_calls())
            code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1", **environment)
            return code, out, err, len(case.gh_pr_create_calls()) - before
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_FAILS="1")
        check("gh pr create that fails on both tries is FAILED with exit 2, naming both failures and the call without "
              "its description, recording nothing",
              code == 2 and creates == 2
              and "FAILED: both tries of gh pr create failed: gh pr create exited 1: GraphQL: something went wrong; "
                  "then gh pr create exited 1: GraphQL: something went wrong\n" in err
              and "again once" not in err and fails_line("open-pull-request") in err and err.endswith(SUBAGENT_END)
              and "answers" not in case.answers() and description.exists(), err)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_OUTPUT="no link here")
        check("gh pr create that prints no link, when gh pr list finds no pull request either, is FAILED with exit 2, "
              "handing the agent the sentence for the user, with no gh pr create run again",
              code == 2 and creates == 1
              and case.gh_calls()[-1] == "pr list --head topic-one --json url --jq .[].url"
              and err == "FAILED: gh pr create exited 0 but printed no pull request link: 'Creating pull "
                         "request\\nno link here', and gh pr list --head topic-one printed 0 pull request links, not "
                         "one: ''\n"
                         "open-pull-request stopped there; what it did before the failure stays done.\n"
                         "Pass this sentence to the user word for word: \"open-pull-request could not record the pull "
                         f"request of branch topic-one, so the follow-up of {FOLLOWED_UP} is stopped until it is "
                         "recorded." + SUBAGENT_END
              and "answers" not in case.answers(), err)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_OUTPUT="no link here",
                                                          FAKE_GH_LIST_OUTPUT=f"{LINK}\n{OPEN_LINK}\n")
        check("gh pr create that prints no link, when gh pr list finds two pull requests, is FAILED, naming both",
              code == 2 and f"printed 2 pull request links, not one: '{LINK}\\n{OPEN_LINK}'\n" in err
              and "open-pull-request could not record the pull request of branch topic-one" in err
              and "answers" not in case.answers(), err)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_OUTPUT="no link here", FAKE_GH_LIST_FAILS="1")
        check("gh pr create that prints no link, when gh pr list fails, is FAILED, naming gh pr list's failure",
              code == 2 and "printed no pull request link: 'Creating pull request\\nno link here', and gh pr list "
                            "exited 1: HTTP 502: list\n" in err
              and "open-pull-request could not record the pull request of branch topic-one" in err
              and "answers" not in case.answers(), err)
        code, out, err, creates = run_counting_pr_creates(
            FAKE_GH_CREATE_ERROR="a pull request for branch \"topic-one\" into branch \"main\" already exists:")
        check("gh pr create that says a pull request already exists but names none is FAILED after two tries, "
              "handing the agent the sentence for the user",
              code == 2 and creates == 2 and "FAILED: both tries of gh pr create failed: gh pr create exited 1: a pull "
                                             "request for branch" in err
              and "again once" not in err and fails_line("open-pull-request") in err and err.endswith(SUBAGENT_END)
              and "answers" not in case.answers(), err)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_ERROR=f"HTTP 502: bad gateway {OPEN_LINK}")
        check("gh pr create that fails naming a link, without saying a pull request is open, is FAILED",
              code == 2 and creates == 2 and "FAILED: both tries of gh pr create failed: gh pr create exited 1: HTTP 502" in err
              and "answers" not in case.answers(), err)
        for signal_number in ("9", "1"):
            code, out, err, creates = run_counting_pr_creates(FAKE_GH_KILLED=signal_number)
            check(f"a gh killed by signal {signal_number} is FAILED with exit 2 after two tries, its sentence for the "
                  "user naming the pull request by its link alone when gh gives no title, recording nothing",
                  code == 2 and creates == 2
                  and f"gh pr create was killed by signal {signal_number}: it printed no error text\n" in err
                  and "again once" not in err
                  and fails_line("open-pull-request", FOLLOWED_UP_LINK_ALONE) in err and err.endswith(SUBAGENT_END)
                  and "answers" not in case.answers(), err)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_FAILS_SILENTLY="1", FAKE_GH_VIEW_FAILS="1")
        check("a gh that exits nonzero without error text is FAILED, saying it printed none, and a title gh pr view "
              "cannot give leaves the link alone",
              code == 2 and "then gh pr create exited 1: it printed no error text\n" in err
              and case.gh_calls()[-1] == f"pr view {NUMBER} --repo nedsnodes/nedsnodes --json title --jq .title"
              and fails_line("open-pull-request", FOLLOWED_UP_LINK_ALONE) in err, err)
        git_only = case.root / "git-only"
        git_only.mkdir()
        (git_only / "git").symlink_to(shutil.which("git"))
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1", PATH=str(git_only))
        check("a gh that cannot start is FAILED with exit 2 after one try, its sentence naming the pull request by "
              "its link alone",
              code == 2 and err.startswith("FAILED: could not start gh") and "both tries" not in err
              and "again once" not in err
              and fails_line("open-pull-request", FOLLOWED_UP_LINK_ALONE) + "could not start gh" in err
              and err.endswith(SUBAGENT_END), err)
        (case.bin / "gh").write_text("#!/bin/sh\nexec sleep 3600\n")
        original_timeout = program.GH_TIMEOUT_SECONDS
        program.GH_TIMEOUT_SECONDS = 0.5
        saved_path = os.environ["PATH"]
        os.environ["PATH"] = case.environment["PATH"]
        try:
            program.gh(["pr", "list"])
        except program.StepFailed as error:
            check("a gh that does not finish in time is a StepFailed with the usual instructions",
                  "did not finish within 0.5 s" in str(error) and error.instructions is None, str(error))
        else:
            check("a gh that does not finish in time is a StepFailed with the usual instructions", False)
        finally:
            os.environ["PATH"] = saved_path
            program.GH_TIMEOUT_SECONDS = original_timeout
        (case.bin / "gh").write_text(FAKE_GH)
        code, out, err, creates = run_counting_pr_creates(FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        check("gh pr create that refuses a second pull request records the one already open, with no second try",
              code == 0 and creates == 1
              and out.startswith(ready_program_printed("2002") + f"Found already open {OPEN_LINK} for finding 1 of pull request 1964's follow-up request, and recorded it.\n")
              and case.answers() == {"started": {"1": "topic-one"}, "answers": {"1": {"link": OPEN_LINK, "branch": "topic-one"}}}, out + err)
    finally:
        case.close()


def test_open_gh_pr_create_second_try_and_gh_pr_list():
    def ready_case():
        case = Case()
        worktree = started(case)
        case.commit_change()
        case.write_description()
        return case, worktree

    case, worktree = ready_case()
    try:
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_FAILS_FIRST=str(case.root / "failed-once"))
        check("gh pr create that fails once and passes on the second try is recorded, with a notice naming the first "
              "failure",
              code == 0 and len(case.gh_pr_create_calls()) == 2
              and out.startswith("Notice: gh pr create failed once (gh pr create exited 1: GraphQL: first try failed) "
                                 f"and passed on the second try.\n{ready_program_printed()}Opened {LINK} for finding 1 of pull request 1964's "
                                 "follow-up request, and recorded it.\n")
              and case.answers()["answers"] == {"1": {"link": LINK, "branch": "topic-one"}}, out + err)
    finally:
        case.close()
    case, worktree = ready_case()
    try:
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_FAILS_FIRST=str(case.root / "failed-once"),
                                  FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        check("a second try of gh pr create that finds the pull request already open records it, with the notice",
              code == 0 and len(case.gh_pr_create_calls()) == 2
              and out.startswith("Notice: gh pr create failed once (gh pr create exited 1: GraphQL: first try failed) "
                                 f"and passed on the second try.\n{ready_program_printed('2002')}Found already open {OPEN_LINK} for finding 1")
              and case.answers()["answers"] == {"1": {"link": OPEN_LINK, "branch": "topic-one"}}, out + err)
    finally:
        case.close()
    case, worktree = ready_case()
    real_gh = program.gh
    pr_creates = []

    def gh_where_the_first_pr_create_hangs(arguments, timeout_seconds=None):
        # Only the call meant to time out gets the short time limit, and it never finishes, so neither call's outcome
        # depends on how loaded the machine is.
        if arguments[:2] != ["pr", "create"]:
            return real_gh(arguments, timeout_seconds)
        pr_creates.append(arguments)
        if len(pr_creates) > 1:
            return real_gh(arguments, timeout_seconds)
        os.environ["FAKE_GH_HANGS"] = "1"
        try:
            return real_gh(arguments, 0.5)
        finally:
            del os.environ["FAKE_GH_HANGS"]

    program.gh = gh_where_the_first_pr_create_hangs
    try:
        with case.in_process(worktree), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            program.open_pull_request(NUMBER, None, confirm_dispatching_agent_checked_new_shared_names=True)
        check("gh pr create that does not finish in time once and passes on the second try is recorded, with the notice",
              len(pr_creates) == 2
              and out.getvalue().startswith("Notice: gh pr create failed once (gh pr create did not finish within "
                                            "0.5 s) and passed on the second try.\n" + ready_program_printed() + "Opened ")
              and case.answers()["answers"]["1"]["link"] == LINK, out.getvalue())
    finally:
        program.gh = real_gh
        case.close()
    case, worktree = ready_case()
    try:
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_OUTPUT="no link here",
                                  FAKE_GH_LIST_OUTPUT=OPEN_LINK + "\n")
        check("gh pr create that exits 0 without a link records the one link gh pr list finds, with a notice",
              code == 0 and len(case.gh_pr_create_calls()) == 1
              and case.gh_calls()[-3:] == ["pr list --head topic-one --json url --jq .[].url", "mark ready 2002",
                                           ISSUE_LIST_CALL]
              and out.startswith("Notice: gh pr create exited 0 but printed no pull request link; gh pr list --head "
                                 f"topic-one found {OPEN_LINK}.\n{ready_program_printed('2002')}Opened {OPEN_LINK} for finding 1")
              and case.answers()["answers"] == {"1": {"link": OPEN_LINK, "branch": "topic-one"}}, out + err)
    finally:
        case.close()


def test_open_finds_pull_request_already_open():
    body = "Keeps the padding.\n\n#no_defect_fixed\n\n#follow_up_request pull request 1964\n"
    edit = f"pr edit {OPEN_LINK} --title Keep code span padding --body {body}"
    mark_ready = "mark ready 2002"
    recorded = {"1": {"link": OPEN_LINK, "branch": "topic-one"}}

    def run_after_create(case, worktree, **environment):
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_ERROR=ALREADY_OPEN, **environment)
        # Left out: gh pr create, the title lookup a failure's sentence for the user makes, and the list of the
        # branch's pull requests a run with recorded text makes.
        calls = [call for call in case.gh_calls()[before:]
                 if not call.startswith(("pr create ", f"pr view {NUMBER} ", "pr list "))]
        return code, out, err, calls

    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        code, out, err, calls = run_after_create(case, worktree)
        check("a pull request found already open, as the turn-end hook opens one, gets the built title and description, "
              "then the ready-for-review program runs on it, then it is recorded and the file removed",
              code == 0 and calls == [edit, mark_ready, ISSUE_LIST_CALL]
              and out.startswith(ready_program_printed("2002") + f"Found already open {OPEN_LINK} for finding 1")
              and case.answers()["answers"] == recorded and not description.exists(), f"{calls}\n{out}{err}")
    finally:
        case.close()

    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        code, out, err, calls = run_after_create(case, worktree, FAKE_GH_EDIT_FAILS="1")
        check("a pull request found already open where gh pr edit fails is FAILED with exit 2, naming the failure, "
              "running no ready-for-review program, keeping the title and description file and recording no link",
              code == 2 and calls == [edit]
              and err.startswith(f"FAILED: gh pr create found pull request {OPEN_LINK} already open, and giving it "
                                 f"the title and description in {description} failed: gh pr edit exited 1: HTTP 502: "
                                 "edit; the file is kept and no link was recorded\n")
              and "If GitHub or the network failed, run the same open-pull-request command again once.\n" in err
              and fails_line("open-pull-request", start="If neither holds, or the command run again fails the same way, pass")
              in err and err.endswith(SUBAGENT_END)
              and description.exists() and "answers" not in case.answers(), f"{calls}\n{out}{err}")
        code, out, err, calls = run_after_create(case, worktree)
        check("after gh pr edit fails, the same open-pull-request command run again sets the title and description, "
              "runs the ready-for-review program and records it",
              code == 0 and calls == [edit, mark_ready, ISSUE_LIST_CALL] and case.answers()["answers"] == recorded
              and not description.exists(), f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_open_records_nothing_when_the_ready_for_review_program_refuses():
    for label, environment, opened_link, mark_ready in (
            ("a pull request it opened", {}, LINK, "mark ready 2001"),
            ("a pull request found already open", {"FAKE_GH_CREATE_ERROR": ALREADY_OPEN}, OPEN_LINK,
             "mark ready 2002")):
        case = Case()
        try:
            worktree = started(case)
            case.commit_change()
            description = case.write_description()
            code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_REFUSES="1", **environment)
            check(f"when the ready-for-review program refuses {label}, open-pull-request is FAILED with exit 2, "
                  "quoting its output, keeping the title and description file and recording no link",
                  code == 2 and case.gh_calls()[-1] == mark_ready
                  and err.startswith(f"FAILED: {program.PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH} {mark_ready.split()[-1]} "
                                     f"exited 1, so it did not confirm that pull request {opened_link} is ready for "
                                     f"review. {description} is kept and no link was recorded. Its output, which says what it changed:\n"
                                     "pull request ready for review: REFUSED: suite x failed\n")
                  and "committing the fix on topic-one. If the fix alters what the pull request does, correct its "
                      f"title and description with gh pr edit {opened_link} --title <title> --body-file <file>, "
                      "keeping the description's last line" in err
                  and "Then, with topic-one checked out, run the same open-pull-request command again" in err
                  and description.exists() and "answers" not in case.answers(), out + err)
            code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
            check(f"after the ready-for-review program refused {label}, the same command run again finds the pull "
                  "request open, runs the program again and records the link",
                  code == 0 and case.gh_calls()[-2:] == ["mark ready 2002", ISSUE_LIST_CALL]
                  and case.answers()["answers"] == {"1": {"link": OPEN_LINK, "branch": "topic-one"}}
                  and not description.exists(), out + err)
        finally:
            case.close()


def test_open_keeps_what_another_subcommand_wrote_while_the_ready_for_review_program_ran():
    def run_program(*arguments):
        return " ".join(shlex.quote(str(word)) for word in (sys.executable, PROGRAM, NUMBER, *arguments))

    leave_out_finding_1 = run_program("record-finding-leave-out-reason", "1", "--reason", "no longer holds")
    leave_out_finding_2 = run_program("record-finding-leave-out-reason", "2", "--reason", "no longer holds")
    left_out = {"reason": "no longer holds"}
    recorded = {"link": LINK, "branch": "topic-one"}
    kept = (f"Opened {LINK}, but finding 1 of pull request 1964's follow-up request got another answer while "
            "open-pull-request ran, so that answer was kept and the link was not recorded:\n"
            "1. Left out: no longer holds\n"
            "If the pull request does not handle a finding listed here, leave that finding as it is.\n"
            f"If it does handle one, add \" (handled after that answer by {LINK})\" at the end of that finding's line in "
            "the message finish-and-print-merge-lane-2-message prints, before you send it.\n")
    for label, findings, meanwhile, expected_code, expected_answers, expected_out in (
            ("an answer to another finding is kept", "1", leave_out_finding_2, 0, {"1": recorded, "2": left_out},
             ready_program_printed()
             + f"Opened {LINK} for finding 1 of pull request 1964's follow-up request, and recorded it.\n"
             "Every finding has an answer: run "
             f"{program.command(NUMBER, 'finish-and-print-merge-lane-2-message')}\n"),
            ("another answer to the only finding it handles is kept and reported", "1", leave_out_finding_1, 1,
             {"1": left_out}, ready_program_printed() + kept + "Finding 2 has no answer yet.\n"),
            ("another answer to one of the findings it handles is kept and reported, and the other gets the link",
             "1,2", leave_out_finding_1, 1, {"1": left_out, "2": recorded},
             ready_program_printed()
             + f"Opened {LINK} for finding 2 of pull request 1964's follow-up request, and recorded it.\n" + kept
             + "Every finding has an answer: run "
             f"{program.command(NUMBER, 'finish-and-print-merge-lane-2-message')}\n")):
        case = Case()
        try:
            worktree = started(case, findings=findings)
            case.commit_change()
            description = case.write_description()
            code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_RUNS=meanwhile)
            check(f"while the ready-for-review program runs, {label}",
                  code == expected_code and out == expected_out and err == ""
                  and case.answers()["answers"] == expected_answers and not description.exists(), out + err)
        finally:
            case.close()

    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        code, out, err = case.run(
            worktree, "open-pull-request",
            FAKE_MARK_READY_RUNS=run_program("start-topic-branch", "topic-two", "--finding-numbers", "2")
            + f" && printf 'Next title' > {shlex.quote(str(description))}")
        check("while the ready-for-review program runs, a topic branch started and a new title and description file "
              "are kept, and the file is reported",
              code == 0 and case.answers() == {"started": {"1": "topic-one", "2": "topic-two"},
                                               "answers": {"1": recorded}}
              and description.read_text() == "Next title"
              and f"{description} changed while open-pull-request ran, so it was left in place; {LINK} has the title "
                  "and description the file held when open-pull-request started.\n"
                  "If it now holds the next topic branch's title and description, leave it.\n"
                  f"If it holds a correction for {LINK}: first add the line \"#follow_up_request pull request 1964\" "
                  f"at the file's end when it lacks it, then run gh pr edit {LINK} with the file's first line as --title "
                  "and the text below its first blank line as --body, and once that succeeds remove the file.\n"
              in out, out + err)
    finally:
        case.close()


def test_open_when_the_ready_for_review_program_cannot_start_or_is_killed():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_KILLED="9")
        check("a ready-for-review program killed by a signal before it prints is FAILED with exit 2, saying it printed "
              "nothing, keeping the title and description file and recording no link",
              code == 2 and err.startswith(
                  f"FAILED: {READY_PROGRAM_PATH} 2001 exited -9, so it did not confirm that pull request {LINK} is ready "
                  f"for review. {description} is kept and no link was recorded. It printed nothing.\n")
              and "Run the same open-pull-request command again once, with topic-one checked out.\n"
                  "If it prints nothing that time too, tell the user" in err
              and "Do what that output says" not in err
              and description.exists() and "answers" not in case.answers(), out + err)
        original_executable = sys.executable
        failed = None
        with case.in_process(worktree):
            sys.executable = str(case.root / "missing-python")
            try:
                program.mark_ready_for_review_after_its_test_suites_pass(NUMBER, "topic-one", str(worktree), LINK, description)
            except program.StepFailed as failure:
                failed = failure
            finally:
                sys.executable = original_executable
        check("a ready-for-review program that cannot start is FAILED, naming the error and that the command can run again",
              failed is not None and str(failed).startswith(
                  f"{READY_PROGRAM_PATH} could not start for pull request {LINK}: [Errno 2]")
              and str(failed).endswith(f"{description} is kept and no link was recorded")
              and failed.instructions.startswith("If the error is one you can fix, fix it, then run the same "
                                                 "open-pull-request command again, which finds the pull request open ")
              and fails_line("open-pull-request", start="If you cannot fix it, or the command run again fails the same "
                             "way, pass") in failed.instructions, f"{failed}\n{failed and failed.instructions}")
    finally:
        case.close()


def test_open_records_nothing_when_a_new_follow_up_request_was_saved_meanwhile():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        saved = case.states() / program.SAVED_FINDINGS_FILE_NAME_FORMAT.format(number=NUMBER)
        new_block = f"#follow_up_request pull request {NUMBER}\n1. another finding.\n2. a second.\n"
        answers_file = case.states() / program.FINDING_ANSWERS_FILE_NAME_FORMAT.format(number=NUMBER)
        meanwhile = f"rm {shlex.quote(str(answers_file))} && printf %s {shlex.quote(new_block)} > {shlex.quote(str(saved))}"
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_RUNS=meanwhile)
        check("a new follow-up request saved while the ready-for-review program runs is REFUSED with exit 1, naming the "
              "pull request, recording no link and keeping the title and description file",
              code == 1 and err.startswith(
                  f"REFUSED: Opened {LINK}, but a new follow-up request for pull request 1964 was saved while "
                  "open-pull-request ran, so the link was not recorded: the numbers of finding 1, which open-pull-request "
                  f"was run for, may name other findings now. {description} is kept.\n")
              and f"Read the new request's findings in {saved}.\n" in err
              and f"If {LINK} has merged, was closed without merging or handles none of them, remove {description}, "
                  "unless it now holds the next topic branch's title and description.\n" in err
              and f"If {LINK} handles none of them, or was closed without merging, leave {LINK} as it is.\n" in err
              and f'record-finding-leave-out-reason <n> --reason "Handled by {LINK}, which merged before its link could '
                  'be recorded"\n' in err
              and description.exists() and case.answers() is None, out + err)
        [command] = [line.partition(": ")[2] for line in err.splitlines() if "is still open, run this" in line]
        _, program_path, number, *arguments = shlex.split(command.replace("<n>[,<n>...]", "2"))
        code, out, err = case.run(worktree, *arguments, confirmed=False, FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        check("the command that refusal prints, run as printed, records the pull request's link for the new request's "
              "finding", (program_path, number) == (program.PROGRAM, str(NUMBER)) and code == 0 and case.answers()["answers"] == {"2": {"link": OPEN_LINK, "branch": "topic-one"}}
              and not description.exists(), out + err)
    finally:
        case.close()


def test_start_refuses_before_the_switch():
    case = Case()
    try:
        worktree = started(case)
        topic_branches_file = case.states() / program.TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT.format(number=NUMBER)
        topic_branches_text = topic_branches_file.read_text()
        topic_branches_file.write_text("{")
        code, out, err = case.run(worktree, "start-topic-branch", "topic-two", "--finding-numbers", "2")
        check("a topic-branches file that cannot be read is FAILED with exit 2 before any branch is made",
              code == 2 and err.startswith(f"FAILED: could not read {topic_branches_file}")
              and git(worktree, "branch", "--show-current") == "topic-one"
              and "topic-two" not in git(worktree, "branch"), out + err)
        topic_branches_file.write_text(topic_branches_text)
        original_run_git = program.git_output.run_git

        def another_subcommand_answers_finding_2_during_the_fetch(directory, arguments, **options):
            if arguments[0] == "fetch":
                case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "no longer holds")
            return original_run_git(directory, arguments, **options)
        program.git_output.run_git = another_subcommand_answers_finding_2_during_the_fetch
        refused = None
        try:
            with case.in_process(worktree):
                program.start_topic_branch(NUMBER, "topic-two", [2])
        except program.Refused as refusal:
            refused = refusal
        finally:
            program.git_output.run_git = original_run_git
        check("a finding another subcommand answers during the fetch is refused, and no branch is made for it",
              "Finding 2 of pull request 1964's follow-up request already has an answer" in str(refused)
              and "topic-two" not in git(worktree, "branch"), str(refused))
    finally:
        case.close()


def test_start_keeps_what_another_subcommand_wrote_during_the_switch():
    case = Case()
    try:
        worktree = started(case)
        other = case.subagent_worktree("other-worktree")
        original_run_git = program.git_output.run_git
        meanwhile = []

        def other_subcommands_run_during_the_switch(directory, arguments, **options):
            if arguments[0] == "switch":
                meanwhile.append(case.run(other, "start-topic-branch", "topic-three", "--finding-numbers", "2"))
                meanwhile.append(case.run(other, "record-finding-leave-out-reason", "1", "--reason", "no longer holds"))
            return original_run_git(directory, arguments, **options)
        program.git_output.run_git = other_subcommands_run_during_the_switch
        try:
            with case.in_process(worktree), contextlib.redirect_stdout(io.StringIO()) as output:
                program.start_topic_branch(NUMBER, "topic-two", [2])
        finally:
            program.git_output.run_git = original_run_git
        check("the subcommands run during the switch exit 0", [code for code, _, _ in meanwhile] == [0, 0], str(meanwhile))
        check("start keeps the answer and the branch another subcommand recorded during its switch, and records its own",
              "On topic branch topic-two" in output.getvalue()
              and case.answers() == {"started": {"1": "topic-one", "2": "topic-two"},
                                     "answers": {"1": {"reason": "no longer holds"}}}
              and case.topic_branches() == [{"branch": "topic-one", "worktree": str(worktree)},
                                            {"branch": "topic-three", "worktree": str(other)},
                                            {"branch": "topic-two", "worktree": str(worktree)}],
              f"{output.getvalue()}{case.answers()} {case.topic_branches()}")
    finally:
        case.close()


def test_push_time_limit_is_the_pre_push_conflict_check_budget_plus_120_seconds():
    file_name = "git-client-side-hooks-pre-push-conflict-check.py"
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_") + "_for_test", PROGRAM.with_name(file_name))
    conflict_check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conflict_check)
    for environment in ({}, {conflict_check.TIME_BUDGET_ENVIRONMENT_VARIABLE: "7.5"}):
        expected = math.ceil(conflict_check.time_budget_seconds(environment) + 120)
        check(f"the push time limit is the pre-push conflict check's budget plus 120 s, rounded up, environment {environment}",
              program.push_time_limit_seconds(environment) == expected
              and isinstance(program.push_time_limit_seconds(environment), int),
              f"{program.push_time_limit_seconds(environment)} != {expected}")


def test_open_run_again_gives_the_pull_request_no_other_text_than_it_was_given():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        path = case.states() / program.FINDING_ANSWERS_FILE_NAME_FORMAT.format(number=NUMBER)
        kept = path.read_text()
        change = (f"printf 'Next title\\n\\nNext description\\n#no_defect_fixed\\n' > {shlex.quote(str(description))}; "
                  f": > {shlex.quote(str(path))}")
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_RUNS=change)
        check("a record that fails after the title and description file was rewritten is FAILED with exit 2",
              code == 2 and f"FAILED: Opened {LINK}, but its link was not recorded" in err, out + err)
        path.write_text(kept)
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        calls = case.gh_calls()[before:]
        check("the same command run again, with the file now holding the next topic branch's text, edits nothing, "
              "creates with the text the pull request was given, records the link and keeps the file",
              code == 0 and not [call for call in calls if call.startswith("pr edit ")]
              and all("Next title" not in call for call in calls)
              and case.answers()["answers"] == {"1": {"link": OPEN_LINK, "branch": "topic-one"}}
              and description.read_text() == "Next title\n\nNext description\n#no_defect_fixed\n"
              and f"{description} does not hold {OPEN_LINK}'s title and description, so it was left in place; "
                  f"{OPEN_LINK} keeps the title and description an earlier open-pull-request run of this branch gave it"
                  in out,
              f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_open_names_the_opened_link_when_the_title_and_description_file_cannot_be_read_after_a_record_failed():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        path = case.states() / program.FINDING_ANSWERS_FILE_NAME_FORMAT.format(number=NUMBER)
        change = (f"rm {shlex.quote(str(description))} && mkdir {shlex.quote(str(description))}; "
                  f": > {shlex.quote(str(path))}")
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_RUNS=change)
        check("a record that fails while a directory stands where the title and description file was still names "
              "the opened pull request and the record failure",
              code == 2 and err.startswith(f"FAILED: Opened {LINK}, but its link was not recorded and {description} "
                                           f"is kept, because could not read {path}"), out + err)
    finally:
        case.close()


def test_open_run_again_on_the_next_topic_branch_after_a_switch_opens_that_branch_with_its_own_text():
    case = Case()
    try:
        worktree = started(case, findings="1,2")
        case.commit_change()
        description = case.write_description()
        path = case.states() / program.FINDING_ANSWERS_FILE_NAME_FORMAT.format(number=NUMBER)
        next_text = "Topic two title\n\nTopic two description\n#no_defect_fixed\n"
        switch = (" ".join(shlex.quote(str(word)) for word in (sys.executable, PROGRAM, NUMBER, "start-topic-branch",
                                                               "topic-two", "--finding-numbers", "2"))
                  + f" && printf {shlex.quote(next_text)} > {shlex.quote(str(description))}"
                  + f" && cp {shlex.quote(str(path))} {shlex.quote(str(path))}.kept; : > {shlex.quote(str(path))}")
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1",
                                  FAKE_MARK_READY_RUNS=switch)
        check("a record that fails after start-topic-branch switched to the next topic tells the agent to run again "
              "with the first topic branch checked out",
              code == 2 and "run the same open-pull-request command again with topic-one checked out" in err,
              out + err)
        Path(f"{path}.kept").replace(path)
        case.commit_change("two.txt")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request")
        creates = [call for call in case.gh_calls()[before:] if call.startswith("pr create ")]
        check("the same command run on the next topic branch opens that branch's pull request with its own title "
              "and description",
              code == 0 and len(creates) == 1 and "--head topic-two --title Topic two title" in creates[0]
              and "Keep code span padding" not in creates[0], f"{creates}\n{out}{err}")
        git(worktree, "switch", "-q", "topic-one")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1",
                                  FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        calls = case.gh_calls()[before:]
        check("run again on the first topic branch, it records that pull request's link and edits nothing",
              code == 0 and not [call for call in calls if call.startswith("pr edit ")]
              and case.answers()["answers"]["1"] == {"link": OPEN_LINK, "branch": "topic-one"}, f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_open_recording_a_second_finding_after_the_file_was_rewritten_leaves_the_pull_request_and_the_file():
    case = Case()
    try:
        worktree = started(case, findings="1,2")
        case.commit_change()
        description = case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("the first finding's record opens the pull request and records its link",
              code == 0 and case.answers()["answers"]["1"] == {"link": LINK, "branch": "topic-one"}, out + err)
        next_text = "Next title\n\nNext description\n#no_defect_fixed\n"
        description.write_text(next_text)
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "2",
                                  FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        calls = case.gh_calls()[before:]
        check("recording a second finding against the same open pull request, with the file now holding the next "
              "topic branch's text, edits nothing, records the link and keeps the file",
              code == 0 and not [call for call in calls if call.startswith("pr edit ")]
              and all("Next title" not in call for call in calls)
              and case.answers()["answers"]["2"] == {"link": OPEN_LINK, "branch": "topic-one"}
              and description.read_text() == next_text,
              f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_open_on_a_branch_name_used_again_after_a_recorded_link_gets_the_file_s_text():
    case = Case()
    try:
        worktree = started(case, findings="1")
        case.commit_change()
        case.write_description()
        code, out, err = case.run(worktree, "open-pull-request")
        check("the first pull request of the branch name opens and its link is recorded", code == 0, out + err)
        git(worktree, "switch", "-q", "--detach", "origin/main")
        git(worktree, "branch", "-q", "-D", "topic-one")
        git(worktree, "push", "-q", "origin", "--delete", "topic-one")
        code, _, err = case.run(worktree, "start-topic-branch", "topic-one", "--finding-numbers", "2")
        case.commit_change("two.txt")
        case.write_description("Second title\n\nSecond description\n#no_defect_fixed\n")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request")
        creates = [call for call in case.gh_calls()[before:] if call.startswith("pr create ")]
        check("a branch name used again opens its new pull request with the file's text",
              code == 0 and len(creates) == 1 and "--title Second title" in creates[0], f"{creates}\n{out}{err}")
    finally:
        case.close()


def test_start_replaces_the_entry_of_a_branch_name_used_again_so_its_given_text_goes():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        path = case.states() / program.FINDING_ANSWERS_FILE_NAME_FORMAT.format(number=NUMBER)
        kept = path.read_text()
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_RUNS=f": > {shlex.quote(str(path))}")
        check("a record that fails after the pull request opened leaves the given text in the branch's entry",
              code == 2 and "title_and_description_given" in case.topic_branches()[0], out + err)
        path.write_text(kept)
        git(worktree, "switch", "-q", "--detach", "origin/main")
        git(worktree, "branch", "-q", "-D", "topic-one")
        git(worktree, "push", "-q", "origin", "--delete", "topic-one")
        code, _, err = case.run(worktree, "start-topic-branch", "topic-one", "--finding-numbers", "1")
        check("start-topic-branch on the same branch name replaces its entry, given text and all",
              code == 0 and case.topic_branches() == [{"branch": "topic-one", "worktree": str(worktree)}],
              f"{case.topic_branches()}\n{err}")
        case.commit_change("again.txt")
        case.write_description("Replacement title\n\nReplacement description\n#no_defect_fixed\n")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request")
        creates = [call for call in case.gh_calls()[before:] if call.startswith("pr create ")]
        check("the replacement pull request opens with the file's text, not the earlier pull request's",
              code == 0 and len(creates) == 1 and "--title Replacement title" in creates[0]
              and "Keep code span padding" not in creates[0], f"{creates}\n{out}{err}")
    finally:
        case.close()


def test_open_names_the_opened_link_when_the_branches_file_cannot_be_read_again():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        branches_file = case.states() / program.TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT.format(number=NUMBER)
        original_read_json = program.read_json
        reads = []

        def second_read_of_the_branches_file_fails(path, empty):
            if Path(path) == branches_file:
                reads.append(path)
                # The third read is the one after GitHub opened it: the second records the text before.
                if len(reads) == 3:
                    raise program.StepFailed(f"could not read {path}: injected I/O error")
            return original_read_json(path, empty)
        program.read_json = second_read_of_the_branches_file_fails
        failed = None
        try:
            with case.in_process(worktree), contextlib.redirect_stdout(io.StringIO()):
                program.open_pull_request(NUMBER, None, confirm_dispatching_agent_checked_new_shared_names=True)
        except program.StepFailed as failure:
            failed = failure
        finally:
            program.read_json = original_read_json
        check("a reread of the branches file that fails after the pull request opened names the opened link",
              failed is not None and str(failed).startswith(f"Opened {LINK}, but its link was not recorded")
              and "injected I/O error" in str(failed), str(failed))
    finally:
        case.close()


def branches_file_writes_failing_from(case, nth):
    """Make the nth and later writes of the topic-branches file fail; return the function that undoes it."""
    branches_file = case.states() / program.TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT.format(number=NUMBER)
    original_write_json = program.write_json
    writes = []

    def failing_write_json(path, value):
        if Path(path) == branches_file:
            writes.append(path)
            if len(writes) >= nth:
                raise program.StepFailed(f"could not write {path}: injected I/O error")
        return original_write_json(path, value)
    program.write_json = failing_write_json

    def undo():
        program.write_json = original_write_json
    return undo


def open_in_process(case, worktree, **environment):
    """open_pull_request run in worktree; its StepFailed, or None, and what it printed."""
    printed = io.StringIO()
    try:
        with case.in_process(worktree, **environment), contextlib.redirect_stdout(printed):
            program.open_pull_request(NUMBER, None, confirm_dispatching_agent_checked_new_shared_names=True)
    except program.StepFailed as failure:
        return failure, printed.getvalue()
    return None, printed.getvalue()


def test_open_records_the_text_before_changing_github_so_a_run_again_gives_no_other():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        undo = branches_file_writes_failing_from(case, 1)
        try:
            failed, _ = open_in_process(case, worktree)
        finally:
            undo()
        check("a record of the text that fails before GitHub is changed stops open-pull-request with nothing pushed "
              "or opened",
              failed is not None and "could not be recorded, so open-pull-request pushed nothing and changed "
              "nothing on GitHub" in str(failed)
              and not [call for call in case.gh_calls() if call.startswith(("pr create ", "pr edit "))],
              f"{failed}\n{case.gh_calls()}")
        undo = branches_file_writes_failing_from(case, 2)
        try:
            failed, _ = open_in_process(case, worktree)
        finally:
            undo()
        check("the link's record that fails after the pull request opened says the run again gives it the text it "
              "recorded before opening it",
              failed is not None and str(failed).startswith(f"Opened {LINK}, but its link was not recorded")
              and "gives it no title and description other than the ones it recorded before opening it" in failed.instructions,
              str(failed))
        description.write_text("Next title\n\nNext description\n#no_defect_fixed\n")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_ERROR=ALREADY_OPEN,
                                  FAKE_GH_LIST_OUTPUT="OPEN\n")
        calls = case.gh_calls()[before:]
        edits = [call for call in calls if call.startswith("pr edit ")]
        check("the run again, with the file now holding the next topic branch's text, gives the open pull request "
              "the recorded text, records its link and keeps the file",
              code == 0 and len(edits) == 1 and "--title Keep code span padding" in edits[0]
              and all("Next title" not in call for call in calls)
              and case.answers()["answers"]["1"] == {"link": OPEN_LINK, "branch": "topic-one"}
              and description.read_text().startswith("Next title"), f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_open_after_the_pull_request_closed_opens_its_replacement_with_the_file_s_text():
    for label, writes_before_failure in (("its link recorded", None), ("its link not recorded", 2)):
        case = Case()
        try:
            worktree = started(case, findings="1,2")
            case.commit_change()
            description = case.write_description()
            if writes_before_failure is None:
                code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
                opened = code == 0
            else:
                undo = branches_file_writes_failing_from(case, writes_before_failure)
                try:
                    failed, _ = open_in_process(case, worktree)
                finally:
                    undo()
                opened = failed is not None and str(failed).startswith(f"Opened {LINK}")
                out = err = str(failed)
            check(f"the first pull request opens, {label}", opened, out + err)
            description.write_text("Fresh title\n\nFresh description\n#no_defect_fixed\n")
            before = len(case.gh_calls())
            code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "2",
                                      FAKE_GH_LIST_OUTPUT="CLOSED\n",
                                      FAKE_GH_CREATE_OUTPUT="https://github.com/nedsnodes/nedsnodes/pull/2003")
            creates = [call for call in case.gh_calls()[before:] if call.startswith("pr create ")]
            check(f"after the first pull request, {label}, closed, its replacement opens with the file's text",
                  code == 0 and len(creates) == 1 and "--title Fresh title" in creates[0]
                  and "Keep code span padding" not in creates[0], f"{creates}\n{out}{err}")
        finally:
            case.close()


def test_open_with_recorded_text_keeps_it_with_a_notice_when_the_branch_s_pull_requests_cannot_be_listed():
    case = Case()
    try:
        worktree = started(case, findings="1,2")
        case.commit_change()
        description = case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        description.write_text("Next title\n\nNext description\n#no_defect_fixed\n")
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "2",
                                  FAKE_GH_CREATE_ERROR=ALREADY_OPEN, FAKE_GH_LIST_FAILS="1")
        calls = case.gh_calls()[before:]
        check("a run again whose gh pr list fails keeps the recorded text, says so in a notice, and records the link",
              code == 0 and "Notice: the pull requests of topic-one could not be listed" in err
              and all("Next title" not in call for call in calls)
              and case.answers()["answers"]["2"] == {"link": OPEN_LINK, "branch": "topic-one"}, f"{calls}\n{out}{err}")
    finally:
        case.close()


def test_next_step_after_the_text_was_recorded_points_to_gh_pr_edit():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_REFUSES="1")
        code, out, err = case.run(worktree, "next-step")
        check("next-step, once the text is recorded and no link yet, says to correct the pull request with gh pr edit "
              "and does not ask for the file",
              code == 0 and "once open-pull-request has opened it, with gh pr edit topic-one --title <title> "
              "--body-file <file>, keeping the description's last line, \"#follow_up_request pull request 1964\"" in out
              and f"Write {program.FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME}" not in out, out + err)
    finally:
        case.close()


def test_open_passes_on_what_a_push_that_succeeds_prints():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        hook = case.repository / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/bin/sh\necho 'pre-push: the conflict check exited with status 1, so x went unchecked' >&2\n"
                        "exit 0\n")
        hook.chmod(0o755)
        code, out, err = case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        check("open prints on stderr what the pre-push hook said on a push it let through",
              code == 0 and "git push -u origin topic-one succeeded, and printed:\n" in err
              and "pre-push: the conflict check exited with status 1, so x went unchecked" in err
              and f"Opened {LINK}" in out, out + err)
    finally:
        case.close()


def test_open_names_the_link_when_the_records_cannot_be_read_again_or_written():
    for label, file_name_format, change, error in (
            ("the saved request emptied", program.SAVED_FINDINGS_FILE_NAME_FORMAT, ": > {}",
             "the saved follow-up request {}"),
            ("the saved request removed", program.SAVED_FINDINGS_FILE_NAME_FORMAT, "rm {}",
             "No follow-up request from merge-lane-2 is saved for pull request 1964: {} does not exist."),
            ("the answers file emptied", program.FINDING_ANSWERS_FILE_NAME_FORMAT, ": > {}", "could not read {}"),
            ("the answers file made read-only", program.FINDING_ANSWERS_FILE_NAME_FORMAT, "chmod 400 {}",
             "could not write {}")):
        case = Case()
        try:
            worktree = started(case)
            case.commit_change()
            description = case.write_description()
            path = case.states() / file_name_format.format(number=NUMBER)
            kept = path.read_text()
            code, out, err = case.run(worktree, "open-pull-request",
                                      FAKE_MARK_READY_RUNS=change.format(shlex.quote(str(path))))
            check(f"{label} while the ready-for-review program runs is FAILED with exit 2, naming the pull request, "
                  "keeping the title and description file and saying to run the command again once it is fixed",
                  code == 2 and err.startswith(f"FAILED: Opened {LINK}, but its link was not recorded and {description} "
                                               f"is kept, because {error.format(path)}")
                  and fails_line("open-pull-request") + f"Opened {LINK}, but" in err
                  and err.endswith("Whoever that sentence reaches fixes the cause, or asks the user to; do not wait "
                                   "for the fix, but go on with other work.\n"
                                   "Once the cause is fixed, run the same open-pull-request command again with "
                                   f"topic-one checked out. It finds {LINK} open, gives it no title and description "
                                   "other than the ones it recorded before opening it, whatever "
                                   f"{description} holds by then, records its link, and removes {description} if the "
                                   "file still holds that text.\n")
                  and description.exists(), out + err)
            path.unlink(missing_ok=True)
            path.write_text(kept)
            code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
            check(f"once it is fixed, after {label}, the same command run again records the link and removes the file",
                  code == 0 and case.answers()["answers"] == {"1": {"link": OPEN_LINK, "branch": "topic-one"}}
                  and not description.exists(), out + err)
        finally:
            case.close()


def test_open_prints_the_ready_for_review_program_messages_without_its_test_runner_output():
    ready = program.load_script_beside_this_one(Path(READY_PROGRAM_PATH).name)
    written = io.StringIO()

    def lines_runner(command, cwd, line_received):
        for line in ("SELECTED scripts/suite-test.py\n", "PASS scripts/suite-test.py (1.0s)\n", "FAIL scripts/mains-test.py\n"):
            line_received(line)
        return 0

    ready.test_run_status_and_log_directory_in_scratch_worktree(
        "0" * 40, "1" * 40, lambda argv, **options: subprocess.CompletedProcess(
            argv, 1 if "remove" in argv else 0, "", "busy" if "remove" in argv else ""),
        lines_runner, written, "retry")
    mains = (ready.MESSAGE_PREFIX + "every failing test case is main's:\n  scripts/mains-test.py: a case\n"
             + ready.MESSAGE_PREFIX + "marked ready for review.")
    printed = written.getvalue()
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        code, out, err = case.run(worktree, "open-pull-request", FAKE_MARK_READY_PRINTS=printed + mains)
        kept_from_run = printed[printed.index(ready.MESSAGE_PREFIX + "the scratch worktree "):]
        check("of the real ready-for-review program's test run, open-pull-request prints the messages and their "
              "continuation lines, and none of the test runner's lines",
              code == 0 and "FAIL scripts/mains-test.py" in printed
              and "If git worktree list still names it: run git worktree prune.\n" in kept_from_run
              and out.startswith(f"What {READY_PROGRAM_PATH} 2001 printed, without its test runner's output:\n"
                                 f"{kept_from_run}{mains}\n"), out + err)
    finally:
        case.close()


def test_open_title_and_description_file_removal_failure():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        worktree.chmod(0o500)
        code, out, err = case.run(worktree, "open-pull-request")
        worktree.chmod(0o700)
        check("a title and description file open-pull-request cannot remove is FAILED with exit 2, after the pull "
              "request is opened, said and recorded",
              code == 2 and out == ready_program_printed() + f"Opened {LINK} for finding 1 of pull request 1964's follow-up request, and recorded it.\n"
              and err.startswith(f"FAILED: could not remove {description}: ")
              and fails_line("open-pull-request") + f"could not remove {description}: " in err
              and err.endswith(SUBAGENT_END)
              and case.answers()["answers"] == {"1": {"link": LINK, "branch": "topic-one"}}, out + err)
    finally:
        case.close()


def test_leave_out_and_finish():
    case = Case()
    try:
        worktree = started(case)
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish refuses, naming each finding without an answer",
              code == 1 and err == "REFUSED: Findings 1 and 2 of pull request 1964's follow-up request have no answer "
                                   "yet, so the follow-up is not finished.\n"
                                   f"Run python3 {program.PROGRAM} {NUMBER} next-step and do what it prints.\n", err)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "3", "--reason", "x")
        check("record-finding-leave-out-reason refuses a finding that does not exist",
              code == 1 and "so there is no finding 3, and nothing was recorded." in err, err)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "  ")
        check("record-finding-leave-out-reason refuses an empty reason",
              code == 1 and "--reason is empty, so nothing was recorded for finding 1." in err
              and f"python3 {program.PROGRAM} {NUMBER} record-finding-leave-out-reason 1 --reason \"<why>\"" in err
              and "answers" not in case.answers(), err)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "already\nfixed on main")
        check("record-finding-leave-out-reason records the reason on one line",
              code == 0 and out == "Recorded finding 1 of pull request 1964's follow-up request as left out.\n"
                                   "Finding 2 has no answer yet.\n"
              and case.answers()["answers"]["1"] == {"reason": "already fixed on main"}, out + err)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "again")
        check("record-finding-leave-out-reason refuses a finding that already has an answer",
              code == 1 and "already has an answer, so nothing was recorded" in err
              and err.endswith("\nEach finding takes one answer, so leave this one as it is and go on with the next.\n")
              and "without that finding" not in err, err)
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish names only the finding still without an answer",
              code == 1 and "Finding 2 of pull request 1964's follow-up request has no answer yet" in err
              and err.endswith(f"\nRun python3 {program.PROGRAM} {NUMBER} next-step and do what it prints.\n"), err)
        case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "a guard nothing calls for")
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish passes and prints the message for merge-lane-2",
              code == 0 and out == "Every finding of pull request 1964's follow-up request has an answer.\n"
                                   "Send merge-lane-2 this message with SendMessage:\n\n"
                                   "Follow-ups on pull request 1964, answering merge-lane-2's #follow_up_request "
                                   "pull request 1964:\n"
                                   "1. Left out: already fixed on main\n"
                                   "2. Left out: a guard nothing calls for\n", out + err)
        case.save()
        check("the same block saved again keeps the answers", case.answers() is not None)
        case.save(BLOCK + "3. a third finding\n")
        check("a changed block removes the answers but keeps the topic branches",
              case.answers() is None and case.topic_branches() is not None)
    finally:
        case.close()


def test_three_findings():
    case = Case()
    try:
        case.save(BLOCK + "3. a third finding\n")
        worktree = case.subagent_worktree()
        command = "finish-and-print-merge-lane-2-message"
        code, out, err = case.run(worktree, "next-step")
        check("next-step judges every one of three findings, quoting the third",
              code == 0 and out.startswith("Next: judge findings 1, 2 and 3, which have no answer yet:\n")
              and "\n3. a third finding\nCheck each against origin/main.\n" in out, out + err)
        code, out, err = case.run(worktree, command)
        check("finish names three findings without an answer as 1, 2 and 3",
              code == 1 and "Findings 1, 2 and 3 of pull request 1964's follow-up request have no answer yet" in err, err)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "b")
        check("record-finding-leave-out-reason names the first and the last finding still without an answer",
              code == 0 and out.endswith("\nFindings 1 and 3 have no answer yet.\n"), out + err)
        check("the answers file is JSON indented by 2",
              (case.states() / f"pull-request-{NUMBER}-follow-up-finding-answers.json").read_text()
              == json.dumps(case.answers(), indent=2) + "\n")
        case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "a")
        code, out, err = case.run(worktree, command)
        check("finish refuses while the last of three findings has no answer",
              code == 1 and "Finding 3 of pull request 1964's follow-up request has no answer yet" in err, out + err)
        case.run(worktree, "record-finding-leave-out-reason", "3", "--reason", "c")
        code, out, err = case.run(worktree, command)
        check("finish lists the answer of every one of three findings",
              code == 0 and out.endswith("\n1. Left out: a\n2. Left out: b\n3. Left out: c\n"), out + err)
    finally:
        case.close()


def test_state_failures():
    case = Case()
    try:
        outside = case.root / "not-a-repository"
        outside.mkdir()
        code, out, err = case.run(outside, "finish-and-print-merge-lane-2-message")
        check("outside a git checkout the program is FAILED with exit 2",
              code == 2 and out == "" and err.startswith("FAILED: git rev-parse")
              and f" in {outside} failed" in err
              and "\n" + fails_line("finish-and-print-merge-lane-2-message") + "git rev-parse" in err
              and "again once" not in err and err.endswith(SUBAGENT_END), err)
        saved = case.save()
        saved.write_text("not a block\n")
        code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
        check("a saved file that holds no block is FAILED", code == 2 and "exactly one block" in err, err)
        for label, text in (("a later pull request", BLOCK.replace(str(NUMBER), str(NUMBER + 1))),
                            ("an earlier pull request", BLOCK.replace(str(NUMBER), str(NUMBER - 1))),
                            ("two blocks", BLOCK + "\n" + BLOCK.replace(str(NUMBER), str(NUMBER - 1)))):
            saved.write_text(text)
            code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
            check(f"a saved file whose block is for {label} is FAILED",
                  code == 2 and "exactly one block, for this pull request" in err, err)
        saved.write_text(f"#follow_up_request pull request {NUMBER}\n2. x\n")
        code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
        check("a saved block with bad numbering is FAILED", code == 2 and "numbered `1.`, `2.`, `3.`" in err, err)
        saved.unlink()
        saved.mkdir()
        code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
        check("a saved file that cannot be read is FAILED", code == 2 and "could not read" in err, err)
        saved.rmdir()
        case.save()
        answers = case.states() / f"pull-request-{NUMBER}-follow-up-finding-answers.json"
        answers.write_text("{not json")
        code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
        check("an answers file that is not JSON is FAILED, not to be run again",
              code == 2 and "is not the JSON this program writes" in err and "again once" not in err
              and fails_line("finish-and-print-merge-lane-2-message") in err
              and err.endswith(SUBAGENT_END), err)
        answers.write_text('{"answers": {"1": {"reason": "the old request\'s answer"}}}\n')
        saved_replace = os.replace

        def replace_that_cannot_set_aside(source, destination):
            if Path(source) == answers:
                raise OSError(13, "Permission denied")
            return saved_replace(source, destination)

        program.os.replace = replace_that_cannot_set_aside
        try:
            case.save(BLOCK + "3. c\n")
        except program.StepFailed as error:
            check("an answers file that cannot be set aside is reported", "could not set aside" in str(error), str(error))
        else:
            check("an answers file that cannot be set aside is reported", False)
        finally:
            program.os.replace = saved_replace
        check("an answers file that cannot be set aside leaves the old block saved", saved.read_text() == BLOCK)
        case.save(BLOCK + "3. c\n")
        check("the new block, saved again after its answers file could not be set aside, removes the old answers",
              case.answers() is None, str(case.answers()))
        case.save()
        case.states().chmod(0o500)
        code, out, err = case.run(case.repository, "record-finding-leave-out-reason", "1", "--reason", "x")
        check("an answers file that cannot be written is FAILED, with nothing printed on stdout",
              code == 2 and out == "" and "could not write" in err, err)
    finally:
        case.close()


def test_a_write_that_fails_partway_leaves_each_state_file_as_it_was():
    directory = Path(tempfile.mkdtemp(prefix="follow-up-program-partial-write-test-"))
    files = {name_format: program.state_file(directory, name_format, NUMBER)
             for name_format in (program.FINDING_ANSWERS_FILE_NAME_FORMAT,
                                 program.TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT,
                                 program.SAVED_FINDINGS_FILE_NAME_FORMAT)}
    old_text = '{\n  "answers": {\n    "1": {"link": "https://example/pull/1", "branch": "b1"}\n  }\n}\n'
    new_text = '{\n  "answers": {\n    "1": {"link": "https://example/pull/1"},\n    "2": {"reason": "x"}\n  }\n}\n'

    def write_20_characters_then_fail(written, destination):
        destination.write(written[:20] if isinstance(written, (str, bytes)) else written.read(20))
        destination.flush()
        raise OSError(28, "No space left on device")

    def partial_path_write_text(path, text, *arguments, **options):
        with open(path, "w") as destination:
            write_20_characters_then_fail(text, destination)

    # Both ways a writer can put text in a file: Path.write_text in place, or a copy into a staged file.
    saved_write_text, saved_copyfileobj = Path.write_text, shutil.copyfileobj
    try:
        for name_format, path in files.items():
            path.parent.mkdir(exist_ok=True)
            path.write_text(old_text)
            Path.write_text, shutil.copyfileobj = partial_path_write_text, write_20_characters_then_fail
            try:
                program.write_text(path, new_text)
            except program.StepFailed as error:
                reported = f"could not write {path}" in str(error) and "No space left on device" in str(error)
            else:
                reported = False
            finally:
                Path.write_text, shutil.copyfileobj = saved_write_text, saved_copyfileobj
            check(f"a write of {name_format} that fails partway is reported as a StepFailed", reported)
            check(f"a write of {name_format} that fails partway leaves the old file whole",
                  path.read_text() == old_text, repr(path.read_text()))
        states = files[program.FINDING_ANSWERS_FILE_NAME_FORMAT].parent
        check("a write that fails partway leaves no staged file behind",
              sorted(p.name for p in states.iterdir()) == sorted(p.name for p in files.values()),
              str(sorted(p.name for p in states.iterdir())))
        program.write_text(files[program.FINDING_ANSWERS_FILE_NAME_FORMAT], new_text)
        check("a write that does not fail replaces the file with the new text",
              files[program.FINDING_ANSWERS_FILE_NAME_FORMAT].read_text() == new_text)
    finally:
        shutil.rmtree(directory)


def test_a_new_request_whose_save_fails_leaves_the_old_request_and_its_answers():
    case = Case()
    new_block = BLOCK + "3. Codex P3: a third finding.\n"
    answers_text = '{"answers": {"1": {"reason": "already fixed"}}}\n'
    saved_write_text, saved_replace, saved_unlink = program.write_text, os.replace, Path.unlink

    def failing_write_text(path, text):
        raise program.StepFailed(f"could not write {path}: [Errno 28] No space left on device")

    try:
        saved = case.save()
        answers = case.states() / f"pull-request-{NUMBER}-follow-up-finding-answers.json"
        answers.write_text(answers_text)
        program.write_text = failing_write_text
        try:
            case.save(new_block)
        except program.StepFailed as error:
            message = str(error)
        else:
            message = ""
        program.write_text = saved_write_text
        check("a new request whose save fails is reported, saying the answers are left as they were",
              "No space left on device" in message and "its answers are left as they were" in message, message)
        check("a new request whose save fails leaves the old request saved", saved.read_text() == BLOCK)
        check("a new request whose save fails leaves the old answers", answers.read_text() == answers_text)

        def replace_that_cannot_put_back(source, destination):
            if str(source).endswith(".set-aside-while-a-new-request-is-saved"):
                raise OSError(13, "Permission denied")
            return saved_replace(source, destination)

        program.write_text, program.os.replace = failing_write_text, replace_that_cannot_put_back
        try:
            case.save(new_block)
        except program.StepFailed as error:
            message = str(error)
        else:
            message = ""
        program.write_text, program.os.replace = saved_write_text, saved_replace
        set_aside = answers.with_name(answers.name + ".set-aside-while-a-new-request-is-saved")
        check("answers that cannot be put back after a failed save are reported with where they are",
              str(set_aside) in message and "could not be put back" in message, message)
        check("answers that cannot be put back are kept whole in the set-aside file",
              set_aside.read_text() == answers_text)
        saved_replace(set_aside, answers)

        def unlink_that_fails_on_the_set_aside(path, *arguments, **options):
            if path.name.endswith(".set-aside-while-a-new-request-is-saved"):
                raise OSError(13, "Permission denied")
            return saved_unlink(path, *arguments, **options)

        Path.unlink = unlink_that_fails_on_the_set_aside
        try:
            case.save(new_block)
        finally:
            Path.unlink = saved_unlink
        check("a new request whose set-aside answers cannot be removed is still saved", saved.read_text() == new_block)
        check("a new request whose set-aside answers cannot be removed starts with no answers", case.answers() is None)
    finally:
        program.write_text, program.os.replace, Path.unlink = saved_write_text, saved_replace, saved_unlink
        case.close()


def test_clean_up():
    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        case.run(worktree, "open-pull-request", "--handled-finding-numbers", "1")
        case.run(worktree, "start-topic-branch", "topic-unpushed", "--finding-numbers", "2")
        case.commit_change("unpushed.txt")
        git(worktree, "switch", "-q", "topic-one")
        git(case.repository, "worktree", "lock", "--reason", "kept by the user", str(worktree))
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("remove-topic-branches-and-worktrees leaves a locked worktree and its branches with exit 1, saying what to do",
              code == 1 and "is locked (lock reason: kept by the user), so remove-topic-branches-and-worktrees left it" in out
              and "left 1 worktree or branch in place;" in out
              and out.endswith(f"\nWhen you have done what each says, run: python3 {program.PROGRAM} {NUMBER} remove-topic-branches-and-worktrees\n")
              and "topic-one" in git(case.repository, "branch")
              and "\nIf anyone may still be using the worktree, leave it, and pass this sentence to the user word "
                  f"for word: \"Worktree {worktree} of the follow-up of {FOLLOWED_UP} is locked (lock reason: kept by "
                  "the user), so remove-topic-branches-and-worktrees left it.\"\nOtherwise list" in out
              and f"Then run: git worktree remove --force --force {worktree}" in out and worktree.exists(), out + err)
        git(case.repository, "worktree", "unlock", str(worktree))
        (worktree / "stray.txt").write_text("stray\n")
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("remove-topic-branches-and-worktrees leaves a worktree with untracked files, listing them",
              code == 1 and f"Worktree {worktree} holds changed or untracked files" in out
              and "?? stray.txt" in out and f"Then run: git worktree remove --force {worktree}" in out
              and worktree.exists(), out + err)
        (worktree / "stray.txt").unlink()
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("remove-topic-branches-and-worktrees removes the worktree and the pushed branch, and leaves the unpushed branch with exit 1",
              code == 1 and f"Removed worktree {worktree}." in out and "Deleted branch topic-one." in out
              and "Branch topic-unpushed holds commits on no branch of origin, so remove-topic-branches-and-worktrees left it:" in out
              and "Then run: git branch -D topic-unpushed" in out and not worktree.exists()
              and "topic-one" not in git(case.repository, "branch")
              and "topic-unpushed" in git(case.repository, "branch"), out + err)
        git(case.repository, "branch", "-D", "topic-unpushed")
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("remove-topic-branches-and-worktrees run again, with everything gone, is done with exit 0",
              code == 0 and "is done: every recorded worktree and topic branch is removed." in out, out + err)
    finally:
        case.close()


def test_clean_up_goes_on_past_each_worktree_and_branch():
    case = Case()
    try:
        case.save()
        command = "remove-topic-branches-and-worktrees"
        worktrees = {}
        for name in ("gone", "locked", "clean-one", "clean-two"):
            worktrees[name] = case.subagent_worktree(f"worktree-{name}")
            code, _, err = case.run(worktrees[name], "start-topic-branch", f"branch-{name}", "--finding-numbers", "1")
            assert code == 0, err
        git(case.repository, "worktree", "remove", str(worktrees["gone"]))
        git(case.repository, "branch", "-D", "branch-gone")
        git(case.repository, "worktree", "lock", "--reason", "kept by the user", str(worktrees["locked"]))
        case.worktree = worktrees["clean-one"]
        case.commit_change()
        git(worktrees["clean-one"], "push", "-q", "origin", "branch-clean-one")
        case.commit_change("unpushed.txt")
        git(worktrees["clean-two"], "push", "-q", "origin", "branch-clean-two")
        code, out, err = case.run(case.repository, command)
        branches = git(case.repository, "branch")
        check("clean-up goes on past a worktree already gone, a locked worktree and a missing or unpushed branch",
              code == 1 and not worktrees["clean-one"].exists() and not worktrees["clean-two"].exists()
              and "Deleted branch branch-clean-two." in out and "branch-clean-two" not in branches
              and "Branch branch-clean-one holds commits on no branch of origin" in out
              and len(out.split("Branch branch-clean-one holds commits on no branch of origin, so "
                                "remove-topic-branches-and-worktrees left it:\n")[1].split("\nRead them")[0]
                      .splitlines()) == 1
              and "Read them with git log -p branch-clean-one --not --remotes=origin, copy out" in out
              and "branch-locked" in branches and worktrees["locked"].exists()
              and "left 2 worktrees or branches in place" in out, out + err)
        git(case.repository, "worktree", "unlock", str(worktrees["locked"]))
        git(case.repository, "worktree", "lock", str(worktrees["locked"]))
        code, out, err = case.run(case.repository, command)
        check("a lock without a reason is named as such",
              code == 1 and "is locked (lock reason: none given)" in out
              and f"of the follow-up of {FOLLOWED_UP} is locked (lock reason: none given), so" in out, out + err)
    finally:
        case.close()


def test_clean_up_failure():
    case = Case()
    try:
        worktree = started(case)
        (case.repository / ".git" / "worktrees" / worktree.name / "index").write_text("not an index")
        code, out, err = case.run(case.repository, "remove-topic-branches-and-worktrees")
        check("a git command remove-topic-branches-and-worktrees cannot run is FAILED with exit 2",
              code == 2 and err.startswith("FAILED: git status --short") and "again once" not in err
              and fails_line("remove-topic-branches-and-worktrees") + "git status --short" in err
              and err.endswith(SUBAGENT_END),
              out + err)
    finally:
        case.close()


def test_clean_up_run_from_inside_a_worktree_it_removes():
    case = Case()
    try:
        command = "remove-topic-branches-and-worktrees"
        # Recorded first, so the worktree the program runs in is removed before the other one.
        worktree = started(case)
        other = case.subagent_worktree("worktree-other")
        code, _, err = case.run(other, "start-topic-branch", "branch-other", "--finding-numbers", "2")
        assert code == 0, err
        case.worktree = worktree
        case.commit_change()
        git(worktree, "push", "-q", "origin", "topic-one")
        code, _, err = case.run(worktree, "start-topic-branch", "topic-unpushed", "--finding-numbers", "1")
        assert code == 0, err
        case.commit_change("unpushed.txt")
        git(worktree, "switch", "-q", "topic-one")
        code, out, err = case.run(worktree, command)
        branches = git(case.repository, "branch")
        check("remove-topic-branches-and-worktrees run from inside a worktree it removes removes the other worktree "
              "after it, deletes the pushed branch and names the unpushed one's commits",
              code == 1 and "Traceback" not in err and not worktree.exists() and not other.exists()
              and f"Removed worktree {worktree}." in out and f"Removed worktree {other}." in out
              and "Deleted branch topic-one." in out and "topic-one" not in branches
              and "Deleted branch branch-other." in out and "branch-other" not in branches
              and "Branch topic-unpushed holds commits on no branch of origin" in out
              and len(out.split("left it:\n")[1].split("\nRead them")[0].splitlines()) == 1
              and "topic-unpushed" in branches, out + err)
    finally:
        case.close()


def judge_text(*findings, decisions=None):
    lines = BLOCK.splitlines()
    decisions = decisions or {}
    numbers = " and ".join(findings)
    plural = len(findings) > 1
    return (f"Next: judge finding{'s' if plural else ''} {numbers}, which {'have' if plural else 'has'} no answer yet:\n"
            + "".join(lines[int(finding)] + "\n" + (decisions[finding] + "\n" if finding in decisions else "")
                      for finding in findings)
            + "Check each against origin/main.\n"
            + ("Do as the user decided on each finding that shows his decision; do not ask him again.\n"
               if decisions else "")
            + f"If a finding no longer holds, run: python3 {program.PROGRAM} {NUMBER} record-finding-leave-out-reason "
            "<n> --reason \"<why>\"\n"
            f"If a finding holds and is still wanted, but you decline to fix it in this follow-up, run: python3 "
            f"{program.PROGRAM} {NUMBER} record-finding-declined-but-still-wanted <n> --reason \"<why>\"\n"
            f"If a finding would change a design or decision of the user's, run: python3 {program.PROGRAM} {NUMBER} "
            "record-finding-as-waiting-for-user-ruling <n> --what-it-would-change \"<what it would change>\"\n"
            "Otherwise group it with the findings of its topic, one pull request per topic, and for one topic run: "
            f"python3 {program.PROGRAM} {NUMBER} start-topic-branch <topic-branch> --finding-numbers <n>[,<n>...]\n")


def branch_text(branch, findings, switch=False):
    return (f"Next: topic branch {branch} takes on {findings}, which {'have' if 'and' in findings else 'has'} no pull "
            "request yet.\n"
            + (f"First run: git switch {branch}\n" if switch else "")
            + "On that branch, make the change with its tests, and commit, unless you have.\n"
            f"Write {program.FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME} at your worktree's root: the pull "
            "request's title on the first line, a blank line, then the description.\n"
            "Do not commit it: it is never part of the pull request.\n"
            "Then run, as a background command, because it runs the test suites and can wait up to an hour for the "
            f"machine's test lock: python3 {program.PROGRAM} {NUMBER} open-pull-request\n"
            "Wait until it ends before you run next-step again.\n")


def test_next_step():
    case = Case()
    try:
        case.save()
        worktree = case.subagent_worktree()
        git(case.repository, "commit", "-q", "--allow-empty", "-m", "newer main")
        git(case.repository, "push", "-q", "origin", "main")
        code, out, err = case.run(worktree, "next-step")
        check("next-step with no answer and no topic branch prints the judge step, quoting every finding",
              code == 0 and out == judge_text("1", "2") and err == "", out + err)
        check("next-step fetches origin first",
              git(worktree, "rev-parse", "origin/main") == git(case.origin, "rev-parse", "main"))
        case.run(worktree, "start-topic-branch", "topic-one", "--finding-numbers", "1")
        code, out, err = case.run(worktree, "next-step")
        check("next-step with a started topic branch that has no pull request prints the branch step",
              code == 0 and out == branch_text("topic-one", "finding 1"), out + err)
        case.commit_change()
        case.write_description()
        case.run(worktree, "open-pull-request")
        code, out, err = case.run(worktree, "next-step")
        check("next-step after the branch's pull request is open judges the finding still without an answer",
              code == 0 and out == judge_text("2"), out + err)
        case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "fixed")
        code, out, err = case.run(worktree, "next-step")
        check("next-step with every finding answered prints the finish step",
              code == 0 and out == "Next: every finding has an answer.\n"
                                   f"Run: python3 {program.PROGRAM} {NUMBER} finish-and-print-merge-lane-2-message\n"
                                   "Send the message it prints to merge-lane-2 with SendMessage.\n", out + err)
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish records the follow-up finished", code == 0 and case.answers().get("finished") is True,
              str(case.answers()))
        code, out, err = case.run(worktree, "next-step")
        check("next-step after finish prints Done",
              code == 0 and out == "Done: pull request 1964's follow-up request is finished.\n"
                                   "End your turn with your report.\n",
              out + err)
        git(worktree, "remote", "set-url", "origin", str(case.root / "missing.git"))
        code, out, err = case.run(worktree, "next-step")
        check("a fetch that fails is FAILED with exit 2, telling the agent to tell the user, before any step",
              code == 2 and out == "" and err.startswith("FAILED: git fetch origin") and "again once" not in err
              and "next-step stopped there; what it did before the failure stays done.\n"
                  + fails_line("next-step") + "git fetch origin in " in err and err.endswith(SUBAGENT_END), out + err)
        original_run_git = program.git_output.run_git

        def fetch_times_out(directory, arguments, **options):
            if arguments[0] == "fetch":
                raise program.git_output.GitCommandFailed(arguments, directory, None, "did not finish within 0.5 s")
            return original_run_git(directory, arguments, **options)
        program.git_output.run_git = fetch_times_out
        errors = io.StringIO()
        try:
            with case.in_process(worktree), contextlib.redirect_stderr(errors):
                code = program.main([str(NUMBER), "next-step"])
        finally:
            program.git_output.run_git = original_run_git
        err = errors.getvalue()
        check("a fetch that times out is FAILED with exit 2, handing the agent the sentence for the user, not a run again",
              code == 2 and err == f"FAILED: git fetch origin in {worktree} failed (did not finish within 0.5 s)\n"
                                   "next-step stopped there; what it did before the failure stays done.\n"
                                   + fails_line("next-step") + f"git fetch origin in {worktree} failed (did not "
                                   "finish within 0.5 s)" + SUBAGENT_END, err)
    finally:
        case.close()


def test_next_step_branch_choice():
    case = Case()
    try:
        worktree = started(case, "topic-both", "1,2")
        code, out, err = case.run(worktree, "next-step")
        check("next-step names every finding of the branch, in the plural",
              code == 0 and out == branch_text("topic-both", "findings 1 and 2"), out + err)
        case.run(worktree, "start-topic-branch", "topic-two", "--finding-numbers", "2")
        code, out, err = case.run(worktree, "next-step")
        check("next-step names the branch of the lowest started finding, and only that branch's findings, "
              "first telling the agent to switch to it when another is checked out",
              code == 0 and out == branch_text("topic-both", "finding 1", switch=True), out + err)
        case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed")
        code, out, err = case.run(worktree, "next-step")
        check("next-step skips a started finding that has an answer, with no switch line on the checked-out branch",
              code == 0 and out == branch_text("topic-two", "finding 2"), out + err)
        case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "fixed")
        code, out, err = case.run(worktree, "next-step")
        check("next-step with every started finding left out prints the finish step",
              code == 0 and out.startswith("Next: every finding has an answer.\n"), out + err)
    finally:
        case.close()


def test_waiting_for_user_ruling():
    case = Case()
    try:
        worktree = started(case)
        waiting = "record-finding-as-waiting-for-user-ruling"
        reopen = "reopen-waiting-finding-with-user-ruling"
        code, out, err = case.run(worktree, waiting, "3", "--what-it-would-change", "x")
        check("record-finding-as-waiting-for-user-ruling refuses a finding that does not exist",
              code == 1 and "so there is no finding 3, and nothing was recorded." in err, err)
        code, out, err = case.run(worktree, waiting, "2", "--what-it-would-change", " ")
        check("record-finding-as-waiting-for-user-ruling refuses empty text, naming the command",
              code == 1 and err == "REFUSED: --what-it-would-change is empty, so nothing was recorded for finding 2.\n"
                                   "Run it again, saying which of the user's designs or decisions the finding would change: "
                                   f"python3 {program.PROGRAM} {NUMBER} {waiting} 2 --what-it-would-change "
                                   "\"<what it would change>\"\n"
              and "answers" not in case.answers(), err)
        code, out, err = case.run(worktree, waiting, "2", "--what-it-would-change", "the hard-wrap\nrule")
        check("record-finding-as-waiting-for-user-ruling records the finding waiting, on one line, and the status line",
              code == 0 and out == "Recorded finding 2 of pull request 1964's follow-up request as waiting for the "
                                   "user's decision.\nFinding 1 has no answer yet.\n"
              and case.answers()["answers"]["2"] == {"waiting_for_user_ruling": "the hard-wrap rule"}, out + err)
        code, out, err = case.run(worktree, waiting, "2", "--what-it-would-change", "y")
        check("record-finding-as-waiting-for-user-ruling refuses a finding that already has an answer, showing it",
              code == 1 and "Finding 2 of pull request 1964's follow-up request already has an answer, so nothing "
                            "was recorded:\n2. Still open, waiting for the user's decision: it would change the "
                            "hard-wrap rule\n" in err, err)
        code, out, err = case.run(worktree, reopen, "1", "--user-ruling", "do it")
        check("reopen-waiting-finding-with-user-ruling refuses a finding with no answer, changing nothing",
              code == 1 and err == "REFUSED: Finding 1 of pull request 1964's follow-up request is not waiting for the "
                                   "user's decision, so nothing was reopened. Its answer: none yet\n"
                                   "Leave the finding as it is: only a finding recorded with "
                                   "record-finding-as-waiting-for-user-ruling is reopened.\n"
              and case.answers()["started"] == {"1": "topic-one"}, err)
        case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed")
        code, out, err = case.run(worktree, reopen, "1", "--user-ruling", "do it")
        check("reopen-waiting-finding-with-user-ruling refuses a finding left out, showing its answer",
              code == 1 and "is not waiting for the user's decision, so nothing was reopened. Its answer: Left out: "
                            "fixed\n" in err and case.answers()["answers"]["1"] == {"reason": "fixed"}, err)
        code, out, err = case.run(worktree, reopen, "3", "--user-ruling", "do it")
        check("reopen-waiting-finding-with-user-ruling refuses a finding that does not exist",
              code == 1 and "so there is no finding 3, and nothing was reopened." in err, err)
        code, out, err = case.run(worktree, "next-step")
        check("next-step with a waiting finding and every other answered prints the finish step",
              code == 0 and out.startswith("Next: every finding has an answer.\n"), out + err)
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish accepts a waiting finding and lists it as still open, saying merge-lane-2 will hear again",
              code == 0 and out.endswith("pull request 1964:\n1. Left out: fixed\n2. Still open, waiting for the "
                                         "user's decision: it would change the hard-wrap rule\n"
                                         "You will get a new message on each still-open finding once the user has "
                                         "decided.\n")
              and case.answers()["finished"] is True, out + err)
        code, out, err = case.run(worktree, "next-step")
        check("Done lists each waiting finding with what it would change and the author's two commands",
              code == 0 and out == "Done: pull request 1964's follow-up request is finished, with finding 2 waiting "
                                   "for the user's decision.\n"
                                   "End your turn with your report, ending it with these lines word for word, for the "
                                   "agent that dispatched you:\n"
                                   f"Finding 2 of the follow-up of {FOLLOWED_UP} waits for the user's decision: "
                                   "mac-claude (inline at :713): send every R through repeat_line.\n"
                                   "It would change the hard-wrap rule.\n"
                                   "Put it to the user as an item of an approval-walk: whether he wants that change.\n"
                                   f"If he does, run: python3 {program.PROGRAM} {NUMBER} {reopen} 2 --user-ruling "
                                   "\"<his words>\"\n"
                                   f"If he does not, run: python3 {program.PROGRAM} {NUMBER} "
                                   "record-finding-leave-out-reason 2 --reason \"The user decided against it: <his "
                                   "words>\"\n", out + err)
        code, out, err = case.run(case.repository, reopen, "2", "--user-ruling", " ")
        check("reopen-waiting-finding-with-user-ruling refuses empty words, changing nothing",
              code == 1 and err == "REFUSED: --user-ruling is empty, so nothing was reopened for finding 2.\n"
                                   "Run it again with the user's decision in his words: "
                                   f"python3 {program.PROGRAM} {NUMBER} {reopen} 2 --user-ruling \"<his words>\"\n"
              and "2" in case.answers()["answers"] and case.answers()["finished"] is True, err)
        answers = case.answers()
        answers["started"]["2"] = "topic-one"
        (case.states() / f"pull-request-{NUMBER}-follow-up-finding-answers.json").write_text(json.dumps(answers))
        code, out, err = case.run(case.repository, reopen, "2", "--user-ruling", "Yes,\ndo it")
        [request] = program.parse_follow_up_request_blocks_from_message_text(BLOCK)
        check("reopen-waiting-finding-with-user-ruling removes the answer, the started branch and the finished mark, "
              "records the user's words, and prints the brief",
              code == 0 and out == "Reopened finding 2 of pull request 1964's follow-up request with the user's "
                                   "decision, and marked the follow-up as not finished.\n"
                                   "Do what the text below says for you, the author: the subagent it starts follows up the "
                                   "reopened finding.\n\n"
                                   + program.build_follow_up_request_forked_subagent_brief(request) + "\n"
              and case.answers() == {"started": {"1": "topic-one"}, "answers": {"1": {"reason": "fixed"}},
                                     "user_rulings": {"2": {"would_change": "the hard-wrap rule",
                                                              "decision": "Yes, do it"}}}, out + err)
        code, out, err = case.run(worktree, "next-step")
        check("next-step after the reopen judges the finding, showing the user's decision",
              code == 0 and out == judge_text("2", decisions={
                  "2": "The user's decision on finding 2, which would change the hard-wrap rule: \"Yes, do it\""}),
              out + err)
        case.run(worktree, waiting, "2", "--what-it-would-change", "the hard-wrap rule")
        case.run(worktree, "finish-and-print-merge-lane-2-message")
        code, out, err = case.run(case.repository, "record-finding-leave-out-reason", "2", "--reason",
                                  "The user decided against it: no")
        check("record-finding-leave-out-reason records a waiting finding left out, pointing to finish",
              code == 0 and out == "Recorded finding 2 of pull request 1964's follow-up request as left out.\n"
                                   f"Every finding has an answer: run python3 {program.PROGRAM} {NUMBER} "
                                   "finish-and-print-merge-lane-2-message\n"
              and case.answers()["answers"]["2"] == {"reason": "The user decided against it: no"}, out + err)
        code, out, err = case.run(case.repository, "finish-and-print-merge-lane-2-message")
        check("finish with no waiting finding adds no still-open line",
              code == 0 and out.endswith("\n2. Left out: The user decided against it: no\n"), out + err)
    finally:
        case.close()


PRINT_BLOCK = "print-follow-up-request-block-from-merge-lane-2-reviews"


def print_block(reviews, comments, gh_failure=None, read_back=None, description="", replaced=None,
                author="another-seat-account", issue_comments=None):
    """Run PRINT_BLOCK in process, gh answering with reviews and comments as one page each, or raising
    gh_failure; read_back replaces the block parser. `replaced` maps a replaced pull request's number to its
    (description, reviews, comments); author is the login gh pr view prints for the pull request's author;
    issue_comments maps a pull request's number to its conversation comments, none when left out.
    Return (exit code, stdout, stderr)."""
    pull_requests = {NUMBER: (description, reviews, comments), **(replaced or {})}

    def fake_gh(arguments, timeout_seconds=None):
        if arguments[:2] == ["pr", "view"] and "body,author" in arguments:
            return author + "\n" + pull_requests[int(arguments[2])][0] + "\n"
        if arguments[:2] == ["pr", "view"]:
            return (pull_requests[int(arguments[2])][0] if "body" in arguments else TITLE) + "\n"
        if gh_failure:
            raise gh_failure
        issue_path = next((argument for argument in arguments if "/issues/" in argument), None)
        if issue_path:
            return json.dumps([(issue_comments or {}).get(int(issue_path.split("/issues/")[1].split("/")[0]), [])])
        _description, pull_request_reviews, pull_request_comments = pull_requests[
            int(next(argument for argument in arguments if "/pulls/" in argument).split("/pulls/")[1].split("/")[0])]
        page = (pull_request_reviews if any(argument.endswith("/reviews?per_page=100") for argument in arguments)
                else pull_request_comments)
        return page if isinstance(page, str) else json.dumps([page])
    saved_gh, saved_parser = program.gh, program.parse_follow_up_request_blocks_from_message_text
    program.gh = fake_gh
    if read_back:
        program.parse_follow_up_request_blocks_from_message_text = read_back
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = program.main([str(NUMBER), PRINT_BLOCK])
    finally:
        program.gh, program.parse_follow_up_request_blocks_from_message_text = saved_gh, saved_parser
    return code, out.getvalue(), err.getvalue()


def round_record_comment(review_ids, settled_comment_ids=(), wording="every finding"):
    """A pull request conversation comment holding the fix-round program's round record for review_ids, naming
    settled_comment_ids as the findings the round settled; wording "without a commit" is the older record, which
    names none."""
    settled = (f" Settled findings' comment ids: {' '.join(map(str, settled_comment_ids)) or 'none'}."
               if wording == "every finding" else "")
    return {"id": 700, "body": f"Fix-round answered {wording}: frozen-head {'a' * 40}, reviews "
                               f"{' '.join(map(str, review_ids))}.{settled}\nPosted by the fix-round program's --check."}


def test_print_block_leaves_out_findings_a_fix_round_settled():
    # Pull request 6143's shape: round 1's changes-requested review graded two findings fix-later, the fix-round
    # fixed both, and the approving review of the fix graded a new one.
    reviews = [merge_lane_review(1, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\n**Blocking: 1**"),
               merge_lane_review(2)]
    comments = [merge_lane_comment(10, 1, "**Blocks** Fix the false success."),
                merge_lane_comment(11, 1, "**fix-later** (Codex finding 595d817ba829.) Check the exact stub."),
                merge_lane_comment(12, 1, "**fix-later** (Codex finding 6a42a72dc46d.) Name the case.", line=7),
                merge_lane_comment(13, 2, "**fix-later** (Codex finding 957f72454904.) Give the test a fresh launch.")]
    new_finding = ("1. fix-later: `scripts/thing.py:3`: (Codex finding 957f72454904.) Give the test a fresh "
                   "launch.\n")
    code, out, err = print_block(reviews, comments,
                                 issue_comments={NUMBER: [round_record_comment([1], [10, 11, 12])]})
    check(f"{PRINT_BLOCK} leaves out the findings a round record names as settled",
          code == 0 and err == "" and out == f"#follow_up_request pull request {NUMBER}\n" + new_finding, out + err)
    code, out, err = print_block(reviews, comments, issue_comments={NUMBER: [round_record_comment([1], [10, 11])]})
    check(f"{PRINT_BLOCK} keeps a finding of a recorded review that the round left for the follow-up",
          code == 0 and "595d817ba829" not in out and "6a42a72dc46d" in out and "957f72454904" in out, out + err)
    corrected = [round_record_comment([1], [10, 11, 12]), round_record_comment([1], [10, 11])]
    code, out, err = print_block(reviews, comments, issue_comments={NUMBER: corrected})
    check(f"{PRINT_BLOCK} reads a review from its latest round record, so a corrected record that leaves a finding "
          "for the follow-up keeps it in the block",
          code == 0 and "595d817ba829" not in out and "6a42a72dc46d" in out and "957f72454904" in out, out + err)
    fewer = [round_record_comment([1, 2], [10, 11, 12]), round_record_comment([2], [])]
    code, out, err = print_block(reviews, comments, issue_comments={NUMBER: fewer})
    check(f"{PRINT_BLOCK} lets a corrected record that names fewer reviews supersede the record it corrects, so the "
          "findings it no longer settles stay in the block",
          code == 0 and "595d817ba829" in out and "6a42a72dc46d" in out and "957f72454904" in out, out + err)
    code, out, err = print_block(reviews, comments,
                                 issue_comments={NUMBER: [round_record_comment([1], wording="without a commit")]})
    check(f"{PRINT_BLOCK} keeps every finding for a record in the older wording, which names none settled",
          code == 0 and "595d817ba829" in out and "6a42a72dc46d" in out and "957f72454904" in out, out + err)
    # A later review that still wants a settled finding posts it again.
    reposted = comments[:2] + [merge_lane_comment(14, 2, "**fix-later** (Codex finding 595d817ba829.) "
                                                         "Check the exact stub.")]
    code, out, err = print_block(reviews, reposted, issue_comments={NUMBER: [round_record_comment([1], [10, 11])]})
    check(f"{PRINT_BLOCK} prints a settled finding that a later review posts again",
          code == 0 and out == (f"#follow_up_request pull request {NUMBER}\n"
                                "1. fix-later: `scripts/thing.py:3`: (Codex finding 595d817ba829.) "
                                "Check the exact stub.\n"), out + err)
    unmarked = comments + [merge_lane_comment(15, 1, "Plain words with no mark.", line=9)]
    code, out, err = print_block(reviews, unmarked,
                                 issue_comments={NUMBER: [round_record_comment([1], [10, 11, 12])]})
    check(f"{PRINT_BLOCK} still refuses a comment with no category mark in a review a round record names",
          code == 1 and out == "" and "scripts/thing.py:9" in err and "does not open with a category mark" in err,
          out + err)
    withdrawn = [merge_lane_review(1, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\n**Blocking: 1**"),
                 merge_lane_review(2, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\n**Blocking: 1**"),
                 merge_lane_review(3)]
    code, out, err = print_block(withdrawn, [merge_lane_comment(20, 1, "**Blocks** Fix the false success."),
                                             merge_lane_comment(21, 1, "**fix-later** Recheck the cache."),
                                             merge_lane_comment(22, 2, "**Blocks** Fix the read-back."),
                                             merge_lane_comment(23, 2, "**dropped** Recheck the cache.")],
                                 issue_comments={NUMBER: [round_record_comment([2], [22])]})
    check(f"{PRINT_BLOCK} applies a recorded review's drop of an earlier finding",
          code == 0 and out == "" and err == "", out + err)
    # A replacement's first round records the findings it carried from the pull request it replaces.
    replaced = {41: ("", [merge_lane_review(5, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\n**Blocking: 1**"),
                          merge_lane_review(6, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\n**Blocking: 1**")],
                     [merge_lane_comment(50, 5, "**fix-later** Settled by the replacement's first round."),
                      merge_lane_comment(51, 6, "**fix-later** Settled by a round on the replaced pull request.",
                                         line=8)])}
    code, out, err = print_block(reviews, comments[:1], replaced=replaced,
                                 description="#replaces https://github.com/nedsnodes/nedsnodes/pull/41",
                                 issue_comments={NUMBER: [round_record_comment([1], [10, 50])],
                                                 41: [round_record_comment([6], [51])]})
    check(f"{PRINT_BLOCK} leaves out a carried finding the replacement's record settles, and one a replaced pull "
          "request's own record settles",
          code == 0 and out == "" and err == "", out + err)


NEW_ID_REFUSAL = "worded as 1 earlier finding(s) but with new Codex finding ids"


def merge_lane_review(review_id, state="APPROVED", body="APPROVE\n\nThe review body.", login="ned-review-merge"):
    return {"id": review_id, "user": {"login": login}, "state": state, "body": body}


def merge_lane_comment(comment_id, review_id, body, line=3, **extra):
    return {"id": comment_id, "pull_request_review_id": review_id, "path": "scripts/thing.py", "line": line,
            "body": body, "user": {"login": "ned-review-merge"}, **extra}


def test_print_block():
    code, out, err = print_block(
        [merge_lane_review(1), merge_lane_review(2, login="mac-claude")],
        [merge_lane_comment(10, 1, "**fix-later** Rename it."),
         merge_lane_comment(11, 1, "Thanks, fixed.", in_reply_to_id=10),
         merge_lane_comment(12, 2, "An unmarked remark of another account's review."),
         merge_lane_comment(13, 1, "**fix-later** File it.", line=None, original_line=9)])
    check(f"{PRINT_BLOCK} reads only merge-lane-2's reviews, leaves out replies, and gives an outdated "
          "comment its original line",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it.\n"
                                               "2. fix-later: `scripts/thing.py:9`: File it.\n"), out + err)
    code, out, err = print_block([merge_lane_review(1)], [merge_lane_comment(10, 1, "**Blocks** Fix it.")])
    check(f"{PRINT_BLOCK} with only fix-now findings prints nothing and exits 0",
          code == 0 and out == "" and err == "", out + err)
    code, out, err = print_block([merge_lane_review(1, state="CHANGES_REQUESTED"), merge_lane_review(2, login="other")],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")])
    check(f"{PRINT_BLOCK} refuses when merge-lane-2 has no approving review, saying when to run it again",
          code == 1 and out == "" and err == (
              f"REFUSED: ned-review-merge, merge-lane-2's GitHub account, has no approving review of pull request "
              f"{NUMBER}: merge-lane-2's review of pull request {NUMBER} is still running, or merge-lane-2 requested "
              "changes and has not yet approved the author's fixes. No #follow_up_request block was printed.\n"
              f"After ned-review-merge posts an approving review of pull request {NUMBER}, run: "
              f"python3 {program.PROGRAM} {NUMBER} {PRINT_BLOCK}\n"), err)
    posted_approval = {"state": program.load_script_beside_this_one(program.POSTING_PROGRAM_FILE_NAME)
                       .EVENT_STATES["COMMENT"], "body": "APPROVE\n\nThe review body."}
    code, out, err = print_block([merge_lane_review(1, **posted_approval)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")], author="ned-review-merge")
    check(f"{PRINT_BLOCK} reads merge-lane-2's approval posted as a COMMENT review on a pull request it opened",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it.\n"), out + err)
    code, out, err = print_block([merge_lane_review(1, **posted_approval)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")])
    check(f"{PRINT_BLOCK} does not read merge-lane-2's only review, a COMMENT review opening with APPROVE, as an "
          "approval on a pull request another account opened",
          code == 1 and out == "" and "has no approving review" in err, out + err)
    code, out, err = print_block([merge_lane_review(1, state="COMMENTED", body="REQUEST_CHANGES\n\n**Blocking: 1**")],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")], author="ned-review-merge")
    check(f"{PRINT_BLOCK} refuses when merge-lane-2's only COMMENT verdict requests changes",
          code == 1 and out == "" and "has no approving review" in err, out + err)
    code, out, err = print_block([merge_lane_review(1, state="CHANGES_REQUESTED"),
                                  merge_lane_review(2, state="COMMENTED", body="APPROVE\n\nA comment.")],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")])
    check(f"{PRINT_BLOCK} does not read a COMMENT review that opens with APPROVE, after a CHANGES_REQUESTED review, "
          "as an approval on a pull request another account opened",
          code == 1 and out == "" and "has no approving review" in err, out + err)
    code, out, err = print_block([merge_lane_review(1)], [merge_lane_comment(10, 1, "Rename it.")])
    check(f"{PRINT_BLOCK} refuses a merge-lane-2 comment with no mark, naming it, and says how to write the block "
          "by hand",
          code == 1 and out == "" and "comment on scripts/thing.py:3 of pull request 1964 does not open with a "
                                      "category mark" in err
          and f"the line #follow_up_request pull request {NUMBER}, then one line" in err
          and f"at the end of {program.MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR}: " in err, err)
    code, out, err = print_block([merge_lane_review(
        1, body="APPROVE\n\nBody.\n\nComments on lines outside this pull request's diff:\n- `a.py:4`: Unmarked.")], [])
    check(f"{PRINT_BLOCK} refuses an unmarked comment moved into the review body",
          code == 1 and "comment on a.py:4 of pull request 1964 does not open with a category mark" in err, err)
    code, out, err = print_block(None, None, gh_failure=program.StepFailed("gh api exited 1: HTTP 502"))
    check(f"{PRINT_BLOCK} reports a failed gh call as FAILED with exit 2",
          code == 2 and out == "" and err.startswith("FAILED: gh api exited 1: HTTP 502\n"), err)
    code, out, err = print_block("not json", [])
    check(f"{PRINT_BLOCK} reports gh output that is not a list of pages as FAILED with exit 2",
          code == 2 and err.startswith(f"FAILED: gh api pulls/{NUMBER}/reviews exited 0, but its output is not "
                                       "the JSON list of result pages that --paginate --slurp prints. The JSON decode error: "), err)
    code, out, err = print_block([{"id": 1}], [])
    check(f"{PRINT_BLOCK} reports a review without its expected fields as FAILED with exit 2",
          code == 2 and err.startswith(f"FAILED: GitHub's reviews of pull request {NUMBER} were not in the "
                                       "expected shape: KeyError"), err)
    without_state = merge_lane_review(2)
    del without_state["state"]
    code, out, err = print_block([without_state, merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")])
    check(f"{PRINT_BLOCK} prints the block when a merge-lane-2 review has no state but another review approves",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it.\n"), out + err)
    code, out, err = print_block([merge_lane_review(1, state="CHANGES_REQUESTED"), without_state],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it.")])
    check(f"{PRINT_BLOCK} prints nothing and fails with exit 2 when a merge-lane-2 review has no state and no "
          "readable review approves",
          code == 2 and out == "" and err.startswith("FAILED: GitHub returned a review by ned-review-merge without a "
                                                     "state, so its verdict cannot be read: "), out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding ba9876543210).")])
    check(f"{PRINT_BLOCK} refuses a later comment alike but for a new Codex finding id, which may be the earlier "
          "finding moved or a new finding worded alike, rather than print the earlier finding once",
          code == 1 and out == "" and "holds 1 fix-later finding(s) on scripts/thing.py worded as 1 earlier "
          "finding(s) but with new Codex finding ids" in err and "Its comments are on lines 3; the earlier findings "
          "are on lines 3." in err and "write the block by hand" in err, out + err)
    code, out, err = print_block([merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 1, "**fix-later** Rename it (Codex finding ba9876543210).", line=7)])
    check(f"{PRINT_BLOCK} prints both of one review's comments alike but for their Codex finding ids",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it (Codex finding "
                                               "0123456789ab).\n"
                                               "2. fix-later: `scripts/thing.py:7`: Rename it (Codex finding "
                                               "ba9876543210).\n"), out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding ba9876543210)."),
                                  merge_lane_comment(12, 2, "**fix-later** Rename it (Codex finding 5555aaaa5555).",
                                                     line=7)])
    check(f"{PRINT_BLOCK} refuses, printing nothing, when a later review has two comments alike but for their "
          "Codex finding ids and one earlier finding alike, naming the lines and saying how to write the block by hand",
          code == 1 and out == "" and "holds 2 fix-later finding(s) on scripts/thing.py worded as 1 earlier finding(s)"
          in err and "Its comments are on lines 3, 7; the earlier findings are on lines 3." in err
          and f"the line #follow_up_request pull request {NUMBER}, then one line" in err, out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding 5555aaaa5555).",
                                                     line=9),
                                  merge_lane_comment(12, 2, "**fix-later** Rename it (Codex finding 0123456789ab).")])
    check(f"{PRINT_BLOCK} pairs an earlier finding with its unchanged restatement, not with a new finding alike "
          "but for its Codex finding id that GitHub numbered first, and prints the new finding",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it (Codex finding "
                                               "0123456789ab).\n"
                                               "2. fix-later: `scripts/thing.py:9`: Rename it (Codex finding "
                                               "5555aaaa5555).\n"), out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding 5555aaaa5555).",
                                                     line=9),
                                  merge_lane_comment(12, 2, "**fix-later** Rename it (Codex finding ba9876543210).",
                                                     line=5)])
    check(f"{PRINT_BLOCK} refuses rather than guess by line which of two later comments, both alike but for new "
          "Codex finding ids, restates the earlier finding",
          code == 1 and out == "" and "worded as 1 earlier finding(s) but with new Codex finding ids" in err
          and "Its comments are on lines 9, 5" in err, out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa).",
                                                     line=10),
                                  merge_lane_comment(11, 1, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=15),
                                  merge_lane_comment(12, 2, "**fix-later** Rename it (Codex finding cccccccccccc).",
                                                     line=6),
                                  merge_lane_comment(13, 2, "**fix-later** Rename it (Codex finding eeeeeeeeeeee).",
                                                     line=11),
                                  merge_lane_comment(14, 2, "**fix-later** Rename it (Codex finding dddddddddddd).",
                                                     line=23)])
    check(f"{PRINT_BLOCK} refuses when two earlier findings alike but for their Codex finding ids are restated "
          "with new ids beside a new finding worded alike, rather than drop the new finding",
          code == 1 and out == "" and "holds 3 fix-later finding(s) on scripts/thing.py worded as 2 earlier "
          "finding(s)" in err and "Its comments are on lines 6, 11, 23; the earlier findings are on lines 10, 15." in err,
          out + err)
    code, out, err = print_block([merge_lane_review(3), merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa).",
                                                     line=10),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=110),
                                  merge_lane_comment(12, 3, "**fix-later** Rename it (Codex finding cccccccccccc).",
                                                     line=112),
                                  merge_lane_comment(13, 3, "**fix-later** Rename it (Codex finding dddddddddddd).",
                                                     line=12)])
    check(f"{PRINT_BLOCK} refuses at the second review when a finding moved with a new id, before a third review "
          "restates it again beside a new finding worded alike, rather than drop the new finding",
          code == 1 and out == "" and "review 2 of pull request 1964 holds 1 fix-later finding(s)" in err
          and "Its comments are on lines 110; the earlier findings are on lines 10." in err, out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa).",
                                                     line=10),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=110)])
    check(f"{PRINT_BLOCK} refuses a later review's one comment alike but for a new Codex finding id on another "
          "line, though one earlier finding alone is alike, rather than drop a new finding worded alike",
          code == 1 and out == "" and "Its comments are on lines 110; the earlier findings are on lines 10." in err,
          out + err)
    code, out, err = print_block([merge_lane_review(2), merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 2, "**fix-later** Rename it (Codex finding ba9876543210).",
                                                     line=5),
                                  merge_lane_comment(12, 2, "**fix-later** Rename it (Codex finding ba9876543210).",
                                                     line=5)])
    check(f"{PRINT_BLOCK} refuses a later review's two copies of one comment under one new Codex finding id, "
          "counted as one finding worded as the earlier one",
          code == 1 and out == "" and "holds 1 fix-later finding(s) on scripts/thing.py " + NEW_ID_REFUSAL in err
          and "Its comments are on lines 5, 5; the earlier findings are on lines 3." in err, out + err)
    code, out, err = print_block([merge_lane_review(1), merge_lane_review(2)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa)."),
                                  merge_lane_comment(20, 2, "**fix-later** Rename the helper (Codex finding "
                                                            "aaaaaaaaaaaa)."),
                                  merge_lane_comment(21, 2, "**fix-later** Rename it (Codex finding eeeeeeeeeeee).",
                                                     line=9)])
    check(f"{PRINT_BLOCK} refuses a later review's comment under an earlier finding's Codex finding id but worded "
          "differently, rather than print it again and drop a new finding worded as the earlier one",
          code == 1 and out == ""
          and ("line 3, under the Codex finding id of an earlier finding, in review 1 of pull request 1964 on line 3 "
               "of the same file, but worded differently") in err
          and "This comment's text: Rename the helper (Codex finding aaaaaaaaaaaa)." in err
          and "write the block by hand" in err, out + err)
    code, out, err = print_block([merge_lane_review(1), merge_lane_review(2)],
                                 [merge_lane_comment(10, 1, "**Blocks** Fix the leak (Codex finding aaaaaaaaaaaa)."),
                                  merge_lane_comment(20, 2, "**Blocks** Fix the reader's leak (Codex finding "
                                                            "aaaaaaaaaaaa).")])
    check(f"{PRINT_BLOCK} prints no block, and refuses nothing, for two differently worded blocking findings under "
          "one Codex finding id, which no block holds",
          code == 0 and out == "" and err == "", out + err)
    code, out, err = print_block([merge_lane_review(1), merge_lane_review(2)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename the helper (Codex finding "
                                                            "aaaaaaaaaaaa)."),
                                  merge_lane_comment(11, 1, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=7),
                                  merge_lane_comment(20, 2, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa)."),
                                  merge_lane_comment(21, 2, "**fix-later** Rename it (Codex finding cccccccccccc).",
                                                     line=7)])
    check(f"{PRINT_BLOCK} refuses when a later review's comment takes an earlier finding's Codex finding id with "
          "another earlier finding's wording, rather than pair a new finding under a third id and drop it",
          code == 1 and out == "" and "worded differently" in err, out + err)
    code, out, err = print_block([merge_lane_review(1), merge_lane_review(2)],
                                 [merge_lane_comment(10, 1, "**fix-later** The reader leaks its file (Codex finding "
                                                            "00c0c20c45bf)."),
                                  merge_lane_comment(20, 2, "**fix-later** The writer leaks its file (Codex finding "
                                                            "00c0c20c45bf).")])
    check(f"{PRINT_BLOCK} refuses two differently worded findings of two reviews that share a Codex finding id, "
          "which hashes only priority and heading, rather than print only the first",
          code == 1 and out == "" and "worded differently" in err, out + err)
    code, out, err = print_block([merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa)."),
                                  merge_lane_comment(11, 1, "**fix-later** Add a test for the rename (Codex finding "
                                                            "aaaaaaaaaaaa).", line=9)])
    check(f"{PRINT_BLOCK} prints both of one review's two differently worded comments under one Codex finding id",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it (Codex finding "
                                               "aaaaaaaaaaaa).\n"
                                               "2. fix-later: `scripts/thing.py:9`: Add a test for the rename "
                                               "(Codex finding aaaaaaaaaaaa).\n"), out + err)
    # The order a set of texts iterates in changes with PYTHONHASHSEED, so the case runs under several seeds, each
    # in an interpreter of its own that loads this file's helpers without running its cases.
    two_wordings_under_one_new_id = (
        "R, C = merge_lane_review, merge_lane_comment\n"
        "print(repr(print_block([R(1), R(2)], ["
        "C(10, 1, '**fix-later** Rename it (Codex finding aaaaaaaaaaaa).'), "
        "C(11, 1, '**fix-later** Add a test (Codex finding bbbbbbbbbbbb).', line=7), "
        "C(20, 2, '**fix-later** Add a test (Codex finding eeeeeeeeeeee).', line=8), "
        "C(21, 2, '**fix-later** Rename it (Codex finding eeeeeeeeeeee).', line=4)])))\n")
    helpers_only = Path(__file__).read_text().split("\nfor test in (")[0]
    # The source goes in on stdin: as one -c argument it would pass the kernel's limit on one argument's length.
    blocks = {subprocess.run([sys.executable, "-"], input=f"__file__ = {str(Path(__file__).resolve())!r}\n"
                             + helpers_only + "\n" + two_wordings_under_one_new_id,
                             capture_output=True, text=True, cwd=Path(__file__).resolve().parent.parent,
                             env={**os.environ, "PYTHONHASHSEED": seed}).stdout
              for seed in ("1", "2", "3", "4")}
    check(f"{PRINT_BLOCK} refuses a later review's two comments under one new Codex finding id, each alike but for "
          "that id an earlier finding, and refuses alike whatever PYTHONHASHSEED is",
          len(blocks) == 1 and next(iter(blocks)).startswith("(1, '', \"REFUSED: ")
          and NEW_ID_REFUSAL in next(iter(blocks)), repr(blocks))
    code, out, err = print_block([merge_lane_review(1), merge_lane_review(2), merge_lane_review(3)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa)."),
                                  merge_lane_comment(11, 1, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=7),
                                  merge_lane_comment(12, 1, "**fix-later** Rename it (Codex finding cccccccccccc).",
                                                     line=11),
                                  merge_lane_comment(20, 2, "**fix-later** Rename it (Codex finding bbbbbbbbbbbb).",
                                                     line=7),
                                  merge_lane_comment(21, 2, "**fix-later** Rename it (Codex finding cccccccccccc).",
                                                     line=11),
                                  merge_lane_comment(22, 2, "**fix-later** Rename it (Codex finding dddddddddddd).",
                                                     line=5),
                                  merge_lane_comment(30, 3, "**fix-later** Rename it (Codex finding aaaaaaaaaaaa).",
                                                     line=5),
                                  merge_lane_comment(31, 3, "**fix-later** Rename it (Codex finding dddddddddddd).",
                                                     line=5)])
    check(f"{PRINT_BLOCK} refuses at the second review, whose comment under a new Codex finding id is alike but "
          "for that id the one earlier finding no restatement took, before a third review can name both ids",
          code == 1 and out == "" and "review 2 of pull request 1964 holds 1 fix-later finding(s)" in err
          and "Its comments are on lines 5; the earlier findings are on lines 3." in err, out + err)
    code, out, err = print_block([merge_lane_review(1)],
                                 [merge_lane_comment(10, 1, "**fix-later** Rename it (Codex finding 0123456789ab)."),
                                  merge_lane_comment(11, 1, "**fix-later** Rename it Codex finding 0123456789ab.",
                                                     line=7)])
    check(f"{PRINT_BLOCK} prints once one review's two comments naming the same Codex finding id in two forms",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:3`: Rename it (Codex finding "
                                               "0123456789ab).\n"), out + err)
    code, out, err = print_block([merge_lane_review(1)], [merge_lane_comment(10, 1, "**fix-later** Rename it.")],
                                 read_back=lambda text: [])
    check(f"{PRINT_BLOCK} prints nothing and fails with exit 2 when its block does not read back as itself",
          code == 2 and out == "" and f"does not read back as itself, so the hook {program.FOLLOW_UP_REQUEST_BLOCK_SAVE_HOOK_PATH}, " in err
          and f"The block was not printed; write it by hand at the end of {program.MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR}.\n" in err, err)
    check("the save hook the read-back failure names is in this repository",
          (PROGRAM.parent.parent / program.FOLLOW_UP_REQUEST_BLOCK_SAVE_HOOK_PATH).is_file(), program.FOLLOW_UP_REQUEST_BLOCK_SAVE_HOOK_PATH)
    code, out, err = print_block([merge_lane_review(1)], [merge_lane_comment(10, 1, "**fix-later** Rename it.")],
                                 read_back=lambda text: (_ for _ in ()).throw(ValueError("unreadable")))
    check(f"{PRINT_BLOCK} fails with exit 2 when the parser refuses its block, quoting the parser",
          code == 2 and out == "" and "the block reads back as 'unreadable'" in err, err)


def test_print_block_exact_restatements_and_new_id_lookalikes():
    def block(*entries):
        return f"#follow_up_request pull request {NUMBER}\n" + "".join(
            f"{number}. fix-later: `scripts/thing.py:{line}`: {text}\n" for number, (line, text) in enumerate(entries, 1))

    def run(*reviews):
        """Each review is a list of (line, comment body after the **fix-later** mark, or the whole body when it opens
        with another mark); all but the last request changes."""
        review_list = [merge_lane_review(number, state="CHANGES_REQUESTED", body="REQUEST_CHANGES\n\nRound.")
                       for number in range(1, len(reviews))] + [merge_lane_review(len(reviews))]
        comments = [merge_lane_comment(100 + index, number, text if text.startswith("**") else f"**fix-later** {text}",
                                       line=line)
                    for index, (number, line, text) in enumerate(
                        (number, line, text) for number, posted in enumerate(reviews, 1) for line, text in posted)]
        return print_block(review_list, comments)

    rename, test_it = "Rename it (Codex finding aaaaaaaaaaaa).", "Add a test for the rename (Codex finding aaaaaaaaaaaa)."
    rename_bare = "Rename it Codex finding aaaaaaaaaaaa."
    both = block((3, rename), (9, test_it))
    reworded = "under the Codex finding id of an earlier finding"
    lookalike = "but with new Codex finding ids"
    cases = [
        ("restates both of review 1's findings under one Codex finding id word for word, and prints both",
         [[(3, rename), (9, test_it)], [(3, rename), (9, test_it)]], both),
        ("restates one of two findings under one Codex finding id word for word, and prints both",
         [[(3, rename), (9, test_it)], [(3, rename)]], both),
        ("restates one of two findings under one id twice on its line, once per Codex mark form, and prints both",
         [[(3, rename), (9, test_it)], [(3, rename), (3, rename_bare)]], both),
        ("restates both findings under one id, and one of them again with the bare Codex mark, and prints both",
         [[(3, rename), (9, test_it)], [(3, rename), (9, test_it), (3, rename_bare)]], both),
        ("restates both findings under one id and posts a third copy of one on another line, which is that "
         "finding, and prints both",
         [[(3, rename), (9, test_it)], [(3, rename), (9, test_it), (25, rename)]], both),
        ("takes a fourth review's copy of a finding's text and Codex finding id, on a line its sibling held, as "
         "that finding, and prints both",
         [[(3, rename), (9, test_it)], [(25, rename), (25, test_it)], [(3, rename), (25, test_it)], [(25, rename)]],
         both),
        ("takes both findings under one id moved word for word to other lines as those findings, and prints both",
         [[(3, rename), (9, test_it)], [(30, rename), (40, test_it)]], both),
        ("refuses a review that rewords a finding on its line and posts its old wording on another line",
         [[(3, rename)], [(3, "Rename it now (Codex finding aaaaaaaaaaaa)."), (25, rename)]], reworded),
        ("refuses a comment worded as one finding under another finding's Codex finding id, rather than drop the "
         "comment posted under a third id",
         [[(3, "Rename it (Codex finding aaaaaaaaaaaa)."), (9, "Delete it (Codex finding bbbbbbbbbbbb).")],
          [(9, "Rename it (Codex finding bbbbbbbbbbbb)."), (25, "Delete it (Codex finding cccccccccccc).")]],
         reworded),
        ("takes two findings alike but for their Codex finding ids, both moved keeping their ids, as those "
         "findings, and prints both",
         [[(3, "Rename it (Codex finding aaaaaaaaaaaa)."), (9, "Rename it (Codex finding bbbbbbbbbbbb).")],
          [(20, "Rename it (Codex finding aaaaaaaaaaaa)."), (30, "Rename it (Codex finding bbbbbbbbbbbb).")]],
         block((3, "Rename it (Codex finding aaaaaaaaaaaa)."), (9, "Rename it (Codex finding bbbbbbbbbbbb)."))),
        ("prints a finding moved word for word under its Codex finding id, and a comment alike but for a new id "
         "as a new finding",
         [[(3, rename)], [(20, rename), (30, "Rename it (Codex finding bbbbbbbbbbbb).")]],
         block((3, rename), (30, "Rename it (Codex finding bbbbbbbbbbbb)."))),
        ("refuses a later comment alike but for a new Codex finding id, posted in both Codex mark forms, which may "
         "be the finding moved or a new finding worded alike",
         [[(3, rename)], [(25, "Rename it (Codex finding bbbbbbbbbbbb)."), (25, "Rename it Codex finding bbbbbbbbbbbb.")]],
         lookalike),
        ("refuses a review that rewords a finding under its Codex finding id beside a new finding in its old wording",
         [[(3, rename)], [(3, "Rename the helper (Codex finding aaaaaaaaaaaa)."),
                          (9, "Rename it (Codex finding bbbbbbbbbbbb).")]], reworded),
        ("refuses a later comment in an earlier finding's wording under a new Codex finding id far from its line, "
         "rather than drop it as a restatement",
         [[(3, rename)], [(90, "Rename it (Codex finding bbbbbbbbbbbb).")]], lookalike),
        ("refuses a reworded restatement on another line that names the earlier finding's Codex finding id in its text",
         [[(3013, "Search the form that keeps the emphasis (Codex finding dddddddddddd).")],
          [(3631, "Codex finding eeeeeeeeeeee repeats Codex finding dddddddddddd: search the form that keeps "
                  "the emphasis, reworded.")]], reworded),
    ]
    dropped_in_round_1 = ("**fix-in-maintenance, dropped** From Codex finding aaaaaaaaaaaa (P2), dropped under "
                          "grading question 6. The handler prints a read warning. No one is asked to fix it.")
    dropped_in_round_2 = ("**dropped** From Codex finding bbbbbbbbbbbb (P2), dropped under grading question 6, the same "
                          "failure as round 1's Codex finding aaaaaaaaaaaa: The handler prints a read warning. No one is "
                          "asked to fix it.")
    cases += [
        ("prints no block for a dropped finding a later review drops again, reworded under the earlier finding's "
         "Codex finding id, as pull request 6138's two reviews did",
         [[(2404, dropped_in_round_1)], [(2423, dropped_in_round_2)]], ""),
        ("refuses a dropped comment reworded under the Codex finding id of an earlier finding not dropped, which "
         "may drop that finding or another",
         [[(2404, "The handler prints a read warning (Codex finding aaaaaaaaaaaa).")], [(2423, dropped_in_round_2)]],
         reworded),
    ]
    read_test = "Add a test for the reader (Codex finding cccccccccccc)."
    dropped_rename, dropped_helper = ("**dropped** Rename it (Codex finding aaaaaaaaaaaa).",
                                      "**dropped** Rename the helper (Codex finding aaaaaaaaaaaa).")
    cases += [
        ("prints the other findings when a later review drops a comment worded as an earlier dropped finding but "
         "under a new Codex finding id, since either reading asks nothing of anyone",
         [[(2404, "**dropped** The handler prints a read warning (Codex finding aaaaaaaaaaaa).")],
          [(2423, "**dropped** The handler prints a read warning (Codex finding bbbbbbbbbbbb)."), (50, read_test)]],
         block((50, read_test))),
        ("refuses a drop reworded under a dropped finding's Codex finding id when a later review regrades that "
         "finding fix-later and a fourth drops the reworded comment again, which may withdraw it",
         [[(3, dropped_rename)], [(3, dropped_helper)], [(3, rename)], [(3, dropped_helper)]], reworded),
        ("prints no block when a third review drops a finding a second review rewords fix-later under a dropped "
         "finding's Codex finding id, since the third drops it whichever finding it is",
         [[(3, dropped_rename)], [(3, "Rename the helper (Codex finding aaaaaaaaaaaa).")], [(3, dropped_helper)]], ""),
    ]
    for name, reviews, expected in cases:
        code, out, err = run(*reviews)
        if expected == "":
            check(f"{PRINT_BLOCK} {name}", code == 0 and err == "" and out == "", out + err)
        elif expected.startswith("#follow_up_request"):
            check(f"{PRINT_BLOCK} {name}", code == 0 and err == "" and out == expected, out + err)
        else:
            check(f"{PRINT_BLOCK} {name}", code == 1 and out == "" and expected in err
                  and "write the block by hand" in err, out + err)
    saved_limit = program.FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT
    program.FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT = 1
    try:
        code, out, err = run([(2404, "**dropped** The handler prints a read warning (Codex finding aaaaaaaaaaaa).")],
                             [(2423, "**dropped** The handler prints a read warning (Codex finding bbbbbbbbbbbb).")])
    finally:
        program.FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT = saved_limit
    check(f"{PRINT_BLOCK} refuses, as for readings that differ, when there are more readings than it may build",
          code == 1 and out == "" and lookalike in err and "write the block by hand" in err, out + err)
    # Three dropped pairs that agree give 8 readings, while the readings left to build never pass 4 at once.
    warnings = ("The handler prints a read warning", "The reader skips a blank line", "The writer leaves a temp file")
    program.FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT = 4
    try:
        code, out, err = run([(10 * number, f"**dropped** {text} (Codex finding {'abc'[number] * 12}).")
                              for number, text in enumerate(warnings)],
                             [(10 * number + 5, f"**dropped** {text} (Codex finding {'def'[number] * 12}).")
                              for number, text in enumerate(warnings)])
    finally:
        program.FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT = saved_limit
    check(f"{PRINT_BLOCK} refuses once it has built as many readings as the limit with more left, though every "
          "reading so far printed the same block",
          code == 1 and out == "" and lookalike in err and "write the block by hand" in err, out + err)


def test_print_block_with_replaced_pull_requests():
    link = "https://github.com/nedsnodes/nedsnodes/pull/"
    replaced = {1900: (f"#replaces {link}1800", [merge_lane_review(5, state="CHANGES_REQUESTED")],
                       [merge_lane_comment(50, 5, "**Blocks** Fix it."),
                        merge_lane_comment(51, 5, "**fix-later** Old finding.", line=7),
                        merge_lane_comment(52, 5, "**fix-later** Rename it.")]),
                1800: ("", [merge_lane_review(4, state="COMMENTED")],
                       [merge_lane_comment(40, 4, "**fix-later** Oldest finding.", line=2)])}
    code, out, err = print_block([merge_lane_review(1)], [merge_lane_comment(10, 1, "**fix-later** Rename it.")],
                                 description=f"Text.\n#replaces {link}1900\n", replaced=replaced)
    check(f"{PRINT_BLOCK} puts the replaced pull requests' findings first, oldest first, leaves out their blocking "
          "findings, and prints a restated finding once",
          code == 0 and err == "" and out == (f"#follow_up_request pull request {NUMBER}\n"
                                               "1. fix-later: `scripts/thing.py:2`: Oldest finding.\n"
                                               "2. fix-later: `scripts/thing.py:7`: Old finding.\n"
                                               "3. fix-later: `scripts/thing.py:3`: Rename it.\n"), out + err)
    replaced[1800] = ("", [merge_lane_review(4, state="COMMENTED")], [merge_lane_comment(40, 4, "Unmarked.")])
    code, out, err = print_block([merge_lane_review(1)], [], description=f"#replaces {link}1900", replaced=replaced)
    check(f"{PRINT_BLOCK} refuses an unmarked comment of a replaced pull request, naming that pull request",
          code == 1 and out == "" and "comment on scripts/thing.py:3 of pull request 1800 does not open" in err, err)
    code, out, err = print_block([merge_lane_review(1)], [], description="#replaces the old one")
    check(f"{PRINT_BLOCK} refuses a #replaces line with no link, printing no block",
          code == 1 and out == "" and "has the line `#replaces the old one`" in err
          and err.rstrip().endswith("No #follow_up_request block was printed."), err)


ISSUE_LINK = "https://github.com/nedsnodes/nedsnodes/issues/77"
ISSUE_INTRO = "The fix-later findings of pull request 1964."


def issue_body(*boxes):
    """A fix-later findings issue body whose box lines are boxes, each "- [ ] " or "- [x] " followed by a line."""
    return ISSUE_INTRO + "\n\n" + "\n".join(boxes) + "\n"


BOX_1, BOX_2 = (f"- [ ] {line}" for line in BLOCK.splitlines()[1:])


def issues_json(body, number=77, title=f"Follow-ups of PR {NUMBER}"):
    return json.dumps([{"number": number, "title": title, "body": body}])


def issue_calls(case, before=0):
    return [call for call in case.gh_calls()[before:] if call.startswith("issue ")]


def edited_body(call):
    return call.split(" --body ", 1)[1]


def test_answers_write_the_fix_later_findings_issue():
    case = Case()
    try:
        worktree = started(case)
        issues = issues_json(issue_body(BOX_1, BOX_2))
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed on main",
                                  FAKE_GH_ISSUES=issues)
        calls = issue_calls(case)
        check("record-finding-leave-out-reason ticks the finding's box on the open fix-later findings issue, leaves the "
              "other box open and the issue open, then records the reason",
              code == 0 and out.startswith(f"Ticked finding 1's box on {ISSUE_LINK}.\n")
              and calls[0] == ISSUE_LIST_CALL and len(calls) == 4 and calls[1] == calls[3] == ISSUE_VIEW_CALL
              and calls[2].startswith("issue edit 77 --repo nedsnodes/nedsnodes --body ")
              and edited_body(calls[2]) == issue_body("- [x]" + BOX_1[len("- [ ]"):], BOX_2)
              and case.answers()["answers"]["1"] == {"reason": "fixed on main"}, f"{calls}\n{out}{err}")
    finally:
        case.close()

    case = Case()
    try:
        worktree = started(case)
        ticked_2 = "- [x]" + BOX_2[len("- [ ]"):]
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed",
                                  FAKE_GH_ISSUES=issues_json(issue_body(BOX_1, ticked_2).replace("\n", "\r\n")))
        calls = issue_calls(case)
        check("a tick that leaves every box ticked closes the issue, and an issue body with CRLF line ends is read",
              code == 0 and out.startswith(f"Ticked finding 1's box on {ISSUE_LINK}, and closed the issue, since every "
                                           "box is ticked.\n")
              and calls[-1] == "issue close 77 --repo nedsnodes/nedsnodes", f"{calls}\n{out}{err}")
    finally:
        case.close()

    for label, environment, words in (
            ("gh issue list that fails", {"FAKE_GH_ISSUE_LIST_FAILS": "1"}, "FAILED: gh issue list exited 1: HTTP 502"),
            ("gh issue list output that is not JSON", {"FAKE_GH_ISSUES": "not json"},
             "FAILED: gh issue list exited 0, but its output is not the JSON list of issues it prints: "),
            ("gh issue view output that is not JSON", {"FAKE_GH_ISSUE_VIEW_OUTPUT": "not json"},
             "FAILED: gh issue view 77 exited 0, but its output is not the JSON object with the issue's body it prints: "),
            ("gh issue edit that fails", {"FAKE_GH_ISSUE_EDIT_FAILS": "1"}, "FAILED: gh issue edit exited 1: HTTP 502"),
            ("gh issue close that fails", {"FAKE_GH_ISSUE_CLOSE_FAILS": "1"},
             f"FAILED: {ISSUE_LINK} has every box ticked, after this run wrote its boxes, but closing it failed: "
             "gh issue close exited 1: HTTP 502")):
        case = Case()
        try:
            worktree = started(case)
            issues = issues_json(issue_body(BOX_1, "- [x]" + BOX_2[len("- [ ]"):]))
            code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed",
                                      **{"FAKE_GH_ISSUES": issues, **environment})
            check(f"{label} fails record-finding-leave-out-reason with exit 2 and records nothing, so the same command "
                  "can run again", code == 2 and err.startswith(words) and "answers" not in case.answers(), out + err)
            code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed",
                                      FAKE_GH_ISSUES=issues)
            check(f"after {label}, the same command run again ticks the box and records the reason",
                  code == 0 and case.answers()["answers"]["1"] == {"reason": "fixed"}, out + err)
        finally:
            case.close()

    case = Case()
    try:
        worktree = started(case)
        code, out, err = case.run(worktree, "record-finding-leave-out-reason", "1", "--reason", "fixed",
                                  FAKE_GH_ISSUES=issues_json(issue_body(BOX_1, BOX_2), title="Follow-ups of PR 1965"))
        check("a pull request whose only open fix-later findings issue is another pull request's gets no tick and no "
              "word about it, and the reason is recorded",
              code == 0 and len(issue_calls(case)) == 1
              and out == "Recorded finding 1 of pull request 1964's follow-up request as left out.\n"
                         "Finding 2 has no answer yet.\n" and case.answers()["answers"]["1"] == {"reason": "fixed"},
              out + err)
    finally:
        case.close()

    declined = "record-finding-declined-but-still-wanted"
    case = Case()
    try:
        worktree = started(case)
        issues = issues_json(issue_body(BOX_1, BOX_2))
        code, out, err = case.run(worktree, declined, "1", "--reason", "  ", FAKE_GH_ISSUES=issues)
        check(f"{declined} refuses an empty reason, posting nothing",
              code == 1 and "--reason is empty, so nothing was recorded for finding 1." in err
              and f"{declined} 1 --reason \"<why>\"" in err and not issue_calls(case), err)
        code, out, err = case.run(worktree, declined, "1", "--reason", "too large\nfor now")
        check(f"{declined} refuses when the pull request has no open fix-later findings issue, recording nothing and "
              "saying to record a leave-out reason instead",
              code == 1 and f"No open issue is titled \"Follow-ups of PR {NUMBER}\", so the reason has no fix-later "
                            "findings issue to go on, and nothing was recorded for finding 1." in err
              and "record-finding-leave-out-reason 1 --reason" in err and "answers" not in case.answers(), err)
        code, out, err = case.run(worktree, declined, "1", "--reason", "too large", FAKE_GH_ISSUES=issues,
                                  FAKE_GH_ISSUE_COMMENT_FAILS="1")
        check(f"gh issue comment that fails fails {declined} with exit 2, recording nothing",
              code == 2 and err.startswith("FAILED: gh issue comment exited 1: HTTP 502")
              and "answers" not in case.answers(), out + err)
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, declined, "1", "--reason", "too large\nfor now", FAKE_GH_ISSUES=issues)
        check(f"{declined} posts the reason as a comment on the issue, leaves the box open, and records the reason",
              code == 0 and issue_calls(case, before) == [
                  ISSUE_LIST_CALL, "issue comment 77 --repo nedsnodes/nedsnodes --body Finding 1 is declined in this "
                                   "follow-up but still wanted, so its box stays open: too large for now"]
              and out == f"Posted the reason on {ISSUE_LINK} and recorded finding 1 of pull request 1964's follow-up "
                         "request as declined but still wanted; its box stays open.\nFinding 2 has no answer yet.\n"
              and case.answers()["answers"]["1"] == {"declined_but_still_wanted": "too large for now"}, out + err)
        code, out, err = case.run(worktree, declined, "1", "--reason", "again", FAKE_GH_ISSUES=issues)
        check(f"{declined} refuses a finding that already has an answer",
              code == 1 and "already has an answer, so nothing was recorded" in err, err)
        case.run(worktree, "record-finding-leave-out-reason", "2", "--reason", "fixed")
        code, out, err = case.run(worktree, "finish-and-print-merge-lane-2-message")
        check("finish accepts a declined finding as answered and names it in the message for merge-lane-2",
              code == 0 and "\n1. Declined in this follow-up but still wanted, its box left open on the fix-later "
                            "findings issue: too large for now\n" in out, out + err)
    finally:
        case.close()

    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        description = case.write_description()
        earlier = BOX_1 + " (follow-up pull request https://github.com/nedsnodes/nedsnodes/pull/1999)"
        issues = issues_json(issue_body(earlier, BOX_2))
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_ISSUES=issues, FAKE_GH_ISSUE_EDIT_FAILS="1")
        check("open-pull-request whose gh issue edit fails is FAILED with exit 2, naming the opened pull request, "
              "recording no link and keeping the title and description file",
              code == 2 and err.startswith(f"FAILED: Opened {LINK}, but its link was not recorded and {description} "
                                           "is kept, because gh issue edit exited 1: HTTP 502")
              and "answers" not in case.answers() and description.exists(), out + err)
        before = len(case.gh_calls())
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_ISSUES=issues, FAKE_GH_CREATE_ERROR=ALREADY_OPEN)
        calls = issue_calls(case, before)
        check("the same open-pull-request run again writes the pull request's link at the end of the finding's box line, "
              "in place of the link written there before, leaves the box open, and records the link",
              code == 0 and len(calls) == 4
              and edited_body(calls[2]) == issue_body(
                  BOX_1 + f" (follow-up pull request {OPEN_LINK})", BOX_2)
              and f"Wrote {OPEN_LINK} on the box of finding 1 on {ISSUE_LINK}; the merge batch ticks it when "
                  f"{OPEN_LINK} merges.\n" in out
              and case.answers()["answers"]["1"] == {"link": OPEN_LINK, "branch": "topic-one"}, f"{calls}\n{out}{err}")
    finally:
        case.close()

    case = Case()
    try:
        worktree = started(case)
        case.commit_change()
        case.write_description()
        ticked_2 = "- [x]" + BOX_2[len("- [ ]"):]
        code, out, err = case.run(worktree, "open-pull-request", FAKE_GH_ISSUES=issues_json(issue_body(BOX_1, BOX_2)),
                                  FAKE_GH_ISSUE_VIEW_BODY=issue_body(BOX_1, ticked_2))
        edits = [call for call in issue_calls(case) if call.startswith("issue edit ")]
        check("open-pull-request builds the body it writes from a read made just before the write, so a box another "
              "command ticked after the issue list stays ticked",
              code == 0 and len(edits) == 1
              and edited_body(edits[0]) == issue_body(BOX_1 + f" (follow-up pull request {LINK})", ticked_2),
              f"{edits}\n{out}{err}")
    finally:
        case.close()


TICK_AND_FILE = program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND
MERGED_BOX_LINK = f" (follow-up pull request {FOLLOWED_UP_LINK})"


def tick_and_file(reviews, comments, issues=(), labels=("follow-up", "high-priority"), failing=(), create_output=None,
                  label_list_output=None, view_bodies=None, author="reboot-test"):
    """Run TICK_AND_FILE in process for pull request NUMBER by reboot-test, gh answering with merge-lane-2's reviews
    and comments, the open fix-later findings issues as (number, title, body), and labels; each gh call whose first
    two words are in failing fails. gh issue view gives an issue's body as the last gh issue edit wrote it, or as listed;
    view_bodies maps an issue number to the bodies its views give first, in turn. Return (exit code, stdout, stderr,
    the gh calls other than the reviews' reads)."""
    calls = []
    bodies = {str(number): body for number, _title, body in issues}
    views = {str(number): list(given) for number, given in (view_bodies or {}).items()}

    def fake_gh(arguments, timeout_seconds=None):
        words = " ".join(arguments[:2])
        if words in ("issue list", "issue view", "issue edit", "issue close", "issue create", "label list", "label create"):
            calls.append(arguments)
            if words in failing:
                raise program.StepFailed(f"gh {words} exited 1: HTTP 502")
            if words == "issue list":
                return json.dumps([{"number": number, "title": title, "body": body} for number, title, body in issues])
            if words == "issue view":
                given = views.get(arguments[2])
                return json.dumps({"body": given.pop(0) if given else bodies[arguments[2]]})
            if words == "issue edit":
                bodies[arguments[2]] = arguments[arguments.index("--body") + 1]
            if words == "label list":
                return label_list_output if label_list_output is not None else json.dumps([{"name": name} for name in labels])
            if words == "issue create":
                return create_output if create_output is not None else ("https://github.com/nedsnodes/nedsnodes/issues/90\n")
            return ""
        if arguments[:2] == ["pr", "view"]:
            return "another-seat-account\n\n"
        page = (reviews if any(argument.endswith("/reviews?per_page=100") for argument in arguments) else comments)
        return json.dumps([page])
    saved_gh = program.gh
    program.gh = fake_gh
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = program.main([str(NUMBER), TICK_AND_FILE, "--author-agent-seat", author])
    finally:
        program.gh = saved_gh
    return code, out.getvalue(), err.getvalue(), calls


def test_tick_and_file():
    lane = [merge_lane_review(1)]
    findings = [merge_lane_comment(10, 1, "**fix-later** Rename it."),
                merge_lane_comment(11, 1, "**fix-in-maintenance, nit** Spell it right.", line=4),
                merge_lane_comment(12, 1, "**dropped** It never happens.", line=5)]
    block = (f"#follow_up_request pull request {NUMBER}\n1. fix-later: `scripts/thing.py:3`: Rename it.\n"
             "2. fix-later: `scripts/thing.py:4`: Spell it right.\n")
    other = ("- [ ] 1. fix-later: `a.py:1`: Answered by the merge." + MERGED_BOX_LINK,
             "- [ ] 2. fix-later: `a.py:2`: Answered by a pull request whose number starts the same."
             f" (follow-up pull request {FOLLOWED_UP_LINK}5)",
             f"- [ ] 3. fix-later: `a.py:3`: Quotes {FOLLOWED_UP_LINK} but awaits another pull request."
             " (follow-up pull request https://github.com/nedsnodes/nedsnodes/pull/1)")
    done = ("- [x] 1. fix-later: `b.py:1`: Left out.", "- [ ] 2. fix-later: `b.py:2`: Answered." + MERGED_BOX_LINK)
    code, out, err, calls = tick_and_file(lane, findings, issues=[(70, "Follow-ups of PR 1900", issue_body(*other)),
                                                                  (71, "Follow-ups of PR 1901", issue_body(*done)),
                                                                  (72, "Follow-ups of PR 1902", issue_body(BOX_1))])
    edits = {call[2]: call[call.index("--body") + 1] for call in calls if call[:2] == ["issue", "edit"]}
    check(f"{TICK_AND_FILE} ticks each open box whose line ends with the merged pull request's link, leaves a box "
          "naming another pull request open, a link with a longer number or quoted in the finding included, and "
          "leaves an issue with no such box unedited",
          code == 0 and set(edits) == {"70", "71"}
          and edits["70"] == issue_body("- [x]" + other[0][len("- [ ]"):], other[1], other[2])
          and edits["71"] == issue_body(done[0], "- [x]" + done[1][len("- [ ]"):]), f"{calls}\n{err}")
    check(f"{TICK_AND_FILE} closes the issue whose boxes are then all ticked, and says what it ticked and closed on "
          "stderr",
          ["issue", "close", "71", "--repo", "nedsnodes/nedsnodes"] in calls
          and not any(call[:3] == ["issue", "close", "70"] for call in calls)
          and f"Ticked the boxes naming {FOLLOWED_UP_LINK} on https://github.com/nedsnodes/nedsnodes/issues/71, and "
              "closed the issue, since every box is ticked.\n" in err, f"{calls}\n{err}")
    create = next((call for call in calls if call[:2] == ["issue", "create"]), [])
    body = create[create.index("--body") + 1] if "--body" in create else ""
    check(f"{TICK_AND_FILE} files the merged pull request's fix-later findings issue, titled and labelled, naming "
          "the author agent-seat, one box per line of the block, dropped findings left out, and prints the block "
          "with the issue's link after it",
          code == 0 and create[:7] == ["issue", "create", "--repo", "nedsnodes/nedsnodes", "--title",
                                       f"Follow-ups of PR {NUMBER}", "--label"] and create[7] == "follow-up"
          and f"merge-lane-2 merged {FOLLOWED_UP_LINK}, by reboot-test." in body
          and body.endswith("\n\n- [ ] 1. fix-later: `scripts/thing.py:3`: Rename it.\n"
                            "- [ ] 2. fix-later: `scripts/thing.py:4`: Spell it right.\n")
          and "never happens" not in body
          and out == block + "Fix-later findings issue: https://github.com/nedsnodes/nedsnodes/issues/90\n"
          and not any(call[:2] == ["label", "create"] for call in calls), f"{calls}\n{out}{err}")
    [request] = program.parse_follow_up_request_blocks_from_message_text(out)
    check(f"what {TICK_AND_FILE} prints reads back as the block alone, the issue's link outside it",
          request.text == block, out)

    code, out, err, calls = tick_and_file(lane, [merge_lane_comment(10, 1, "**Blocks** Fix it.")])
    check(f"{TICK_AND_FILE} with no fix-later finding files no issue and prints nothing",
          code == 0 and out == "" and not any(call[:2] == ["issue", "create"] for call in calls), f"{calls}\n{out}")

    code, out, err, calls = tick_and_file(lane, findings, issues=[(88, f"Follow-ups of PR {NUMBER}", issue_body(BOX_1))])
    check(f"{TICK_AND_FILE} run again after a filed issue prints the open issue's link and files no second one",
          code == 0 and out == block + "Fix-later findings issue: https://github.com/nedsnodes/nedsnodes/issues/88\n"
          and not any(call[:2] in (["issue", "create"], ["label", "list"]) for call in calls), f"{calls}\n{out}")

    code, out, err, calls = tick_and_file(lane, findings, labels=("high-priority",))
    check(f"{TICK_AND_FILE} makes the follow-up label when it is missing, then files the issue",
          code == 0 and ["label", "create", "follow-up", "--repo", "nedsnodes/nedsnodes", "--description",
                         program.FIX_LATER_FINDINGS_ISSUE_LABEL_DESCRIPTION] in calls
          and calls.index(next(call for call in calls if call[:2] == ["label", "create"]))
          < calls.index(next(call for call in calls if call[:2] == ["issue", "create"]))
          and "Made the label follow-up, which was missing." in err, f"{calls}\n{err}")

    # gh label list prints nothing, not [], when no label matches its --search.
    code, out, err, calls = tick_and_file(lane, findings, label_list_output="")
    check(f"{TICK_AND_FILE} makes the follow-up label when gh label list prints nothing, then files the issue",
          code == 0 and any(call[:2] == ["label", "create"] for call in calls)
          and any(call[:2] == ["issue", "create"] for call in calls), f"{calls}\n{err}")

    code, out, err, calls = tick_and_file(lane, findings, labels=("high-priority",), failing=("label create",))
    check(f"{TICK_AND_FILE} reports a failed label create with exit 2, after printing the block, and files no issue",
          code == 2 and out == block
          and err.startswith("FAILED: the label follow-up is missing and making it failed, so no fix-later findings "
                             "issue was filed: gh label create exited 1: HTTP 502")
          and not any(call[:2] == ["issue", "create"] for call in calls), f"{calls}\n{out}{err}")

    for failing, words in (("issue list", "FAILED: gh issue list exited 1: HTTP 502"),
                           ("issue edit", "FAILED: gh issue edit exited 1: HTTP 502"),
                           ("issue close", "FAILED: https://github.com/nedsnodes/nedsnodes/issues/71 has every box "
                                           "ticked, after this run wrote its boxes, but closing it failed: gh issue "
                                           "close exited 1: HTTP 502")):
        code, out, err, calls = tick_and_file(lane, findings, issues=[(71, "Follow-ups of PR 1901", issue_body(*done))],
                                              failing=(failing,))
        check(f"{TICK_AND_FILE} whose gh {failing} fails exits 2, says so, and files nothing, so the same command can "
              "run again",
              code == 2 and out == "" and err.startswith(words)
              and not any(call[:2] == ["issue", "create"] for call in calls), f"{calls}\n{out}{err}")
    for label, options, words in (
            ("gh issue create that fails", {"failing": ("issue create",)}, "FAILED: gh issue create exited 1: HTTP 502"),
            ("gh issue create that prints no issue link", {"create_output": "Created.\n"},
             "FAILED: gh issue create exited 0 but printed no issue link: 'Created.'"),
            ("gh label list output that is not JSON", {"label_list_output": "not json"},
             "FAILED: gh label list exited 0, but its output is not the JSON list of labels it prints: ")):
        code, out, err, calls = tick_and_file(lane, findings, **options)
        check(f"{TICK_AND_FILE} with {label} exits 2 after printing the block, and prints no issue link",
              code == 2 and out == block and err.startswith(words), f"{calls}\n{out}{err}")
    code, out, err, calls = tick_and_file(lane, findings, create_output="Created.\n")
    check(f"{TICK_AND_FILE} with gh issue create that prints no issue link says to look for the issue before running "
          "again", f"Look for an open issue titled \"Follow-ups of PR {NUMBER}\"" in err, err)
    done_ticked = issue_body(done[0], "- [x]" + done[1][len("- [ ]"):])
    code, out, err, calls = tick_and_file(lane, findings, issues=[(71, "Follow-ups of PR 1901", done_ticked),
                                                                  (72, "Follow-ups of PR 1902", issue_body(BOX_1))])
    check(f"{TICK_AND_FILE} run again after a run that ticked an issue's last box and failed to close it closes "
          "that issue, though this run edits nothing on it, and leaves an issue with an open box open",
          code == 0 and ["issue", "close", "71", "--repo", "nedsnodes/nedsnodes"] in calls
          and not any(call[:2] == ["issue", "edit"] or call[:3] == ["issue", "close", "72"] for call in calls)
          and "Closed https://github.com/nedsnodes/nedsnodes/issues/71, since every box is ticked.\n" in err,
          f"{calls}\n{err}")

    ticked_by_another = issue_body(other[0], "- [x]" + other[1][len("- [ ]"):], other[2])
    code, out, err, calls = tick_and_file(lane, findings, issues=[(70, "Follow-ups of PR 1900", issue_body(*other))],
                                          view_bodies={70: [ticked_by_another]})
    edits = [call[call.index("--body") + 1] for call in calls if call[:2] == ["issue", "edit"]]
    check(f"{TICK_AND_FILE} builds each body it writes from a read made just before the write, so a box another "
          "command ticked after the issue list stays ticked",
          code == 0 and edits == [issue_body("- [x]" + other[0][len("- [ ]"):], "- [x]" + other[1][len("- [ ]"):],
                                             other[2])], f"{calls}\n{err}")

    overwritten = issue_body(*other)
    code, out, err, calls = tick_and_file(lane, findings, issues=[(70, "Follow-ups of PR 1900", issue_body(*other))],
                                          view_bodies={70: [issue_body(*other), overwritten]})
    ticked_again = issue_body("- [x]" + other[0][len("- [ ]"):], other[1], other[2])
    check(f"{TICK_AND_FILE} whose write another command's whole-body write undoes reports, with exit 2, the box "
          "that is no longer ticked and the gh issue edit command that ticks it again",
          code == 2 and err.startswith("FAILED: wrote https://github.com/nedsnodes/nedsnodes/issues/70, but read back, "
                                       "the box of finding 1 is no longer ticked: another command wrote the issue's "
                                       "whole body at the same time, over this one")
          and "Run this, which ticks it again and changes nothing else: "
              + shlex.join(["gh", "issue", "edit", "70", "--repo", "nedsnodes/nedsnodes", "--body", ticked_again])
              + "\nThen run the same command again." in err, f"{calls}\n{err}")

    code, out, err, calls = tick_and_file(lane, findings, author="not-named")
    create = next((call for call in calls if call[:2] == ["issue", "create"]), [])
    body = create[create.index("--body") + 1] if "--body" in create else ""
    check(f"{TICK_AND_FILE} given the author not-named, as a merge-queue line with no author has, leaves the author "
          "clause out of the issue",
          code == 0 and body.startswith(f"merge-lane-2 merged {FOLLOWED_UP_LINK}. Each box"), body)

    code, out, err, calls = tick_and_file([merge_lane_review(1, state="CHANGES_REQUESTED")], findings,
                                          issues=[(71, "Follow-ups of PR 1901", issue_body(*done))])
    check(f"{TICK_AND_FILE} ticks the boxes the merge answers even when the merged pull request's block is refused",
          code == 1 and any(call[:3] == ["issue", "close", "71"] for call in calls)
          and "has no approving review" in err, f"{calls}\n{err}")


for test in (test_open_records_the_text_before_changing_github_so_a_run_again_gives_no_other,
             test_open_after_the_pull_request_closed_opens_its_replacement_with_the_file_s_text,
             test_open_with_recorded_text_keeps_it_with_a_notice_when_the_branch_s_pull_requests_cannot_be_listed,
             test_next_step_after_the_text_was_recorded_points_to_gh_pr_edit,
             test_help, test_block_parsing, test_print_block, test_print_block_exact_restatements_and_new_id_lookalikes,
             test_print_block_leaves_out_findings_a_fix_round_settled,
             test_print_block_with_replaced_pull_requests, test_brief_text, test_no_saved_block, test_start,
             test_open_refusals, test_open, test_build_pull_request_description_ending_with_follow_up_request_line,
             test_new_shared_names_wait_for_the_dispatching_agent,
             test_open_pushes_the_checked_out_recorded_branch_not_the_last,
             test_open_failures, test_open_passes_on_what_a_push_that_succeeds_prints,
             test_open_gh_pr_create_second_try_and_gh_pr_list, test_open_finds_pull_request_already_open,
             test_open_records_nothing_when_the_ready_for_review_program_refuses,
             test_open_keeps_what_another_subcommand_wrote_while_the_ready_for_review_program_ran,
             test_open_names_the_link_when_the_records_cannot_be_read_again_or_written,
             test_open_run_again_gives_the_pull_request_no_other_text_than_it_was_given,
             test_open_names_the_opened_link_when_the_title_and_description_file_cannot_be_read_after_a_record_failed,
             test_open_run_again_on_the_next_topic_branch_after_a_switch_opens_that_branch_with_its_own_text,
             test_open_recording_a_second_finding_after_the_file_was_rewritten_leaves_the_pull_request_and_the_file,
             test_open_on_a_branch_name_used_again_after_a_recorded_link_gets_the_file_s_text,
             test_start_replaces_the_entry_of_a_branch_name_used_again_so_its_given_text_goes,
             test_open_names_the_opened_link_when_the_branches_file_cannot_be_read_again,
             test_open_prints_the_ready_for_review_program_messages_without_its_test_runner_output,
             test_open_when_the_ready_for_review_program_cannot_start_or_is_killed,
             test_open_records_nothing_when_a_new_follow_up_request_was_saved_meanwhile,
             test_start_refuses_before_the_switch,
             test_start_keeps_what_another_subcommand_wrote_during_the_switch,
             test_push_time_limit_is_the_pre_push_conflict_check_budget_plus_120_seconds,
             test_open_title_and_description_file_removal_failure,
             test_leave_out_and_finish, test_three_findings, test_waiting_for_user_ruling,
             test_state_failures, test_a_write_that_fails_partway_leaves_each_state_file_as_it_was,
             test_a_new_request_whose_save_fails_leaves_the_old_request_and_its_answers, test_clean_up, test_clean_up_goes_on_past_each_worktree_and_branch,
             test_clean_up_failure, test_clean_up_run_from_inside_a_worktree_it_removes, test_next_step, test_next_step_branch_choice,
             test_answers_write_the_fix_later_findings_issue, test_tick_and_file):
    test()

print(f"FAILED: {len(failures)} failed" if failures else "PASSED: 0 failed")
sys.exit(1 if failures else 0)
