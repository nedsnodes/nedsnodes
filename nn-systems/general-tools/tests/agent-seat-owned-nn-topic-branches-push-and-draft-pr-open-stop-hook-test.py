#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook.py.

Each test runs the hook as Claude Code does, as a program reading the Stop payload on stdin, in a
real clone of a bare origin made in a temporary directory, with a fake `gh` first on PATH that
records its calls and answers as the test sets.
"""

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
HOOK = REPO_ROOT / "nn-systems" / "general-tools" / "agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook.py"
SEAT = "test-seat"

_specification = importlib.util.spec_from_file_location(
    "worktree_owner_file_read_and_write", REPO_ROOT / "scripts" / "worktree-owner-file-read-and-write.py")
worktree_owner_file = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(worktree_owner_file)

_hook_specification = importlib.util.spec_from_file_location(
    "agent_seat_owned_nn_topic_branches_push_and_draft_pr_open_stop_hook", HOOK)
hook = importlib.util.module_from_spec(_hook_specification)
_hook_specification.loader.exec_module(hook)

_git_environment_fixture_specification = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    REPO_ROOT / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_specification)
_git_environment_fixture_specification.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys, time
with open(os.environ["FAKE_GH_CALLS"], "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
kind = sys.argv[2] if len(sys.argv) > 2 else ""
slow_head = os.environ.get("FAKE_GH_SLOW_FOR_HEAD")
if slow_head and slow_head in sys.argv:
    time.sleep(float(os.environ["FAKE_GH_SLOW_SECONDS"]))
sys.stdout.write(os.environ.get("FAKE_GH_" + kind.upper() + "_STDOUT", ""))
sys.stderr.write(os.environ.get("FAKE_GH_" + kind.upper() + "_STDERR", ""))
sys.exit(int(os.environ.get("FAKE_GH_" + kind.upper() + "_STATUS", "0")))
"""


# The tests' git runs with this identity and no global or system configuration, whatever the
# machine running them has.
GIT_ENVIRONMENT = {
    "GIT_AUTHOR_NAME": SEAT, "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": SEAT, "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def python_string_literals_starting_with(source, text):
    return sum(1 for node in ast.walk(ast.parse(source))
               if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith(text))


def sh_source_without_comments(source):
    # sh starts a comment only at an unquoted # that begins a word, so "$#" and ${x#y} stay code.
    kept, quote, index = [], None, 0
    while index < len(source):
        character = source[index]
        if quote == "'":
            quote = None if character == "'" else quote
        elif character == "\\":
            kept.append(source[index:index + 2])
            index += 2
            continue
        elif quote == '"':
            quote = None if character == '"' else quote
        elif character in "'\"":
            quote = character
        elif character == "#" and (index == 0 or source[index - 1] in " \t\n;&|()"):
            newline = source.find("\n", index)
            index = len(source) if newline == -1 else newline
            continue
        kept.append(character)
        index += 1
    return "".join(kept)


def git(directory, *arguments):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(["git", *arguments], cwd=directory, check=True, capture_output=True,
                          text=True, env={**environment, **GIT_ENVIRONMENT}).stdout.strip()


class StopHookTest(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="turn-end-push-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.origin = self.root / "origin.git"
        git(self.root, "init", "--quiet", "--bare", "--initial-branch=main", str(self.origin))
        self.clone = self.root / "clone"
        git(self.root, "clone", "--quiet", str(self.origin), str(self.clone))
        git(self.clone, "commit", "--quiet", "--allow-empty", "-m", "first")
        git(self.clone, "push", "--quiet", "origin", "main")
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        (fake_bin / "gh").write_text(FAKE_GH)
        (fake_bin / "gh").chmod(0o755)
        self.calls = self.root / "gh-calls"
        self.calls.write_text("")
        self.environment = environment = {
            key: value for key, value in os.environ.items()
            if not key.startswith(("GIT_", "FAKE_GH_", "NEDSNODES_", "CLAUDE_CODE_SESSION_ATTENDED",
                                   "CLAUDE_PROJECT_DIR"))}
        environment.update({
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_GH_CALLS": str(self.calls),
            "FAKE_GH_LIST_STDOUT": "[]", "CLAUDE_PROJECT_DIR": str(self.clone),
            "NEDSNODES_EMERGENCY_STOP_FOLDER": str(self.root / "emergency-stop"), **GIT_ENVIRONMENT})

    def worktree(self, branch, owner_seat=SEAT, commit=True):
        path = self.root / branch
        git(self.clone, "worktree", "add", "--quiet", "-b", branch, str(path), "origin/main")
        if commit:
            git(path, "commit", "--quiet", "--allow-empty", "-m", f"work on {branch}")
        if owner_seat:
            worktree_owner_file.worktree_owner_file_write(path, "agent-seat", owner_seat)
        return path

    def run_hook(self, payload=None, stdin_text=None, hook_file=HOOK, **environment_changes):
        environment = dict(self.environment)
        for key, value in environment_changes.items():
            if value is None:
                environment.pop(key, None)
            else:
                environment[key] = value
        if stdin_text is None:
            stdin_text = json.dumps({"cwd": str(self.root), "stop_hook_active": False, **(payload or {})})
        return subprocess.run([sys.executable, str(hook_file)], input=stdin_text, capture_output=True,
                              text=True, env=environment, cwd=self.clone)

    def on_origin(self, branch):
        return subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                              cwd=self.origin, capture_output=True, env=self.environment).returncode == 0

    def gh_calls(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def created(self):
        return [call for call in self.gh_calls() if call[:2] == ["pr", "create"]]

    def context(self, result):
        return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_branch_with_no_pull_request_is_pushed_and_gets_a_draft_with_no_defect_line(self):
        self.worktree("topic-a")
        result = self.run_hook()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertTrue(self.on_origin("topic-a"))
        [create] = self.created()
        self.assertIn("--draft", create)
        self.assertEqual(create[create.index("--head") + 1], "topic-a")
        self.assertEqual(create[create.index("--title") + 1], "work on topic-a")
        body = create[create.index("--body") + 1]
        self.assertFalse([line for line in body.splitlines() if line.lstrip("-* ").startswith("#")])

    def test_branch_with_an_open_draft_is_pushed_and_gets_no_second_pull_request(self):
        self.worktree("topic-a")
        result = self.run_hook(FAKE_GH_LIST_STDOUT='[{"number": 5, "isDraft": true}]')
        self.assertEqual(result.returncode, 0)
        self.assertTrue(self.on_origin("topic-a"))
        self.assertEqual(self.created(), [])

    def test_branch_whose_pull_request_is_ready_is_not_pushed(self):
        self.worktree("topic-a")
        self.run_hook(FAKE_GH_LIST_STDOUT='[{"number": 5, "isDraft": false}]')
        self.assertFalse(self.on_origin("topic-a"))
        self.assertEqual(self.created(), [])

    def test_ready_query_asks_for_the_branch_open_pull_requests_only(self):
        self.worktree("topic-a")
        self.run_hook()
        [listing] = [call for call in self.gh_calls() if call[:2] == ["pr", "list"]]
        self.assertEqual(listing[listing.index("--head") + 1], "topic-a")
        self.assertEqual(listing[listing.index("--state") + 1], "open")

    def test_other_seats_unowned_main_detached_and_unchanged_worktrees_are_left_alone(self):
        self.worktree("other-seats", owner_seat="another-seat")
        self.worktree("no-owner-file", owner_seat=None)
        self.worktree("nothing-new", commit=False)
        git(self.clone, "worktree", "add", "--quiet", "--detach", str(self.root / "detached"), "origin/main")
        git(self.clone, "switch", "--quiet", "--detach")
        main_worktree = self.root / "main-worktree"
        git(self.clone, "worktree", "add", "--quiet", str(main_worktree), "main")
        git(main_worktree, "commit", "--quiet", "--allow-empty", "-m", "on main")
        worktree_owner_file.worktree_owner_file_write(main_worktree, "agent-seat", SEAT)
        gone = self.worktree("prunable")
        shutil.rmtree(gone)
        result = self.run_hook()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.gh_calls(), [])
        self.assertEqual(git(self.origin, "for-each-ref", "--format=%(refname)"), "refs/heads/main")
        self.assertNotEqual(git(self.origin, "rev-parse", "main"), git(main_worktree, "rev-parse", "HEAD"))

    def test_subagent_worktree_owned_by_an_agent_session_of_this_seat_is_pushed(self):
        path = self.root / "subagent"
        git(self.clone, "worktree", "add", "--quiet", "-b", "subagent", str(path), "origin/main")
        git(path, "commit", "--quiet", "--allow-empty", "-m", "subagent work")
        worktree_owner_file.worktree_owner_file_write(path, "agent-session", SEAT, "boot:1:2")
        self.run_hook()
        self.assertTrue(self.on_origin("subagent"))

    def test_nothing_runs_without_an_agent_seat_or_in_a_session_no_user_attends(self):
        self.worktree("topic-a")
        for changes in ({"GIT_AUTHOR_NAME": None}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"},
                        {"NEDSNODES_SESSION_REINCARNATION_OWNED_BY_CALLER": "1"}):
            with self.subTest(changes=changes):
                result = self.run_hook(**changes)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertFalse(self.on_origin("topic-a"))
        self.assertEqual(self.gh_calls(), [])

    def test_failed_question_to_github_pushes_nothing_and_is_reported(self):
        self.worktree("topic-a")
        for changes, quoted in (({"FAKE_GH_LIST_STATUS": "1", "FAKE_GH_LIST_STDERR": "HTTP 502"}, "HTTP 502"),
                                ({"FAKE_GH_LIST_STDOUT": "not json"}, "not json")):
            with self.subTest(changes=changes):
                result = self.run_hook(**changes)
                self.assertEqual(result.returncode, 0)
                context = self.context(result)
                self.assertIn("branch topic-a: GitHub could not be asked", context)
                self.assertIn(quoted, context)
        self.assertFalse(self.on_origin("topic-a"))
        self.assertEqual(self.created(), [])

    def test_push_the_pre_push_hook_refuses_is_reported_with_its_message_and_opens_no_draft(self):
        self.worktree("topic-a")
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\necho 'pre-push: REFUSED: conflicts with main' >&2\nexit 1\n")
        (hooks / "pre-push").chmod(0o755)
        git(self.clone, "config", "core.hooksPath", str(hooks))
        context = self.context(self.run_hook())
        self.assertIn("branch topic-a: `git push origin topic-a`", context)
        self.assertIn("pre-push: REFUSED: conflicts with main", context)
        self.assertFalse(self.on_origin("topic-a"))
        self.assertEqual(self.created(), [])

    def test_draft_that_fails_to_open_after_the_push_is_reported_with_the_command_to_run(self):
        self.worktree("topic-a")
        context = self.context(self.run_hook(FAKE_GH_CREATE_STATUS="1", FAKE_GH_CREATE_STDERR="rate limited"))
        self.assertTrue(self.on_origin("topic-a"))
        self.assertIn("branch topic-a: pushed, but its draft pull request could not be opened", context)
        self.assertIn("rate limited", context)
        self.assertIn("gh pr create --draft --base main --head topic-a", context)

    def run_hook_in_process_with_seconds_left(self, seconds_left, **environment_changes):
        environment = {**self.environment, **environment_changes}
        payload = json.dumps({"cwd": str(self.root), "stop_hook_active": False})
        started = time.monotonic() - hook.PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS + seconds_left
        with mock.patch.dict(os.environ, environment, clear=True):
            return hook.run(payload, environment, str(self.clone), started=started)

    def test_draft_failure_found_early_is_still_reported_when_a_later_command_runs_out_of_time(self):
        self.worktree("topic-a")
        self.worktree("topic-b")
        self.worktree("topic-c")
        stdout = self.run_hook_in_process_with_seconds_left(
            6, FAKE_GH_CREATE_STATUS="1", FAKE_GH_CREATE_STDERR="rate limited",
            FAKE_GH_SLOW_FOR_HEAD="topic-b", FAKE_GH_SLOW_SECONDS="30")
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("branch topic-a: pushed, but its draft pull request could not be opened", context)
        self.assertIn("rate limited", context)
        self.assertIn("branch topic-b: `gh pr list --head topic-b", context)
        self.assertIn("ran out, so the hook stopped there", context)
        self.assertIn("not tried this turn end, because the hook's time ran out: topic-c", context)
        self.assertFalse(self.on_origin("topic-c"))

    def test_draft_command_that_runs_out_of_time_says_to_check_and_names_the_command(self):
        self.worktree("topic-a")
        self.worktree("topic-b")
        stdout = self.run_hook_in_process_with_seconds_left(
            6, FAKE_GH_SLOW_FOR_HEAD="--draft", FAKE_GH_SLOW_SECONDS="30")
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("pushed, but `gh pr create` did not finish before the hook's time ran out", context)
        self.assertIn("gh pr create --draft --base main --head topic-a", context)
        self.assertNotIn("so the hook stopped there", context)
        self.assertIn("not tried this turn end, because the hook's time ran out: topic-b", context)

    def test_push_waits_for_the_branch_lock_and_then_pushes_the_rebased_head(self):
        path = self.worktree("topic-a")
        git_directory = git(path, "rev-parse", "--absolute-git-dir")
        with hook.branch_lock.branch_rebase_and_push_per_checkout_mutual_exclusion_lock(git_directory, 0) as held:
            self.assertTrue(held)
            running = subprocess.Popen(
                [sys.executable, str(HOOK)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, env=self.environment, cwd=self.clone)
            running.stdin.write(json.dumps({"cwd": str(self.root), "stop_hook_active": False}))
            running.stdin.close()
            running.stdin = None
            deadline = time.monotonic() + 30
            while not [call for call in self.gh_calls() if call[:2] == ["pr", "list"]]:
                self.assertLess(time.monotonic(), deadline, "the hook never asked GitHub")
                time.sleep(0.05)
            time.sleep(1)
            self.assertFalse(self.on_origin("topic-a"))
            git(path, "commit", "--quiet", "--amend", "--allow-empty", "-m", "rebased work on topic-a")
        _, stderr_text = running.communicate(timeout=60)
        self.assertEqual(running.returncode, 0, stderr_text)
        self.assertEqual(git(self.origin, "rev-parse", "topic-a"), git(path, "rev-parse", "HEAD"))

    def test_push_whose_lock_wait_runs_out_is_reported_and_later_branches_are_not_tried(self):
        path = self.worktree("topic-a")
        self.worktree("topic-b")
        git_directory = git(path, "rev-parse", "--absolute-git-dir")
        with hook.branch_lock.branch_rebase_and_push_per_checkout_mutual_exclusion_lock(git_directory, 0) as held:
            self.assertTrue(held)
            stdout = self.run_hook_in_process_with_seconds_left(2)
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("branch topic-a: `waiting for scripts/checkout-freshness-catch-up.py to finish with", context)
        self.assertIn("not tried this turn end, because the hook's time ran out: topic-b", context)
        self.assertFalse(self.on_origin("topic-a"))
        self.assertFalse(self.on_origin("topic-b"))

    def test_time_running_out_on_the_draft_title_leaves_the_branch_unpushed_for_the_next_turn_end(self):
        self.worktree("topic-a")
        real_run_command = hook.run_command

        def title_runs_out(arguments, directory, deadline):
            if arguments[:2] == ["git", "log"]:
                raise hook.OutOfTime(" ".join(arguments))
            return real_run_command(arguments, directory, deadline)

        with mock.patch.object(hook, "run_command", title_runs_out):
            stdout = self.run_hook_in_process_with_seconds_left(60)
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("At this agent-seat's next turn end the hook tries again each branch that still has commits origin lacks", context)
        self.assertFalse(self.on_origin("topic-a"))

    def test_listing_that_runs_out_of_time_still_reports_the_failures_found_before_it(self):
        path = self.worktree("topic-a", owner_seat=None)
        worktree_owner_file.worktree_owner_file_path_find(path).write_text("not json")
        self.worktree("topic-b")
        real_run_command = hook.run_command

        def rev_list_runs_out(arguments, directory, deadline):
            if arguments[:2] == ["git", "rev-list"]:
                raise hook.OutOfTime(" ".join(arguments))
            return real_run_command(arguments, directory, deadline)

        with mock.patch.object(hook, "run_command", rev_list_runs_out):
            stdout = self.run_hook_in_process_with_seconds_left(60)
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("branch topic-a: the file that says which agent-seat owns worktree", context)
        self.assertIn("`git rev-list", context)
        self.assertIn("so no branch was pushed; the hook tries again at this agent-seat's next turn end", context)
        self.assertFalse(self.on_origin("topic-b"))

    def test_inherited_git_directory_variable_does_not_redirect_the_hook_from_each_worktree(self):
        self.worktree("topic-a")
        result = self.run_hook(GIT_DIR=str(self.clone / ".git"))
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
        self.assertTrue(self.on_origin("topic-a"))

    def test_push_the_pre_push_hook_could_not_check_is_reported_with_its_words(self):
        self.worktree("topic-a")
        self.worktree("topic-b")
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text(
            "#!/bin/sh\nif grep -q topic-a; then\n"
            "  echo 'pre-push: branch topic-a was not checked for conflicts with origin/main.' >&2\n"
            "  echo 'Check it by hand.' >&2\nfi\nexit 0\n")
        (hooks / "pre-push").chmod(0o755)
        git(self.clone, "config", "core.hooksPath", str(hooks))
        context = self.context(self.run_hook())
        self.assertIn("branch topic-a: pushed from", context)
        self.assertIn("pre-push hook did not fully check it; the push printed: pre-push: branch topic-a was "
                      "not checked for conflicts with origin/main. Check it by hand.", context)
        self.assertNotIn("To ", context)
        self.assertNotIn("branch topic-b", context)
        self.assertTrue(self.on_origin("topic-a"))
        self.assertTrue(self.on_origin("topic-b"))

    def test_push_made_during_an_emergency_stop_another_agent_seat_coordinates_is_reported(self):
        self.worktree("topic-a")
        folder = self.root / "emergency-stop"
        folder.mkdir()
        stop_file = folder / "2026-11-26T12-00-00Z.md"
        for coordinator, reported in (("other-seat", True), (SEAT, False)):
            with self.subTest(coordinator=coordinator):
                git(self.root / "topic-a", "commit", "--quiet", "--allow-empty", "-m", f"more for {coordinator}")
                stop_file.write_text(f"stop\ncoordinating agent-seat: {coordinator}\n")
                result = self.run_hook()
                line = f"; just before that push, the emergency stop in {stop_file} was in force"
                if reported:
                    self.assertIn(line, self.context(result))
                else:
                    self.assertEqual(result.stdout, "")
                self.assertEqual(git(self.origin, "rev-parse", "topic-a"),
                                 git(self.root / "topic-a", "rev-parse", "HEAD"))

    def test_hung_emergency_stop_read_leaves_time_to_push_and_the_line_says_the_state_is_unknown(self):
        self.worktree("topic-a")
        released = threading.Event()
        self.addCleanup(released.set)

        def hung_read(folder):
            released.wait(60)
            return hook.emergency_stop.NoStop(folder)

        with mock.patch.object(hook.emergency_stop, "emergency_stop_file_state_read", hung_read), \
                mock.patch.object(hook.emergency_stop, "READ_DEADLINE_SECONDS", 0.3):
            stdout = self.run_hook_in_process_with_seconds_left(20)
        self.assertTrue(self.on_origin("topic-a"))
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("branch topic-a: pushed from", context)
        self.assertIn("; just before that push, the emergency-stop state was unknown, because reading", context)

    def test_hung_emergency_stop_read_that_uses_up_the_time_is_named_and_the_branch_not_pushed(self):
        self.worktree("topic-a")
        self.worktree("topic-b")
        released = threading.Event()
        self.addCleanup(released.set)

        def hung_read(folder):
            released.wait(60)
            return hook.emergency_stop.NoStop(folder)

        # Longer than all the time the hook has left, so the read always uses it up.
        with mock.patch.object(hook.emergency_stop, "emergency_stop_file_state_read", hung_read), \
                mock.patch.object(hook.emergency_stop, "READ_DEADLINE_SECONDS", 6):
            stdout = self.run_hook_in_process_with_seconds_left(5)
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(f"branch topic-a: not pushed, because reading the emergency-stop state in "
                      f"{self.root / 'emergency-stop'} used up", context)
        self.assertNotIn("git push", context)
        self.assertNotIn("so the hook stopped there", context)
        self.assertIn("not tried this turn end, because the hook's time ran out: topic-b", context)
        self.assertFalse(self.on_origin("topic-a"))

    def test_emergency_stop_read_deadline_fits_between_the_hooks_budget_and_claude_codes_timeout(self):
        settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())
        [timeout] = [entry["timeout"] for group in settings["hooks"]["Stop"] for entry in group["hooks"]
                     if HOOK.name in entry["command"]]
        self.assertGreater(hook.emergency_stop.READ_DEADLINE_SECONDS, 0)
        self.assertLess(hook.PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS
                        + hook.emergency_stop.READ_DEADLINE_SECONDS, timeout)

    def test_push_made_while_the_emergency_stop_file_cannot_be_read_is_made_and_reported(self):
        self.worktree("topic-a")
        folder = self.root / "emergency-stop"
        folder.mkdir()
        stop_file = folder / "2026-11-26T12-00-00Z.md"
        stop_file.write_bytes(b"coordinating agent-seat: " + SEAT.encode() + b"\n\xff\xfe")
        context = self.context(self.run_hook())
        self.assertIn("branch topic-a: pushed from", context)
        self.assertIn(f"; just before that push, the emergency stop in {stop_file} was in force", context)
        self.assertTrue(self.on_origin("topic-a"))

    def test_emergency_stop_that_starts_during_a_lock_wait_is_reported_for_that_push_and_not_an_earlier_one(self):
        for branch in ("topic-a", "topic-b"):
            self.worktree(branch)
        real_lock = hook.branch_lock.branch_rebase_and_push_per_checkout_mutual_exclusion_lock
        folder = self.root / "emergency-stop"
        waits = []

        def stop_starts_during_the_second_wait(*arguments):
            waits.append(arguments)
            if len(waits) == 2:
                folder.mkdir()
                (folder / "2026-11-26T12-00-00Z.md").write_text("stop\n")
            return real_lock(*arguments)

        with mock.patch.object(hook.branch_lock, "branch_rebase_and_push_per_checkout_mutual_exclusion_lock",
                               stop_starts_during_the_second_wait):
            stdout = self.run_hook_in_process_with_seconds_left(60)
        context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("branch topic-a", context)
        self.assertIn("branch topic-b: pushed from", context)
        self.assertIn("; just before that push, the emergency stop in", context)
        self.assertTrue(self.on_origin("topic-a"))
        self.assertTrue(self.on_origin("topic-b"))

    def test_draft_is_titled_from_the_head_catch_up_rebases_to_during_the_lock_wait(self):
        path = self.worktree("topic-a")
        real_lock = hook.branch_lock.branch_rebase_and_push_per_checkout_mutual_exclusion_lock

        def rebase_during_the_wait(*arguments):
            git(path, "commit", "--quiet", "--amend", "--allow-empty", "-m", "rebased work on topic-a")
            return real_lock(*arguments)

        with mock.patch.object(hook.branch_lock, "branch_rebase_and_push_per_checkout_mutual_exclusion_lock",
                               rebase_during_the_wait):
            self.run_hook_in_process_with_seconds_left(60)
        [create] = self.created()
        self.assertEqual(create[create.index("--title") + 1], "rebased work on topic-a")

    def test_push_git_ignored_the_pre_push_hook_of_is_reported(self):
        self.worktree("topic-a")
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
        (hooks / "pre-push").chmod(0o644)
        git(self.clone, "config", "core.hooksPath", str(hooks))
        context = self.context(self.run_hook())
        self.assertTrue(self.on_origin("topic-a"))
        self.assertIn(f"pre-push hook did not fully check it; the push printed: hint: The '{hooks}/pre-push' "
                      "hook was ignored because it's not set as executable.", context)

    def test_push_git_ignored_the_pre_push_hook_of_is_reported_when_git_colors_its_hints(self):
        self.worktree("topic-a")
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
        (hooks / "pre-push").chmod(0o644)
        git(self.clone, "config", "core.hooksPath", str(hooks))
        git(self.clone, "config", "color.advice", "always")
        context = self.context(self.run_hook())
        self.assertTrue(self.on_origin("topic-a"))
        self.assertIn(f"the push printed: hint: The '{hooks}/pre-push' hook was ignored", context)

    def test_push_is_made_in_the_c_locale_so_that_git_prints_the_hint_in_english(self):
        self.worktree("topic-a")
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\necho \"pre-push: LC_ALL=$LC_ALL\" >&2\nexit 0\n")
        (hooks / "pre-push").chmod(0o755)
        git(self.clone, "config", "core.hooksPath", str(hooks))
        context = self.context(self.run_hook(LC_ALL="C.UTF-8", LANGUAGE="de"))
        self.assertIn("the push printed: pre-push: LC_ALL=C\n", context)

    def test_git_words_of_a_push_are_not_taken_for_the_pre_push_hooks(self):
        for push_stderr in ("Everything up-to-date\n",
                            "warning: not sending a push certificate since the receiving end does not support "
                            "--signed push\nTo /origin.git\n * [new branch] topic-a -> topic-a\n"):
            with self.subTest(push_stderr=push_stderr):
                self.assertEqual(hook.pre_push_hook_words(push_stderr), "")

    def test_error_printed_before_the_pre_push_hooks_message_is_quoted_with_it(self):
        self.assertEqual(
            hook.pre_push_hook_words("Traceback: boom\npre-push: the check exited with status 1.\nTo /origin.git\n"),
            "Traceback: boom pre-push: the check exited with status 1.")

    def test_pre_push_hook_and_its_programs_print_the_prefix_the_hook_looks_for(self):
        scripts = REPO_ROOT / "scripts"
        shell_hook = (scripts / "git-client-side-hooks" / "pre-push").read_text()
        self.assertIn(f'\npre_push_hook_message_line_prefix="{hook.PRE_PUSH_HOOK_MESSAGE_LINE_PREFIX}"\n', shell_hook)
        self.assertEqual(sh_source_without_comments(shell_hook).count('"pre-push: '), 1,
                         "only the prefix variable's own definition spells it out")
        self.assertIn('echo "${pre_push_hook_message_line_prefix}', shell_hook)
        for name in ("git-client-side-hooks-pre-push-conflict-check.py",
                     "git-client-side-hooks-pre-push-mutation-testing-worktree-push-refusal.py"):
            with self.subTest(name=name):
                self.assertIn(f'\nPRE_PUSH_HOOK_MESSAGE_LINE_PREFIX = "{hook.PRE_PUSH_HOOK_MESSAGE_LINE_PREFIX}"\n',
                              (scripts / name).read_text())

    def test_pre_push_conflict_check_prints_the_push_goes_on_line_with_the_prefix_constant(self):
        source = (REPO_ROOT / "scripts" / "git-client-side-hooks-pre-push-conflict-check.py").read_text()
        self.assertEqual(python_string_literals_starting_with(source, "pre-push: "), 1,
                         "only the prefix constant's own definition spells it out")
        self.assertIn("PUSH_GOES_ON_LINE = PRE_PUSH_HOOK_MESSAGE_LINE_PREFIX + (", source)

    def test_prefix_counts_leave_out_a_comment_after_code_and_keep_every_string(self):
        self.assertEqual(python_string_literals_starting_with(
            'X = 1  # "pre-push: " quoted\nY = f"pre-push: {X}"\nZ = "pre-push: "\n', "pre-push: "), 2)
        self.assertEqual(sh_source_without_comments(
            'a="pre-push: "  # "pre-push: " quoted\n# "pre-push: "\n'
            'echo "$# x # y" ${a#p} \\# \'#\' "pre-push: "\n').count('"pre-push: '), 2)

    def test_branch_is_pushed_when_the_pre_push_hooks_programs_are_missing(self):
        self.worktree("topic-a")
        tree = self.root / "tree-with-no-pre-push-program"
        general_tools = tree / "nn-systems" / "general-tools"
        general_tools.mkdir(parents=True)
        for module in HOOK.parent.glob("*-common.py"):
            (general_tools / module.name).symlink_to(module)
        (tree / "nn-systems" / "skills").symlink_to(REPO_ROOT / "nn-systems" / "skills")
        (tree / "scripts").mkdir()
        owner_file_program = "worktree-owner-file-read-and-write.py"
        (tree / "scripts" / owner_file_program).symlink_to(REPO_ROOT / "scripts" / owner_file_program)
        shutil.copy2(HOOK, general_tools)
        result = self.run_hook(hook_file=general_tools / HOOK.name)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertTrue(self.on_origin("topic-a"))

    def test_push_made_while_the_emergency_stop_state_is_unknown_is_made_and_reported(self):
        self.worktree("topic-a")
        unreachable = self.root / "no-log-store" / "emergency-stop"
        context = self.context(self.run_hook(NEDSNODES_EMERGENCY_STOP_FOLDER=str(unreachable)))
        self.assertIn("branch topic-a: pushed from", context)
        self.assertIn("; just before that push, the emergency-stop state was unknown, because", context)
        self.assertTrue(self.on_origin("topic-a"))

    def test_unreadable_owner_file_is_reported_and_its_branch_not_pushed(self):
        path = self.worktree("topic-a", owner_seat=None)
        worktree_owner_file.worktree_owner_file_path_find(path).write_text("not json")
        context = self.context(self.run_hook())
        self.assertIn("branch topic-a: the file that says which agent-seat owns worktree", context)
        self.assertFalse(self.on_origin("topic-a"))

    def test_failed_rev_list_is_reported(self):
        path = self.worktree("topic-a")
        git(path, "update-ref", "-d", "refs/heads/topic-a")
        context = self.context(self.run_hook())
        self.assertIn("branch topic-a: `git rev-list` failed", context)

    def test_stop_ending_the_answer_to_a_stop_hook_pushes_nothing_and_says_nothing(self):
        self.worktree("topic-a")
        result = self.run_hook({"stop_hook_active": True}, FAKE_GH_LIST_STATUS="1")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertFalse(self.on_origin("topic-a"))
        self.assertEqual(self.gh_calls(), [])

    def test_payload_that_is_not_a_json_object_is_one_stderr_line_with_exit_1(self):
        for stdin_text in ("not json", "[]"):
            with self.subTest(stdin_text=stdin_text):
                result = self.run_hook(stdin_text=stdin_text)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertIn("no branch was pushed", result.stderr)

    def test_failed_worktree_listing_is_one_stderr_line_with_exit_1(self):
        not_a_clone = self.root / "not-a-clone"
        not_a_clone.mkdir()
        result = self.run_hook(CLAUDE_PROJECT_DIR=str(not_a_clone))
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("`git worktree list` failed", result.stderr)


if __name__ == "__main__":
    unittest.main()
