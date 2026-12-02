#!/usr/bin/env python3
"""Claude Code Stop hook: at each turn end, put the ending agent-seat's committed work on GitHub.

For each worktree of the clone CLAUDE_PROJECT_DIR names (else the payload's cwd), whose owner file, scripts/worktree-owner-file-read-and-write.py's,
names the agent-seat GIT_AUTHOR_NAME names, and whose checked-out branch is not main and has a
commit no origin branch holds (`git rev-list <branch> --not --remotes=origin` prints something):

  - asks GitHub for the branch's open pull request, before any push;
  - skips the branch when that pull request is ready for review, since its head is a frozen-head
    that only a fix-round pushes;
  - otherwise runs `git push origin <branch>` from the worktree, so the pre-push hook checks it
    as it checks any push; it never forces, so a draft rewritten since its last push is refused
    and reported;
  - when the branch has no open pull request, opens a draft one whose description is a
    placeholder with no defect line, so the mark-ready command and scripts/merge-gate.sh refuse
    it until its owner writes the real description.

A subagent's worktree whose owner file names an agent-session of this agent-seat counts too.

Silent, doing nothing, at a Stop that ends the agent's answer to a Stop hook, as
nn-systems/general-tools/claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule__common.py
says every Stop hook is; the next turn end pushes instead. Silent too when GIT_AUTHOR_NAME is unset, since no agent-seat is ending, and when no
user attends the agent-session, as
nn-systems/general-tools/agent_session_unattended_by_user_check__common.py says: a headless child
inherits the agent-seat's name, and its own turn end would push the same branches the agent-seat's
turn end pushes, and would make the report its caller's answer.

OUTPUT. Nothing pushed or nothing failed: nothing printed, exit 0. Something failed, such as a
question to GitHub, a push the pre-push hook refused or a draft that could not be opened: one line
per failure, naming the branch and quoting the command's own error, sent to the agent as
{"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": ...}}, exit 0. A failure the
agent leaves unfixed is reported again at its next turn end. A failure that stops the hook as a whole, such as a payload that is not a JSON object or
`git worktree list` failing, is one line on stderr, exit 1.

A draft that fails to open after its push succeeded is not tried again at the next turn end,
because the branch then has no commit origin lacks; its failure line gives the command to run.

A push that succeeds gets a line too when it printed a line opening "pre-push: ", as a push that
succeeds does only when the pre-push hook could not check the branch, when git printed that it ignored
the pre-push hook because its file is not executable, and when an emergency stop, as
nn-systems/skills/emergency-stop/emergency_stop_file_in_force_read__common.py reads it just before
that push, was in force and named another agent-seat as its coordinating one, or its state could
not be read within the reader's READ_TIMEOUT_SECONDS.

The git-redirecting variables, such as GIT_DIR, are removed from the hook's own environment
before any git command, so each worktree's git reads that worktree.

TIME. Claude Code kills the hook at the timeout .claude/settings.json gives it, and a killed hook
prints nothing, which would lose the failures already found. So every command is bounded by the time
left before PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS, and a command that runs out of it ends the pushing: the hook reports
the failures found so far, that command, and the branches it did not try, which the next turn end
tries again.

ORDER WITH CATCH-UP. scripts/checkout-freshness-catch-up.py runs in the same Stop group, in parallel,
and rebases a never-pushed branch. Each `git push` is made holding the checkout's lock from
nn-systems/general-tools/branch_rebase_and_push_per_checkout_mutual_exclusion_lock__common.py, which catch-up
holds from deciding the branch was never pushed until its rebase ends, so the push sends either the
head before that decision, after which catch-up sees the branch pushed and leaves it, or the rebased
head.
"""

import importlib.util
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_NAME = "agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook"
MAIN_BRANCH = "main"
# Ten seconds under the 180-second timeout .claude/settings.json gives this hook, to print.
PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS = 170
# Not loaded from a program of the pre-push hook, so that a missing or broken one, which lets a push
# go on, does not stop this hook.
PRE_PUSH_HOOK_MESSAGE_LINE_PREFIX = "pre-push: "
DRAFT_PULL_REQUEST_DESCRIPTION = (
    "Draft opened by the turn-end hook, "
    "nn-systems/general-tools/agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook.py, "
    "so that this branch's committed work is on GitHub and not only in a local worktree.\n\n"
    "This description is a placeholder. Before marking the pull request ready for review, its "
    "owner replaces it with what the pull request changes, ending with the defect line CLAUDE.md "
    "asks for.\n")
BRANCHES_NOT_FULLY_ON_GITHUB_OPENING_MESSAGE = (
    "[rule turn-end-push-branches-not-fully-on-github] At each turn end, a hook pushes your "
    "agent-seat's branches and opens their draft pull requests. Each line below says what is "
    "missing, such as a push, a draft pull request or the pre-push hook's check of a push, or that "
    "a push was made while an emergency stop was, or may have been, in force:")
BRANCHES_NOT_FULLY_ON_GITHUB_NEXT_STEP_MESSAGE = (
    "When a line quotes the pre-push hook's refusal, the branch's pull request is not ready, since "
    "the turn-end hook pushes no branch whose pull request is, so follow that refusal's steps, "
    "including any push.\n"
    "When any other line says a branch was not pushed, fix what the line names, and leave the push "
    "to the next turn end, which asks GitHub first and skips a ready pull request; do not push it "
    "by hand, because its pull request may be ready.\n"
    "When only the user can fix what a line names, ask him in an approval-walk.")


def load_module(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


worktree_owner_file = load_module(
    "worktree_owner_file_read_and_write", REPO_ROOT / "scripts" / "worktree-owner-file-read-and-write.py")
stop_hooks_stay_silent_rule = load_module(
    "claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule__common",
    REPO_ROOT / "nn-systems" / "general-tools"
    / "claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule__common.py")
branch_lock = load_module(
    "branch_rebase_and_push_per_checkout_mutual_exclusion_lock__common",
    REPO_ROOT / "nn-systems" / "general-tools" / "branch_rebase_and_push_per_checkout_mutual_exclusion_lock__common.py")
attendance = load_module(
    "agent_session_unattended_by_user_check__common",
    REPO_ROOT / "nn-systems" / "general-tools" / "agent_session_unattended_by_user_check__common.py")
git_redirecting_environment = load_module(
    "git_redirecting_environment_variables_removal__common",
    REPO_ROOT / "nn-systems" / "general-tools" / "git_redirecting_environment_variables_removal__common.py")
emergency_stop = load_module(
    "emergency_stop_file_in_force_read__common",
    REPO_ROOT / "nn-systems" / "skills" / "emergency-stop" / "emergency_stop_file_in_force_read__common.py")


class HookFailure(Exception):
    pass


class OutOfTime(Exception):
    """A command did not finish before the hook's budget ran out; reported is True once a failure
    line already says so."""
    reported = False


def seconds_left(deadline):
    return deadline - time.monotonic()


def run_command(arguments, directory, deadline, environment=None):
    left = seconds_left(deadline)
    if left <= 0:
        raise OutOfTime(shlex.join(arguments))
    try:
        return subprocess.run(arguments, cwd=directory, capture_output=True, text=True, timeout=left,
                              env=environment)
    except subprocess.TimeoutExpired:
        raise OutOfTime(shlex.join(arguments)) from None


def single_line(text):
    return " ".join(text.split())


def command_error(result):
    return single_line(result.stderr or result.stdout) or f"exit status {result.returncode}, no output"


def pre_push_hook_words(push_stderr):
    """What a push printed before git's report of it, when the pre-push hook said there that it could
    not check the branch, or git that it ignored the hook; else "". Git's report starts with "remote:" or
    "To "; git can print other lines before it, and an error can come before the pre-push hook's message."""
    words = []
    for line in push_stderr.splitlines():
        if line.startswith(("remote:", "To ")):
            break
        words.append(line)
    if not any(line.startswith(PRE_PUSH_HOOK_MESSAGE_LINE_PREFIX)
               or line.startswith("hint: The '") and "pre-push' hook was ignored" in line for line in words):
        return ""
    return single_line("\n".join(words))


def emergency_stop_state_read_and_push_line_note_build(agent_seat):
    """What the line of a push about to be made says about the emergency stop, or None when no stop needs saying:
    a stop in force that does not name agent_seat as its coordinating agent-seat, an unreadable
    stop file, which counts as in force, or a stop state that could not be read.
    The read has its own short timeout because a hung ned-box mount on the Mac would otherwise use
    up the hook's budget and stop every push."""
    state = emergency_stop.emergency_stop_file_state_read_with_timeout(emergency_stop.emergency_stop_folder())
    if isinstance(state, emergency_stop.FolderUnreachable):
        return f"the emergency-stop state was unknown, because {state.error}"
    if isinstance(state, emergency_stop.Unreadable) or (
            isinstance(state, emergency_stop.InForce)
            and emergency_stop.coordinating_agent_seat(state.text) != agent_seat):
        return (f"the emergency stop in {state.path} was in force, and this agent-seat is not "
                f"its coordinating agent-seat")
    return None


def worktrees_with_branches(clone_directory, deadline):
    """(worktree path, branch) for each linked worktree of the clone with a branch checked out."""
    result = run_command(["git", "worktree", "list", "--porcelain"], clone_directory, deadline)
    if result.returncode != 0:
        raise HookFailure(f"`git worktree list` failed in {clone_directory}, so no branch was pushed: "
                          f"{command_error(result)}")
    found = []
    # The first entry is the reference-checkout, which has no owner file.
    for entry in result.stdout.strip().split("\n\n")[1:]:
        fields = dict(line.partition(" ")[::2] for line in entry.splitlines())
        branch_reference = fields.get("branch", "")
        if "prunable" in fields or not branch_reference.startswith("refs/heads/"):
            continue
        found.append((Path(fields["worktree"]), branch_reference[len("refs/heads/"):]))
    return found


def agent_seat_owned_nn_topic_branches_with_commits_origin_lacks(clone_directory, agent_seat, failures,
                                                                 deadline):
    """(worktree, branch) pairs to push; an owner file that cannot be read adds a line to failures."""
    owned = []
    for worktree, branch in worktrees_with_branches(clone_directory, deadline):
        if branch == MAIN_BRANCH:
            continue
        try:
            owner = worktree_owner_file.worktree_owner_file_read(worktree)
        except worktree_owner_file.WorktreeOwnerFileError as error:
            failures.append(f"branch {branch}: the file that says which agent-seat owns worktree {worktree} "
                            f"could not be read, so the branch, which may be yours or another agent-seat's, "
                            f"was not pushed; fix the file only if you know the worktree is yours: "
                            f"{single_line(str(error))}")
            continue
        if owner is None or owner["agent_seat"] != agent_seat:
            continue
        unpushed = run_command(["git", "rev-list", "--max-count=1", f"refs/heads/{branch}",
                                "--not", "--remotes=origin"], worktree, deadline)
        if unpushed.returncode != 0:
            failures.append(f"branch {branch}: `git rev-list` failed in {worktree}, so the branch was "
                            f"not pushed: {command_error(unpushed)}")
        elif unpushed.stdout.strip():
            owned.append((worktree, branch))
    return owned


def branch_push_and_draft_open(worktree, branch, failures, deadline, agent_seat):
    asked = run_command(["gh", "pr", "list", "--head", branch, "--state", "open",
                         "--json", "number,isDraft"], worktree, deadline)
    try:
        open_pull_requests = json.loads(asked.stdout) if asked.returncode == 0 else None
    except json.JSONDecodeError:
        open_pull_requests = None
    if not isinstance(open_pull_requests, list):
        failures.append(f"branch {branch}: GitHub could not be asked whether its open pull request is "
                        f"ready for review, so it was not pushed: {command_error(asked)}")
        return
    if any(not pull_request.get("isDraft") for pull_request in open_pull_requests):
        return
    git_directory = run_command(["git", "rev-parse", "--absolute-git-dir"], worktree, deadline)
    if git_directory.returncode != 0:
        failures.append(f"branch {branch}: `git rev-parse --absolute-git-dir` failed in {worktree}, so "
                        f"the branch was not pushed: {command_error(git_directory)}")
        return
    with branch_lock.branch_rebase_and_push_per_checkout_mutual_exclusion_lock(
            git_directory.stdout.strip(), seconds_left(deadline)) as held:
        if not held:
            raise OutOfTime(f"waiting for scripts/checkout-freshness-catch-up.py to finish with {worktree}")
        # Under the lock, so that catch-up cannot rebase the commit the title comes from; before the
        # push, so that running out of time here leaves the branch unpushed and tried again, rather
        # than pushed with no draft and a line saying it will be tried again.
        title = None
        if not open_pull_requests:
            title = run_command(["git", "log", "-1", "--format=%s", f"refs/heads/{branch}"], worktree,
                                deadline).stdout.strip() or branch
        stop_note = emergency_stop_state_read_and_push_line_note_build(agent_seat)
        if seconds_left(deadline) <= 0:
            failures.append(f"branch {branch}: not pushed, because reading the emergency-stop state in "
                            f"{emergency_stop.emergency_stop_folder()} used up the last of this turn-end push "
                            f"hook's {PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS} seconds; the hook tries "
                            f"again at this agent-seat's next turn end.")
            error = OutOfTime("reading the emergency-stop state")
            error.reported = True
            raise error
        # pre_push_hook_words matches git's own words, which the user's locale and colors change.
        pushed = run_command(["git", "-c", "color.advice=false", "push", "origin",
                              f"refs/heads/{branch}:refs/heads/{branch}"],
                             worktree, deadline, {**os.environ, "LC_ALL": "C"})
    if pushed.returncode != 0:
        failures.append(f"branch {branch}: `git push origin {branch}` from {worktree} failed, so it was "
                        f"not pushed: {command_error(pushed)}")
        return
    unchecked = pre_push_hook_words(pushed.stderr)
    if unchecked:
        failures.append(f"branch {branch}: pushed from {worktree}, but the pre-push hook did not "
                        f"fully check it; the push printed: {unchecked}")
    if stop_note is not None:
        failures.append(f"branch {branch}: pushed from {worktree}; just before that push, {stop_note}")
    if open_pull_requests:
        return
    create = ["gh", "pr", "create", "--draft", "--base", MAIN_BRANCH, "--head", branch,
              "--title", title, "--body", DRAFT_PULL_REQUEST_DESCRIPTION]
    try:
        created = run_command(create, worktree, deadline)
    except OutOfTime as error:
        failures.append(
            f"branch {branch}: pushed, but `gh pr create` did not finish before the hook's time ran "
            f"out, so its draft pull request may not be open, and the next turn end will not try "
            f"again. Check with `gh pr list --head {branch}` and, if none is open, open it yourself "
            f"from {worktree} with: {shlex.join(create)}")
        error.reported = True
        raise
    if created.returncode != 0:
        failures.append(
            f"branch {branch}: pushed, but its draft pull request could not be opened, and the next "
            f"turn end will not try again because the branch is then pushed: {command_error(created)}. "
            f"Open it yourself from {worktree} with: {shlex.join(create)}")


def run(stdin_text, environment, default_directory, started=None):
    """The hook's stdout text."""
    deadline = (time.monotonic() if started is None else started) + PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS
    try:
        payload = json.loads(stdin_text)
    except json.JSONDecodeError as error:
        raise HookFailure(f"the Stop payload is not JSON, so no branch was pushed: {error}") from None
    if stop_hooks_stay_silent_rule.stop_hook_stays_silent_while_agent_answers_a_stop_hook(payload):
        return ""
    if not isinstance(payload, dict):
        raise HookFailure("the Stop payload is not a JSON object, so no branch was pushed")
    agent_seat = environment.get("GIT_AUTHOR_NAME", "")
    if not agent_seat or attendance.agent_session_unattended_by_user(environment):
        return ""
    # Not the payload's cwd first: it follows the agent's `cd`, which can leave the clone.
    clone_directory = environment.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or default_directory
    failures = []
    try:
        to_push = agent_seat_owned_nn_topic_branches_with_commits_origin_lacks(
            clone_directory, agent_seat, failures, deadline)
    except OutOfTime as error:
        failures.append(f"`{error}` did not finish within {PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS} "
                        f"seconds, so no branch was pushed; the hook tries again at this agent-seat's next turn end.")
        to_push = []
    for index, (worktree, branch) in enumerate(to_push):
        try:
            branch_push_and_draft_open(worktree, branch, failures, deadline, agent_seat)
        except OutOfTime as error:
            not_tried = [later_branch for _, later_branch in to_push[index + 1:]]
            if not error.reported:
                failures.append(
                    f"branch {branch}: `{error}` did not finish before the hook's {PUSH_AND_DRAFT_PR_OPEN_STOP_HOOK_BUDGET_SECONDS} "
                    f"seconds ran out, so the hook stopped there. At this agent-seat's next turn end the hook "
                    f"tries again each branch that still has commits origin lacks.")
            if not_tried:
                failures.append(f"not tried this turn end, because the hook's time ran out: "
                                f"{', '.join(not_tried)}; the hook tries them at this agent-seat's next turn end.")
            break
    if not failures:
        return ""
    lines = [BRANCHES_NOT_FULLY_ON_GITHUB_OPENING_MESSAGE, *(f"- {failure}" for failure in failures),
             BRANCHES_NOT_FULLY_ON_GITHUB_NEXT_STEP_MESSAGE]
    output = {"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": "\n".join(lines)}}
    return json.dumps(output) + "\n"


def main():
    for name in git_redirecting_environment.GIT_REDIRECTING_ENVIRONMENT_VARIABLES:
        os.environ.pop(name, None)
    try:
        stdout_text = run(sys.stdin.read(), os.environ, os.getcwd())
    except HookFailure as error:
        print(f"{HOOK_NAME}: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(stdout_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
