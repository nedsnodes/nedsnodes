#!/usr/bin/env python3
"""Do the mechanical steps of following up the non-blocking findings merge-lane-2 sends after merging a pull request.

Usage:
  PROGRAM <number> next-step
  PROGRAM <number> start-topic-branch <topic-branch> --finding-numbers <n>[,<n>...]
  PROGRAM <number> open-pull-request [--handled-finding-numbers <n>[,<n>...]] [--confirm-dispatching-agent-checked-new-shared-names]
  PROGRAM <number> record-finding-leave-out-reason <n> --reason "<why>"
  PROGRAM <number> record-finding-declined-but-still-wanted <n> --reason "<why>"
  PROGRAM <number> record-finding-as-waiting-for-user-ruling <n> --what-it-would-change "<what>"
  PROGRAM <number> reopen-waiting-finding-with-user-ruling <n> --user-ruling "<his words>"
  PROGRAM <number> finish-and-print-merge-lane-2-message
  PROGRAM <number> remove-topic-branches-and-worktrees
  PROGRAM <number> print-follow-up-request-block-from-merge-lane-2-reviews
  PROGRAM <number> tick-boxes-the-merged-pull-request-follows-up-close-done-issues-and-file-its-fix-later-findings-issue --author-agent-seat <agent-seat>

merge-lane-2 ends a merge message that asks for follow-ups with the line
"#follow_up_request pull request <number>", then each non-blocking finding on a
numbered line of its own, "1. ", "2. " and so on, which
tick-boxes-the-merged-pull-request-follows-up-close-done-issues-and-file-its-fix-later-findings-issue prints for it, with
the link of the pull request's fix-later findings issue on the line after the block. The issue, titled
FIX_LATER_FINDINGS_ISSUE_TITLE_FORMAT and labelled FIX_LATER_FINDINGS_ISSUE_LABEL, holds one box per finding,
"- [ ] " followed by the finding's numbered line; it is the record that is ticked and closed, while the block
is what the hook below saves for the author, since the author's steps below run on the saved block. The hook
nn-systems/general-tools/pull-request-follow-up-request-from-merge-lane-2-message-save-and-forked-subagent-brief-hand-over-user-prompt-submit-hook.py
saves that block word for word to SAVED_FINDINGS_FILE_NAME_FORMAT in
PULL_REQUEST_FOLLOW_UP_REQUESTS_DIRECTORY_NAME under the git common directory,
which every worktree of the checkout shares, and hands the author
build_follow_up_request_forked_subagent_brief(): dispatch one forked subagent in a worktree of its own,
which runs next-step and does what it prints until it prints "Done"; then run
remove-topic-branches-and-worktrees.

next-step, in the subagent's worktree: git fetch origin, then print the one step that comes next,
decided from the records alone, first match wins: "Done" once finish-and-print-merge-lane-2-message
has recorded the follow-up finished; the topic branch of the lowest finding start-topic-branch took on that has no
answer yet, to switch to it first when the worktree has another checked out, make the change, commit, write the title
and description, and run open-pull-request; the findings with
no answer, each with the user's decision when reopen-waiting-finding-with-user-ruling recorded one, to judge each against
origin/main and either run record-finding-leave-out-reason or record-finding-as-waiting-for-user-ruling, or group it
into a topic and run start-topic-branch; and, every finding answered, finish-and-print-merge-lane-2-message and
the message to merge-lane-2. Done lists each finding waiting for the user's decision, with the commands the author
runs once the user has answered. The judging and the change stay with the subagent.

start-topic-branch, in the subagent's worktree: git fetch origin; refuse a finding that does not exist or already has
an answer, and a worktree with uncommitted changes to tracked files, which git switch could refuse to carry over, and
fail when a file it will record in cannot be read; git switch --no-overwrite-ignore -c <topic-branch> origin/main; then record the branch and the worktree's path in
TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT, so remove-topic-branches-and-worktrees can remove them, and
record under "started" in FINDING_ANSWERS_FILE_NAME_FORMAT that the branch takes on the findings, so next-step and
open-pull-request know them; a finding named again moves to the new branch. A branch git could not make is not
recorded.

open-pull-request, in that worktree, with the change committed on its topic branch: without
--handled-finding-numbers, handle the findings start-topic-branch recorded for the branch that have no answer, and
refuse when there are none; refuse a
finding that does not exist or already has an answer, a worktree start-topic-branch recorded no
branch for, a worktree whose checked-out branch, or detached HEAD, is not one start-topic-branch recorded for it,
and a FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME at the worktree's root that is
missing, is not a title, a blank line and a description, or whose description
has no defect line, the rule scripts/merge-gate.sh applies, read by the same
reader; unless --confirm-dispatching-agent-checked-new-shared-names is given, refuse while the new-shared-names
lister lists names the worktree adds beside origin/main, leaving out the topic branch's name, which is not
checked, and fail when git cannot list them, since the subagent cannot start the naming fresh-agent and must
hand the names to the agent that dispatched it before the push; it waits until the topic branch holds a commit,
because the agent harness removes a worktree with no change when its subagent ends; then git push -u origin <branch>, where <branch> is the recorded topic branch the worktree has
checked out, whose pre-push hook runs no test suites; gh pr create --draft against main; the worktree's own copy of
scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py, below "the
ready-for-review program", run on the pull request, which runs the test suites and marks it ready for review only when
they pass, or, when it is already ready for review, exits 0 with no test run; print what it printed, its test runner's output left out; read
FINDING_ANSWERS_FILE_NAME_FORMAT and the saved request again, since either can have been written while the
ready-for-review program ran; refuse, recording nothing and keeping the title and description file, when the saved
request is now another one, whose finding numbers can mean other findings; write the pull request's link at the end of
each finding's box line on the fix-later findings issue, as
FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_FORMAT, in place of a link written there before; and
record the pull request's link against each finding; a finding that got another answer meanwhile keeps that answer,
which is printed,
and the exit code is 1; then remove FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME, so the
next topic branch's pull request cannot take this one's title and description, unless it no longer holds the text
the pull request was given, when it is left, and that is printed. A gh pr create that fails, other than
by gh not starting, is tried once more, and a second try that passes is printed as a notice; when a try refuses
because a pull request for the branch is already open, as after a first try that opened it but failed, after a
run of the ready-for-review program that refused, or after
the turn-end hook opened it as a draft with a placeholder description, gh pr edit gives that pull request the title
and description gh pr create was given before the ready-for-review program runs on it. The title and description are
recorded with the topic branch in TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT before the push, and the pull request's
link with them once gh opens or finds it; a run again on that branch reads no title and description file and gives
the pull request no other text, and once that link is recorded it edits nothing: the file can hold the next topic
branch's text by then. When every pull request gh lists for the branch is closed or merged, the recorded text is
dropped and the file is read again, so a replacement pull request takes the file's text. Only once the
ready-for-review program exits 0 is the link recorded against the findings and the file removed, so a failure of
gh pr edit, or a refusal or failure of the ready-for-review program, leaves both for the same command run again,
which finds the
pull request open, a draft or, when a failed run marked it ready all the same, ready for review. The
ready-for-review program can wait up to an hour for the machine's test lock, so open-pull-request
is run as a background command. When gh pr create exits 0 printing no link, the link gh pr list --head <branch> prints is
recorded. A push that fails is not tried again. What a push that succeeds prints on stderr, such as the pre-push
hook saying it let the push through without one of its checks, is printed on stderr. The description gh pr create
gets ends with the line "#follow_up_request pull request <number>", unless a line of it already is that line, so
scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts.py gives the reviewer this follow-up request's block.

record-finding-leave-out-reason: tick the finding's box on the fix-later findings issue, then record the reason
against the finding; refuse a finding that does not exist or already has an answer other than waiting for the user's
decision, and an empty reason.

record-finding-declined-but-still-wanted, for a finding the author declines to fix in this follow-up though it is
still wanted: post the reason as a comment on the fix-later findings issue, leaving the finding's box open, then
record the reason against the finding; refuse as record-finding-leave-out-reason does, and when the pull request has
no open fix-later findings issue.

The answers above write the fix-later findings issue before the local record, so that a failed gh call leaves the
finding without an answer and the same command run again does both. A pull request with no open fix-later findings
issue, such as one whose request was saved before this program filed issues, has no box to write: the answer is
recorded all the same, with nothing said about the issue. Each write of the issue's body is built from a read made
just before it, changing only the command's own box lines, and is read back after it; a box ticked in either that
read or the write that the read-back shows unticked, as when another command wrote the whole body at the same time,
fails the command, naming the box and the gh issue edit command that ticks it again. Not caught: a box another
command ticks, writes and reads back wholly between this command's read and its write, which this write then unticks
while both commands report success. When a tick leaves every box of the issue ticked, the issue is closed.

record-finding-as-waiting-for-user-ruling: record the finding as waiting for the user's decision, with what it would
change, an answer finish accepts; refuse a finding that does not exist or already has an answer, and empty text.

reopen-waiting-finding-with-user-ruling, in the author's checkout, once the user has decided for a waiting finding: remove
its answer and the topic branch start-topic-branch recorded for it, record the user's words for next-step's judging
step, remove the finished mark, and print the brief again, for a new subagent; refuse a finding that does not exist or
is not waiting, and empty words. A finding the user decided against is recorded with record-finding-leave-out-reason
instead.

finish-and-print-merge-lane-2-message: refuse, naming each finding without an answer, until every finding has
one; then record the follow-up finished, for next-step, and print the message
for merge-lane-2, which lists each waiting finding as still open, and which the subagent sends with SendMessage,
since a program cannot.

remove-topic-branches-and-worktrees, in the author's checkout once the subagent has ended: remove each
recorded worktree with git worktree remove, unless it is locked or it holds
changed or untracked files; then delete each recorded
topic branch whose commits are all on a remote-tracking branch of origin.
Every git command after the worktree list runs in the main worktree, the
first git worktree list names, so the step works from any worktree of the
checkout, one it removes included. Each worktree or branch left in place is printed with what the author should
do, and the exit code is 1.

tick-boxes-the-merged-pull-request-follows-up-close-done-issues-and-file-its-fix-later-findings-issue, run by the merge batch after
each merge: tick every open box, on the open issues labelled FIX_LATER_FINDINGS_ISSUE_LABEL, whose line ends with the
merged pull request's link as FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_FORMAT writes it,
closing each listed issue whose boxes are then all ticked, edited by this run or not, as after a run whose close
failed, and say so on stderr; then print the block as
print-follow-up-request-block-from-merge-lane-2-reviews does and, when it holds a finding, file the fix-later findings
issue, naming --author-agent-seat unless it is MERGE_QUEUE_LINE_AUTHOR_NOT_NAMED, and print its link on the next
line. The ticks come first, so that a block that
is refused or fails still leaves them done. A box whose pull request closes unmerged stays open. When the label is
missing it is made with gh label create first. An open issue already titled for the pull request, as after a run that
failed past the filing, is not filed again; its link is printed.

print-follow-up-request-block-from-merge-lane-2-reviews, which also gives the reviewer brief its block: read every
review of the pull request that merge-lane-2's GitHub account posted, with its inline comments, replies left out, and
the comments the posting program, POSTING_PROGRAM_FILE_NAME, moved into its body; read each comment's category by the
mark that program opened it with, a mark of a retired grade name read as the grade it maps to; then print the
request line and one numbered line for each fix-later finding, "<n>. fix-later: `<path>:<line>`: <text>", its text
joined onto one line; a nit is a fix-later finding, so it is printed as one. A comment whose id a round record
names as settled, a record matching the fix-round program's ROUND_RECORD_SETTLED_FINDING_COMMENT_IDS_PATTERN on this
pull request or one it replaces, among the records that program's round_records_in_force() keeps, is left out once its category mark is read: that program's --check names there
only the findings a fix-round fixed, moved or showed do not hold. A dropped finding, a comment opening with the posting program's DROPPED_MARK, is asked of no one, so it is not printed. A finding a later review restates, with the same category, path and text, is printed once; the text is compared without its "(Codex finding <id>)" mark, since a Codex finding's id changes when its line range does. Before printing,
the block is parsed back with parse_follow_up_request_blocks_from_message_text(), as the hook parses it, and must
read back as the same lines. With no such finding it prints nothing. It refuses when merge-lane-2 has no approving
review of the pull request, and when one of merge-lane-2's comments opens with no mark, as a review posted before
the posting program wrote category marks does. The findings of merge-lane-2's reviews of each pull request this one
replaces, by its description's #replaces lines followed as REPLACES_READER_FILE_NAME reads them, come first, oldest
pull request first, read the same way but with no approving review needed; a #replaces line that reader cannot
follow is refused.

A block that differs from the saved one is a new request: saving it removes
the answers file, with its started findings and its finished mark, but keeps the topic branch records,
which remove-topic-branches-and-worktrees still needs.

Not handled: whether a pull request handles its findings, which merge-lane-2
judges; two subagents following up one pull request at once, or a subcommand run at the same moment as another one, or
as a new request is saved, whose records can overwrite each other; a finding that spans more than one line, which the
hook does not save; the branch the agent harness made the worktree on, which
start-topic-branch leaves; commits made on any branch but the checked-out one, which the push leaves out.

Each text that has the agent tell the user something hands it the finished sentence, which names the pull request
followed up by its link, built from REPOSITORY, and by its title when gh pr view gives it within
TITLE_TIMEOUT_SECONDS; otherwise by its link alone.

Exit codes: 0 done; 1 refused, or remove-topic-branches-and-worktrees left something in place, or open-pull-request
left a finding the answer it got meanwhile, each said with what to do; 2 git, gh or a file failed, said on stderr, and what the subcommand
did before the failure stays done, or the arguments are not ones the program
takes, which argparse says on stderr, followed by what to do.
"""

import argparse
import functools
import importlib.util
import itertools
import json
import math
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

_git_output_spec = importlib.util.spec_from_file_location(
    "git_machine_readable_output_runner_and_parser__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git_machine_readable_output_runner_and_parser__common.py")
git_output = importlib.util.module_from_spec(_git_output_spec)
_git_output_spec.loader.exec_module(git_output)
_put_back_spec = importlib.util.spec_from_file_location(
    "saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common.py")
put_back = importlib.util.module_from_spec(_put_back_spec)
_put_back_spec.loader.exec_module(put_back)


def load_script_beside_this_one(file_name):
    spec = importlib.util.spec_from_file_location(
        Path(file_name).stem.replace("-", "_"), Path(__file__).resolve().with_name(file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


defect_line_reader = load_script_beside_this_one(
    "pull-request-description-defect-line-root-cause-status-and-follow-up-link-reader.py")
pre_push_conflict_check = load_script_beside_this_one("git-client-side-hooks-pre-push-conflict-check.py")
new_shared_names_lister = load_script_beside_this_one("new-shared-names-in-changed-files-list.py")

PROGRAM = "scripts/" + Path(__file__).name
REPOSITORY = "nedsnodes/nedsnodes"
POSTING_PROGRAM_FILE_NAME = "merge-lane-pull-request-reviewer-review-post-and-read-back.py"
REPLACES_READER_FILE_NAME = "pull_request_description_replaces_line_replaced_pull_request_chain_reader__common.py"
FOLLOW_UP_REQUEST_LINE_START = "#follow_up_request"
FOLLOW_UP_REQUEST_BLOCK_SAVE_HOOK_PATH = ("nn-systems/general-tools/pull-request-follow-up-request-from-merge-lane-2-message-save-and-"
                  "forked-subagent-brief-hand-over-user-prompt-submit-hook.py")
MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR = "the SendMessage message in which merge-lane-2 tells the pull request's author that the pull request merged"
FOLLOW_UP_REQUEST_LINE_PATTERN = re.compile(r"^#follow_up_request#? pull request (\d+)[ \t]*$")
FINDING_LINE_PATTERN = re.compile(r"^(\d+)\.\s+(\S.*)$")
ASCII_LINE_END_PATTERN = re.compile(r"\r\n|\r|\n")
PULL_REQUEST_LINK_PATTERN = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/\d+")
PULL_REQUEST_FOLLOW_UP_REQUESTS_DIRECTORY_NAME = "pull-request-follow-up-requests"
SAVED_FINDINGS_FILE_NAME_FORMAT = "pull-request-{number}-non-blocking-findings.md"
TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT = "pull-request-{number}-follow-up-topic-branches-and-worktrees.json"
FINDING_ANSWERS_FILE_NAME_FORMAT = "pull-request-{number}-follow-up-finding-answers.json"
FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME = "follow-up-pull-request-title-and-description.md"
GH_TIMEOUT_SECONDS = 60
# Short, as the title only adds to a sentence the user gets after a failure, which it must not hold up.
TITLE_TIMEOUT_SECONDS = 15
GH_PR_CREATE_TRIES = 2
PUSH_ITSELF_SECONDS = 120
FETCH_TIMEOUT_SECONDS = 300
# gh pr create's words, when a pull request for the head branch is already open, before its link.
PULL_REQUEST_ALREADY_OPEN_WORDS = "already exists"
# Run from the worktree, so it tests the worktree's own scripts, as it says it does.
PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH = "scripts/pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py"
# How that program's messages start, and the one its test runner's output follows.
READY_FOR_REVIEW_PROGRAM_MESSAGE_START = "pull request ready for review: "
READY_FOR_REVIEW_PROGRAM_TEST_RUN_MESSAGE_START = READY_FOR_REVIEW_PROGRAM_MESSAGE_START + "running, in a scratch worktree of "
GH_PR_CREATE_OUTCOME_OPENED = "Opened"
FIX_LATER_FINDINGS_ISSUE_LABEL = "follow-up"
FIX_LATER_FINDINGS_ISSUE_LABEL_DESCRIPTION = "A merged pull request's fix-later findings, one box each"
FIX_LATER_FINDINGS_ISSUE_TITLE_FORMAT = "Follow-ups of PR {number}"
FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_FORMAT = " (follow-up pull request {link})"
FIX_LATER_FINDINGS_ISSUE_BOX_PATTERN = re.compile(r"^- \[([ xX])\] (\d+)\. ")
FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_PATTERN = re.compile(
    r" \(follow-up pull request (https://github\.com/[^/\s]+/[^/\s]+/pull/\d+)\)$")
ISSUE_LINK_PATTERN = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/issues/\d+")
# Open fix-later findings issues are few; a list this long would mean they are not being closed.
OPEN_FIX_LATER_FINDINGS_ISSUES_LIST_LIMIT = 1000
FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT = 256
# The author field of a merge-queue line written without the author's agent-seat.
MERGE_QUEUE_LINE_AUTHOR_NOT_NAMED = "not-named"
GH_PR_CREATE_OUTCOME_FOUND_ALREADY_OPEN = "Found already open"
START_ARGUMENTS = "start-topic-branch <topic-branch> --finding-numbers <n>[,<n>...]"
LEAVE_OUT_ARGUMENTS = 'record-finding-leave-out-reason <n> --reason "<why>"'
DECLINED_ARGUMENTS = 'record-finding-declined-but-still-wanted <n> --reason "<why>"'
WAITING_ARGUMENTS = 'record-finding-as-waiting-for-user-ruling <n> --what-it-would-change "<what it would change>"'
REOPEN_ARGUMENTS = 'reopen-waiting-finding-with-user-ruling <n> --user-ruling "<his words>"'
WAITING_KEY = "waiting_for_user_ruling"
DECLINED_KEY = "declined_but_still_wanted"
TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND = "tick-boxes-the-merged-pull-request-follows-up-close-done-issues-and-file-its-fix-later-findings-issue"
TITLE_AND_DESCRIPTION_FORM = "the pull request's title on the first line, a blank line, then the description"
DO_NOT_COMMIT_LINE = "Do not commit it: it is never part of the pull request."
SUBAGENT_LINE = "If you are a subagent, pass that sentence to the agent that dispatched you instead."
# Each text this program hands an agent follows
# docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.


def push_time_limit_seconds(environment):
    # Sized from the time budget the pre-push conflict check bounds itself to, plus the push itself.
    return math.ceil(pre_push_conflict_check.time_budget_seconds(environment) + PUSH_ITSELF_SECONDS)


class Refused(Exception):
    """A rule stops the subcommand; the text says which and what to do."""


class StepFailed(Exception):
    """git, gh or a file failed. instructions, when given, replace the usual ones."""

    def __init__(self, text, instructions=None):
        super().__init__(text)
        self.instructions = instructions


class GhCouldNotStart(StepFailed):
    """gh could not be started, which a second try does not change."""


def command(number, subcommand):
    return f"python3 {PROGRAM} {number} {subcommand}"


@functools.lru_cache(maxsize=None)
def build_followed_up_pull_request_citation_with_title_and_link(number):
    """"pull request [<title>](<link>)" for the pull request followed up, or "pull request <link>" when gh pr view
    gives no title. Fetched only when a sentence for the user is built, so no other step waits on GitHub."""
    link = f"https://github.com/{REPOSITORY}/pull/{number}"
    try:
        title = gh(["pr", "view", str(number), "--repo", REPOSITORY, "--json", "title", "--jq", ".title"],
                   timeout_seconds=TITLE_TIMEOUT_SECONDS).strip()
    except StepFailed:
        title = ""
    return f"pull request [{title}]({link})" if title else f"pull request {link}"


def pass_on_to_the_user(sentence, start="Pass"):
    return f'{start} this sentence to the user word for word: "{sentence}"'


def fails_sentence(subcommand, number, error):
    # On one line, as git's error text can span several.
    return (f"{subcommand} fails with this error, so the follow-up of {build_followed_up_pull_request_citation_with_title_and_link(number)} is "
            f"stopped until it is fixed: {' '.join(str(error).split())}")


def build_follow_up_request_forked_subagent_brief(request):
    """The brief the hook hands the author for request."""
    number = request.number
    return "\n".join([
        f"merge-lane-2 merged pull request {number} and sent {request.finding_count} non-blocking "
        "findings to follow up now:",
        "",
        *request.lines,
        "",
        f"Each \"Program:\" below means: run {command(number, '')}followed by the words after it.",
        "",
        "For you, the author:",
        "Dispatch one subagent with the Agent tool: subagent_type \"fork\", isolation \"worktree\", "
        "run_in_background true. Give it this whole text unchanged; it skips the lines under "
        "\"For you, the author\".",
        "When it has ended, do what the lines that end its report say for the agent that dispatched it, if it has such lines, then Program: remove-topic-branches-and-worktrees",
        "",
        "For the subagent, in your own worktree: Program: next-step. Do what it prints, then run Program: next-step "
        "again, until it prints \"Done\".",
        "If a command refuses or fails, do what it prints.",
    ])


class FollowUpRequest:
    """One "#follow_up_request pull request <number>" line and the numbered findings after it."""

    def __init__(self, number, lines):
        self.number = number
        self.lines = lines

    @property
    def text(self):
        return "\n".join(self.lines) + "\n"

    @property
    def finding_count(self):
        return len(self.lines) - 1


def parse_follow_up_request_blocks_from_message_text(text):
    """Every follow-up request block in text, in order.

    A block ends at the first line after its request line that is not a numbered finding. Raises
    ValueError, naming the pull request, for a block whose findings are not numbered 1, 2, 3 and so
    on, or that has none; and, quoting the line, for a line that starts with #follow_up_request but is
    not the request line, since merge-lane-2 writes the block by hand and a variant would otherwise be
    skipped without a word."""
    # Not str.splitlines(): a finding may quote U+0085, U+2028 or U+2029, which it would treat as line ends.
    lines = ASCII_LINE_END_PATTERN.split(text)
    requests = []
    for index, line in enumerate(lines):
        request = FOLLOW_UP_REQUEST_LINE_PATTERN.match(line)
        if not request:
            if line.startswith(FOLLOW_UP_REQUEST_LINE_START):
                raise ValueError(f"the line `{line.strip()}` starts with {FOLLOW_UP_REQUEST_LINE_START} but is not "
                                 f"`{FOLLOW_UP_REQUEST_LINE_START} pull request <number>` alone on its line, with "
                                 "the findings numbered `1.`, `2.`, `3.` and so on, one to a line, on the lines after it")
            continue
        number = int(request.group(1))
        findings = []
        for following in lines[index + 1:]:
            finding = FINDING_LINE_PATTERN.match(following)
            if not finding:
                break
            findings.append(following)
        numbers = [int(FINDING_LINE_PATTERN.match(finding).group(1)) for finding in findings]
        if not findings or numbers != list(range(1, len(findings) + 1)):
            raise ValueError(f"the lines after `#follow_up_request pull request {number}` are not "
                             "findings numbered `1.`, `2.`, `3.` and so on, one finding to a line")
        requests.append(FollowUpRequest(number, [line, *findings]))
    return requests


def git(directory, arguments, **options):
    """git's stdout."""
    # Absolute, so a failure names the directory: "." says nothing to the agent reading it.
    try:
        return git_output.run_git(Path(directory).absolute(), arguments, **options).decode()
    except git_output.GitCommandFailed as failure:
        raise StepFailed(str(failure)) from None


def gh(arguments, timeout_seconds=None):
    # The subcommand alone names the call: pr create's arguments hold the whole description.
    name = "gh " + " ".join(arguments[:2])
    timeout_seconds = timeout_seconds or GH_TIMEOUT_SECONDS
    try:
        completed = subprocess.run(["gh", *arguments], capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"{name} did not finish within {timeout_seconds} s") from None
    except OSError as error:
        raise GhCouldNotStart(f"could not start gh: {error}") from None
    if completed.returncode < 0:
        raise StepFailed(f"{name} was killed by signal {-completed.returncode}: "
                         f"{completed.stderr.strip() or 'it printed no error text'}")
    if completed.returncode != 0:
        raise StepFailed(f"{name} exited {completed.returncode}: "
                         f"{completed.stderr.strip() or 'it printed no error text'}")
    return completed.stdout


def state_directory(directory=".", environment=None):
    """PULL_REQUEST_FOLLOW_UP_REQUESTS_DIRECTORY_NAME in the git common directory, which the checkout and its worktrees share.
    git runs in `environment`, by default this process's."""
    common = git(directory, ["rev-parse", "--path-format=absolute", "--git-common-dir"],
                 environment=environment).strip()
    return Path(common) / PULL_REQUEST_FOLLOW_UP_REQUESTS_DIRECTORY_NAME


def state_file(directory, name_format, number):
    return directory / name_format.format(number=number)


def read_text_if_present(path):
    try:
        return path.read_text()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StepFailed(f"could not read {path}: {error}") from None


def write_text(path, text):
    """Write text to path whole, or leave the file already there as it was."""
    try:
        put_back.saved_copy_put_back_at_path(text.encode(), path)
    except OSError as error:
        raise StepFailed(f"could not write {path}: {error}") from None


def remove_file(path):
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise StepFailed(f"could not remove {path}: {error}") from None


def read_json(path, empty):
    text = read_text_if_present(path)
    if text is None:
        return empty
    try:
        return json.loads(text)
    except ValueError as error:
        raise StepFailed(f"could not read {path}: it is not the JSON this program writes: {error}") from None


def write_json(path, value):
    write_text(path, json.dumps(value, indent=2) + "\n")


def save_follow_up_request_and_clear_answers_when_its_findings_changed(request, directory="."):
    """Save request's block for its pull request, as the hook does. A block that differs from the one
    saved is a new request, so the answers file, its started findings and finished mark included, is removed."""
    states = state_directory(directory)
    saved = state_file(states, SAVED_FINDINGS_FILE_NAME_FORMAT, request.number)
    if read_text_if_present(saved) == request.text:
        return saved
    answers = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, request.number)
    # Set aside, not removed, before the save: answers left in place on a new block would stay on it for good,
    # and answers removed before a save that fails would be lost while the old block stays.
    set_aside = answers.with_name(answers.name + ".set-aside-while-a-new-request-is-saved")
    try:
        os.replace(answers, set_aside)
    except FileNotFoundError:
        set_aside = None
    except OSError as error:
        raise StepFailed(f"could not set aside {answers} before saving the new request: {error}") from None
    try:
        write_text(saved, request.text)
    except StepFailed as error:
        if set_aside is not None:
            try:
                os.replace(set_aside, answers)
            except OSError as put_back_error:
                raise StepFailed(f"{error}; the old request is still saved, but its answers are now in {set_aside} "
                                 f"and could not be put back: {put_back_error}. Move {set_aside} back to {answers} "
                                 "before the next step, or the step asks again for findings already answered.") from None
        raise StepFailed(f"{error}; the old request and its answers are left as they were.") from None
    if set_aside is not None:
        try:
            set_aside.unlink()
        except OSError:
            pass  # Nothing reads the set-aside file, and the next new request's set-aside replaces it.
    return saved


def saved_follow_up_request(states, number):
    saved = state_file(states, SAVED_FINDINGS_FILE_NAME_FORMAT, number)
    text = read_text_if_present(saved)
    if text is None:
        raise Refused(f"No follow-up request from merge-lane-2 is saved for pull request {number}: "
                      f"{saved} does not exist.\n"
                      "If merge-lane-2's message for that pull request has no line "
                      f"\"#follow_up_request pull request {number}\", this program does not handle it: "
                      "follow up the message's findings by hand, as CLAUDE.md says.\n"
                      "If the message has that line, the hook did not save the block: follow up the "
                      "message's findings by hand, as CLAUDE.md says, and "
                      + pass_on_to_the_user("The follow-up request hook did not save merge-lane-2's findings for "
                                            f"{build_followed_up_pull_request_citation_with_title_and_link(number)}.", "pass")
                      + f"\n{SUBAGENT_LINE}")
    try:
        requests = parse_follow_up_request_blocks_from_message_text(text)
    except ValueError as error:
        requests, problem = [], str(error)
    else:
        problem = "it does not hold exactly one block, for this pull request"
    if len(requests) != 1 or requests[0].number != number:
        raise StepFailed(f"the saved follow-up request {saved} cannot be read: {problem}")
    return requests[0]


def numbers_text(numbers):
    numbers = [str(number) for number in numbers]
    return numbers[0] if len(numbers) == 1 else ", ".join(numbers[:-1]) + " and " + numbers[-1]


def findings_text(numbers):
    return ("finding " if len(numbers) == 1 else "findings ") + numbers_text(numbers)


def answer_text(answer):
    if "link" in answer:
        return answer["link"]
    if WAITING_KEY in answer:
        return "Still open, waiting for the user's decision: it would change " + answer[WAITING_KEY]
    if DECLINED_KEY in answer:
        return ("Declined in this follow-up but still wanted, its box left open on the fix-later findings issue: "
                + answer[DECLINED_KEY])
    return "Left out: " + answer["reason"]


def waiting_findings(request, answers):
    return [index for index in range(1, request.finding_count + 1) if WAITING_KEY in answers.get(str(index), {})]


def finding_text(request, finding):
    return FINDING_LINE_PATTERN.match(request.lines[finding]).group(2)


def still_unanswered_text(number, request, answers):
    unanswered = [index for index in range(1, request.finding_count + 1) if str(index) not in answers]
    if not unanswered:
        return f"Every finding has an answer: run {command(number, 'finish-and-print-merge-lane-2-message')}"
    return (f"{findings_text(unanswered).capitalize()} "
            f"{'has' if len(unanswered) == 1 else 'have'} no answer yet.")


def refuse_unknown_or_answered(number, request, answers, findings, not_done, answered_instruction):
    unknown = [finding for finding in findings if not 1 <= finding <= request.finding_count]
    if unknown:
        raise Refused(f"merge-lane-2 sent {request.finding_count} findings for pull request {number}, "
                      f"numbered 1 to {request.finding_count}, so there "
                      f"{'is no' if len(unknown) == 1 else 'are no'} {findings_text(unknown)}, and {not_done}.\n"
                      f"Run the same command again with finding numbers from 1 to {request.finding_count}.")
    answered = [finding for finding in findings if str(finding) in answers]
    if answered:
        raise Refused(f"{findings_text(answered).capitalize()} of pull request {number}'s follow-up "
                      f"request already {'has' if len(answered) == 1 else 'have'} an answer, so {not_done}:\n"
                      + "\n".join(f"{finding}. {answer_text(answers[str(finding)])}" for finding in answered)
                      + "\n" + answered_instruction(answered))


def start_topic_branch(number, branch, findings):
    states = state_directory()
    # Before the reads: another subcommand can write the files during a fetch, which can be slow.
    git(".", ["fetch", "origin"], timeout_seconds=FETCH_TIMEOUT_SECONDS)
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    branches_file = state_file(states, TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT, number)
    # Read for its failure alone, which after the switch would leave a branch no file records.
    read_json(branches_file, [])
    refuse_unknown_or_answered(
        number, request, read_json(answers_file, {}).get("answers", {}), findings, "no topic branch was made",
        lambda answered: "Each finding takes one answer: run the same command again without "
                         + ("that finding." if len(answered) == 1 else "those findings."))
    worktree = git(".", ["rev-parse", "--show-toplevel"]).strip()
    # rstrip, not strip: a line git status prints for an unstaged change starts with a space.
    changed = git(".", ["status", "--porcelain", "--untracked-files=no"]).rstrip("\n")
    if changed:
        raise Refused(f"{worktree} has uncommitted changes to tracked files, so no topic branch was made:\n"
                      f"{changed}\n"
                      "Commit or remove them, then run the same start-topic-branch command again.")
    try:
        git(".", ["switch", "--no-overwrite-ignore", "-c", branch, "origin/main"])
    except StepFailed as failure:
        raise StepFailed(str(failure),
                         "If git says the branch already exists or is not a valid branch name, run "
                         f"{command(number, START_ARGUMENTS.replace('<topic-branch>', '<another topic-branch>'))}\n"
                         + pass_on_to_the_user(fails_sentence("start-topic-branch", number, failure), "Otherwise pass")
                         + f"\n{SUBAGENT_LINE}") from None
    # Read again: another subcommand can have written either file during the switch.
    records = read_json(branches_file, [])
    # Replaced, not added beside: a branch name used again must not carry the title and description an earlier pull
    # request of that name was given.
    write_json(branches_file, [*(entry for entry in records
                                 if (entry["branch"], entry["worktree"]) != (branch, worktree)),
                               {"branch": branch, "worktree": worktree}])
    answers_record = read_json(answers_file, {})
    answers_record["started"] = {**answers_record.get("started", {}),
                                 **{str(finding): branch for finding in findings}}
    write_json(answers_file, answers_record)
    print(f"On topic branch {branch}, made from origin/main and recorded for pull request {number}'s "
          "follow-up.")


def read_title_and_description(path, given=None):
    """The text, title and description in path, or in given, the text open-pull-request already gave the branch's
    pull request, when no file is read."""
    if given is not None:
        title, _, rest = given.partition("\n")
        return given, title.strip(), rest.partition("\n")[2]
    text = read_text_if_present(path)
    if text is None:
        raise Refused(f"{path} does not exist, so open-pull-request pushed nothing.\n"
                      f"Write it at the root of your worktree: {TITLE_AND_DESCRIPTION_FORM}.\n"
                      f"{DO_NOT_COMMIT_LINE}\n"
                      "Then run the same open-pull-request command again.")
    title, _, rest = text.partition("\n")
    blank, _, description = rest.partition("\n")
    if not title.strip() or blank.strip() or not description.strip():
        raise Refused(f"{path} is not {TITLE_AND_DESCRIPTION_FORM}, so open-pull-request pushed nothing.\n"
                      "Write it in that form.\n"
                      f"{DO_NOT_COMMIT_LINE}\n"
                      "Then run the same open-pull-request command again.")
    if not defect_line_reader.pull_request_description_defect_lines(description):
        raise Refused(f"The description in {path} has no line beginning \"#root_cause\", "
                      "\"#root_cause_not_fixed\" or \"#no_defect_fixed\", so open-pull-request pushed nothing: "
                      "scripts/merge-gate.sh does not merge a pull request without one.\n"
                      "Add a line for each defect the pull request fixes, or one line if it fixes none, "
                      "starting each line with its hashtag:\n"
                      "If the change removes the defect's root cause: #root_cause, then that cause.\n"
                      "If the root cause stays, or none was found: #root_cause_not_fixed, then the cause, or "
                      "that none was found, and the reason, then, on the same line, #follow_up and the full "
                      "https://github.com/ link of the open issue or pull request that will fix the cause or "
                      "look for it.\n"
                      "If the pull request fixes no defect: #no_defect_fixed.\n"
                      "Then run the same open-pull-request command again.")
    return text, title.strip(), description


def build_pull_request_description_ending_with_follow_up_request_line(description, number):
    """The description, with the line "#follow_up_request pull request <number>" added at its end unless a line of it
    already is that line, with or without the hashtag's closing `#`."""
    request_line = f"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}"
    if any((request := FOLLOW_UP_REQUEST_LINE_PATTERN.match(line)) and int(request.group(1)) == number
           for line in description.splitlines()):
        return description
    return description.rstrip("\n") + f"\n\n{request_line}\n"


def unanswered_started_findings(record, branch=None):
    """The findings start-topic-branch recorded, for branch or for any, that have no answer, lowest first."""
    answers = record.get("answers", {})
    return sorted(int(finding) for finding, started in record.get("started", {}).items()
                  if finding not in answers and branch in (None, started))


def open_pull_request(number, findings, confirm_dispatching_agent_checked_new_shared_names=False):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    worktree = git(".", ["rev-parse", "--show-toplevel"]).strip()
    branches_file = state_file(states, TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT, number)
    entries = [entry for entry in read_json(branches_file, []) if entry["worktree"] == worktree]
    recorded = [entry["branch"] for entry in entries]
    if not recorded:
        raise Refused(f"start-topic-branch recorded no topic branch in {worktree} for pull request {number}'s "
                      "follow-up, so open-pull-request has no branch to push, and pushed nothing.\n"
                      f"Run {command(number, START_ARGUMENTS)} in this worktree, make "
                      "and commit the change on that branch, and run the same open-pull-request command again.")
    branch = git(".", ["branch", "--show-current"]).strip()
    if branch not in recorded:
        commits = git(".", ["log", "--oneline", "origin/main..HEAD"]).rstrip("\n")
        raise Refused(f"this worktree has {branch or 'no branch'} checked out, which start-topic-branch did not "
                      f"record for pull request {number}'s follow-up, so open-pull-request pushed nothing.\n"
                      "HEAD holds these commits that are not on origin/main:\n"
                      f"{commits}\n"
                      "Switch to the topic branch whose pull request you are opening, one of "
                      f"{numbers_text(recorded)}, with git switch <topic-branch>, and run the same open-pull-request "
                      "command again.")
    if findings is None:
        findings = unanswered_started_findings(record, branch)
        if not findings:
            raise Refused(f"start-topic-branch recorded no finding without an answer for topic branch {branch} of "
                          f"pull request {number}'s follow-up, so open-pull-request pushed nothing.\n"
                          "If the pull request handles findings, run the same command again with "
                          "--handled-finding-numbers <n>[,<n>...] naming them.\n"
                          f"Otherwise run {command(number, 'next-step')} and do what it prints.")
    refuse_unknown_or_answered(
        number, request, answers, findings, "open-pull-request pushed nothing",
        lambda answered: ("Each finding takes one answer: run the same command again without "
                          + ("that finding." if len(answered) == 1 else "those findings.")
                          + ("" if len(answered) < len(findings) else
                             "\nIf that leaves no finding, do not open this branch's pull request: other "
                             "answers already cover what it handles. Go on with the next topic, and leave the "
                             "branch: remove-topic-branches-and-worktrees shows its commits to the "
                             "author, who decides whether to keep them.")))
    description_file = Path(worktree) / FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME
    entry = next(entry for entry in entries if entry["branch"] == branch)
    given, given_to = entry.get("title_and_description_given"), entry.get("title_and_description_given_to")
    # A pull request closed or merged since, whether or not its link was recorded, gets a replacement, which takes the
    # file's text, not the recorded one.
    if given is not None:
        try:
            states_of_pull_requests = branch_pull_request_states(branch)
        except GhCouldNotStart:
            raise
        except StepFailed as failure:
            # Keeping the recorded text can at worst open a replacement with an old description, which its review reads.
            states_of_pull_requests = []
            print(f"Notice: the pull requests of {branch} could not be listed ({' '.join(str(failure).split())}), so "
                  "open-pull-request uses the title and description it recorded, as it does while the branch's pull "
                  "request is open. If it opens a new pull request in place of one closed or merged, check that new "
                  "pull request's title and description, and if they are the closed or merged one's, correct them "
                  "with gh pr edit <new pull request> --title <title> --body-file <file>, keeping the description's "
                  f"last line, \"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}\".", file=sys.stderr)
        if "OPEN" not in states_of_pull_requests and states_of_pull_requests:
            given = given_to = None
    # The text is recorded before GitHub is changed, so a run again gives the pull request no other, such as the next
    # topic branch's that the file holds by then, and reads no file.
    title_and_description_text, title, description = read_title_and_description(description_file, given)
    if not confirm_dispatching_agent_checked_new_shared_names:
        refuse_new_shared_names_the_dispatching_agent_has_not_checked(number, worktree)
    if given is None:
        try:
            record_topic_branch_entry_fields(branches_file, worktree, branch, {
                "title_and_description_given": title_and_description_text, "title_and_description_given_to": None})
        except StepFailed as failure:
            raise StepFailed(f"the title and description in {description_file} could not be recorded, so "
                             f"open-pull-request pushed nothing and changed nothing on GitHub: {failure}",
                             "Fix the cause, then run the same open-pull-request command again.\n"
                             + pass_on_to_the_user(fails_sentence("open-pull-request", number, failure),
                                                   "If you cannot fix it, pass")
                             + f"\n{SUBAGENT_LINE}") from None
    try:
        # --quiet leaves on stderr only errors and what the hooks and the remote print.
        _, push_warnings = git_output.run_git(".", ["push", "--quiet", "-u", "origin", branch], return_stderr=True,
                                              timeout_seconds=push_time_limit_seconds(os.environ))
    except git_output.GitCommandFailed as failure:
        if failure.returncode is None:
            raise StepFailed(f"git push -u origin {branch} failed ({failure.stderr}), so no pull request "
                             "was opened.") from None
        raise StepFailed(
            f"git push -u origin {branch} exited {failure.returncode}, so no pull request was "
            f"opened. git's output:\n{failure.stderr.strip()}",
            "If git's output shows the pre-push hook refusing the push, do what it "
            "says, commit the fix, and run the same open-pull-request command again.\n"
            + pass_on_to_the_user(f"git push of {branch} fails, so the follow-up of "
                                  f"{build_followed_up_pull_request_citation_with_title_and_link(number)} is stopped until it works.",
                                  "Otherwise pass")
            + f"\n{SUBAGENT_LINE}") from None
    # The pre-push hook lets a push through when one of its checks fails, and says so only on stderr.
    if push_warnings.strip():
        print(f"git push -u origin {branch} succeeded, and printed:\n{push_warnings.rstrip()}", file=sys.stderr)
    body = build_pull_request_description_ending_with_follow_up_request_line(description, number)
    output, opened = gh_pr_create_tried_twice(
        ["pr", "create", "--draft", "--base", "main", "--head", branch, "--title", title, "--body", body])
    links = PULL_REQUEST_LINK_PATTERN.findall(output)
    if not links:
        links = [link_gh_pr_list_finds(number, branch, output)]
    link = links[-1]
    if given_to != link:
        if given_to is None and opened == GH_PR_CREATE_OUTCOME_FOUND_ALREADY_OPEN:
            set_title_and_description_of_pull_request_found_already_open(number, link, title, body, description_file)
        try:
            record_topic_branch_entry_fields(branches_file, worktree, branch, {"title_and_description_given_to": link})
        except StepFailed as failure:
            raise opened_pull_request_link_not_recorded(number, opened, link, branch, description_file,
                                                        failure) from None
    mark_ready_for_review_after_its_test_suites_pass(number, branch, worktree, link, description_file)
    # Read again: an answer or a new request can have been saved during the check, which can take an hour.
    try:
        record = read_json(answers_file, {})
        request_now = saved_follow_up_request(states, number)
    except (StepFailed, Refused) as failure:
        raise opened_pull_request_link_not_recorded(number, opened, link, branch, description_file, failure) from None
    if request_now.text != request.text:
        retry = "open-pull-request --handled-finding-numbers <n>[,<n>...]"
        if confirm_dispatching_agent_checked_new_shared_names:
            retry += f" {new_shared_names_lister.CONFIRM_DISPATCHING_AGENT_CHECKED_NEW_SHARED_NAMES_COMMAND_LINE_FLAG}"
        record_merged = LEAVE_OUT_ARGUMENTS.replace(
            "<why>", f"Handled by {link}, which merged before its link could be recorded")
        raise Refused(f"{opened} {link}, but a new follow-up request for pull request {number} was saved while "
                      f"open-pull-request ran, so the link was not recorded: the numbers of "
                      f"{findings_text(findings)}, which open-pull-request was run for, may name other findings now. {description_file} is kept.\n"
                      "Read the new request's findings in "
                      f"{state_file(states, SAVED_FINDINGS_FILE_NAME_FORMAT, number)}.\n"
                      f"If {link} handles some or all of them and is still open, run this, which opens no second "
                      f"pull request but records {link}, and removes {description_file} if it still holds {link}'s title and "
                      "description, as a background command and "
                      f"with {branch} checked out: {command(number, retry)}\n"
                      f"If {link} handles some or all of them and has merged, run this for each finding it handles: "
                      f"{command(number, record_merged)}\n"
                      f"If {link} handles none of them, or was closed without merging, leave {link} as it is.\n"
                      f"If {link} has merged, was closed without merging or handles none of them, remove "
                      f"{description_file}, unless it now holds the next topic branch's title and description.")
    answers = record.get("answers", {})
    answer = {"link": link, "branch": branch}
    answered_meanwhile = [finding for finding in findings if answers.get(str(finding), answer) != answer]
    to_record = [finding for finding in findings if finding not in answered_meanwhile]
    if to_record:
        try:
            written = fix_later_findings_issue_box_lines_pull_request_link_write(number, to_record, link)
        except StepFailed as failure:
            raise opened_pull_request_link_not_recorded(number, opened, link, branch, description_file, failure) from None
        answers.update({str(finding): answer for finding in to_record})
        record["answers"] = answers
        try:
            write_json(answers_file, record)
        except StepFailed as failure:
            raise opened_pull_request_link_not_recorded(number, opened, link, branch, description_file, failure) from None
        if written:
            print(written)
        print(f"{opened} {link} for {findings_text(to_record)} of pull request {number}'s follow-up "
              "request, and recorded it.")
    if answered_meanwhile:
        print(f"{opened} {link}, but {findings_text(answered_meanwhile)} of pull request {number}'s follow-up request "
              "got another answer while open-pull-request ran, so that answer was kept and the link was not recorded:\n"
              + "\n".join(f"{finding}. {answer_text(answers[str(finding)])}" for finding in answered_meanwhile)
              + "\nIf the pull request does not handle a finding listed here, leave that finding as it is.\n"
              f"If it does handle one, add \" (handled after that answer by {link})\" at the end of that finding's line in "
              "the message finish-and-print-merge-lane-2-message prints, before you send it.")
    text_now = read_text_if_present(description_file)
    if text_now == title_and_description_text:
        remove_file(description_file)
    elif text_now is not None:
        left = (f"{description_file} changed while open-pull-request ran, so it was left in place; {link} has the title "
                "and description the file held when open-pull-request started." if given is None else
                f"{description_file} does not hold {link}'s title and description, so it was left in place; {link} keeps "
                "the title and description an earlier open-pull-request run of this branch gave it.")
        print(f"{left}\n"
              "If it now holds the next topic branch's title and description, leave it.\n"
              f"If it holds a correction for {link}: first add the line "
              f"\"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}\" at the file's end when it lacks it, then run "
              f"gh pr edit {link} with the file's first line as --title and the text below its first blank line as --body, "
              "and once that succeeds remove the file.")
    print(still_unanswered_text(number, request, answers))
    return 1 if answered_meanwhile else 0


def record_topic_branch_entry_fields(branches_file, worktree, branch, fields):
    """Set fields on the topic-branches file's entry for branch in worktree; a failed read or write raises StepFailed."""
    # Read again: start-topic-branch in another worktree can have written the file meanwhile.
    records = read_json(branches_file, [])
    for entry in records:
        if entry["worktree"] == worktree and entry["branch"] == branch:
            entry.update(fields)
    write_json(branches_file, records)


def branch_pull_request_states(branch):
    """The states, OPEN, CLOSED or MERGED, of every pull request gh lists for branch."""
    return gh(["pr", "list", "--head", branch, "--state", "all", "--json", "state", "--jq", ".[].state"]).split()


def opened_pull_request_link_not_recorded(number, opened, link, branch, description_file, failure):
    """The StepFailed for a pull request that is open when a record open-pull-request needs cannot be read or written."""
    # A Refused's other lines say what to do when the file was never there.
    stopped = StepFailed(f"{opened} {link}, but its link was not recorded and {description_file} is kept, because "
                         f"{str(failure).splitlines()[0]}")
    stopped.instructions = (
        pass_on_to_the_user(fails_sentence("open-pull-request", number, stopped))
        + f"\n{SUBAGENT_LINE}\n"
        "Whoever that sentence reaches fixes the cause, or asks the user to; do not wait for the fix, but go on with "
        "other work.\n"
        f"Once the cause is fixed, run the same open-pull-request command again with {branch} checked out. It finds "
        f"{link} open, gives it no title and description other than the ones it recorded before opening it, whatever "
        f"{description_file} holds by then, records its link, and removes {description_file} if the file still holds "
        "that text."
        + (f"\nAbout the issue: {failure.instructions}" if isinstance(failure, StepFailed) and failure.instructions else ""))
    return stopped


def refuse_new_shared_names_the_dispatching_agent_has_not_checked(number, worktree):
    try:
        names = new_shared_names_lister.new_shared_names(Path(worktree))
    except new_shared_names_lister.GitFailure as failure:
        raise StepFailed(f"the new shared names of the topic branch could not be listed, so open-pull-request "
                         f"pushed nothing: {failure}") from None
    if names:
        raise Refused(new_shared_names_lister.unchecked_new_shared_names_refusal_text(
            names, "open-pull-request pushed nothing",
            "Make each rename in a commit on the topic branch.",
            "the same open-pull-request command again, with "
            f"{new_shared_names_lister.CONFIRM_DISPATCHING_AGENT_CHECKED_NEW_SHARED_NAMES_COMMAND_LINE_FLAG} added"))


def gh_pr_create_tried_twice(arguments):
    """gh pr create's output, and "Opened", or "Found already open" when a try refuses because the branch's pull
    request is already open and names it. A failure other than gh not starting gets a second try, and a second try
    that passes is printed as a notice."""
    first_failure = None
    for attempt in range(1, GH_PR_CREATE_TRIES + 1):
        try:
            output, opened = gh(arguments), GH_PR_CREATE_OUTCOME_OPENED
        except GhCouldNotStart:
            raise
        except StepFailed as failure:
            if PULL_REQUEST_ALREADY_OPEN_WORDS in str(failure) and PULL_REQUEST_LINK_PATTERN.search(str(failure)):
                output, opened = str(failure), GH_PR_CREATE_OUTCOME_FOUND_ALREADY_OPEN
            elif attempt < GH_PR_CREATE_TRIES:
                first_failure = failure
                continue
            else:
                raise StepFailed(f"both tries of gh pr create failed: {first_failure}; then {failure}") from None
        if first_failure is not None:
            print(f"Notice: gh pr create failed once ({' '.join(str(first_failure).split())}) and passed on the "
                  "second try.")
        return output, opened


def set_title_and_description_of_pull_request_found_already_open(number, link, title, body, description_file):
    """Give the pull request gh pr create found already open the title and description a fresh gh pr create gives."""
    try:
        gh(["pr", "edit", link, "--title", title, "--body", body])
    except StepFailed as failure:
        stopped = StepFailed(f"gh pr create found pull request {link} already open, and giving it the title and "
                             f"description in {description_file} failed: {failure}; the file is kept and no link was "
                             "recorded")
        stopped.instructions = (
            "If the error is one you can fix, such as a description GitHub does not take, fix it, then run the same "
            "open-pull-request command again.\n"
            "If GitHub or the network failed, run the same open-pull-request command again once.\n"
            + pass_on_to_the_user(fails_sentence("open-pull-request", number, stopped),
                                  "If neither holds, or the command run again fails the same way, pass")
            + f"\n{SUBAGENT_LINE}")
        raise stopped from None


def mark_ready_for_review_after_its_test_suites_pass(number, branch, worktree, link, description_file):
    """Run the ready-for-review program on the pull request at link, which it leaves as it is, with no test run, when
    it is already ready for review, and print what it prints, on success without its test runner's output: that can be a
    scratch worktree it could not remove, a run whose failing cases are main's, or that it ran no test suites."""
    ready_for_review_program = PULL_REQUEST_READY_FOR_REVIEW_MARK_AFTER_TEST_SUITES_CHECK_PROGRAM_RELATIVE_PATH
    pull_request_number = link.rstrip("/").rsplit("/", 1)[-1]
    try:
        completed = subprocess.run([sys.executable, ready_for_review_program, pull_request_number],
                                   cwd=worktree, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except OSError as error:
        stopped = StepFailed(f"{ready_for_review_program} could not start for pull request {link}: {error}; "
                             f"{description_file} is kept and no link was recorded")
        stopped.instructions = (
            "If the error is one you can fix, fix it, then run the same open-pull-request command again, which finds "
            "the pull request open and starts that program again.\n"
            + pass_on_to_the_user(fails_sentence("open-pull-request", number, stopped),
                                  "If you cannot fix it, or the command run again fails the same way, pass")
            + f"\n{SUBAGENT_LINE}")
        raise stopped from None
    printed = (completed.stdout + completed.stderr).strip()
    if completed.returncode != 0:
        tell = ("tell the user, quoting what this message says{}; if you are a subagent, tell the agent that "
                "dispatched you instead.")
        raise StepFailed(
            f"{ready_for_review_program} {pull_request_number} exited {completed.returncode}, so it did not confirm "
            f"that pull request {link} is ready for review. "
            f"{description_file} is kept and no link was recorded. "
            + (f"Its output, which says what it changed:\n{printed}" if printed else "It printed nothing."),
            ("Do what that output says, such as fixing a failing test suite and committing the fix on "
             f"{branch}. If the fix alters what the pull request does, correct its title and description with "
             f"gh pr edit {link} --title <title> --body-file <file>, keeping the description's last line, "
             f"\"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}\": the run again does not read {description_file} "
             f"and leaves the pull request's title and description as they are. Then, with {branch} checked out, run "
             "the "
             "same open-pull-request command again, which pushes the fix, finds the pull request open and runs that "
             "program again.\n"
             "If the output names a cause you cannot fix, "
             + tell.format(" up to that output and the output's lines that name the cause"))
            if printed else
            (f"Run the same open-pull-request command again once, with {branch} checked out.\n"
             "If it prints nothing that time too, " + tell.format(""))) from None
    shown = []
    in_test_runner_output = False
    for line in printed.splitlines():
        if line.startswith(READY_FOR_REVIEW_PROGRAM_MESSAGE_START):
            in_test_runner_output = line.startswith(READY_FOR_REVIEW_PROGRAM_TEST_RUN_MESSAGE_START)
        if not in_test_runner_output:
            shown.append(line)
    if shown:
        print(f"What {ready_for_review_program} {pull_request_number} printed, without its test runner's output:\n"
              + "\n".join(shown))


def link_gh_pr_list_finds(number, branch, create_output):
    """The link of the one open pull request gh pr list finds for branch, after gh pr create printed none."""
    lost = f"gh pr create exited 0 but printed no pull request link: {create_output.strip()!r}"
    instructions = (pass_on_to_the_user(f"open-pull-request could not record the pull request of branch {branch}, "
                                        f"so the follow-up of {build_followed_up_pull_request_citation_with_title_and_link(number)} is stopped "
                                        "until it is recorded.")
                    + f"\n{SUBAGENT_LINE}")
    try:
        listed = gh(["pr", "list", "--head", branch, "--json", "url", "--jq", ".[].url"])
    except StepFailed as failure:
        raise StepFailed(f"{lost}, and {failure}", instructions) from None
    links = PULL_REQUEST_LINK_PATTERN.findall(listed)
    if len(links) != 1:
        raise StepFailed(f"{lost}, and gh pr list --head {branch} printed {len(links)} pull request links, not one: "
                         f"{listed.strip()!r}", instructions)
    print(f"Notice: gh pr create exited 0 but printed no pull request link; gh pr list --head {branch} found "
          f"{links[0]}.")
    return links[0]


def record_finding_leave_out_reason(number, finding, reason):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    refuse_unknown_or_answered(
        number, request, {key: answer for key, answer in answers.items() if WAITING_KEY not in answer},
        [finding], "nothing was recorded",
        lambda answered: "Each finding takes one answer, so leave this one as it is and go on with the next.")
    if not reason.strip():
        raise Refused(f"--reason is empty, so nothing was recorded for finding {finding}.\n"
                      f"Run it again with the reason the finding is left out: "
                      f"{command(number, LEAVE_OUT_ARGUMENTS.replace('<n>', str(finding)))}")
    ticked = fix_later_findings_issue_box_tick(number, finding)
    answers[str(finding)] = {"reason": " ".join(reason.split())}
    record["answers"] = answers
    write_json(answers_file, record)
    if ticked:
        print(ticked)
    print(f"Recorded finding {finding} of pull request {number}'s follow-up request as left out.")
    print(still_unanswered_text(number, request, answers))


def record_finding_declined_but_still_wanted(number, finding, reason):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    refuse_unknown_or_answered(
        number, request, {key: answer for key, answer in answers.items() if WAITING_KEY not in answer},
        [finding], "nothing was recorded",
        lambda answered: "Each finding takes one answer, so leave this one as it is and go on with the next.")
    if not reason.strip():
        raise Refused(f"--reason is empty, so nothing was recorded for finding {finding}.\n"
                      f"Run it again with the reason the finding is declined in this follow-up: "
                      f"{command(number, DECLINED_ARGUMENTS.replace('<n>', str(finding)))}")
    reason = " ".join(reason.split())
    found = open_fix_later_findings_issue_of_pull_request(number)
    if found is None:
        raise Refused(f"No open issue is titled \"{FIX_LATER_FINDINGS_ISSUE_TITLE_FORMAT.format(number=number)}\", so the reason "
                      f"has no fix-later findings issue to go on, and nothing was recorded for finding {finding}.\n"
                      f"Run {command(number, LEAVE_OUT_ARGUMENTS.replace('<n>', str(finding)))} with a reason that starts "
                      "\"Declined in this follow-up but still wanted:\", so that merge-lane-2 reads it in the message "
                      "finish-and-print-merge-lane-2-message prints.")
    issue, _body = found
    gh(["issue", "comment", str(issue), "--repo", REPOSITORY, "--body",
        f"Finding {finding} is declined in this follow-up but still wanted, so its box stays open: {reason}"])
    answers[str(finding)] = {DECLINED_KEY: reason}
    record["answers"] = answers
    write_json(answers_file, record)
    print(f"Posted the reason on {issue_link(issue)} and recorded finding {finding} of pull request {number}'s "
          "follow-up request as declined but still wanted; its box stays open.")
    print(still_unanswered_text(number, request, answers))


def record_finding_as_waiting_for_user_ruling(number, finding, what_it_would_change):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    refuse_unknown_or_answered(
        number, request, answers, [finding], "nothing was recorded",
        lambda answered: "Each finding takes one answer, so leave this one as it is and go on with the next.")
    if not what_it_would_change.strip():
        raise Refused(f"--what-it-would-change is empty, so nothing was recorded for finding {finding}.\n"
                      "Run it again, saying which of the user's designs or decisions the finding would change: "
                      f"{command(number, WAITING_ARGUMENTS.replace('<n>', str(finding)))}")
    answers[str(finding)] = {WAITING_KEY: " ".join(what_it_would_change.split())}
    record["answers"] = answers
    write_json(answers_file, record)
    print(f"Recorded finding {finding} of pull request {number}'s follow-up request as waiting for the user's decision.")
    print(still_unanswered_text(number, request, answers))


def reopen_waiting_finding_with_user_ruling(number, finding, user_ruling):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    refuse_unknown_or_answered(number, request, {}, [finding], "nothing was reopened", None)
    answer = answers.get(str(finding))
    if answer is None or WAITING_KEY not in answer:
        raise Refused(f"Finding {finding} of pull request {number}'s follow-up request is not waiting for the user's "
                      f"decision, so nothing was reopened. Its answer: {answer_text(answer) if answer else 'none yet'}\n"
                      "Leave the finding as it is: only a finding recorded with "
                      "record-finding-as-waiting-for-user-ruling is reopened.")
    if not user_ruling.strip():
        raise Refused(f"--user-ruling is empty, so nothing was reopened for finding {finding}.\n"
                      "Run it again with the user's decision in his words: "
                      f"{command(number, REOPEN_ARGUMENTS.replace('<n>', str(finding)))}")
    del answers[str(finding)]
    record.get("started", {}).pop(str(finding), None)
    record["user_rulings"] = {**record.get("user_rulings", {}), str(finding): {
        "would_change": answer[WAITING_KEY], "decision": " ".join(user_ruling.split())}}
    record.pop("finished", None)
    write_json(answers_file, record)
    print("\n".join([
        f"Reopened finding {finding} of pull request {number}'s follow-up request with the user's decision, and "
        "marked the follow-up as not finished.",
        "Do what the text below says for you, the author: the subagent it starts follows up the reopened finding.",
        "",
        build_follow_up_request_forked_subagent_brief(request),
    ]))


def finish_and_print_merge_lane_2_message(number):
    states = state_directory()
    request = saved_follow_up_request(states, number)
    answers_file = state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number)
    record = read_json(answers_file, {})
    answers = record.get("answers", {})
    unanswered = [index for index in range(1, request.finding_count + 1) if str(index) not in answers]
    if unanswered:
        raise Refused(f"{findings_text(unanswered).capitalize()} of pull request {number}'s follow-up "
                      f"request {'has' if len(unanswered) == 1 else 'have'} no answer yet, so the follow-up is not finished.\n"
                      f"Run {command(number, 'next-step')} and do what it prints.")
    record["finished"] = True
    write_json(answers_file, record)
    print("\n".join([
        f"Every finding of pull request {number}'s follow-up request has an answer.",
        "Send merge-lane-2 this message with SendMessage:",
        "",
        f"Follow-ups on pull request {number}, answering merge-lane-2's #follow_up_request pull request "
        f"{number}:",
        *(f"{index}. {answer_text(answers[str(index)])}" for index in range(1, request.finding_count + 1)),
        *(["You will get a new message on each still-open finding once the user has decided."]
          if waiting_findings(request, answers) else []),
    ]))


def branch_title_and_description_given(states, number, branch):
    """Whether open-pull-request recorded a title and description for branch in this worktree."""
    worktree = git(".", ["rev-parse", "--show-toplevel"]).strip()
    branches_file = state_file(states, TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT, number)
    return any(entry.get("title_and_description_given") is not None for entry in read_json(branches_file, [])
               if (entry["branch"], entry["worktree"]) == (branch, worktree))


def next_step(number):
    states = state_directory()
    git(".", ["fetch", "origin"], timeout_seconds=FETCH_TIMEOUT_SECONDS)
    request = saved_follow_up_request(states, number)
    record = read_json(state_file(states, FINDING_ANSWERS_FILE_NAME_FORMAT, number), {})
    answers = record.get("answers", {})
    if record.get("finished"):
        waiting = waiting_findings(request, answers)
        if not waiting:
            print(f"Done: pull request {number}'s follow-up request is finished.\n"
                  "End your turn with your report.")
            return
        print("\n".join([
            f"Done: pull request {number}'s follow-up request is finished, with {findings_text(waiting)} waiting for "
            "the user's decision.",
            "End your turn with your report, ending it with these lines word for word, for the agent that dispatched you:",
            *(line for finding in waiting for line in (
                f"Finding {finding} of the follow-up of {build_followed_up_pull_request_citation_with_title_and_link(number)} "
                "waits for the user's decision: "
                f"{finding_text(request, finding)}",
                f"It would change {answers[str(finding)][WAITING_KEY]}.",
                "Put it to the user as an item of an approval-walk: whether he wants that change.",
                "If he does, run: " + command(number, REOPEN_ARGUMENTS.replace("<n>", str(finding))),
                "If he does not, run: " + command(number, LEAVE_OUT_ARGUMENTS.replace("<n>", str(finding)).replace(
                    '"<why>"', '"The user decided against it: <his words>"')),
            )),
        ]))
        return
    started = unanswered_started_findings(record)
    if started:
        branch = record["started"][str(started[0])]
        findings = unanswered_started_findings(record, branch)
        switch = ("" if git(".", ["branch", "--show-current"]).strip() == branch
                  else f"First run: git switch {branch}\n")
        print(f"Next: topic branch {branch} takes on {findings_text(findings)}, which "
              f"{'has' if len(findings) == 1 else 'have'} no pull request yet.\n"
              + switch +
              "On that branch, make the change with its tests, and commit, unless you have.\n"
              + (f"open-pull-request already recorded the title and description it gives {branch}'s pull request, "
                 f"and does not read {FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME} again for it. If your "
                 "change alters what that pull request does, correct its title and description, once open-pull-request "
                 f"has opened it, with gh pr edit {branch} --title <title> --body-file <file>, keeping the "
                 f"description's last line, \"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}\".\n"
                 if branch_title_and_description_given(states, number, branch) else
                 f"Write {FOLLOW_UP_PULL_REQUEST_TITLE_AND_DESCRIPTION_FILE_NAME} at your worktree's root: "
                 f"{TITLE_AND_DESCRIPTION_FORM}.\n"
                 f"{DO_NOT_COMMIT_LINE}\n") +
              f"Then run, as a background command, because it runs the test suites and can wait up to an hour "
              f"for the machine's test lock: {command(number, 'open-pull-request')}\n"
              "Wait until it ends before you run next-step again.")
        return
    unanswered = [index for index in range(1, request.finding_count + 1) if str(index) not in answers]
    decisions = record.get("user_rulings", {})
    if unanswered:
        print("\n".join([
            f"Next: judge {findings_text(unanswered)}, which {'has' if len(unanswered) == 1 else 'have'} no answer yet:",
            *(line for index in unanswered for line in (
                request.lines[index],
                *([f"The user's decision on finding {index}, which would change "
                   f"{decisions[str(index)]['would_change']}: \"{decisions[str(index)]['decision']}\""]
                  if str(index) in decisions else []))),
            "Check each against origin/main.",
            *(["Do as the user decided on each finding that shows his decision; do not ask him again."]
              if any(str(index) in decisions for index in unanswered) else []),
            f"If a finding no longer holds, run: {command(number, LEAVE_OUT_ARGUMENTS)}",
            f"If a finding holds and is still wanted, but you decline to fix it in this follow-up, run: "
            f"{command(number, DECLINED_ARGUMENTS)}",
            f"If a finding would change a design or decision of the user's, run: {command(number, WAITING_ARGUMENTS)}",
            "Otherwise group it with the findings of its topic, one pull request per topic, and for one topic run: "
            f"{command(number, START_ARGUMENTS)}",
        ]))
        return
    print("Next: every finding has an answer.\n"
          f"Run: {command(number, 'finish-and-print-merge-lane-2-message')}\n"
          "Send the message it prints to merge-lane-2 with SendMessage.")


def remove_topic_branches_and_worktrees(number):
    states = state_directory()
    records = read_json(state_file(states, TOPIC_BRANCHES_AND_WORKTREES_FILE_NAME_FORMAT, number), [])
    if not records:
        print(f"No topic branch is recorded for pull request {number}'s follow-up, so remove-topic-branches-and-worktrees removed "
              "nothing.")
        return 0
    again = command(number, "remove-topic-branches-and-worktrees")
    listed_worktrees = git_output.worktree_records(git(".", ["worktree", "list", "--porcelain", "-z"]))
    # The worktree this program runs in may be one it removes; git run there after the removal fails at os.getcwd.
    main_worktree = listed_worktrees[0].path
    worktrees = {worktree.path.rstrip("/"): worktree for worktree in listed_worktrees}
    left_paths, left = set(), []
    for path in dict.fromkeys(record["worktree"] for record in records):
        worktree = worktrees.get(path.rstrip("/"))
        if worktree is None:
            continue
        reason = worktree.locked_reason
        if reason is not None:
            locked = f"locked (lock reason: {reason or 'none given'})"
            left.append(f"Worktree {path} is {locked}, so remove-topic-branches-and-worktrees "
                        "left it and the topic branches recorded with it.\n"
                        + pass_on_to_the_user(
                            f"Worktree {path} of the follow-up of {build_followed_up_pull_request_citation_with_title_and_link(number)} is {locked}, "
                            "so remove-topic-branches-and-worktrees left it.",
                            "If anyone may still be using the worktree, leave it, and pass") + "\n"
                        f"Otherwise list its changed or untracked files with git -C {path} status "
                        "--short, read them, copy out any that is work to keep, and tell merge-lane-2 "
                        "about it with SendMessage.\n"
                        f"Then run: git worktree remove --force --force {path}\n"
                        "If you are a subagent, pass any sentence for the user to the agent that "
                        "dispatched you instead.")
        else:
            changed = git(path, ["status", "--short"]).rstrip("\n")
            if changed:
                left.append(f"Worktree {path} holds changed or untracked files, so remove-topic-branches-and-worktrees left it and "
                            f"the topic branches recorded with it:\n{changed}\n"
                            "Read them, copy out of the worktree any file that is work to keep, such as a "
                            "change the subagent did not push, and tell merge-lane-2 about it with "
                            "SendMessage.\n"
                            f"Then run: git worktree remove --force {path}")
            else:
                git(main_worktree, ["worktree", "remove", path])
                print(f"Removed worktree {path}.")
                continue
        left_paths.add(path)
    for record in records:
        branch = record["branch"]
        if record["worktree"] in left_paths:
            continue
        if not git(main_worktree, ["rev-parse", "--verify", "--quiet", "refs/heads/" + branch],
                   accepted_exit_codes=(0, 1)).strip():
            continue
        if not git(main_worktree, ["for-each-ref", "--contains", "refs/heads/" + branch, "refs/remotes/origin/"]).strip():
            commits = git(main_worktree, ["log", "--oneline", "refs/heads/" + branch, "--not", "--remotes=origin"]).rstrip("\n")
            left.append(f"Branch {branch} holds commits on no branch of origin, so remove-topic-branches-and-worktrees left it:\n"
                        f"{commits}\n"
                        f"Read them with git log -p {branch} --not --remotes=origin, copy out any that is work to keep, "
                        "and tell merge-lane-2 about it with SendMessage.\n"
                        f"Then run: git branch -D {branch}")
            continue
        git(main_worktree, ["branch", "-D", branch])
        print(f"Deleted branch {branch}.")
    if left:
        print("\n".join(left))
        print(f"Clean-up of pull request {number}'s follow-up left {len(left)} "
              + ("worktree or branch" if len(left) == 1 else "worktrees or branches")
              + " in place; each is above, with what to do.\n"
              + f"When you have done what each says, run: {again}")
        return 1
    print(f"Clean-up of pull request {number}'s follow-up is done: every recorded worktree and topic "
          "branch is removed.")
    return 0


def gh_api_pages(path):
    """Every item of a paginated GitHub list, read with gh api --paginate --slurp."""
    output = gh(["api", "--paginate", "--slurp", f"repos/{REPOSITORY}/{path}?per_page=100"])
    try:
        return [item for page in json.loads(output) for item in page]
    except (ValueError, TypeError) as error:
        raise StepFailed(f"gh api {path} exited 0, but its output is not the JSON list of result pages that "
                         f"--paginate --slurp prints. The JSON decode error: {error}") from None


def merge_lane_2_reviews_and_their_comments(number, posting, account):
    """merge-lane-2's reviews of the pull request, and their comments, each marked with the pull request's number
    and its review's id."""
    try:
        reviews = sorted((review for review in gh_api_pages(f"pulls/{number}/reviews")
                          if review["user"]["login"] == account), key=lambda review: review["id"])
        review_ids = {review["id"] for review in reviews}
        inline = sorted((comment for comment in gh_api_pages(f"pulls/{number}/comments")
                         if comment["pull_request_review_id"] in review_ids and not comment.get("in_reply_to_id")),
                        key=lambda comment: comment["id"])
        comments = []
        for review in reviews:
            comments += [{"id": comment["id"], "path": comment["path"],
                          "line": comment.get("line") or comment.get("original_line"),
                          "body": comment["body"], "review": review["id"]}
                         for comment in inline if comment["pull_request_review_id"] == review["id"]]
            comments += [{**comment, "review": review["id"]}
                         for comment in posting.outside_the_diff_comments_read_back_from_review_body(review.get("body") or "")]
    except (KeyError, TypeError, AttributeError) as error:
        raise StepFailed(f"GitHub's reviews of pull request {number} were not in the expected shape: "
                         f"{type(error).__name__}: {error}") from None
    return reviews, [{**comment, "pull_request": number} for comment in comments]


def comment_ids_a_fix_round_settled(number, fix_round):
    """The review comment ids that the pull request's round records in force, by fix_round's supersede rule,
    name as settled."""
    try:
        records = fix_round.round_records_read_from_issue_comments(gh_api_pages(f"issues/{number}/comments"))
    except AttributeError as error:
        raise StepFailed(f"GitHub's comments on pull request {number} were not in the expected shape: "
                         f"{type(error).__name__}: {error}") from None
    return fix_round.finding_comment_ids_settled_by_round_records(records)


def replaced_pull_request_numbers(number, description):
    """The pull requests this one, whose description is given, replaces by its #replaces lines, oldest first."""
    replaces_reader = load_script_beside_this_one(REPLACES_READER_FILE_NAME)

    def read_description(replaced):
        if replaced == number:
            return description
        return gh(["pr", "view", str(replaced), "--repo", REPOSITORY, "--json", "body", "--jq", ".body"])
    try:
        return replaces_reader.replaced_pull_request_chain_numbers_oldest_first(number, REPOSITORY, read_description)
    except replaces_reader.ReplacedPullRequestChainUnreadable as error:
        raise Refused(f"{error} No {FOLLOW_UP_REQUEST_LINE_START} block was printed.") from None


def follow_up_request_block_lines_from_merge_lane_2_reviews(number):
    """The #follow_up_request block's lines, the request line first, built from merge-lane-2's reviews of the pull
    request, or an empty list when they hold no fix-later finding."""
    # Loaded here, not at the top, so the hook, which loads this program for every merge-lane-2 message, does not load it.
    posting = load_script_beside_this_one(POSTING_PROGRAM_FILE_NAME)
    account = posting.MERGE_LANE_ACCOUNT
    reviews, comments = merge_lane_2_reviews_and_their_comments(number, posting, account)
    # A login holds no newline, so the first line is the author and the rest the description.
    author, _, description = gh(["pr", "view", str(number), "--repo", REPOSITORY, "--json", "body,author",
                                 "--jq", '.author.login + "\\n" + .body']).partition("\n")
    verdicts, unreadable = [], None
    for review in reviews:
        try:
            verdicts.append(posting.fix_round.merge_lane_review_verdict_from_review_state_or_comment_review_first_line(
                review, author, account))
        except posting.fix_round.StepFailed as failure:
            unreadable = unreadable or failure
    # A review whose verdict cannot be read changes nothing once another review approves.
    if "APPROVE" not in verdicts and unreadable:
        raise StepFailed(str(unreadable))
    if "APPROVE" not in verdicts:
        raise Refused(f"{account}, merge-lane-2's GitHub account, has no approving review of pull request {number}: "
                      f"merge-lane-2's review of pull request {number} is still running, or merge-lane-2 requested "
                      f"changes and has not yet approved the author's fixes. No "
                      f"{FOLLOW_UP_REQUEST_LINE_START} block was printed.\n"
                      f"After {account} posts an approving review of pull request {number}, run: "
                      f"{command(number, 'print-follow-up-request-block-from-merge-lane-2-reviews')}")
    replaced_comments = []
    for replaced in replaced_pull_request_numbers(number, description):
        replaced_comments += merge_lane_2_reviews_and_their_comments(replaced, posting, account)[1]
    # A replacement's first round records the findings it carried from a replaced pull request on the replacement,
    # so every record is read for every comment. A later review that still wants a settled finding posts it again,
    # as a comment of its own id, and that comment stays.
    settled = set()
    for pull_request in {number, *(comment["pull_request"] for comment in replaced_comments)}:
        settled |= comment_ids_a_fix_round_settled(pull_request, posting.fix_round)
    write_block_by_hand = (
        "If merge-lane-2's reviews of the pull request hold a fix-later finding, which a review may name by a retired grade, "
        f"fix-next, fix-in-maintenance or file-for-later, write the block by hand at the end of "
        f"{MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR}: the line "
        f"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}, then one line for each such finding, numbered "
        "from 1, such as: 1. fix-later: `<path>:<line>`: <the finding on one line>\n"
        "If merge-lane-2's reviews hold no such finding, write no block.")
    def block_lines(choose):
        """The block's lines under one reading: at each comment that may restate an earlier finding or be a new one,
        choose(count, refusal) picks reading 0, new, or reading n, a restatement of the nth candidate."""
        findings = []
        for review, review_comments in itertools.groupby(replaced_comments + comments,
                                                         key=lambda comment: (comment["pull_request"], comment["review"])):
            parsed = []
            for comment in review_comments:
                marked = posting.finding_category_and_text_read_from_review_comment_opening_mark(comment["body"])
                if marked is None:
                    raise Refused(
                        f"{account}'s comment on {comment['path']}:{comment['line']} of pull request {comment['pull_request']} does not open "
                        f"with a category mark, such as **fix-later**, so its category cannot be read and no "
                        f"{FOLLOW_UP_REQUEST_LINE_START} block was printed; reviews posted before "
                        f"scripts/{POSTING_PROGRAM_FILE_NAME} wrote category marks have none.\n" + write_block_by_hand)
                if comment.get("id") in settled:
                    continue
                category, text, _nit, dropped = marked
                parsed.append({
                    "dropped": dropped,
                    "finding": (category, comment["path"], " ".join(text.split())), "line": comment["line"],
                    "compared": (category, comment["path"],
                                 " ".join(posting.CODEX_FINDING_ID_MARK_IN_REVIEW_COMMENT_PATTERN.sub("", text).split())),
                    "codex_finding_ids": frozenset(posting.CODEX_FINDING_ID_MARK_IN_REVIEW_COMMENT_PATTERN.findall(text))})
                # The block prints a finding's first wording, but a later comment is compared with every wording
                # the finding has been restated in.
                parsed[-1]["wordings"] = {parsed[-1]["compared"]}
                parsed[-1]["texts"] = {parsed[-1]["finding"]}
            earlier = [found for found in findings if found["review"] != review]
            restates = [None] * len(parsed)

            def same_finding(one, other):
                return bool(one["wordings"] & other["wordings"]) and (
                    bool(one["texts"] & other["texts"]) or bool(one["codex_finding_ids"] & other["codex_finding_ids"]))

            def chosen(found):
                return any(paired is found for paired in restates)

            # A Codex finding id is a hash of the finding's priority and heading only, so a later comment under an
            # earlier finding's id but worded differently may be that finding reworded or another defect with the
            # same heading: both readings are taken. A comment with an earlier finding's own text and id is that
            # finding on any line, however its siblings under the id are worded.
            for index, comment in enumerate(parsed):
                if comment["finding"][0] == posting.BLOCKING_CATEGORY or any(
                        same_finding(comment, found) for found in earlier):
                    continue
                candidates = [found for found in earlier
                              if comment["compared"][:2] == found["compared"][:2]
                              and comment["compared"] not in found["wordings"]
                              and comment["codex_finding_ids"] & found["codex_finding_ids"] and not chosen(found)]
                if not candidates:
                    continue
                category, path, _text = comment["compared"]
                found = candidates[0]
                pick = choose(len(candidates) + 1, (
                    f"{account}'s review {review[1]} of pull request {review[0]} holds a {category} finding on "
                    f"{path}, line {comment['line']}, under the Codex finding id of an earlier finding, in "
                    f"review {found['review'][1]} of pull request {found['review'][0]} on line {found['line']} "
                    "of the same file, but worded differently, so whether it is that finding reworded or a new "
                    f"one cannot be told, and no {FOLLOW_UP_REQUEST_LINE_START} block was printed.\n"
                    f"This comment's text: {comment['finding'][2]}\nThe earlier finding's text: "
                    f"{found['finding'][2]}\n"
                    + write_block_by_hand))
                if pick:
                    restates[index] = candidates[pick - 1]
            # A later review restates each earlier finding at most once. A restatement that keeps the earlier
            # text or Codex finding id is paired first, so that the order GitHub numbered the comments in cannot
            # pair a new finding with the earlier one.
            for index, comment in enumerate(parsed):
                if restates[index] is None:
                    restates[index] = next((found for found in earlier
                                            if same_finding(comment, found) and not chosen(found)), None)
            # A moved line range gives a restatement a new Codex finding id, and then nothing tells it from a new
            # finding worded alike: every pairing is taken. Only a comment or an earlier finding with no Codex
            # finding id pairs by its text, when one earlier finding and one finding of this review are left with it.
            for compared in dict.fromkeys(comment["compared"] for index, comment in enumerate(parsed)
                                          if restates[index] is None):
                free = [found for found in earlier if compared in found["wordings"] and not chosen(found)]
                unpaired = [(index, comment) for index, comment in enumerate(parsed)
                            if restates[index] is None and comment["compared"] == compared
                            and not any(restates[other] is not None and (same_finding(comment, parsed[other])
                                                                         or same_finding(comment, restates[other]))
                                        for other in range(len(parsed)))]
                distinct = []
                for index, comment in unpaired:
                    if not any(same_finding(comment, other) for _other_index, other in distinct):
                        distinct.append((index, comment))
                if not free or not unpaired:
                    continue
                if len(free) == 1 and len(distinct) == 1 and not (distinct[0][1]["codex_finding_ids"]
                                                                  and free[0]["codex_finding_ids"]):
                    restates[unpaired[0][0]] = free[0]
                    continue
                category, path, text = compared
                refusal = (
                    f"{account}'s review {review[1]} of pull request {review[0]} holds {len(distinct)} {category} "
                    f"finding(s) on {path} worded as {len(free)} earlier finding(s) but with new Codex finding ids, "
                    "so which are restatements and which are new cannot be told, and no "
                    f"{FOLLOW_UP_REQUEST_LINE_START} block was printed. The text: {text}\n"
                    f"Its comments are on lines {', '.join(str(comment['line']) for _index, comment in unpaired)}; "
                    f"the earlier findings are on lines {', '.join(str(found['line']) for found in free)}.\n"
                    + write_block_by_hand)
                for index, _comment in distinct:
                    left = [found for found in free if not chosen(found)]
                    pick = choose(len(left) + 1, refusal)
                    if pick:
                        restates[index] = left[pick - 1]
            # Within one review, a comment repeating another's text or naming one of its Codex finding ids is the
            # same finding; two comments alike but for their Codex finding ids are two findings.
            in_this_review = [found for found in restates if found is not None]
            for index, comment in enumerate(parsed):
                found = restates[index] or next((found for found in in_this_review if same_finding(comment, found)), None)
                if found is not None:
                    found["codex_finding_ids"] |= comment["codex_finding_ids"]
                    found["wordings"] |= comment["wordings"]
                    found["texts"] |= comment["texts"]
                    # The latest review's word holds: a finding it drops is asked of no one, though an earlier review
                    # listed it.
                    found["dropped"] = comment["dropped"]
                elif comment["finding"][0] != posting.BLOCKING_CATEGORY:
                    found = {**comment, "review": review, "wordings": set(comment["wordings"]),
                             "texts": set(comment["texts"])}
                    findings.append(found)
                    in_this_review.append(found)
        findings = [found for found in findings if not found["dropped"]]
        if not findings:
            return []
        return [f"{FOLLOW_UP_REQUEST_LINE_START} pull request {number}"] + [
            f"{index}. {found['finding'][0]}: `{found['finding'][1]}:{found['line']}`: {found['finding'][2]}"
            for index, found in enumerate(findings, 1)]

    # Each reading is built on the final grades; when every reading prints the same block, which reading is
    # right changes nothing, so the block is printed. The readings, each a pairing of comments to findings, double
    # with each choice, so each one built is counted, and the block is refused once the limit is built with more left.
    blocks, refusals, pending, built = set(), [], [[]], 0
    while pending:
        built += 1
        prefix, made = pending.pop(), []

        def choose(count, refusal):
            if len(made) < len(prefix):
                made.append(prefix[len(made)])
            else:
                refusals.append(refusal)
                pending.extend(made + [pick] for pick in range(1, count))
                made.append(0)
            return made[-1]

        blocks.add(tuple(block_lines(choose)))
        if len(blocks) > 1 or (pending and built >= FOLLOW_UP_REQUEST_BLOCK_COMMENT_TO_FINDING_PAIRINGS_LIMIT):
            raise Refused(refusals[0])
    lines = list(blocks.pop())
    if not lines:
        return []
    block = "\n".join(lines) + "\n"
    try:
        read_back = [request.lines for request in parse_follow_up_request_blocks_from_message_text(block)]
    except ValueError as error:
        read_back = str(error)
    if read_back != [lines]:
        raise StepFailed(f"the block built from {account}'s reviews does not read back as itself, so the hook "
                         f"{FOLLOW_UP_REQUEST_BLOCK_SAVE_HOOK_PATH}, which saves the block from merge-lane-2's message for the author, would "
                         f"save something else: the block reads back as {read_back!r}.\n"
                         f"The block was not printed; write it by hand at the end of {MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR}.")
    return lines


def print_follow_up_request_block_from_merge_lane_2_reviews(number):
    lines = follow_up_request_block_lines_from_merge_lane_2_reviews(number)
    if lines:
        print("\n".join(lines))


def issue_link(issue):
    return f"https://github.com/{REPOSITORY}/issues/{issue}"


def open_fix_later_findings_issues():
    """(issue number, title, body) of each open issue labelled FIX_LATER_FINDINGS_ISSUE_LABEL."""
    output = gh(["issue", "list", "--repo", REPOSITORY, "--label", FIX_LATER_FINDINGS_ISSUE_LABEL, "--state", "open",
                 "--limit", str(OPEN_FIX_LATER_FINDINGS_ISSUES_LIST_LIMIT), "--json", "number,title,body"])
    try:
        return [(issue["number"], issue["title"], issue["body"]) for issue in json.loads(output)]
    except (ValueError, TypeError, KeyError) as error:
        raise StepFailed(f"gh issue list exited 0, but its output is not the JSON list of issues it prints: "
                         f"{type(error).__name__}: {error}") from None


def open_fix_later_findings_issue_of_pull_request(number):
    """(issue number, body) of the pull request's open fix-later findings issue, or None when it has none."""
    title = FIX_LATER_FINDINGS_ISSUE_TITLE_FORMAT.format(number=number)
    return next(((issue, body) for issue, issue_title, body in open_fix_later_findings_issues() if issue_title == title), None)


def fix_later_findings_issue_body_with_box_lines_edited(body, edit):
    """body with each box line replaced by edit(line, finding number, whether its box is ticked)."""
    lines = []
    for line in ASCII_LINE_END_PATTERN.split(body):
        box = FIX_LATER_FINDINGS_ISSUE_BOX_PATTERN.match(line)
        lines.append(edit(line, int(box[2]), box[1] != " ") if box else line)
    return "\n".join(lines)


def box_line_ticked(line):
    return "- [x]" + line[len("- [ ]"):]


def fix_later_findings_issue_box_findings(body, ticked):
    """The finding numbers of body's box lines whose box is ticked, or unticked when ticked is False."""
    boxes = [FIX_LATER_FINDINGS_ISSUE_BOX_PATTERN.match(line) for line in ASCII_LINE_END_PATTERN.split(body)]
    return {int(box[2]) for box in boxes if box and (box[1] != " ") == ticked}


def fix_later_findings_issue_every_box_ticked(body):
    return bool(fix_later_findings_issue_box_findings(body, True)) and not fix_later_findings_issue_box_findings(body, False)


def fix_later_findings_issue_body_read(issue):
    output = gh(["issue", "view", str(issue), "--repo", REPOSITORY, "--json", "body"])
    try:
        body = json.loads(output)["body"]
    except (ValueError, TypeError, KeyError) as error:
        raise StepFailed(f"gh issue view {issue} exited 0, but its output is not the JSON object with the issue's body "
                         f"it prints: {type(error).__name__}: {error}") from None
    return body


def fix_later_findings_issue_close(issue, done):
    """Close the issue, every box of which is ticked; done says what this run already did to it, for the failure."""
    try:
        gh(["issue", "close", str(issue), "--repo", REPOSITORY])
    except StepFailed as failure:
        raise StepFailed(f"{issue_link(issue)} has every box ticked{done}, but closing it failed: {failure}",
                         "Run the same command again: it closes an open fix-later findings issue whose boxes are all "
                         "ticked, edited or not.") from None


def fix_later_findings_issue_body_edit_from_fresh_read(issue, edit, close_when_every_box_ticked=True):
    """Read the issue's body just before writing it, so that a box another command ticked before that read stays ticked,
    replace each box line with edit(line, finding number, whether its box is ticked), write the body when it changed,
    read it back, and close the issue when every box is then ticked; True when it was closed.
    Fails, naming the boxes, when the read-back body has unticked a box this write or the read before it had ticked,
    since another command wrote the whole body over this one at the same time.
    Not caught: a box another command ticks, writes and reads back wholly between this read and this write; this
    write unticks it, and neither command reports it."""
    read = fix_later_findings_issue_body_read(issue)
    new_body = fix_later_findings_issue_body_with_box_lines_edited(read, edit)
    body, done = read, ""
    if new_body != read:
        gh(["issue", "edit", str(issue), "--repo", REPOSITORY, "--body", new_body])
        body, done = fix_later_findings_issue_body_read(issue), ", after this run wrote its boxes"
        lost = sorted(fix_later_findings_issue_box_findings(new_body, True) & fix_later_findings_issue_box_findings(body, False))
        if lost:
            ticked_again = fix_later_findings_issue_body_with_box_lines_edited(
                body, lambda line, finding, ticked: box_line_ticked(line) if finding in lost and not ticked else line)
            raise StepFailed(
                f"wrote {issue_link(issue)}, but read back, the box of {findings_text(lost)} is no longer ticked: "
                "another command wrote the issue's whole body at the same time, over this one",
                f"Run this, which ticks {'it' if len(lost) == 1 else 'them'} again and changes nothing else: "
                + shlex.join(["gh", "issue", "edit", str(issue), "--repo", REPOSITORY, "--body", ticked_again])
                + "\nThen run the same command again.")
    if close_when_every_box_ticked and fix_later_findings_issue_every_box_ticked(body):
        fix_later_findings_issue_close(issue, done)
        return True
    return False


def fix_later_findings_issue_box_tick(number, finding):
    """Tick the finding's box on the pull request's open fix-later findings issue, and close the issue when every box is then
    ticked; return the line that says what was done, or None when the pull request has no open fix-later findings
    issue."""
    found = open_fix_later_findings_issue_of_pull_request(number)
    if found is None:
        return None
    issue, _listed_body = found
    closed = fix_later_findings_issue_body_edit_from_fresh_read(
        issue, lambda line, box_finding, ticked: box_line_ticked(line) if box_finding == finding and not ticked else line)
    return (f"Ticked finding {finding}'s box on {issue_link(issue)}"
            + (", and closed the issue, since every box is ticked." if closed else "."))


def fix_later_findings_issue_box_lines_pull_request_link_write(number, findings, link):
    """Write link at the end of each finding's box line on the pull request's open fix-later findings issue, in place of a link
    written there before; return the line that says what was done, or None when the pull request has no open fix-later
    findings issue."""
    found = open_fix_later_findings_issue_of_pull_request(number)
    if found is None:
        return None
    issue, _listed_body = found
    suffix = FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_FORMAT.format(link=link)
    fix_later_findings_issue_body_edit_from_fresh_read(
        issue, lambda line, finding, _ticked: FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_PATTERN.sub("", line) + suffix
        if finding in findings else line, close_when_every_box_ticked=False)
    return (f"Wrote {link} on the box of {findings_text(findings)} on {issue_link(issue)}; the merge batch ticks "
            f"{'it' if len(findings) == 1 else 'them'} when {link} merges.")


def fix_later_findings_issue_label_create_when_missing():
    output = gh(["label", "list", "--repo", REPOSITORY, "--search", FIX_LATER_FINDINGS_ISSUE_LABEL, "--limit", "100",
                 "--json", "name"])
    try:
        # gh label list prints nothing, not [], when no label matches the search.
        names = [label["name"] for label in json.loads(output)] if output.strip() else []
    except (ValueError, TypeError, KeyError) as error:
        raise StepFailed(f"gh label list exited 0, but its output is not the JSON list of labels it prints: "
                         f"{type(error).__name__}: {error}") from None
    if FIX_LATER_FINDINGS_ISSUE_LABEL in names:
        return
    try:
        gh(["label", "create", FIX_LATER_FINDINGS_ISSUE_LABEL, "--repo", REPOSITORY, "--description",
            FIX_LATER_FINDINGS_ISSUE_LABEL_DESCRIPTION])
    except StepFailed as failure:
        raise StepFailed(f"the label {FIX_LATER_FINDINGS_ISSUE_LABEL} is missing and making it failed, so no fix-later findings issue "
                         f"was filed: {failure}") from None
    print(f"Made the label {FIX_LATER_FINDINGS_ISSUE_LABEL}, which was missing.", file=sys.stderr)


def tick_boxes_the_merged_pull_request_follows_up_close_done_issues_and_file_its_fix_later_findings_issue(number, author_agent_seat):
    merged = f"https://github.com/{REPOSITORY}/pull/{number}"
    issues = open_fix_later_findings_issues()

    def ticked_when_merged(line, _finding, ticked):
        suffix = FIX_LATER_FINDINGS_ISSUE_BOX_FOLLOW_UP_PULL_REQUEST_LINK_SUFFIX_PATTERN.search(line)
        return box_line_ticked(line) if not ticked and suffix and suffix[1] == merged else line
    for issue, _title, body in issues:
        if fix_later_findings_issue_body_with_box_lines_edited(body, ticked_when_merged) != body:
            closed = fix_later_findings_issue_body_edit_from_fresh_read(issue, ticked_when_merged)
            print(f"Ticked the boxes naming {merged} on {issue_link(issue)}"
                  + (", and closed the issue, since every box is ticked." if closed else "."), file=sys.stderr)
        elif fix_later_findings_issue_every_box_ticked(body):
            # An earlier run can have ticked the last box and then failed to close the issue.
            fix_later_findings_issue_close(issue, "")
            print(f"Closed {issue_link(issue)}, since every box is ticked.", file=sys.stderr)
    lines = follow_up_request_block_lines_from_merge_lane_2_reviews(number)
    if not lines:
        return
    # Printed before the filing, so that a failed filing still leaves the block in the merge notice.
    print("\n".join(lines), flush=True)
    title = FIX_LATER_FINDINGS_ISSUE_TITLE_FORMAT.format(number=number)
    issue = next((issue for issue, issue_title, _body in issues if issue_title == title), None)
    if issue is not None:
        print(f"Fix-later findings issue: {issue_link(issue)}")
        return
    fix_later_findings_issue_label_create_when_missing()
    body = "\n".join([
        f"merge-lane-2 merged {merged}"
        + ("" if author_agent_seat == MERGE_QUEUE_LINE_AUTHOR_NOT_NAMED else f", by {author_agent_seat}")
        + ". Each box is a fix-later finding of merge-lane-2's "
        f"reviews of it, numbered as the {FOLLOW_UP_REQUEST_LINE_START} block of its merge notice numbers it. "
        f"{PROGRAM} ticks a box when the author leaves its finding out, or when the pull request named at the end of "
        "its line merges, and closes this issue once every box is ticked.",
        "", *(f"- [ ] {line}" for line in lines[1:])]) + "\n"
    output = gh(["issue", "create", "--repo", REPOSITORY, "--title", title, "--label", FIX_LATER_FINDINGS_ISSUE_LABEL,
                 "--body", body])
    links = ISSUE_LINK_PATTERN.findall(output)
    if not links:
        raise StepFailed(f"gh issue create exited 0 but printed no issue link: {output.strip()!r}",
                         f"Look for an open issue titled \"{title}\". If there is one, put its link after the block in "
                         f"{MERGE_LANE_2_MERGED_MESSAGE_TO_AUTHOR}; otherwise run the same command again.")
    print(f"Fix-later findings issue: {links[-1]}")


def finding_numbers(text):
    try:
        numbers = [int(part) for part in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not finding numbers separated by commas, "
                                         "such as 1,3") from None
    return list(dict.fromkeys(numbers))


class ArgumentParserThatSaysWhatToDo(argparse.ArgumentParser):
    """argparse's parser, whose error text ends with what the agent should do."""

    def error(self, message):
        super().error(f"{message}, so nothing was done.\n"
                      "Run the same command again with arguments in the form the usage above shows.")


def main(argv=None):
    parser = ArgumentParserThatSaysWhatToDo(
        description="Do the mechanical steps of following up the non-blocking findings merge-lane-2 "
                    "sent after merging a pull request.")
    parser.add_argument("number", metavar="<number>", type=int, help="the merged pull request's number")
    # Without prog, argparse builds it by wrapping the usage line, which can break it onto two lines.
    subcommands = parser.add_subparsers(dest="subcommand", required=True, prog=f"{parser.prog} <number>")
    subcommands.add_parser("next-step", help="in the subagent's worktree: fetch origin and print the step that "
                                             "comes next")
    start_parser = subcommands.add_parser(
        "start-topic-branch", help="in the subagent's worktree: make a topic branch from origin/main and record it")
    start_parser.add_argument("branch", metavar="topic-branch")
    start_parser.add_argument("--finding-numbers", type=finding_numbers, required=True,
                              help="the findings the topic branch takes on, such as 1,3")
    open_parser = subcommands.add_parser(
        "open-pull-request", help="push the recorded topic branch, open its pull request and record its link")
    open_parser.add_argument("--handled-finding-numbers", type=finding_numbers,
                             help="the findings the pull request handles, such as 1,3; by default those "
                                  "start-topic-branch recorded for the branch that have no answer")
    open_parser.add_argument(new_shared_names_lister.CONFIRM_DISPATCHING_AGENT_CHECKED_NEW_SHARED_NAMES_COMMAND_LINE_FLAG, action="store_true",
                             help="the agent that dispatched you has checked the new shared names the topic "
                                  "branch adds, and the renames are committed")
    leave_out_parser = subcommands.add_parser("record-finding-leave-out-reason", help="record why a finding is left out")
    leave_out_parser.add_argument("finding", type=int)
    leave_out_parser.add_argument("--reason", required=True)
    declined_parser = subcommands.add_parser(
        "record-finding-declined-but-still-wanted",
        help="post why a finding still wanted is declined in this follow-up on its fix-later findings issue, and record it")
    declined_parser.add_argument("finding", type=int)
    declined_parser.add_argument("--reason", required=True)
    waiting_parser = subcommands.add_parser(
        "record-finding-as-waiting-for-user-ruling",
        help="record that a finding waits for the user's decision, because it would change a design or decision of his")
    waiting_parser.add_argument("finding", type=int)
    waiting_parser.add_argument("--what-it-would-change", required=True,
                                help="which of the user's designs or decisions the finding would change")
    reopen_parser = subcommands.add_parser(
        "reopen-waiting-finding-with-user-ruling",
        help="in the author's checkout, once the user wants a waiting finding's change: record his decision and "
             "reopen the finding for a new subagent")
    reopen_parser.add_argument("finding", type=int)
    reopen_parser.add_argument("--user-ruling", required=True, help="the user's decision, in his words")
    subcommands.add_parser("finish-and-print-merge-lane-2-message", help="check every finding has an answer and print the message "
                                          "for merge-lane-2")
    subcommands.add_parser("remove-topic-branches-and-worktrees", help="in the author's checkout, once the subagent has ended: "
                                            "remove each recorded worktree and topic branch")
    subcommands.add_parser("print-follow-up-request-block-from-merge-lane-2-reviews",
                           help="print the #follow_up_request block of the fix-later findings in merge-lane-2's "
                                "reviews")
    tick_parser = subcommands.add_parser(
        TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND,
        help="after each merge: tick the fix-later findings issue boxes the merged pull request answers, file its own "
             "fix-later findings issue, and print its #follow_up_request block and the issue's link")
    tick_parser.add_argument("--author-agent-seat", required=True, help="the agent-seat that authored the pull request")
    arguments = parser.parse_args(argv)
    try:
        if arguments.subcommand == "print-follow-up-request-block-from-merge-lane-2-reviews":
            print_follow_up_request_block_from_merge_lane_2_reviews(arguments.number)
        elif arguments.subcommand == TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND:
            tick_boxes_the_merged_pull_request_follows_up_close_done_issues_and_file_its_fix_later_findings_issue(arguments.number,
                                                                              arguments.author_agent_seat)
        elif arguments.subcommand == "next-step":
            next_step(arguments.number)
        elif arguments.subcommand == "start-topic-branch":
            start_topic_branch(arguments.number, arguments.branch, arguments.finding_numbers)
        elif arguments.subcommand == "open-pull-request":
            return open_pull_request(arguments.number, arguments.handled_finding_numbers,
                                     arguments.confirm_dispatching_agent_checked_new_shared_names)
        elif arguments.subcommand == "record-finding-leave-out-reason":
            record_finding_leave_out_reason(arguments.number, arguments.finding, arguments.reason)
        elif arguments.subcommand == "record-finding-declined-but-still-wanted":
            record_finding_declined_but_still_wanted(arguments.number, arguments.finding, arguments.reason)
        elif arguments.subcommand == "record-finding-as-waiting-for-user-ruling":
            record_finding_as_waiting_for_user_ruling(arguments.number, arguments.finding, arguments.what_it_would_change)
        elif arguments.subcommand == "reopen-waiting-finding-with-user-ruling":
            reopen_waiting_finding_with_user_ruling(arguments.number, arguments.finding, arguments.user_ruling)
        elif arguments.subcommand == "finish-and-print-merge-lane-2-message":
            finish_and_print_merge_lane_2_message(arguments.number)
        else:
            return remove_topic_branches_and_worktrees(arguments.number)
    except Refused as refusal:
        print(f"REFUSED: {refusal}", file=sys.stderr)
        return 1
    except StepFailed as failure:
        instructions = failure.instructions or (
            pass_on_to_the_user(fails_sentence(arguments.subcommand, arguments.number, failure))
            + f"\n{SUBAGENT_LINE}")
        print(f"FAILED: {failure}\n"
              f"{arguments.subcommand} stopped there; what it did before the failure stays done.\n"
              + instructions, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
