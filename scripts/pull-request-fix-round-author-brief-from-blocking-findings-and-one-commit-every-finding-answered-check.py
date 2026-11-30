#!/usr/bin/env python3
"""Print a pull request author's fix-round brief from merge-lane-2's blocking findings and nits, and check the round.

Usage:
  scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py <number>
  scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py <number> --check [--answers FILE] [--commit REV] [--confirm-dispatching-agent-checked-new-shared-names]
      [--overview-write-architecture-overview-claim-check-report-directory DIR]
  scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py <number> --abort-merge
  scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py <number> --move-change-to-own-pull-request-cut-new-topic-branch NEW_TOPIC_BRANCH [PATH ...]
  scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py <number> --move-change-to-own-pull-request-finish --title TITLE --body-file FILE

The round is set by merge-lane-2's latest review that requests changes, as long as every later
review of merge-lane-2's comments on the same commit, where merge-lane-2 can add or re-post
blockers. That commit is the frozen-head. The round's reviews are every review of the frozen-head,
in the order GitHub returns them, whoever posted it and whatever its state, apart from PENDING and
DISMISSED, and apart from those a round record names that does not name that latest review: the
commissioned reviewer posts its review as a comment, before merge-lane-2's, and merge-lane-2 may
split its own review of one head into several changes-requested reviews, or re-post an earlier
one's blockers in a later one. The brief names that latest review first. A round record is a pull request comment whose first line matches
ROUND_RECORD_PATTERN; --check posts one when a round ends with no commit, naming the frozen-head
and the round's reviews, because nothing else on GitHub tells that round's reviews apart from those
of a later round on the same head. The round's number counts merge-lane-2's changes-requested
reviews, taking as one those of the same commit that no round record tells apart. The blocking
findings are the round's reviews' inline comments whose body starts with a match of
BLOCKING_MARKER_PATTERN, and, in a review merge-lane-2's account posted, each such comment the
posting program moved into the body under OUTSIDE_THE_DIFF_HEADING, briefed with the review's
link; the bodies' other free text is never parsed for findings. A review states a
**Blocking: N** count only when merge-lane-2's account posted it and its body starts with the
lines merge-lane-pull-request-reviewer-review-post-and-read-back.py writes, matched by
BLOCKING_COUNT_PATTERN: the verdict REQUEST_CHANGES, a blank line, and the count alone on its
line; the same words anywhere else, or in another account's review, state nothing. When one of
merge-lane-2's reviews of the round carries such a comment and states a count, only the marked comments of merge-lane-2's own reviews of the round block, a later addendum
without a count included, since that review grades every finding of the round and the
commissioned reviewer's marks it leaves out were graded lower. A blocker re-posted
with the same path, line and body counts once. A review's stated **Blocking: N** is checked against
its own marked comments, or, when it has none, against those of the round's other reviews, such as
the commissioned reviewer's Blocks it grades or a later review that re-posts its blockers.
The nits are the inline comments of merge-lane-2's own reviews of the round whose body starts with
NIT_MARK, a re-posted nit counted once; a nit the posting program moved into a review's body is not
read, since the bodies' text is never parsed for findings. A round with nits but no blocking
finding is refused as a round with no blocking finding is, so nits alone produce no brief.

A pull request whose description has a #replaces line, read by REPLACES_READER_FILE_NAME, carries over
the pull requests it replaces, through replacements of replacements. The round's number adds each
replaced pull request's round count, counted as above. The blocking findings and nits of a replaced
pull request's latest round are carried, after this pull request's own and marked with that round's
review, only into this pull request's first round, and only when the replaced round was never answered:
the replaced pull request's head is still that round's frozen-head and no round record names it. A
round that was answered has its fix commit carried onto the replacing branch, and merge-lane-2's review
of the replacement, which the brief still needs, grades it. Once this pull request's first round is
answered, by a fix commit or a round record, that answer covers the carried findings, so its later
rounds carry none. For the same reason, when C replaces B and B replaces A, A's findings are not carried
into C when B's first round was answered, by a fix commit, a round record or merge-lane-2's later approval of B,
even of the round's unchanged frozen-head, since they were carried into that round. A carried finding or nit with the same path, line and body as one of this pull
request's own counts once. A #replaces line the reader cannot follow is refused.

Every merge-lane posts as one account, so the round's merge-lane, to which every message the brief and --check
tell the author to send goes, is the one the round's latest changes-requested review names on the line
REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_PATTERN matches, which the posting program writes after the **Blocking: N** line. A review
posted before the posting program wrote that line names none, and its round's messages go to merge-lane-2.

Without --check, run in the author's checkout: refuse when the pull request's head has moved past
the frozen-head, adding the --check command to run when the topic-worktree is at that head, in case the
fix-round subagent stopped before sending its message; else run that checkout's scripts/branch-conflict-check.py --pull-request <number>,
which fetches origin; when it reports a conflict with no answer, or cannot answer, fail. Then find the pull request's topic-worktree, the worktree of this clone that has the
pull request's branch checked out, or, when there is none, make one with that checkout's
scripts/agent-seat-worktree-create-with-owner-file.py, so it has an owner file from the start; a failure
of that program is a failure here, its message passed on. Refuse when a merge is under way in the
topic-worktree: when git diff --name-only --diff-filter=U lists files, naming them and how to resolve or abort
the merge, else giving the command that commits it. Refuse when the topic-worktree has uncommitted
changes or untracked files, ignored files apart, or its HEAD is neither the frozen-head nor the round's merge,
a merge whose first parent is the frozen-head and whose second is on origin/main; when HEAD is that merge, or
one commit on top of it or of the frozen-head, and the answers file, written after the round's review was submitted,
has an entry for every finding, the refusal says to finish the round with --check. Refuse too when HEAD is
the frozen-head and that answers file has an entry for every finding: the refusal says to finish the round
with --check, or, when the answers describe fixes, whose commit was reset away, to move the answers file
into the round's kept-copies directory and run this again, so that the brief names that copy; this program
cannot tell the two apart. When the conflict check reported a conflict and
HEAD is the frozen-head, print the steps for replacing the pull request when --abort-merge recorded that frozen-head;
else start the round's hand-merge: run git merge --no-edit origin/main in the topic-worktree,
which stops on the conflicts, and fail when git leaves neither a merge nor a conflict. Otherwise write the answers file with a line
"<n>. " per finding, replacing any file there, and print the brief, after the conflict check's report when it
reported a conflict:
the frozen-head, ADVISOR_FIX_ROUND_INSTRUCTION when the round's number is ADVISOR_FIX_ROUND_NUMBER and on
no other, each blocking finding word for word, then each nit word for word, numbered on from the blocking
findings, to fix in the same round, how to dispatch the fix-round subagent, a fork without Claude Code's
worktree isolation, to work in the topic-worktree, what the author does when the subagent hands back new
shared names, that nothing is removed by hand afterwards and that this program, run again, prints the next
step after a stopped subagent, the round's rules, and the --check command to finish with. The rules name the
`.walk-approved` marker file at the root of the checkout the nearest `claude` process among this program's
parent processes runs in, read from /proc on Linux and with lsof elsewhere, or, when that cannot be read,
say how to find it. Every command the brief has the subagent run, and the answers file's path, name the
topic-worktree's path.

With --check, run in the topic-worktree, and refuse anywhere else, naming the topic-worktree when this
clone has one: the commits from the frozen-head to --commit (default
HEAD) must be none; or one non-merge commit; or a merge whose first parent is the frozen-head and whose
second is on origin/main, alone or followed by one non-merge commit. Either of the last two may be followed by
one more non-merge commit that changes only nn-architecture-overview pages, since an overview in a pull request
that changes the code it describes names a commit earlier than the overview edit. When git merge-tree --write-tree
makes the merge of its two parents with no conflict, the merge's tree must be that tree, since a change made in
a merge git could make by itself would not show in a review of the fix commit; a merge whose parents conflict
is the round's hand-merge, its resolution reviewed with the whole pull request. The answers file holds one entry per blocking finding
and per nit, each starting "<n>. " on its own line; an entry that starts with MOVED_TO_PULL_REQUEST_PREFIX_PATTERN,
in any case, must go on with MOVED_TO_PULL_REQUEST_PATTERN naming a pull request gh pr view finds, or --check refuses it;
--check also refuses when, for any file of that pull request's gh pr diff, the file's whole patch reversed
applies cleanly to the checked commit's tree, since the moved change is then still on this branch. A file
whose moved part was undone but whose patch context the kept part changed is not caught. By default it is ANSWERS_FILE_NAME_FORMAT at the root of
the worktree --check runs in. Since that file outlives the round, --check refuses one last written before
merge-lane-2's latest changes-requested review was submitted, as an earlier round's answers; a review
GitHub gives no submitted_at is not compared. --check refuses when the checked commit's tree holds
an answers file the frozen-head's tree does not, since a branch cut before .gitignore named the file does not leave it out of
commits. It prints the files the fix commit changes that no blocking
finding or nit names. It reads the pushed head from origin's branch with git ls-remote, not from GitHub's
headRefOid, which can lag a push by seconds; it fails when origin has no such branch. While that head is
still the frozen-head and the round has a commit, it first
lists the shared names the round adds, read by the new-shared-names lister from the worktree's files that
the frozen-head to the checked commit changes, leaving out names the frozen-head's tree holds; unless
--confirm-dispatching-agent-checked-new-shared-names is given, it refuses while that list is not empty, printing the
names and SUBAGENT_REPORT_HEADING_ABOVE_NEW_SHARED_NAMES_FOR_DISPATCHING_AGENT_TO_CHECK, since a forked subagent cannot start the
naming fresh-agent and must hand the names to the agent that dispatched it before the push, so that
the renames go into the round's one commit; it fails when git cannot list them. Then it runs
scripts/pull-request-review-plan.py's two nn-architecture-overview checks of its rule 4 on the checked
commit, against its merge base with origin/main, and refuses when either would refuse: the plan is refused
at every head where they fail, so a pushed round that fails them costs a second push under review. The
claim-check reports are read from --overview-write-architecture-overview-claim-check-report-directory, by
default the review plan's default. Then it runs
the nn-test-suites, as the pull request ready command runs them, in a scratch worktree of the checked
commit; each suite that fails there is run again in a scratch worktree of the frozen-head, with that
checkout's own runner, recording nothing. It refuses when a suite fails at the checked commit and not
at the frozen-head, which includes a suite the frozen-head does not have; a suite that fails at both is
not the round's doing, so it passes, names the suite, and records it in
PULL_REQUEST_FIX_ROUND_CHECK_TEST_SUITES_ALSO_FAILING_AT_FROZEN_HEAD_RECORD_FILE_NAME in the git directory under the checked commit. Once
the pushed head is the checked commit or the frozen-head, it prints the message for the round's merge-lane, which
the agent sends with SendMessage, since a program cannot, naming the suites that record holds for the
checked commit; it runs no suite then. When the round has no commit, it first posts the round record,
unless one already names the round's latest changes-requested review.

With --abort-merge, refuse when no merge is under way in the pull request's topic-worktree; else record the
commit that worktree is at, the frozen-head, in the pull request's HAND_MERGE_GIVEN_UP_RECORD_FILE_NAME_FORMAT file in the common
git directory, and abort the merge. The record is written first, so that an abort never goes unrecorded.

--move-change-to-own-pull-request-cut-new-topic-branch and --move-change-to-own-pull-request-finish carry a
change the round moves out of the pull request to a new topic branch, in the same worktree. The first runs on
the pull request's branch after the round's commit, with a clean worktree apart from the answers file: it
switches to NEW_TOPIC_BRANCH cut from origin/main and copies each PATH from the frozen-head, and only then
records the move in MOVE_STATE_FILE_NAME in the git directory and moves the answers file there, so a failed
switch or copy leaves nothing recorded and the answers file in place. The second refuses while an answers
file or the description file is in the worktree, stages every change, runs the nn-test-suites in this
worktree, with no wait for the machine's test lock, commits,
pushes with the pre-push hook's time limit, opens the pull request with gh pr create, switches back,
restores the answers file, deletes the local NEW_TOPIC_BRANCH and checks that it is gone. A failure after
the commit undoes nothing and prints the commit, the steps done and the steps still to do, which are
done by hand. A run on NEW_TOPIC_BRANCH refuses when the branch already holds a commit beside origin/main,
and says how to undo it, keeping its changes, so that a new run tests and commits them again. Whatever git
push writes on stderr, such as the pre-push hook saying it skipped a check, is printed whole, labelled as
the pre-push hook's output: after the success line, or inside the failure report when a later step fails.
The finish step does not judge those lines, so it exits 0 when every step succeeded even if the hook
skipped a check; the agent reads the printed lines and does what they say.

Exit codes: 0 brief or replacement steps printed, round passes, merge aborted or move step done; 1 the review or the round breaks
a rule, said on stderr; 2 gh, git or the answers file could not be read, the answers file could not be written, the
kept copies of the answers file could not be listed, the conflict check could not answer, the hand-merge could not start,
the given-up hand-merge could not be recorded or aborted,
the new shared names could not be listed, the worktree creator failed, or the suite runner stopped before
judging every suite, said on stderr; 143 or 129 a --check stopped by SIGTERM or SIGHUP, its scratch worktree removed, unless the signal arrived
while git worktree remove ran: git is then stopped with no message, and git worktree prune removes the entry it leaves.
"""

import argparse
import datetime
import importlib.util
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_git_output_spec = importlib.util.spec_from_file_location(
    "git_machine_readable_output_runner_and_parser_common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git-machine-readable-output-runner-and-parser-common.py")
git_output = importlib.util.module_from_spec(_git_output_spec)
_git_output_spec.loader.exec_module(git_output)
_frozen_heads_record_spec = importlib.util.spec_from_file_location(
    "pr_fix_round_briefed_frozen_heads_record_write_and_read_in_topic_worktree_own_git_directory_common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "pr-fix-round-briefed-frozen-heads-record-write-and-read-in-topic-worktree-own-git-directory-common.py")
frozen_heads_record = importlib.util.module_from_spec(_frozen_heads_record_spec)
_frozen_heads_record_spec.loader.exec_module(frozen_heads_record)
_ready_command_spec = importlib.util.spec_from_file_location(
    "pull_request_ready_for_review_mark_after_description_defect_line_and_test_suites_check",
    Path(__file__).resolve().parent
    / "pull-request-ready-for-review-mark-after-description-defect-line-and-test-suites-check.py")
ready_command = importlib.util.module_from_spec(_ready_command_spec)
_ready_command_spec.loader.exec_module(ready_command)
_test_suite_runner_spec = importlib.util.spec_from_file_location(
    "run_all_test_suites", Path(__file__).resolve().parent / "run-all-test-suites.py")
test_suite_runner = importlib.util.module_from_spec(_test_suite_runner_spec)
_test_suite_runner_spec.loader.exec_module(test_suite_runner)

_lister_spec = importlib.util.spec_from_file_location(
    "new_shared_names_in_changed_files_list", Path(__file__).resolve().parent / "new-shared-names-in-changed-files-list.py")
new_shared_names_lister = importlib.util.module_from_spec(_lister_spec)
_lister_spec.loader.exec_module(new_shared_names_lister)

_review_plan_spec = importlib.util.spec_from_file_location(
    "pull_request_review_plan", Path(__file__).resolve().parent / "pull-request-review-plan.py")
review_plan = importlib.util.module_from_spec(_review_plan_spec)
_review_plan_spec.loader.exec_module(review_plan)

REPLACES_READER_FILE_NAME = "pull-request-description-replaces-line-replaced-pull-request-chain-reader-common.py"
_replaces_reader_spec = importlib.util.spec_from_file_location(
    "pull_request_description_replaces_line_replaced_pull_request_chain_reader_common",
    Path(__file__).resolve().with_name(REPLACES_READER_FILE_NAME))
replaces_reader = importlib.util.module_from_spec(_replaces_reader_spec)
_replaces_reader_spec.loader.exec_module(replaces_reader)
_conflict_check_spec = importlib.util.spec_from_file_location(
    "branch_conflict_check", Path(__file__).resolve().with_name("branch-conflict-check.py"))
branch_conflict_check = importlib.util.module_from_spec(_conflict_check_spec)
_conflict_check_spec.loader.exec_module(branch_conflict_check)

MERGE_LANE_2_REVIEWER_LOGIN = "ned-review-merge"
# Every merge-lane posts as that one account, so only this line, which
# merge-lane-pull-request-reviewer-review-post-and-read-back.py writes after the **Blocking: N** line, tells them
# apart; a merge-lane named anywhere else in the body, such as "merge-lane-2 merges", names nothing.
REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_FORMAT = "**Merge-lane: {merge_lane}**"
REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_PATTERN = re.compile(
    r"\AREQUEST_CHANGES\n\n\*\*Blocking: \d+\*\*\n\n\*\*Merge-lane: (merge-lane-\d+)\*\*(?:\n|\Z)")
# merge-lane-2 reviewed every pull request before the posting program wrote the line.
MERGE_LANE_OF_REVIEW_WITHOUT_POSTED_BY_MERGE_LANE_LINE = "merge-lane-2"
# Reviewers spell the mark several ways, such as "**Blocks.**", "**Blocks:**", "**Blocks**" or "**Blocks** (...)"; no instruction fixes one.
BLOCKING_MARKER_PATTERN = re.compile(r"\*\*Blocks\b[^*\n]*\*\*")
BLOCKING_MARKER_DESCRIPTION = "the bold word **Blocks**"
# merge-lane-pull-request-reviewer-review-post-and-read-back.py writes the count as a line of its own after
# the verdict line and a blank line; the same words anywhere else, such as a reviewer quoting them, are prose.
BLOCKING_COUNT_PATTERN = re.compile(r"\AREQUEST_CHANGES\n\n\*\*Blocking: (\d+)\*\*\n")
# merge-lane-pull-request-reviewer-review-post-and-read-back.py opens a nit's comment with this mark;
# BLOCKING_MARKER_PATTERN must never match it, or a nit would block.
NIT_MARK = "**fix-in-maintenance, nit** "
# merge-lane-pull-request-reviewer-review-post-and-read-back.py moves each comment GitHub would refuse,
# on a line outside the diff, into its review's body under this heading, one comment each.
OUTSIDE_THE_DIFF_HEADING = "Comments on lines outside this pull request's diff:"
OUTSIDE_THE_DIFF_LINE_PATTERN = re.compile(r"^- `(?P<path>[^`]+):(?P<line>\d+)`: (?P<body>.*)$")
OUTSIDE_THE_DIFF_CONTINUATION_INDENT = "  "
ROUND_RECORD_FORMAT = ("Fix-round answered without a commit: frozen-head {frozen_head}, reviews {review_ids}.\n"
                       "Posted by {program} --check. A changes-requested review of the same head posted "
                       "after this comment starts a new fix-round.")
ROUND_RECORD_PATTERN = re.compile(r"Fix-round answered without a commit: frozen-head ([0-9a-f]+), "
                                  r"reviews (\d+(?: \d+)*)\.")
ANSWER_START_PATTERN = re.compile(r"^(\d+)\.\s+(\S.*)$")
ANSWER_PLACEHOLDER_LINE_PATTERN = re.compile(rb"^\s*\d+\.\s*$")
MOVED_TO_PULL_REQUEST_PREFIX = "Moved to pull request "
MOVED_TO_PULL_REQUEST_PREFIX_PATTERN = re.compile(
    re.escape(MOVED_TO_PULL_REQUEST_PREFIX.rstrip()) + r"\b", re.IGNORECASE)
MOVED_TO_PULL_REQUEST_PATTERN = re.compile(
    re.escape(MOVED_TO_PULL_REQUEST_PREFIX) + r"(#?\d+|https://github\.com/[^/\s]+/[^/\s]+/pull/\d+)\b",
    re.IGNORECASE)
MOVE_CHANGE_TO_OWN_PULL_REQUEST_INSTRUCTION = (
    "   If a blocking finding shows that one change in this pull request should not land with the rest, "
    "you may move that change to a pull request of its own instead of fixing it here, so that the rest "
    "can merge. Undo the change on this branch as part of step 4's one commit; never amend or rewrite a "
    "pushed commit. Once that commit is made, run: cd {worktree} && {program_command} "
    "--move-change-to-own-pull-request-cut-new-topic-branch <new topic branch> [<path> ...]\n"
    "   naming as <path> each file whose every change belongs to the moved change, its tests included. "
    "It puts you on <new topic branch>, cut from origin/main, with those files as the frozen-head has "
    "them. Then make by hand the moved part of each file that is only partly moved; do not stage or "
    "commit it: the finish step does both, and refuses when the new topic branch already holds a commit. "
    "Write the new pull request's description "
    "as CLAUDE.md says in a file outside this worktree, and run: cd {worktree} && {program_command} "
    "--move-change-to-own-pull-request-finish --title <title> --body-file <description file>\n"
    "   --move-change-to-own-pull-request-finish runs the nn-test-suites, commits, pushes and opens the new pull request, then puts "
    "you back on {pull_request_branch}. If either command refuses or fails, it says why and what to do next; do "
    "that. Answer the finding in step 5 with an entry that starts "
    f"\"{MOVED_TO_PULL_REQUEST_PREFIX}\" followed by the URL --move-change-to-own-pull-request-finish prints; the check in "
    "step 6 refuses the entry when no such pull request exists, or when its change is still on this "
    "branch.")
FIX_ROUND_BRIEF_GUARDED_FILE_CHANGE_CARRYING_OUT_USER_RULING_PARAGRAPH_TEMPLATE = (
    "   When a finding asks you to change a file the instruction-file guard protects, and the fix only "
    "makes the file do what a ruling of the user's already says, the change is a user-approved-change: "
    "before each edit, write the ruling's words, quoted from the walk-minutes item or the agent-session "
    "where he gave it, with its time, into {marker}; and cite the ruling in the commit message. A change the guard's refusal lets through without a "
    "ruling, such as an obvious-error-fix, goes as that refusal says. Leave out any other change to such "
    "a file, go on with the other findings, and name that change in your report to the agent that "
    "dispatched you.")
WALK_APPROVED_MARKER_FILE_AT_PATH = (
    "the `.walk-approved` marker file {path}, where the instruction-file guard reads it for your agent-session")
# Used when the dispatching agent-session's checkout cannot be read, such as when no `claude` process is among
# this program's parent processes.
WALK_APPROVED_MARKER_FILE_FOUND_BY_HAND = (
    "the `.walk-approved` marker file at the root of the checkout your agent-session started in, which the "
    "instruction-file guard reads it from, not the topic-worktree's: the root git rev-parse --show-toplevel prints "
    "when run without the cd this brief puts before other commands")
WALK_APPROVED_MARKER_FILE_NAME = ".walk-approved"
LSOF_TIMEOUT_SECONDS = 30
MOVE_STATE_FILE_NAME = "fix-round-move-to-own-pull-request.json"
# Written by the run before the push and read by the run after it, which runs no suite.
PULL_REQUEST_FIX_ROUND_CHECK_TEST_SUITES_ALSO_FAILING_AT_FROZEN_HEAD_RECORD_FILE_NAME = "pull-request-fix-round-check-test-suites-also-failing-at-frozen-head-record.json"
# The answers file waits in the git directory while the new topic branch is checked out, so no commit
# or check made there can pick it up.
ANSWERS_SET_ASIDE_DIRECTORY_NAME = "fix-round-answers-set-aside"
ANSWERS_KEPT_COPIES_DIRECTORY_NAME = "fix-round-answers-kept-copies"
# What gh pr view prints on stderr for a number or URL that names no pull request.
PULL_REQUEST_NOT_FOUND_MARKER = "Could not resolve to a PullRequest"
GH_TIMEOUT_SECONDS = 60
# Absolute, so a command run from the topic-worktree runs this copy, whose lane and refusals match the brief it
# printed, not the worktree's own older copy.
PROGRAM = str(Path(__file__).resolve())


def program_command(number, reviewer_login, *options):
    """The command that runs this program again on the same pull request and reviewer, so a rerun reads the round
    the printing run read."""
    reviewer = [] if reviewer_login == MERGE_LANE_2_REVIEWER_LOGIN else ["--reviewer-login", reviewer_login]
    return shlex.join(["python3", PROGRAM, str(number), *reviewer, *options])
ANSWERS_FILE_NAME_FORMAT = "fix-round-answers-pull-request-{number}.md"
ANSWERS_FILE_NAME_PATTERN = re.compile(r"fix-round-answers-pull-request-\d+\.md")
# Claude Code's isolation worktree is locked to the author's agent-session and deleted, with the
# git-ignored answers file, when its subagent stops; the topic-worktree is neither.
TOPIC_WORKTREE_DISPATCH_INSTRUCTION = (
    "For the author: dispatch the fix-round subagent with the Agent tool, as a fork (subagent_type: "
    "\"fork\") with run_in_background: true and no isolation parameter at all, so that it works in pull request "
    "{number}'s own topic-worktree, {worktree}. Edit nothing in that worktree until the subagent has "
    "finished, so that its commit holds only the round's changes. Give it this whole brief, and tell it "
    "that the paragraphs starting \"For the author\" are yours, not its.")
AUTHOR_INSTRUCTION_WHEN_FIX_ROUND_SUBAGENT_HANDS_BACK_NEW_SHARED_NAMES_TO_CHECK = (
    "For the author, when the subagent's final report ends with a line for the agent that dispatched it, "
    "as it does when it lists new shared names under the heading "
    f"`{new_shared_names_lister.SUBAGENT_REPORT_HEADING_ABOVE_NEW_SHARED_NAMES_FOR_DISPATCHING_AGENT_TO_CHECK}`: do what that line says "
    "before anything the next paragraph calls for.")
TOPIC_WORKTREE_CLEANUP_INSTRUCTION = (
    "For the author, when the subagent has finished: remove nothing by hand. scripts/clean-worktrees.py "
    "removes {worktree} and its branch after the pull request has merged, when the worktree has an owner "
    "file, as every worktree scripts/agent-seat-worktree-create-with-owner-file.py makes has. If the "
    "subagent stopped before its last step, run {program_command} again: it reads what the subagent "
    "left in {worktree} and prints the next step.")
WORKTREE_CREATOR_FILE_NAME = "agent-seat-worktree-create-with-owner-file.py"
# git fetch, then git worktree add, which checks out the whole tree.
WORKTREE_CREATOR_TIMEOUT_SECONDS = 300
PULL_REQUEST_FIELDS = ("url", "headRefOid", "headRefName")
# scripts/branch-conflict-check.py's exit code for a conflict, its verdict line for one, and the answer line that
# says how the conflict is cleared could not be found. Python exits 1 on an uncaught exception too, so exit 1 is a
# conflict only with the line.
CONFLICT_CHECK_EXIT_CONFLICT = 1
CONFLICT_CHECK_EXIT_NO_CONFLICT = 0
CONFLICT_CHECK_CONFLICT_VERDICT_PREFIX = "VERDICT: CONFLICT"
CONFLICT_CHECK_NO_ANSWER_PREFIX = "ANSWER: none"
# The check reads GitHub up to 6 times, 10 seconds apart, after a fetch.
CONFLICT_CHECK_TIMEOUT_SECONDS = 300
CONFLICT_CHECK_ANSWER_PREFIX = "ANSWER: "
# In the common git directory, which outlives the worktree, and where no file can reach a commit.
HAND_MERGE_GIVEN_UP_RECORD_FILE_NAME_FORMAT = "fix-round-hand-merge-given-up-frozen-head-commit-hash-pr-{number}.txt"
HAND_MERGE_GIVEN_UP_REPLACE_HEADING = (
    "No fix-round runs: the round's merge of origin/main was given up at this frozen-head, because both changes "
    "could not be made to work. Replace pull request {number} instead, in these steps:")
HAND_MERGE_GIVEN_UP_REPLACE_LAST_STEP = (
    "The new pull request's #replaces line carries this round's findings into its first round. Then tell "
    "{merge_lane} with SendMessage that this round stopped on a conflict with main, naming the new pull request's "
    "link and head, or the comment that closed this one.")
ADVISOR_FIX_ROUND_NUMBER = 3
ADVISOR_FIX_ROUND_INSTRUCTION = (
    "This is the pull request's third fix-round, its last before merge-lane-2 brings it to the user: "
    "before you change anything, call the advisor with the blocking findings and the fix you plan.")


# Messages to agents follow docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.
class Refused(Exception):
    """The review or the round breaks a rule; the text says which and what to do."""


class StepFailed(Exception):
    """gh, git or a file could not be read."""


def gh(arguments):
    try:
        completed = subprocess.run(["gh", *arguments], capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=GH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"gh {' '.join(arguments)} did not finish within "
                         f"{GH_TIMEOUT_SECONDS} s") from None
    except OSError as error:
        raise StepFailed(f"could not start gh: {error}") from None
    if completed.returncode != 0:
        raise StepFailed(f"gh {' '.join(arguments)} exited {completed.returncode}: "
                         f"{completed.stderr.strip()}")
    return completed.stdout


def gh_json_lines(arguments):
    """Each line of `gh api --paginate ... --jq '.[]'` is one JSON object."""
    output = gh(arguments)
    try:
        return [json.loads(line) for line in output.splitlines() if line.strip()]
    except json.JSONDecodeError as error:
        raise StepFailed(f"gh {' '.join(arguments)} printed a line that is not JSON: {error}") from None


def git(arguments, **options):
    try:
        return git_output.run_git(".", arguments, **options).decode()
    except git_output.GitCommandFailed as failure:
        raise StepFailed(f"git {' '.join(failure.arguments)} failed: {failure.stderr.strip()}") from None


def is_ancestor(ancestor, descendant):
    try:
        completed = subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant],
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                   timeout=git_output.GIT_TIMEOUT_SECONDS)
    except (subprocess.TimeoutExpired, OSError) as error:
        raise StepFailed(f"git merge-base --is-ancestor {ancestor} {descendant} did not run: {error}") from None
    if completed.returncode not in (0, 1):
        raise StepFailed(f"git merge-base --is-ancestor {ancestor} {descendant} exited "
                         f"{completed.returncode}: {completed.stderr.strip()}")
    return completed.returncode == 0


def pull_request(number):
    """(url, head, branch, description, author's login) of the pull request; the description may be empty, and
    the login None when GitHub names no author."""
    arguments = ["pr", "view", str(number), "--json", ",".join((*PULL_REQUEST_FIELDS, "body", "author"))]
    command = "gh " + " ".join(arguments)
    rerun = (f" Run {command} yourself: if it now prints an object with all three fields filled in, "
             f"run {shlex.join(['python3', *sys.argv])} again.")
    output = gh(arguments)
    try:
        facts = json.loads(output)
    except json.JSONDecodeError as error:
        raise StepFailed(f"{command} printed output that is not JSON; Python's JSON parser said: "
                         f"{error}. The output began: {output[:200]!r}." + rerun) from None
    if not isinstance(facts, dict):
        raise StepFailed(f"{command} printed JSON that is not an object with named fields: {facts!r}."
                         + rerun)
    missing = [field for field in PULL_REQUEST_FIELDS if not facts.get(field)]
    if missing:
        raise StepFailed(f"{command} printed JSON in which these fields are missing or empty: "
                         f"{', '.join(missing)}." + rerun)
    return (*(facts[field] for field in PULL_REQUEST_FIELDS), facts.get("body") or "",
            (facts.get("author") or {}).get("login"))


def round_records(number):
    """(frozen-head, set of review ids) for each round record on the pull request, oldest first."""
    comments = gh_json_lines(["api", "--paginate", f"repos/{{owner}}/{{repo}}/issues/{number}/comments",
                              "--jq", ".[]"])
    records = []
    for comment in comments:
        match = ROUND_RECORD_PATTERN.match(comment.get("body") or "")
        if match:
            records.append((match.group(1), {int(review_id) for review_id in match.group(2).split()}))
    return records


def round_count(requested_reviews, records):
    """Changes-requested reviews of one commit are one round, until a round record names some of them."""
    def round_key(review):
        commit = review.get("commit_id")
        naming = [index for index, (head, review_ids) in enumerate(records)
                  if head == commit and review.get("id") in review_ids]
        return commit, naming[0] if naming else None
    return len({round_key(review) for review in requested_reviews})


def verdict_line(review):
    return (review.get("body") or "").split("\n", 1)[0]


def merge_lane_review_verdict_from_review_state_or_comment_review_first_line(
        review, pull_request_author_login, reviewer_login):
    """APPROVE, REQUEST_CHANGES, or None for a review by reviewer_login, merge-lane-2's account, that carries no
    verdict. GitHub refuses an approving or changes-requesting review from a pull request's author, so on a pull
    request that account opened the posting program posts the verdict as a COMMENT review opening with the
    verdict line, and on any other pull request as the review's own state; the author alone decides which is read.
    Raises StepFailed for a review GitHub returned without a state, whose verdict cannot be known."""
    state = review.get("state")
    if not state:
        raise StepFailed(f"GitHub returned a review by {reviewer_login} without a state, so its verdict cannot be "
                         f"read: {json.dumps(review)[:300]}")
    if state == "APPROVED":
        return "APPROVE"
    if state == "CHANGES_REQUESTED":
        return "REQUEST_CHANGES"
    if (state == "COMMENTED" and pull_request_author_login == reviewer_login
            and verdict_line(review) in ("APPROVE", "REQUEST_CHANGES")):
        return verdict_line(review)
    return None


def does_merge_lane_review_ask_for_fix_round(review, pull_request_author_login, reviewer_login):
    return merge_lane_review_verdict_from_review_state_or_comment_review_first_line(
        review, pull_request_author_login, reviewer_login) == "REQUEST_CHANGES"


def round_reviews(number, pull_request_author_login, reviewer_login):
    """merge-lane-2's latest changes-requested review; the round's reviews, in the order GitHub
    returns them; whether a round record already names that review; the round's number; and the id of every
    review on the frozen-head that no earlier round's record names, dismissed ones included."""
    reviews = gh_json_lines(["api", "--paginate", f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews",
                             "--jq", ".[]"])
    records = round_records(number)
    own = [(position, review) for position, review in enumerate(reviews)
           if (review.get("user") or {}).get("login") == reviewer_login
           and review.get("state") != "PENDING"]
    if not own:
        raise Refused(f"Pull request {number} has no review by {reviewer_login}, the account the merge-lanes "
                      "post as, so there is no fix-round to brief.\n"
                      "Wait for a merge-lane's review; run this again when it requests changes.")
    requested = [index for index, (_, review) in enumerate(own)
                 if does_merge_lane_review_ask_for_fix_round(review, pull_request_author_login, reviewer_login)]
    if requested:
        _, anchor = own[requested[-1]]
        frozen_head = anchor.get("commit_id")
        # A later approval posted as a COMMENT review closes the round, as an APPROVED one does.
        if all(review.get("state") == "COMMENTED" and review.get("commit_id") == frozen_head
               and merge_lane_review_verdict_from_review_state_or_comment_review_first_line(
                   review, pull_request_author_login, reviewer_login) != "APPROVE"
               for _, review in own[requested[-1] + 1:]):
            on_head = [review_ids for head, review_ids in records if head == frozen_head]
            recorded = any(anchor.get("id") in review_ids for review_ids in on_head)
            earlier_rounds = set().union(*(review_ids for review_ids in on_head
                                           if anchor.get("id") not in review_ids))
            round_list = [review for review in reviews
                          if review.get("commit_id") == frozen_head and review.get("id") not in earlier_rounds
                          and review.get("state") not in ("PENDING", "DISMISSED")]
            return (anchor, round_list, recorded,
                    round_count([own[index][1] for index in requested], records),
                    [review.get("id") for review in reviews
                     if review.get("commit_id") == frozen_head and review.get("id") not in earlier_rounds])
    latest = own[-1][1]
    on_commit = f" on commit {latest.get('commit_id')}" if latest.get("state") == "COMMENTED" else ""
    raise Refused(f"The latest review of pull request {number} by {reviewer_login} ({latest.get('html_url')}) "
                  f"is {latest.get('state')}{on_commit}, not CHANGES_REQUESTED, so there is no fix-round to brief.\n"
                  "If that review lists follow-ups, answer them in a new pull request or tell "
                  "merge-lane-2 why not, with SendMessage.")


def read_merge_lane_that_posted_changes_requested_review_from_body(review):
    """The merge-lane, such as merge-lane-1, that the review's posted-by-merge-lane line names, or
    MERGE_LANE_OF_REVIEW_WITHOUT_POSTED_BY_MERGE_LANE_LINE when it has none."""
    named = REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_PATTERN.match(review.get("body") or "")
    return named.group(1) if named else MERGE_LANE_OF_REVIEW_WITHOUT_POSTED_BY_MERGE_LANE_LINE


def changes_requested_round_count(number, pull_request_author_login, reviewer_login):
    """The round count round_reviews gives, read also for a pull request with no open round."""
    reviews = gh_json_lines(["api", "--paginate", f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews",
                             "--jq", ".[]"])
    own = [review for review in reviews if (review.get("user") or {}).get("login") == reviewer_login]
    return round_count([review for review in own
                        if does_merge_lane_review_ask_for_fix_round(review, pull_request_author_login, reviewer_login)],
                       round_records(number))


def replaced_pull_requests(number, url, description):
    """(number, head, numbers it replaces directly, author's login) of each pull request this one replaces, oldest
    first, by the #replaces lines."""
    repository = "/".join(url.split("/")[3:5])
    facts = {number: (url, None, None, description, None)}

    def read_description(replaced):
        if replaced not in facts:
            facts[replaced] = pull_request(replaced)
        return facts[replaced][3]
    try:
        chain = replaces_reader.replaced_pull_request_chain_numbers_oldest_first(number, repository, read_description)
    except replaces_reader.ReplacedPullRequestChainUnreadable as error:
        raise Refused(str(error)) from None
    return [(replaced, facts[replaced][1],
             replaces_reader.replaced_pull_request_numbers_on_replaces_lines(facts[replaced][3], repository, replaced),
             facts[replaced][4])
            for replaced in chain]


def unanswered_round_findings_of_replaced_pull_requests(replaced, reviewer_login):
    """The blocking findings and nits of each replaced pull request's latest round that was never answered,
    each marked with that round's review under "carried_from", leaving out the pull requests that a replaced
    pull request whose first round was answered replaces, directly or through others: that answer covered them."""
    open_rounds, answered_first_round = {}, []
    for replaced_number, replaced_head, _replaces, replaced_author in replaced:
        try:
            anchor, reviews, recorded, round_number, _frozen_head_review_ids = round_reviews(
                replaced_number, replaced_author, reviewer_login)
        except Refused:
            # No open round: any changes-requested round it had was answered.
            if changes_requested_round_count(replaced_number, replaced_author, reviewer_login):
                answered_first_round.append(replaced_number)
            continue
        if not recorded and anchor.get("commit_id") == replaced_head:
            open_rounds[replaced_number] = (anchor, reviews)
        if round_number > 1 or replaced_number not in open_rounds:
            answered_first_round.append(replaced_number)
    replaces = {replaced_number: direct for replaced_number, _head, direct, _author in replaced}
    covered = set()
    pending = [older for number in answered_first_round for older in replaces[number]]
    while pending:
        older = pending.pop()
        if older not in covered:
            covered.add(older)
            pending += replaces.get(older, [])
    blocking, nits = [], []
    for replaced_number, _head, _replaces, _author in replaced:
        if replaced_number not in open_rounds or replaced_number in covered:
            continue
        anchor, reviews = open_rounds[replaced_number]
        carried = {"carried_from": anchor.get("html_url")}
        blocking += [{**finding, **carried}
                     for finding in blocking_findings(replaced_number, anchor, reviews, reviewer_login)]
        nits += [{**nit, **carried}
                 for nit in nit_findings_of_merge_lane_2_reviews_in_round(replaced_number, reviews, reviewer_login)]
    return blocking, nits


def review_links(reviews):
    return " and ".join(str(review.get("html_url")) for review in reviews)


def finding_identity(comment):
    return (comment.get("path"), comment.get("line") or comment.get("original_line"),
            (comment.get("body") or "").strip())


def marked(comments):
    return [comment for comment in comments
            if BLOCKING_MARKER_PATTERN.match((comment.get("body") or "").lstrip())]


def without_reposts(comments):
    seen, kept = set(), []
    for comment in comments:
        if finding_identity(comment) not in seen:
            seen.add(finding_identity(comment))
            kept.append(comment)
    return kept


def latest_first(anchor, reviews):
    return [anchor, *(review for review in reviews if review is not anchor)]


def stated_blocking_count(review, reviewer_login):
    """Return the **Blocking: N** count of a review merge-lane-2's account posted, or None."""
    if (review.get("user") or {}).get("login") != reviewer_login:
        return None
    stated = BLOCKING_COUNT_PATTERN.match(review.get("body") or "")
    return int(stated.group(1)) if stated else None


def outside_the_diff_comments_read_back_from_review_body(body):
    """The comments merge-lane-pull-request-reviewer-review-post-and-read-back.py moved into a posted
    review body, each a dict of path, line and body. A comment starts at a line matching
    OUTSIDE_THE_DIFF_LINE_PATTERN after OUTSIDE_THE_DIFF_HEADING; each indented line after it continues
    it, with OUTSIDE_THE_DIFF_CONTINUATION_INDENT removed."""
    lines = iter(body.split("\n"))
    # `in` consumes the iterator through the heading, so the loop below reads only the lines after it.
    if OUTSIDE_THE_DIFF_HEADING not in lines:
        return []
    comments = []
    for line in lines:
        match = OUTSIDE_THE_DIFF_LINE_PATTERN.match(line)
        if match:
            comments.append({"path": match.group("path"), "line": int(match.group("line")),
                             "body": match.group("body")})
        elif comments and line.startswith(OUTSIDE_THE_DIFF_CONTINUATION_INDENT):
            comments[-1]["body"] += "\n" + line[len(OUTSIDE_THE_DIFF_CONTINUATION_INDENT):]
    return comments


def blocks_moved_into_review_body(review, reviewer_login):
    """The blocking findings a merge-lane-2 review's body lists under OUTSIDE_THE_DIFF_HEADING, each
    shaped like an inline comment and linked to the review, since GitHub gives it no link of its own."""
    if (review.get("user") or {}).get("login") != reviewer_login:
        return []
    moved = outside_the_diff_comments_read_back_from_review_body(review.get("body") or "")
    return [{**comment, "html_url": review.get("html_url")} for comment in marked(moved)]


def blocking_findings(number, anchor, reviews, reviewer_login=MERGE_LANE_2_REVIEWER_LOGIN):
    merge_lane = read_merge_lane_that_posted_changes_requested_review_from_body(anchor)
    comments_by_review = [gh_json_lines(["api", "--paginate",
                                         f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews/{review['id']}/comments",
                                         "--jq", ".[]"]) for review in reviews]
    marked_by_review = [marked(comments) + blocks_moved_into_review_body(review, reviewer_login)
                        for review, comments in zip(reviews, comments_by_review)]
    # A merge-lane-2 review with its own marks and a stated count was posted from categorized
    # findings, so it grades every finding of the round, and another reviewer's Blocks it graded
    # below must-fix-now does not block. merge-lane-2's own marks in its other reviews of the
    # round, such as a later addendum posted without a count, still block. A round without such a
    # review may leave some blockers marked only in the commissioned reviewer's comments.
    lane_marks = [found for review, found in zip(reviews, marked_by_review)
                  if (review.get("user") or {}).get("login") == reviewer_login and found]
    graded = any(found and stated_blocking_count(review, reviewer_login) is not None
                 for review, found in zip(reviews, marked_by_review))
    deciding = lane_marks if graded else marked_by_review
    findings = without_reposts([comment for found in deciding for comment in found])
    named = review_links(latest_first(anchor, reviews))
    asked_about = anchor.get("html_url")
    whose = "its" if len(reviews) == 1 else f"the reviews {named}'"
    ask = (f"Until {merge_lane} answers, change nothing and push nothing.\n"
           f"Ask {merge_lane} with SendMessage which findings block, naming its changes-requested review, "
           f"{asked_about}")
    if not findings:
        total = sum(len(comments) for comments in comments_by_review)
        raise Refused(f"The review {asked_about} requests changes, but none of {whose} "
                      f"{total} inline comments starts with {BLOCKING_MARKER_DESCRIPTION}, the mark this "
                      "program reads blocking findings by.\n"
                      + ask + "; do not guess them from the reviews' text.")
    for index, review in enumerate(reviews):
        stated = stated_blocking_count(review, reviewer_login)
        if stated is None:
            continue
        own = without_reposts(marked_by_review[index])
        counted = own or findings
        if stated != len(counted):
            where = ("its own inline comments" if own or len(reviews) == 1
                     else "the inline comments of the round's other reviews")
            raise Refused(f"The review {review.get('html_url')} says **Blocking: {stated}**, "
                          f"but {len(counted)} of {where} start with {BLOCKING_MARKER_DESCRIPTION}"
                          + (f" ({named})" if len(reviews) > 1 else "") + ".\n"
                          + ask + ", and both counts.")
    return findings


def nit_findings_of_merge_lane_2_reviews_in_round(number, reviews, reviewer_login=MERGE_LANE_2_REVIEWER_LOGIN):
    """The inline comments of merge-lane-2's reviews of the round that open with NIT_MARK, reposts dropped."""
    nits = []
    for review in reviews:
        if (review.get("user") or {}).get("login") != reviewer_login:
            continue
        comments = gh_json_lines(["api", "--paginate",
                                  f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews/{review['id']}/comments",
                                  "--jq", ".[]"])
        nits += [comment for comment in comments if (comment.get("body") or "").lstrip().startswith(NIT_MARK)]
    return without_reposts(nits)


def finding_place(comment):
    line = comment.get("line") or comment.get("original_line")
    place = f"{comment.get('path')}:{line}" if line else str(comment.get("path"))
    if comment.get("carried_from"):
        place += f", carried over from the replaced pull request's review {comment['carried_from']}"
    return place


def round_facts(number, reviewer_login):
    url, head, branch, description, author = pull_request(number)
    anchor, reviews, recorded, own_round_number, frozen_head_review_ids = round_reviews(number, author,
                                                                                         reviewer_login)
    frozen_head = anchor.get("commit_id")
    if not frozen_head:
        raise StepFailed(f"The changes-requested review {anchor.get('html_url')} carries no commit_id")
    merge_lane = read_merge_lane_that_posted_changes_requested_review_from_body(anchor)
    # blocking_findings refuses a round with no blocking finding, so nits are read only beside one.
    findings = blocking_findings(number, anchor, reviews, reviewer_login)
    nits = nit_findings_of_merge_lane_2_reviews_in_round(number, reviews, reviewer_login)
    replaced = replaced_pull_requests(number, url, description)
    fix_round_number = own_round_number + sum(changes_requested_round_count(replaced_number, replaced_author, reviewer_login)
                                              for replaced_number, _head, _replaces, replaced_author in replaced)
    # The answer to this pull request's first round, a fix commit or a round record, answers the carried
    # findings too, so a later round carries none.
    if own_round_number == 1:
        carried_blocking, carried_nits = unanswered_round_findings_of_replaced_pull_requests(replaced, reviewer_login)
        findings = without_reposts(findings + carried_blocking)
        nits = without_reposts(nits + carried_nits)
    # A second changes-requested review on the same frozen-head before the round is answered stays in the round,
    # so the round's first one names its copies directory, which that second review leaves as it was.
    first_requesting = next((review for review in reviews
                             if (review.get("user") or {}).get("login") == reviewer_login
                             and does_merge_lane_review_ask_for_fix_round(review, author, reviewer_login)), anchor)
    return (url, head, branch, review_links(latest_first(anchor, reviews)), frozen_head,
            findings, nits, fix_round_number,
            None if recorded else [review.get("id") for review in reviews], anchor.get("submitted_at"),
            first_requesting.get("id"), frozen_head_review_ids, merge_lane)


def conflict_check_report(number):
    """The report lines of this checkout's scripts/branch-conflict-check.py when it finds that the pull request
    conflicts with main, else None."""
    try:
        top_level = git(["rev-parse", "--show-toplevel"]).strip()
    except StepFailed as failure:
        raise StepFailed(f"git found no checkout here to run the conflict check from: {failure}") from failure
    command = [sys.executable, str(Path(top_level) / "scripts" / "branch-conflict-check.py"),
               "--pull-request", str(number)]
    try:
        completed = subprocess.run(command, cwd=top_level, capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=CONFLICT_CHECK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"{shlex.join(command)} did not finish in {CONFLICT_CHECK_TIMEOUT_SECONDS} seconds, so "
                         "whether this pull request conflicts with main is not known") from None
    report = completed.stdout.splitlines()
    if completed.returncode == CONFLICT_CHECK_EXIT_NO_CONFLICT:
        return None
    if (completed.returncode != CONFLICT_CHECK_EXIT_CONFLICT
            or not any(line.startswith(CONFLICT_CHECK_CONFLICT_VERDICT_PREFIX) for line in report)):
        raise StepFailed(f"{shlex.join(command)} exited {completed.returncode}, so whether this pull request "
                         "conflicts with main is not known. It printed:\n"
                         + (completed.stdout + completed.stderr).strip())
    if any(line.startswith(CONFLICT_CHECK_NO_ANSWER_PREFIX) for line in report):
        raise StepFailed(f"{shlex.join(command)} found a conflict with main but could not say how it is cleared. "
                         "It printed:\n" + completed.stdout.strip())
    return report


def round_merge_of_origin_main(worktree, commit, frozen_head):
    """Whether commit is the round's merge: its first parent the frozen-head, its second on origin/main."""
    parents = git(["-C", str(worktree), "rev-list", "--parents", "-n", "1", commit]).split()[1:]
    return len(parents) == 2 and parents[0] == frozen_head and is_ancestor(parents[1], "refs/remotes/origin/main")


def merge_under_way(worktree):
    return subprocess.run(["git", "-C", str(worktree), "rev-parse", "-q", "--verify", "MERGE_HEAD"],
                          capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=git_output.GIT_TIMEOUT_SECONDS).returncode == 0


def conflicted_paths_of_merge_under_way(worktree):
    """The paths git still holds unmerged; a path resolved but not staged is one of them."""
    return git_output.nul_separated_fields(git(["-C", str(worktree), "diff", "-z", "--name-only",
                                                "--diff-filter=U"]))


def hand_merge_given_up_record_path(worktree, number):
    common = git(["-C", str(worktree), "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    return Path(common) / HAND_MERGE_GIVEN_UP_RECORD_FILE_NAME_FORMAT.format(number=number)


def hand_merge_given_up_at_frozen_head(worktree, number, frozen_head):
    record = hand_merge_given_up_record_path(worktree, number)
    try:
        return record.read_text().strip() == frozen_head
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError) as error:
        raise StepFailed(f"could not read {record}, which says whether the round's merge of origin/main was given "
                         f"up: {error}") from None


def abort_merge(number, reviewer_login):
    """Abort the merge under way in the pull request's topic-worktree and record the frozen-head it was given up at."""
    _url, _head, branch, _description, _author = pull_request(number)
    worktree = topic_worktree_of_branch(branch)
    rerun = program_command(number, reviewer_login)
    if worktree is None or not merge_under_way(worktree):
        why = (f"its topic-worktree {worktree} has no merge under way" if worktree
               else f"no worktree of this clone has its branch {branch} checked out")
        raise Refused(f"There is no merge to abort for pull request {number}: {why}.\n"
                      "If you are the fix-round subagent, change nothing more and tell the agent that dispatched you "
                      "what this printed.\n"
                      "Otherwise run this command, which prints the round's next step:\n"
                      + (f"cd {shlex.quote(str(worktree))} && {rerun}" if worktree else rerun))
    frozen_head = git(["-C", str(worktree), "rev-parse", "HEAD"]).strip()
    record = hand_merge_given_up_record_path(worktree, number)
    try:
        record.write_text(frozen_head + "\n")
    except OSError as error:
        raise StepFailed(f"could not write {record}, so the merge was not aborted: {error}") from None
    git(["-C", str(worktree), "merge", "--abort"])
    print(f"Aborted the merge in {worktree}, which is back at {frozen_head}, and recorded in {record} that the "
          "round's merge of origin/main was given up there.\n"
          "If you are the fix-round subagent, stop and tell the agent that dispatched you which file and what you "
          "could not reconcile, and to run the command below.\n"
          "Otherwise run this command, and do what it prints:\n"
          f"cd {shlex.quote(str(worktree))} && {rerun}")


def hand_merge_of_origin_main_start(worktree, frozen_head):
    """Merge origin/main into the topic-worktree at the frozen-head; return the paths git left in conflict, [] when
    git made the merge itself."""
    # The conflict check fetched origin, so origin/main is the main it found the conflict with.
    git(["-C", str(worktree), "merge", "--no-edit", "origin/main"], accepted_exit_codes=(0, 1))
    conflicted = conflicted_paths_of_merge_under_way(worktree)
    if conflicted:
        return conflicted
    if round_merge_of_origin_main(worktree, git(["-C", str(worktree), "rev-parse", "HEAD"]).strip(), frozen_head):
        return []
    # Such as a fast-forward when origin/main moved after the conflict check; the frozen-head is what the round needs.
    git(["-C", str(worktree), "reset", "--quiet", "--hard", frozen_head])
    raise StepFailed(f"git merge --no-edit origin/main in {worktree} left neither a merge nor a conflict to "
                     f"resolve, so the round's hand-merge did not start. This program put {worktree} back at the "
                     f"frozen-head {frozen_head}.\n"
                     "Run this same command again, which runs the conflict check afresh")


def topic_worktree_of_branch(branch):
    """The path of the worktree of this clone that has branch checked out, or None."""
    for record in git_output.worktree_records(git(["worktree", "list", "--porcelain", "-z"])):
        if record.branch == f"refs/heads/{branch}" and not record.prunable_reason:
            return Path(record.path)
    return None


def topic_worktree_made_by_creator(branch):
    """Make a worktree on branch with this checkout's worktree creator and return its path."""
    top_level = git(["rev-parse", "--show-toplevel"]).strip()
    command = [sys.executable, str(Path(top_level) / "scripts" / WORKTREE_CREATOR_FILE_NAME), branch]
    try:
        completed = subprocess.run(command, cwd=top_level, capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=WORKTREE_CREATOR_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"{shlex.join(command)} did not finish in {WORKTREE_CREATOR_TIMEOUT_SECONDS} seconds "
                         f"and was stopped, so a topic-worktree for {branch} may be half made") from None
    if completed.returncode != 0:
        raise StepFailed(f"no worktree of this clone has {branch} checked out, and {shlex.join(command)}, run to "
                         f"make one, exited {completed.returncode}. Do what its message says, then run this "
                         "again. It printed:\n" + (completed.stdout + completed.stderr).strip())
    return Path(completed.stdout.strip())


def instruction_file_guard_walk_approved_marker_file_path_for_nearest_claude_parent_process(start_process_id=None, proc_root="/proc",
                                                           platform=sys.platform):
    """The `.walk-approved` marker file the instruction-file guard reads for a fork of the agent-session that runs
    this program: at the root of the checkout the nearest `claude` process among this process and its parents
    runs in, which is the checkout the agent-session started in. None when that cannot be read."""
    snapshots_spec = importlib.util.spec_from_file_location(
        "uncommitted_work_snapshots",
        Path(__file__).resolve().parents[1] / "nn-systems" / "handoff" / "uncommitted-work-snapshots.py")
    snapshots = importlib.util.module_from_spec(snapshots_spec)
    snapshots_spec.loader.exec_module(snapshots)
    try:
        process_id = snapshots.claude_owner_process_id(start_process_id or os.getpid(), proc_root, platform)
        if process_id is None:
            return None
        if platform.startswith("linux"):
            directory = Path(proc_root, str(process_id), "cwd").resolve(strict=True)
        else:
            listing = subprocess.run(["lsof", "-a", "-p", str(process_id), "-d", "cwd", "-Fn"], capture_output=True,
                                     text=True, stdin=subprocess.DEVNULL, timeout=LSOF_TIMEOUT_SECONDS)
            names = [line[1:] for line in listing.stdout.splitlines() if line.startswith("n")]
            if listing.returncode != 0 or not names:
                return None
            directory = Path(names[0])
        top_level = git(["-C", str(directory), "rev-parse", "--show-toplevel"]).strip()
    except (OSError, subprocess.TimeoutExpired, StepFailed, snapshots.WorkSnapshotError):
        return None
    return Path(top_level) / WALK_APPROVED_MARKER_FILE_NAME


def fix_round_brief_guarded_file_change_carrying_out_user_ruling_paragraph_compose(marker_path):
    marker = (WALK_APPROVED_MARKER_FILE_AT_PATH.format(path=marker_path) if marker_path
              else WALK_APPROVED_MARKER_FILE_FOUND_BY_HAND)
    return FIX_ROUND_BRIEF_GUARDED_FILE_CHANGE_CARRYING_OUT_USER_RULING_PARAGRAPH_TEMPLATE.format(marker=marker)


def answer_entries(text):
    """({finding number: the entry's lines}, numbers with more than one entry) of an answers file's text."""
    entries, repeated, current = {}, [], None
    for line in text.splitlines():
        match = ANSWER_START_PATTERN.match(line)
        if match:
            current = int(match.group(1))
            if current in entries:
                repeated.append(current)
            entries[current] = [match.group(2)]
        elif current is not None and line.strip():
            entries[current].append(line.strip())
    return entries, repeated


def review_submitted_timestamp(review_submitted_at):
    # Python before 3.11 reads no "Z" suffix, and GitHub writes one.
    return datetime.datetime.fromisoformat(review_submitted_at.replace("Z", "+00:00")).timestamp()


def answers_file_answers_every_finding_of_round(path, finding_count, review_submitted_at):
    """Whether the answers file at path was written after the round's review was submitted and has an entry for
    every finding; a review GitHub gives no submitted_at leaves the file's round unknown, so False."""
    if not review_submitted_at or not path.exists():
        return False
    try:
        if path.stat().st_mtime < review_submitted_timestamp(review_submitted_at):
            return False
        entries, _repeated = answer_entries(path.read_text())
    except (OSError, UnicodeDecodeError) as error:
        raise StepFailed(f"could not read the answers file {path}: {error}") from None
    return set(range(1, finding_count + 1)) <= entries.keys()


def pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(worktree, number, round_review_id, common=None):
    """Where this round's copies of the answers file go: in the common git directory, because removing a linked
    worktree deletes its own git directory; one directory per round, named by the round's first changes-requested
    review, which a rerun shares and a later round on the same frozen-head does not. Directories named
    pr-<n>-frozen-head-<sha>, which earlier versions of this program wrote, are not read. common, when given, is
    the worktree's common git directory, so that a caller naming several reviews' directories resolves it once."""
    if common is None:
        common = git(["-C", str(worktree), "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    return Path(common) / ANSWERS_KEPT_COPIES_DIRECTORY_NAME / f"pr-{number}-review-{round_review_id}"


def answers_kept_copies_oldest_first(kept_copies_directory):
    """Every whole copy in kept_copies_directory, oldest first; none when the directory is missing."""
    try:
        try:
            names = os.listdir(kept_copies_directory)
        except FileNotFoundError:
            return []
        copies = [kept_copies_directory / name for name in names if name.endswith(".md")]
        return sorted(copies, key=lambda copy: (copy.stat().st_mtime_ns, copy.name))
    except OSError as error:
        raise StepFailed(f"could not list the kept copies of the answers file in {kept_copies_directory}: "
                         f"{error}") from None


def answers_file_text_kept_in_new_copy(path, kept_copies_directory):
    """The new file in kept_copies_directory that now holds path's bytes, or None when path is missing or holds
    only blank lines and "<n>." lines, so that nothing is lost when path is then replaced."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    if all(not line.strip() or ANSWER_PLACEHOLDER_LINE_PATTERN.match(line) for line in data.splitlines()):
        return None
    kept_copies_directory.mkdir(parents=True, exist_ok=True)
    # The .incomplete name keeps a copy cut short by a killed run from passing for a whole one.
    descriptor, incomplete = tempfile.mkstemp(prefix=f"{path.stem}-", suffix=".incomplete", dir=kept_copies_directory)
    kept = Path(incomplete).with_suffix(path.suffix)
    try:
        with os.fdopen(descriptor, "wb") as copy:
            copy.write(data)
        # link, not replace: it fails when the name is taken, so an earlier copy is never overwritten.
        os.link(incomplete, kept)
        os.unlink(incomplete)
    except OSError:
        os.unlink(incomplete)
        raise
    return kept


def fix_round_answers_file_placeholder_line_per_finding_write_and_earlier_files_kept_copies_list_oldest_first(path, finding_count, kept_copies_directory):
    """Write the answers file as answers_file_with_one_line_per_finding_write does, and return every whole copy
    of the round, oldest first."""
    # Listed before the write, so that a directory that cannot be listed stops the brief with nothing changed, and
    # again after it, so that a copy an overlapping brief run made meanwhile is named too.
    answers_kept_copies_oldest_first(kept_copies_directory)
    answers_file_with_one_line_per_finding_write(path, finding_count, kept_copies_directory)
    return answers_kept_copies_oldest_first(kept_copies_directory)


def answers_file_with_one_line_per_finding_write(path, finding_count, kept_copies_directory):
    """Write the answers file with a line "<n>. " per finding, which read_answers reads as no entry until the agent
    writes the answer after it; return the new copy of the text it replaced, or None when it made none."""
    kept = None
    try:
        kept = answers_file_text_kept_in_new_copy(path, kept_copies_directory)
        # A unique name, because two brief runs can overlap; .md, so that the ignore line covers a file a killed
        # run leaves.
        descriptor, temporary = tempfile.mkstemp(prefix=f"{path.stem}-", suffix=".md", dir=path.parent)
        try:
            with os.fdopen(descriptor, "w") as new_file:
                new_file.write("".join(f"{index}. \n" for index in range(1, finding_count + 1)))
            os.replace(temporary, path)
        except OSError:
            os.unlink(temporary)
            raise
    except OSError as error:
        copy_note = f" A copy of its text is in {kept}." if kept else ""
        raise StepFailed(f"could not write the answers file {path}: {error}.{copy_note}") from None
    return kept


def topic_worktree_at_frozen_head(number, reviewer_login, branch, frozen_head, finding_count, review_submitted_at,
                                  round_review_id, merge_lane):
    """The pull request's topic-worktree, made when this clone has none; refuse unless it is clean at frozen_head,
    and say how to finish the round when a stopped fix-round subagent left every answer, with its commit or none."""
    worktree = topic_worktree_of_branch(branch) or topic_worktree_made_by_creator(branch)
    in_worktree = ["-C", str(worktree)]
    quoted = shlex.quote(str(worktree))
    rerun = f"cd {quoted} && {program_command(number, reviewer_login)}"
    if merge_under_way(worktree):
        conflicted = conflicted_paths_of_merge_under_way(worktree)
        said = (f"Pull request {number}'s topic-worktree {worktree} has a merge under way, such as the round's merge "
                "of origin/main this program started, so the brief cannot start from it.\n")
        wait = "If a fix-round subagent is still working there, wait for it to finish.\n"
        if conflicted:
            raise Refused(said + f"These files are still in conflict: {', '.join(conflicted)}.\n" + wait
                          + "Otherwise, if both changes can be made to work, resolve each file, changing nothing else in "
                          "the merge, stage it with the first command, then run the second, which says what comes next:\n"
                          f"git -C {quoted} add <each resolved file>\n{rerun}\n"
                          "If both changes cannot be made to work, abort the merge with this command, and do what it "
                          "says:\n"
                          f"cd {quoted} && {program_command(number, reviewer_login, '--abort-merge')}")
        raise Refused(said + "No file is still in conflict.\n" + wait
                      + "Otherwise commit the merge with the first command, then run the second, whose brief starts "
                      "from it:\n"
                      f"git -C {quoted} commit --no-edit\n{rerun}")
    # Ignored files are left out: they never reach a commit. So is the answers file this program writes while it is
    # untracked, which a branch cut before .gitignore named it does not ignore; a staged one is a change, because
    # the next commit would carry it.
    answers_name = ANSWERS_FILE_NAME_FORMAT.format(number=number)
    changed = [entry for entry in git_output.nul_separated_fields(git([*in_worktree, "status", "--porcelain", "-z",
                                                                       "--untracked-files=all"]))
               if not (entry[3:] == answers_name and entry[:2] == "??")]
    # Each command stands on a line of its own, so that no punctuation of the sentence around it is copied with it.
    finish = ("Otherwise finish the round with this command, and do what it says:\n"
              f"cd {quoted} && {program_command(number, reviewer_login, '--check')}")
    if changed:
        raise Refused(f"Pull request {number}'s topic-worktree {worktree} has uncommitted changes or untracked "
                      "files, so the fix-round's commit would carry them: "
                      + ", ".join(entry[3:] for entry in changed) + ".\n"
                      "If a fix-round subagent is still working there, wait for it to finish.\n"
                      "If they are your own work, finish them elsewhere or set them aside first.\n"
                      "If an earlier fix-round subagent left them, read them, keep what the next subagent "
                      "should know, then remove them with these three commands, which leave the answers file "
                      f"{answers_name} in place and unstaged:\n"
                      # The exclude keeps an answers file git add -A staged, which restoring "." would delete,
                      # because HEAD does not hold it.
                      f"git -C {quoted} restore --staged --worktree -- . "
                      f"{shlex.quote(':(exclude)' + answers_name)}\n"
                      # reset, not rm --cached or restore --staged: it alone succeeds whether the file is unstaged,
                      # staged and then edited, or tracked by HEAD, and it never stages a deletion.
                      f"git -C {quoted} reset --quiet -- {shlex.quote(answers_name)}\n"
                      # --exclude, because a branch whose .gitignore does not name the answers file would
                      # otherwise lose it to clean, along with a temporary file a killed brief run left beside it.
                      f"git -C {quoted} clean -d --force --exclude={shlex.quote('/' + answers_name)}\n"
                      f"Then run this command again:\n{rerun}")
    head = git([*in_worktree, "rev-parse", "HEAD"]).strip()
    answers = worktree / answers_name
    if head == frozen_head:
        if answers_file_answers_every_finding_of_round(answers, finding_count, review_submitted_at):
            kept_copies_directory = (
                pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
                    worktree, number, round_review_id))
            # Named by the file's modification time, so that a second move in the same round cannot overwrite the
            # first; .md, so that answers_kept_copies_oldest_first lists it.
            moved = kept_copies_directory / f"{answers.stem}-moved-{answers.stat().st_mtime_ns}.md"
            raise Refused(f"Pull request {number}'s topic-worktree {worktree} is at the frozen-head "
                          f"{frozen_head[:12]} with no fix-round commit, and its answers file {answers} answers "
                          "every finding of this round, so a fix-round subagent wrote every answer.\n"
                          "If that subagent is still working there, wait for it to finish.\n"
                          "If the answers describe fixes, which means the fix-round commit was reset away, or if you "
                          "mean to start the round again: move the answers file into this round's kept-copies "
                          "directory with this command, then run the command after it, whose brief names the moved "
                          "copy for the next subagent to read:\n"
                          f"mkdir -p {shlex.quote(str(kept_copies_directory))} && "
                          f"mv {shlex.quote(str(answers))} {shlex.quote(str(moved))}\n"
                          f"{rerun}\n" + finish)
        return worktree
    is_round_merge = round_merge_of_origin_main(worktree, head, frozen_head)
    parents = git([*in_worktree, "rev-list", "--parents", "-n", "1", head]).split()[1:]
    on_round_start = len(parents) == 1 and (parents[0] == frozen_head
                                            or round_merge_of_origin_main(worktree, parents[0], frozen_head))
    if ((is_round_merge or on_round_start)
            and answers_file_answers_every_finding_of_round(answers, finding_count, review_submitted_at)):
        raise Refused(f"Pull request {number}'s topic-worktree {worktree} holds the unpushed commit {head[:12]} on "
                      f"top of the frozen-head {frozen_head[:12]}, and its answers file {answers} answers every "
                      "finding of this round, so a fix-round subagent wrote every answer and its commit.\n"
                      "If that subagent is still working there, wait for it to finish.\n" + finish)
    if is_round_merge:
        return worktree
    if subprocess.run(["git", *in_worktree, "cat-file", "-e", f"{frozen_head}^{{commit}}"], capture_output=True,
                      stdin=subprocess.DEVNULL, timeout=git_output.GIT_TIMEOUT_SECONDS).returncode != 0:
        git([*in_worktree, "fetch", "--quiet", "origin"])
    if is_ancestor(head, frozen_head):
        raise Refused(f"Pull request {number}'s topic-worktree {worktree} is at {head[:12]}, behind the "
                      f"frozen-head {frozen_head[:12]} that {merge_lane} reviewed.\n"
                      "Bring it up to the frozen-head with this command, then run this again:\n"
                      f"git -C {quoted} merge --ff-only {frozen_head}")
    raise Refused(f"Pull request {number}'s topic-worktree {worktree} is at {head[:12]}, which holds commits "
                  f"that the frozen-head {frozen_head[:12]}, which {merge_lane} reviewed, does not, such as a "
                  "fix-round commit that was never pushed. A fix-round starts from the frozen-head.\n"
                  "If a fix-round subagent made that commit for this round and stopped before its push, finish "
                  "the round instead with this command, and do what it says:\n"
                  f"cd {quoted} && {program_command(number, reviewer_login, '--check')}\n"
                  f"Otherwise keep those commits on a branch of their own and move {branch} back with this command, "
                  "then run this again, and tell the next subagent about the kept branch if it holds a fix to reuse:\n"
                  f"git -C {quoted} branch <a new branch name> HEAD && git -C {quoted} reset --keep {frozen_head}")


def step_1_lines(number, reviewer_login, worktree, in_worktree, conflicted, merged):
    """Step 1 of the round's rules: resolve the hand-merge this program started, or, with none started, check for
    a conflict and merge origin/main when a finding needs it."""
    rerun = program_command(number, reviewer_login)
    if conflicted:
        return [
            f"1. This program started the round's hand-merge, its first commit: it ran git merge --no-edit "
            f"origin/main in {worktree}, which stopped on conflicts in {', '.join(conflicted)}. Before anything "
            "else, resolve each conflict so that both changes work, reading what main's side was for as the "
            "conflict check's report above says, and change nothing else in the merge. Then stage each resolved "
            f"file and commit the merge: {in_worktree}git add <each resolved file> && git commit --no-edit",
            "   If you cannot make both changes work, run this command and do what it says: "
            f"{in_worktree}{program_command(number, reviewer_login, '--abort-merge')}",
        ]
    if merged:
        return ["1. The round's merge of origin/main is already its first commit; merge nothing else."]
    return [
        f"1. Before changing anything, run: {in_worktree}python3 scripts/branch-conflict-check.py --pull-request {number}",
        "   If it reports VERDICT: CONFLICT, stop and tell the agent that dispatched you what it printed: that agent "
        f"runs {rerun} again, which starts the round's merge of origin/main.",
        "   Then, if a finding can be fixed or tested only with what origin/main has and the branch lacks, such as "
        "a function main has changed that the branch calls, or a file only main has, merge origin/main once, "
        f"before changing anything: {in_worktree}git fetch origin && git merge --no-edit origin/main",
        "   Resolve nothing by hand and change nothing in the merge's commit: the check in step 6 refuses a merge "
        "that differs from the merge git makes. If git stops on a conflict, run "
        f"{in_worktree}git merge --abort, then stop and tell the agent that dispatched you what git printed: "
        f"that agent runs {rerun} again, which starts that merge for the round, its conflicts for you to resolve. "
        "Merge nothing but origin/main.",
    ]


def print_brief(number, reviewer_login):
    (url, head, branch, review_link, frozen_head, findings, nits,
     fix_round_number, _unrecorded_review_ids, review_submitted_at, round_review_id,
     frozen_head_review_ids, merge_lane) = round_facts(number, reviewer_login)
    if head != frozen_head:
        pushed_from = topic_worktree_of_branch(branch)
        wait = (f"Wait for {merge_lane}'s review of the new head, and run this again if it "
                "requests changes.")
        if pushed_from and git(["-C", str(pushed_from), "rev-parse", "HEAD"]).strip() == head:
            wait = (f"If the fix-round subagent sent {merge_lane} the message --check prints, wait for {merge_lane}'s "
                    "review of the new head, and run this again if it requests changes.\n"
                    f"Otherwise run this command and send {merge_lane} what it prints, with SendMessage:\n"
                    f"cd {shlex.quote(str(pushed_from))} && {program_command(number, reviewer_login, '--check')}")
        raise Refused(f"Pull request {url} has head {head}, but {merge_lane} reviewed {frozen_head}; "
                      "a commit was pushed after the review, so this fix-round has already pushed.\n" + wait)
    conflict_report = conflict_check_report(number)
    worktree = topic_worktree_at_frozen_head(number, reviewer_login, branch, frozen_head, len(findings) + len(nits),
                                             review_submitted_at, round_review_id, merge_lane)
    # Step 1 may merge origin/main into the frozen-head; the record tells scripts/checkout-freshness-catch-up.py
    # that merge is this round's, not the catch-up merge it reports.
    frozen_heads_record.pull_request_fix_round_frozen_head_record_add(
        Path(git(["-C", str(worktree), "rev-parse", "--absolute-git-dir"]).strip()), frozen_head)
    # topic_worktree_at_frozen_head returns a worktree at the frozen-head or at the round's merge.
    merged = git(["-C", str(worktree), "rev-parse", "HEAD"]).strip() != frozen_head
    conflicted = []
    if conflict_report is not None and not merged:
        if hand_merge_given_up_at_frozen_head(worktree, number, frozen_head):
            # The report's answer says the fix-round starts the merge, which is given up.
            before_answer = itertools.takewhile(lambda line: not line.startswith(CONFLICT_CHECK_ANSWER_PREFIX),
                                                conflict_report)
            print("\n".join([
                f"Pull request {url} is not given a fix-round.", f"Frozen-head: {frozen_head}",
                f"The round's reviews: {review_link}", "", "The conflict check's report:", *before_answer, "",
                HAND_MERGE_GIVEN_UP_REPLACE_HEADING.format(number=number),
                *branch_conflict_check.instruction_lines_for_replacing_an_open_pull_request(number),
                HAND_MERGE_GIVEN_UP_REPLACE_LAST_STEP.format(merge_lane=merge_lane)]))
            return
        conflicted = hand_merge_of_origin_main_start(worktree, frozen_head)
        merged = not conflicted
    answers_path = worktree / ANSWERS_FILE_NAME_FORMAT.format(number=number)
    kept_copies_directory = pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
        worktree, number, round_review_id
    )
    common = git(["-C", str(worktree), "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    other_reviews_directories = [
        pull_request_fix_round_answers_kept_copies_directory_path_named_by_changes_requested_review(
            worktree, number, other_review_id, common)
        for other_review_id in frozen_head_review_ids if other_review_id != round_review_id]
    # Listed before the answers file is rewritten, so that a directory that cannot be listed stops the brief while
    # the subagent's answers are still in place, and again after it, so that a copy an overlapping brief run made
    # meanwhile is named too.
    for directory in other_reviews_directories:
        answers_kept_copies_oldest_first(directory)
    kept_copies = fix_round_answers_file_placeholder_line_per_finding_write_and_earlier_files_kept_copies_list_oldest_first(answers_path, len(findings) + len(nits),
                                                                     kept_copies_directory)
    other_reviews_kept_copies = [kept_answers for directory in other_reviews_directories
                                 for kept_answers in answers_kept_copies_oldest_first(directory)]
    lines = [
        f"Fix-round brief for pull request {url}",
        f"Frozen-head: {frozen_head}",
        f"The round's reviews: {review_link}",
    ]
    for kept_answers in kept_copies:
        lines.append(f"The answers file held text, now kept unchanged at {kept_answers}, which may be numbered for "
                     "another round; this program wrote a new answers file. Read that copy, and copy into the new "
                     "file each answer that still answers a finding below, under that finding's number. An answer "
                     "that describes a fix answers its finding only when that fix is in the topic-worktree.")
    # A copies directory named by another review on this frozen-head: one an earlier version of this program
    # named by the round's latest changes-requested review, or one named by a first review since dismissed.
    for kept_answers in other_reviews_kept_copies:
        lines.append(f"An earlier brief on this frozen-head kept a copy of the answers file under another review, "
                     f"at {kept_answers}. Read that copy too, and copy into the new file each answer that still "
                     "answers a finding below, under that finding's number.")
    if conflict_report is not None:
        lines += ["", "The conflict check's report:", *conflict_report]
    if fix_round_number == ADVISOR_FIX_ROUND_NUMBER:
        lines += ["", ADVISOR_FIX_ROUND_INSTRUCTION]
    lines += [
        "",
        f"Blocking findings ({len(findings)}), word for word:",
    ]
    for index, finding in enumerate(findings, 1):
        lines += ["", f"{index}. {finding_place(finding)} ({finding.get('html_url')})",
                  (finding.get("body") or "").strip()]
    if nits:
        lines += ["", f"Nits to fix in this round too ({len(nits)}), word for word, numbered on from the "
                      "blocking findings:"]
    for index, nit in enumerate(nits, len(findings) + 1):
        lines += ["", f"{index}. {finding_place(nit)} ({nit.get('html_url')})", (nit.get("body") or "").strip()]
    in_worktree = f"cd {shlex.quote(str(worktree))} && "
    check_command = f"{in_worktree}{program_command(number, reviewer_login, '--check')}"
    lines += [
        "",
        TOPIC_WORKTREE_DISPATCH_INSTRUCTION.format(number=number, worktree=worktree),
        AUTHOR_INSTRUCTION_WHEN_FIX_ROUND_SUBAGENT_HANDS_BACK_NEW_SHARED_NAMES_TO_CHECK,
        TOPIC_WORKTREE_CLEANUP_INSTRUCTION.format(worktree=worktree,
                                                  program_command=program_command(number, reviewer_login)),
        "",
        f"For the subagent, the rules of the round, in order, run in the pull request's topic-worktree {worktree}, "
        f"on its branch {branch} at the frozen-head: edit only files under it, and start every command you run "
        f"with {in_worktree.strip()}, as each command below does.",
        *step_1_lines(number, reviewer_login, worktree, in_worktree, conflicted, merged),
        "2. Check each finding against the code. Fix each one that holds, root cause included, "
        "with a test that fails without the fix; a nit needs no test.",
        fix_round_brief_guarded_file_change_carrying_out_user_ruling_paragraph_compose(
            instruction_file_guard_walk_approved_marker_file_path_for_nearest_claude_parent_process()),
        "3. Change nothing else, apart from the tests, callers, documents and citations that "
        "keep the pull request atomic. Findings that do not block, in this review or any other, "
        "are not part of this round, apart from the nits listed above: merge-lane-2 sends them after the merge.",
        MOVE_CHANGE_TO_OWN_PULL_REQUEST_INSTRUCTION.format(program_command=program_command(number, reviewer_login),
                                                           worktree=shlex.quote(str(worktree)),
                                                           pull_request_branch=branch),
        "4. Put every change in one commit on top of the branch as step 1 left it, after the merge when step 1 "
        "made one. If no finding holds, or the merge alone fixes every finding that holds, make no commit of "
        "your own. The one other commit a round may have is the one nn-architecture-overview commit the check "
        "in step 6 asks for when the round changes code an overview of the pull request describes.",
        f"5. Fill in the answers file {answers_path}, which this program wrote with a line \"<n>. \" for each "
        "finding above: after each number, on the same line, write what you fixed, why the finding does not hold, "
        "or, for a change moved as step 3 says, the new pull request; further lines of an entry may follow. "
        "Never commit it: "
        "the branch's .gitignore may not leave it out, and the check in step 6 refuses a commit "
        "that holds it.",
        f"6. Run the check: {check_command}",
        "   If it refuses, change the "
        "answers file or the unpushed commit as it says (git commit --amend is allowed before the "
        "push; first stage each changed file with git add <path>, never the answers file) and run the "
        "check again. Before the push, the check runs the nn-test-suites, which can "
        "take many minutes, and refuses when one fails because of the round's change. Start the check as a "
        "background command, because it can wait up to an hour for the machine's test lock and a foreground "
        "command is stopped at your tool's time limit. Before the suites, "
        "it refuses when the round's commit adds shared names no agent has checked, or when an "
        f"nn-architecture-overview the pull request changes would make {merge_lane}'s review plan refuse the "
        "round's head; do what it prints.",
        f"7. When it passes with a commit not yet pushed, push once, with: {in_worktree}git push origin HEAD:{shlex.quote(branch)}",
        "   Then run the same check command "
        f"again. When it passes and prints a message for {merge_lane}, which it does at once if you "
        "made no commit, after recording on the pull request, in a comment, which reviews this round "
        f"answered, send that message to {merge_lane} with SendMessage.",
        "8. If anything fails after the push, do not push again or rewrite the branch: tell "
        f"{merge_lane} with SendMessage what failed, and the next fix-round takes it.",
        "   If the push itself fails, do not retry it by force or rewrite the branch: tell "
        f"{merge_lane} with SendMessage what git printed.",
    ]
    print("\n".join(lines))


def default_answers_path(number):
    """The answers file at the root of the worktree or checkout this runs in."""
    try:
        top_level = git(["rev-parse", "--show-toplevel"]).strip()
    except StepFailed as failure:
        raise Refused(f"This must run in the worktree or checkout of pull request {number}'s branch "
                      f"whose root holds the answers file, but git found no worktree here: {failure}.\n"
                      "Change to that worktree and run this again.") from None
    return str(Path(top_level) / ANSWERS_FILE_NAME_FORMAT.format(number=number))


def read_answers(path, blocking_count, nit_count):
    try:
        text = Path(path).read_text()
    except OSError as error:
        raise StepFailed(f"could not read the answers file {path}: {error}") from None
    answers, repeated = answer_entries(text)
    if repeated:
        raise Refused(f"The answers file {path} has two entries for finding {repeated[0]}.\n"
                      "Merge them into one entry.")
    finding_count = blocking_count + nit_count
    expected = set(range(1, finding_count + 1))
    missing = sorted(expected - answers.keys())
    extra = sorted(answers.keys() - expected)
    if missing or extra:
        problems = []
        if missing:
            problems.append(f"no entry for finding {', '.join(map(str, missing))}")
        if extra:
            problems.append(f"an entry for finding {', '.join(map(str, extra))}, which does not exist")
        nits = f" and {nit_count} nit{'' if nit_count == 1 else 's'}" if nit_count else ""  # pragma: no mutate, nit_count is a len() and the f-string runs only when it is nonzero, so `<=` matches only 1 as `==` does
        raise Refused(f"The answers file {path} has {' and '.join(problems)}; the review has "
                      f"{blocking_count} blocking findings{nits}.\n"
                      "Give each finding, numbered as the brief numbers it, exactly one entry "
                      "starting \"<n>. \" on its own line.")
    return {number: " ".join(parts) for number, parts in sorted(answers.items())}


def refuse_moved_to_missing_pull_request(answers, path):
    """An entry that says its change moved to a new pull request must name one that exists."""
    for index, answer in answers.items():
        if not MOVED_TO_PULL_REQUEST_PREFIX_PATTERN.match(answer):
            continue
        moved = MOVED_TO_PULL_REQUEST_PATTERN.match(answer)
        if not moved:
            raise Refused(f"The answers file {path} says in entry {index} that the finding's change moved "
                          "to a new pull request, but no pull request number or URL follows "
                          f"\"{MOVED_TO_PULL_REQUEST_PREFIX}\". An entry that moves a change must name the "
                          "pull request that now carries it, or the change leaves this pull request and "
                          "lands nowhere.\n"
                          "If you have not opened the new pull request yet, open it as CLAUDE.md says, "
                          f"make the entry start \"{MOVED_TO_PULL_REQUEST_PREFIX}\" followed by its number "
                          "or URL, then run the check again.\n"
                          "If the change did not move after all, put it back in the round's commit, rewrite "
                          "the entry to say what you fixed or why the finding does not hold, then run the "
                          "check again.\n"
                          f"The check is: {shlex.join(['python3', *sys.argv])}")
        named = moved.group(1).lstrip("#")
        try:
            gh(["pr", "view", named, "--json", "number"])
        except StepFailed as failure:
            if PULL_REQUEST_NOT_FOUND_MARKER not in str(failure):
                raise
            raise Refused(f"The answers file {path} says in entry {index} that the finding's change moved "
                          f"to pull request {named}, but GitHub has no such pull request ({failure}). "
                          "An entry that moves a change must name the pull request that now carries it, "
                          "or the change leaves this pull request and lands nowhere.\n"
                          "If you have not opened the new pull request yet, open it as CLAUDE.md says, "
                          f"make the entry start \"{MOVED_TO_PULL_REQUEST_PREFIX}\" followed by its number "
                          "or URL, then run the check again.\n"
                          "If the entry names the wrong number or URL, correct it so that the entry starts "
                          f"\"{MOVED_TO_PULL_REQUEST_PREFIX}\" followed by the number or URL of the pull "
                          "request that carries the change, then run the check again.\n"
                          "If the change did not move after all, put it back in the round's commit, rewrite "
                          "the entry to say what you fixed or why the finding does not hold, then run the "
                          "check again.\n"
                          f"The check is: {shlex.join(['python3', *sys.argv])}") from None


def moved_pull_requests(answers):
    """{finding number: the pull request an entry says its change moved to}, for the entries that say so."""
    moved = {}
    for index, answer in answers.items():
        match = MOVED_TO_PULL_REQUEST_PATTERN.match(answer)
        if match:
            moved[index] = match.group(1).lstrip("#")
    return moved


def patch_by_file(patch):
    """Split a unified diff, as gh pr diff prints it, into one patch per file."""
    pieces = re.split(r"(?m)^(?=diff --git )", patch)
    return [piece for piece in pieces if piece.startswith("diff --git ")]


def files_whose_moved_change_is_still_here(named, commit):
    """Files of pull request named whose whole change, reversed, applies cleanly to commit's tree."""
    patch = gh(["pr", "diff", named])
    still_here = []
    with tempfile.TemporaryDirectory() as scratch:
        # A scratch index holding commit's tree, so the check reads that tree and not the worktree's index.
        environment = dict(os.environ, GIT_INDEX_FILE=str(Path(scratch) / "index"))
        git(["read-tree", commit], environment=environment)
        patch_file = Path(scratch) / "file.patch"
        for piece in patch_by_file(patch):
            patch_file.write_text(piece)
            check = ["apply", "--cached", "--reverse", "--check", str(patch_file)]
            try:
                completed = subprocess.run(["git", *check], capture_output=True, text=True,
                                           stdin=subprocess.DEVNULL, env=environment,
                                           timeout=git_output.GIT_TIMEOUT_SECONDS)
            except (subprocess.TimeoutExpired, OSError) as error:
                raise StepFailed(f"git {' '.join(check)} did not run: {error}") from None
            if completed.returncode not in (0, 1):
                raise StepFailed(f"git {' '.join(check)} exited {completed.returncode} on pull request "
                                 f"{named}'s patch: {completed.stderr.strip()}")
            if completed.returncode == 0:  # pragma: no mutate, returncode is 0 or 1 here, so `<=` matches only 0 as `==` does
                still_here.append(piece.splitlines()[0].removeprefix("diff --git "))
    return still_here


def refuse_moved_change_still_here(answers, commit, path, merge_lane):
    """A change moved to its own pull request must be undone on this branch, or it lands twice."""
    for index, named in moved_pull_requests(answers).items():
        still_here = files_whose_moved_change_is_still_here(named, commit)
        if still_here:
            raise Refused(f"The answers file {path} says in entry {index} that the finding's change moved to "
                          f"pull request {named}, but {commit[:12]} still holds that pull request's change to "
                          f"{', '.join(still_here)}, so the change would land twice.\n"
                          "If the round's commit is not pushed, undo the moved change in it, amend it with "
                          "git commit --amend, and run the check again.\n"
                          f"If it is pushed, tell {merge_lane} with SendMessage which files still hold the "
                          "moved change; do not force-push.")


def commits_since(frozen_head, commit):
    """The round's own commits after frozen_head up to commit, oldest first, as (sha, [parents])."""
    if not is_ancestor(frozen_head, commit):
        raise Refused(f"The checked commit {commit} does not have the frozen-head {frozen_head} in "
                      "its history, so the round rewrote or replaced the reviewed commits.\n"
                      "Put the fix in one commit on top of the frozen-head; never amend or rebase "
                      "a pushed head.")
    # --first-parent lists a merge as one commit with two parents, instead of listing every commit
    # the merge brings in.
    listing = git(["rev-list", "--reverse", "--first-parent", "--parents", f"{frozen_head}..{commit}"])
    return [(fields[0], fields[1:]) for fields in (line.split() for line in listing.splitlines())]


ROUND_SHAPE_RULE = ("A fix-round is, on top of the frozen-head, one non-merge commit; or a merge of origin/main, "
                    "alone or followed by one non-merge commit; either may be followed by one non-merge commit that "
                    "changes only nn-architecture-overview pages.")


def origin_main_merge_conflicted_names(frozen_head, main_side):
    """The clean merge's tree and [], or None and the names git merge-tree finds in conflict."""
    output = git(["merge-tree", "--write-tree", "--name-only", "-z", frozen_head, main_side],
                 accepted_exit_codes=(0, 1))
    conflicted = git_output.merge_tree_conflicted_names(output)
    return (None, conflicted) if conflicted else (output.split("\0", 1)[0], [])


def refuse_round_merge_other_than_merge_of_origin_main(frozen_head, merge, main_side, merge_lane):
    """A merge git can make by itself must be exactly that merge, since a change made in it would not show in a
    review of the fix commit; a merge whose parents conflict is the round's hand-merge."""
    if not is_ancestor(main_side, "origin/main"):
        raise Refused(f"The merge {merge[:12]} brings in {main_side[:12]}, which is not on origin/main. "
                      f"{ROUND_SHAPE_RULE}\n"
                      "If origin/main is out of date, run git fetch origin and check again.\n"
                      "If the merge is not pushed, make the round again on the frozen-head "
                      f"{frozen_head[:12]}, merging origin/main itself or nothing.\n"
                      f"If it is pushed, tell {merge_lane} with SendMessage; do not force-push.")
    clean_tree, conflicted = origin_main_merge_conflicted_names(frozen_head, main_side)
    if conflicted:
        return
    if git(["rev-parse", f"{merge}^{{tree}}"]).strip() != clean_tree:
        raise Refused(f"The merge {merge[:12]} differs from the merge git makes of the frozen-head "
                      f"{frozen_head[:12]} and origin/main's {main_side[:12]}, so it holds changes of its own, "
                      f"which a review of the round's fix commit would not show. {ROUND_SHAPE_RULE}\n"
                      f"If it is not pushed, save every change of the round with git diff {clean_tree} HEAD > "
                      f"<a file outside this worktree>, run git reset --hard {frozen_head} and git merge "
                      f"--no-edit {main_side}, apply the saved changes with git apply <that file>, and commit "
                      "them as the one commit after the merge.\n"
                      f"If it is pushed, tell {merge_lane} with SendMessage; do not force-push.")


def commit_changes_only_architecture_overviews(commit):
    changed = git_output.nul_separated_fields(git(["diff", "-z", "--name-only", "--no-renames", f"{commit}^", commit]))
    return bool(changed) and all(
        review_plan.overview_claim_check.nn_architecture_overview_described_system_name_from_page_path(path)
        for path in changed)


def fix_commit_range(frozen_head, commits, merge_lane):
    """Check the shape of the round; return (base, the round's last commit) for its file list, or None."""
    if not commits:
        return None
    if len(commits) == 1 and commits[0][1] == [frozen_head]:
        return frozen_head, commits[0][0]
    # An overview in a pull request that changes the code it describes names a commit earlier than the overview
    # edit, which the round's own fix commit can only be when the edit is a commit of its own.
    overview = None
    core = commits
    if (len(commits) >= 2 and commits[-1][1] == [commits[-2][0]]
            and commit_changes_only_architecture_overviews(commits[-1][0])):
        overview, core = commits[-1][0], commits[:-1]
    if len(core) == 1 and core[0][1] == [frozen_head]:
        return frozen_head, overview or core[0][0]
    merge, merge_parents = core[0]
    if (len(merge_parents) == 2 and merge_parents[0] == frozen_head and len(core) <= 2
            and all(len(parents) == 1 for _, parents in core[1:])):
        refuse_round_merge_other_than_merge_of_origin_main(frozen_head, merge, merge_parents[1], merge_lane)
        last = overview or (core[1][0] if len(core) == 2 else None)
        return (merge, last) if last else None
    described = ", ".join(f"{sha[:12]} ({len(parents)} parent{'' if len(parents) == 1 else 's'})"
                          for sha, parents in commits)
    raise Refused(f"The round has {len(commits)} commits after the frozen-head {frozen_head[:12]}: "
                  f"{described}. {ROUND_SHAPE_RULE}\n"
                  "If the commits are not pushed, squash them into one commit on top of the frozen-head, or "
                  "on top of the round's merge of origin/main when it has one. If an overview must name that "
                  "commit, run this check again once it is squashed, and do what it prints.\n"
                  f"If they are pushed, tell {merge_lane} with SendMessage; do not force-push.")


def files_added_since(frozen_head, commit):
    """Files commit's tree holds that frozen_head's tree does not, whichever commit of the round added them."""
    # --no-renames, so that an answers file renamed from a file the frozen-head holds still counts as added.
    listing = git(["diff", "-z", "--name-only", "--no-renames", "--diff-filter=A", frozen_head, commit])
    return git_output.nul_separated_fields(listing)


def refuse_committed_answers_file(frozen_head, commit, merge_lane):
    committed = [path for path in files_added_since(frozen_head, commit)
                 if ANSWERS_FILE_NAME_PATTERN.fullmatch(Path(path).name)]
    if committed:
        raise Refused(f"The round does not pass: its commits after the frozen-head {frozen_head[:12]} "
                      f"add these answers files: {', '.join(committed)}. An answers file must never "
                      "reach the pull request.\n"
                      "If the round's commit is not pushed, run git rm --cached on each answers file "
                      "named above, then git commit --amend --no-edit, and check again.\n"
                      f"If the round's commit is pushed, tell {merge_lane} with SendMessage which "
                      "answers files the pushed commit holds; do not force-push.")


def unnamed_files(base, fix_commit, findings):
    if base is None:
        return []
    changed = git_output.nul_separated_fields(git(["diff", "-z", "--name-only", base, fix_commit]))
    named_text = "\n".join(f"{finding.get('path')}\n{finding.get('body') or ''}" for finding in findings)
    # A finding names a file by its path or by its file name alone, and a path holds its file name.
    return [path for path in changed if Path(path).name not in named_text]


def file_exists_at(commit, path):
    return subprocess.run(["git", "cat-file", "-e", f"{commit}:{path}"], capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=git_output.GIT_TIMEOUT_SECONDS).returncode == 0


def failing_suites_in_scratch_worktree(commit, command_for_checkout, merge_lane):
    """Run the suite runner command_for_checkout(checkout) names in a scratch worktree of commit, passing
    its output through as it arrives; return each suite it reports failing, once, in its order."""
    failing = []
    unfinished = []

    def line_received(line):
        sys.stdout.write(line)
        sys.stdout.flush()
        if line.startswith(test_suite_runner.FAILED_SUITE_LINE_PREFIX):
            suite = line[len(test_suite_runner.FAILED_SUITE_LINE_PREFIX):].split(" ", 1)[0].strip()
            if suite not in failing:
                failing.append(suite)
        elif line.startswith((test_suite_runner.NOT_RUN_SUITE_LINE_PREFIX,
                              *test_suite_runner.TEST_RUNNER_WHOLE_RUN_NOT_RUN_TO_THE_END_LINE_PREFIXES_FILE_PATH_AND_BARE_NAME_FORMS)):
            unfinished.append(line.strip())

    with tempfile.TemporaryDirectory(prefix="fix-round-check-suites-") as scratch:
        checkout = Path(scratch) / "checkout"
        git(["worktree", "add", "--quiet", "--detach", str(checkout), commit])
        try:
            command = command_for_checkout(checkout)
            print(f"Running the nn-test-suites in a scratch worktree of {commit[:12]}: {shlex.join(command)}",
                  flush=True)
            status = ready_command.run_passing_on_each_output_line(command, checkout, line_received)
        finally:
            git(["worktree", "remove", "--force", str(checkout)])
    # The runner exits 1 when a suite failed even if others never ran, so a failure the
    # frozen-head shares must not let an unfinished run through.
    if unfinished:
        raise StepFailed(f"the suite runner, {shlex.join(command)}, run on {commit[:12]}, did not judge every "
                         "suite: it printed\n" + "".join(f"  {line}\n" for line in unfinished)
                         + "Its output is above. Nothing was pushed.\n"
                         "Run this --check again once, not the suite runner by itself.\n"
                         "If the runner again prints a line opening 'NOT RUN' or "
                         + " or ".join(f"'{prefix}'" for prefix in test_suite_runner.TEST_RUNNER_WHOLE_RUN_NOT_RUN_TO_THE_END_LINE_PREFIXES_FILE_PATH_AND_BARE_NAME_FORMS)
                         + f", tell {merge_lane} with SendMessage, quoting each such line, and do "
                         "not push.")
    if status == test_suite_runner.EXIT_ALL_PASSED or (status == test_suite_runner.EXIT_SOME_FAILED and failing):
        return failing
    raise StepFailed(f"the suite runner, {shlex.join(command)}, run on {commit[:12]}, ended with "
                     f"{test_suite_runner.describe_exit(status)} and named no failing suite, so it stopped "
                     "before judging every suite; its output is above. Nothing was pushed.\n"
                     f"Run the check again once. If the runner stops the same way, tell {merge_lane} with "
                     "SendMessage what it printed, and do not push.")


def suites_the_round_broke_and_suites_failing_at_frozen_head_too(frozen_head, commit, merge_base, merge_lane):
    """Run the suites at commit, and those that fail there at frozen_head too; return
    (failing at commit only, failing at both)."""
    at_commit = failing_suites_in_scratch_worktree(
        commit, lambda checkout: [*ready_command.selective_test_run_command(checkout, merge_base),
                                 *ready_command.TEST_RUNNER_MACHINE_LOCK_WAIT_ARGUMENTS], merge_lane)
    at_frozen_head = [suite for suite in at_commit if file_exists_at(frozen_head, suite)]
    if at_frozen_head:
        failing_there = failing_suites_in_scratch_worktree(frozen_head, lambda checkout: [
            "python3", str(checkout / "scripts" / "run-all-test-suites.py"),
            "--leave-recorded-inputs-and-failure-history-unchanged",
            *ready_command.TEST_RUNNER_MACHINE_LOCK_WAIT_ARGUMENTS,
            "--only-suites-named", *at_frozen_head], merge_lane)
        at_frozen_head = [suite for suite in at_frozen_head if suite in failing_there]
    return [suite for suite in at_commit if suite not in at_frozen_head], at_frozen_head


def suites_failing_at_frozen_head_too_record_path():
    return Path(git(["rev-parse", "--absolute-git-dir"]).strip()) / PULL_REQUEST_FIX_ROUND_CHECK_TEST_SUITES_ALSO_FAILING_AT_FROZEN_HEAD_RECORD_FILE_NAME


def suites_failing_at_frozen_head_too_recorded_for(commit):
    path = suites_failing_at_frozen_head_too_record_path()
    if not path.exists():
        return []
    record = json.loads(path.read_text())
    return record["suites"] if record["commit"] == commit else []


def refuse_fix_round_commit_whose_architecture_overviews_the_review_plan_would_refuse(number, commit, merge_base,
                                                                                    report_directory):
    """Runs pull-request-review-plan.py's nn-architecture-overview checks on the round's last commit, before the
    push, since a refusal there after the push costs a second push under review."""
    repository = Path(worktree_root())
    try:
        changed_files = [{"status": status, "path": path} for status, path in
                         review_plan.changed_file_statuses_and_paths(repository, merge_base, commit)]
        problems = review_plan.architecture_overview_checked_against_commit_problems(repository, commit, changed_files)
        shortfalls = [] if problems else review_plan.architecture_overview_claim_check_shortfalls(
            repository, commit, changed_files, report_directory)
    except review_plan.ReviewPlanRefusal as refusal:
        raise StepFailed(f"scripts/pull-request-review-plan.py's nn-architecture-overview check could not read the "
                         f"round's commit {commit[:12]}: {refusal}") from None
    claim_check = "python3 nn-systems/skills/overview-write/overview-write-architecture-overview-claim-check-by-fresh-agent.py"
    if problems:
        paths = [problem["path"] for problem in problems]
        raise Refused("\n".join([
            f"The round does not pass, and nothing may be pushed yet: pull request {number} changes "
            f"{len(problems)} nn-architecture-overview(s) whose **Checked against:** commit does not hold the code "
            f"the overview describes at the round's commit {commit[:12]}. scripts/pull-request-review-plan.py "
            "refuses to plan a review of such a head, so pushing it would cost a second push under review.",
            *review_plan.architecture_overview_checked_against_commit_refusal_message_lines_one_per_overview(commit, problems),
            "Do these steps in this topic-worktree on ned-box, where the claim check's reports are kept:",
            "  1. Keep every change to the code an overview describes in the round's fix commit, the one commit "
            "on top of the frozen-head; if the round already has an overview commit on top of it, first run "
            "git reset --mixed HEAD~1, which keeps the overview edit uncommitted.",
            "  2. Make one more commit, on top of the fix commit, that changes only the overview(s) listed: set each "
            "one's **Checked against:** line to name the fix commit's full id, as the section \"Keeping an overview "
            "true\" of docs/nedsnodes-wiki/nedsnodes-how-to-write-an-architecture-overview.md says. An overview "
            "cannot name the commit it is in, so this is the one second commit a round may have; it holds only "
            "nn-architecture-overview pages.",
            *(f"  3. Run the claim check: {claim_check} --overview {shlex.quote(path)}" for path in paths),
            "  4. Do what the claim check prints. Put each fix to an overview into the overview commit with git add "
            "<path> and git commit --amend, never the answers file, and run the claim check again until its report "
            "shows no must-fix claim remains.",
            "  5. Run this check again. Push only when it passes, so that the round is pushed once."]))
    if shortfalls:
        raise Refused("\n".join([
            f"The round does not pass, and nothing may be pushed yet: for each nn-architecture-overview pull request "
            f"{number} changes that is listed below, no claim-check report on the overview's text at the round's "
            f"commit {commit[:12]} shows that no must-fix claim remains. scripts/pull-request-review-plan.py refuses "
            "to plan a review of such a head, so pushing it would cost a second push under review.",
            *review_plan.architecture_overview_claim_check_refusal_message_lines_one_per_overview(shortfalls, report_directory),
            "In this topic-worktree on ned-box, where the claim check's reports are kept, for each overview listed:",
            *(f"  Run: {claim_check} --overview {shlex.quote(shortfall['path'])}" for shortfall in shortfalls),
            "Do what it prints. Put each fix to an overview into the round's overview commit with git add <path> and "
            "git commit --amend, never the answers file, and run the claim check again until its report shows no "
            "must-fix claim remains; then run this check again."]))


def refuse_new_shared_names_the_dispatching_agent_has_not_checked(number, frozen_head, commit):
    try:
        names = new_shared_names_lister.new_shared_names_in_files_changed_since(Path.cwd(), frozen_head, commit)
    except new_shared_names_lister.GitFailure as failure:
        raise StepFailed(f"the new shared names the round's commit adds could not be listed: {failure}") from None
    if names:
        raise Refused(new_shared_names_lister.unchecked_new_shared_names_refusal_text(
            names, "The check stopped before the nn-test-suites, and nothing may be pushed yet",
            "Make every rename in the round's one commit: stage each changed file with git add <path>, never the "
            "answers file, and run git commit --amend.",
            "the same check command again, with "
            f"{new_shared_names_lister.CONFIRM_DISPATCHING_AGENT_CHECKED_NEW_SHARED_NAMES_COMMAND_LINE_FLAG} added"))


def refuse_outside_topic_worktree(number, reviewer_login, branch):
    """The round's commit and answers file are in the topic-worktree, so --check runs nowhere else."""
    here = git(["branch", "--show-current"]).strip()
    if here == branch:
        return
    worktree = topic_worktree_of_branch(branch)
    where = ("Run it there:\n"
             f"cd {shlex.quote(str(worktree))} && {program_command(number, reviewer_login, '--check')}"
             if worktree else
             f"No worktree of this clone has {branch} checked out: run this command, which makes one and prints the "
             f"fix-round brief:\n{program_command(number, reviewer_login)}")
    raise Refused(f"--check runs only in pull request {number}'s topic-worktree, the worktree that has its branch "
                  f"{branch} checked out, but this worktree, {worktree_root()}, is on "
                  f"{here or 'a detached HEAD'}.\n" + where)


def refuse_answers_written_before_review(answers_path, review_submitted_at, review_link, merge_lane):
    """An answers file older than the round's latest changes-requested review answers an earlier round; read_answers
    has read the file already."""
    if not review_submitted_at:
        return
    if os.stat(answers_path).st_mtime < review_submitted_timestamp(review_submitted_at):
        raise Refused(f"The answers file {answers_path} was last written before {merge_lane} submitted the "
                      f"review that opened this round ({review_link}), so it answers an earlier round.\n"
                      "Write this round's answers into it, one entry per finding of this round's brief, and "
                      "run the check again.")


def origin_branch_head(url, branch, merge_lane):
    """The commit origin's branch points at now; GitHub's headRefOid can lag a push by seconds."""
    ref = f"refs/heads/{branch}"
    for line in git(["ls-remote", "origin", ref]).splitlines():
        commit, _, name = line.partition("\t")
        if name == ref:
            return commit
    raise StepFailed(f"git ls-remote origin {ref} found no branch {branch} on origin, though pull request {url} "
                     "names it as its head branch, so the round's commit is not on origin, and whether the pull "
                     "request still takes pushes to that branch is in doubt.\n"
                     "Do not push.\n"
                     f"Send {merge_lane} this message with Claude Code's SendMessage tool: \"The fix-round check of "
                     f"{url} found no branch {branch} on origin, so the round's commit is not pushed.\" The round "
                     f"stops there, and {merge_lane}'s answer says how it goes on.")


def check_round(number, reviewer_login, answers_path, commit_name,
                confirm_dispatching_agent_checked_new_shared_names,
                overview_claim_check_report_directory):
    (url, _github_head, branch, review_link, frozen_head, blocking, nits,
     _fix_round_number, unrecorded_review_ids, review_submitted_at, _round_review_id,
     _frozen_head_review_ids, merge_lane) = round_facts(number, reviewer_login)
    findings = blocking + nits
    answers_path = answers_path or default_answers_path(number)
    refuse_outside_topic_worktree(number, reviewer_login, branch)
    answers = read_answers(answers_path, len(blocking), len(nits))
    refuse_answers_written_before_review(answers_path, review_submitted_at, review_link, merge_lane)
    refuse_moved_to_missing_pull_request(answers, answers_path)
    commit = git(["rev-parse", "--verify", f"{commit_name}^{{commit}}"]).strip()
    refuse_moved_change_still_here(answers, commit, answers_path, merge_lane)
    git(["cat-file", "-e", f"{frozen_head}^{{commit}}"])
    commits = commits_since(frozen_head, commit)
    fix_range = fix_commit_range(frozen_head, commits, merge_lane)
    merge = commits[0] if commits and len(commits[0][1]) == 2 else None
    refuse_committed_answers_file(frozen_head, commit, merge_lane)
    leftovers = unnamed_files(*(fix_range or (None, None)), findings)
    lines = [f"PASS: the fix-round on {url} keeps to its rules; {len(findings)} findings answered."]
    if leftovers:
        lines += ["Files the fix commit changes that no blocking finding or nit names; say in the message "
                  "why each belongs in this round, or take it out:"]
        lines += [f"  {path}" for path in leftovers]
    head = origin_branch_head(url, branch, merge_lane)
    if head not in (commit, frozen_head):
        raise Refused(f"origin's branch {branch} of {url} is at {head}, which is neither the checked commit "
                      f"{commit} nor the frozen-head {frozen_head}.\n"
                      "Check --commit names what you pushed; if someone else pushed, tell "
                      f"{merge_lane} with SendMessage.")
    if head == frozen_head and commit != frozen_head:
        if not confirm_dispatching_agent_checked_new_shared_names:
            refuse_new_shared_names_the_dispatching_agent_has_not_checked(number, frozen_head, commit)
        merge_base = git(["merge-base", "refs/remotes/origin/main", commit]).strip()
        refuse_fix_round_commit_whose_architecture_overviews_the_review_plan_would_refuse(
            number, commit, merge_base, overview_claim_check_report_directory
            or review_plan.overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_REPORT_DIRECTORY)
        broken, failing_at_frozen_head_too = suites_the_round_broke_and_suites_failing_at_frozen_head_too(
            frozen_head, commit, merge_base, merge_lane)
        if broken:
            too = (f" These fail at the frozen-head too, so they are not the round's doing: "
                   f"{', '.join(failing_at_frozen_head_too)}." if failing_at_frozen_head_too else "")
            raise Refused(f"The round does not pass: these nn-test-suites fail at the round's commit {commit[:12]} "
                          f"and not at the frozen-head {frozen_head[:12]}, so the round's change broke them: "
                          f"{', '.join(broken)}. Each one's log is named in the runner's output above.{too}\n"
                          "Fix the cause of each failure in the round's one non-merge fix commit, which is not "
                          "pushed yet: amend it with git commit --amend, or, when the round is a merge of "
                          "origin/main alone, make that commit on top of the merge; then run the check again. If "
                          "the round also has an nn-architecture-overview commit on top of the fix commit, first "
                          "run git reset --mixed HEAD~1, and after the amend make that overview commit again as "
                          "the check prints.\n"
                          "If a suite named here fails for a cause outside the round's change, such as a test "
                          "case that fails only now and then, run the check again once; if that suite fails "
                          f"again, tell {merge_lane} with SendMessage the suite and its log, and do not push.")
        suites_failing_at_frozen_head_too_record_path().write_text(
            json.dumps({"commit": commit, "suites": failing_at_frozen_head_too}))
        if failing_at_frozen_head_too:
            lines += ["These nn-test-suites fail at the round's commit and at the frozen-head too, so not "
                      f"because of this round; the message for {merge_lane} will name them: "
                      + ", ".join(failing_at_frozen_head_too)]
        lines += [f"Not pushed yet. Push once, with git push origin {commit}:{shlex.quote(branch)}, then run this "
                  f"same command again to get the message for {merge_lane}."]
        print("\n".join(lines))
        return
    if merge:
        how = ("whose conflicts with main were resolved by hand, so its resolution is for review"
               if origin_main_merge_conflicted_names(frozen_head, merge[1][1])[1]
               else "that git makes without a conflict, as --check confirmed")
        pushed = (f"New head {commit}: on top of the frozen-head {frozen_head}, a merge {merge[0]} of origin/main's "
                  f"{merge[1][1]} {how}"
                  + {1: ", and no other commit.", 2: f", then one fix commit {commit}."}.get(
                      len(commits), f", then one fix commit and one nn-architecture-overview commit, ending in {commit}."))
    elif commit != frozen_head:
        pushed = (f"New head {commit}, the round's {len(commits)} commit{'' if len(commits) == 1 else 's'} "
                  f"on top of the frozen-head {frozen_head}.")
    else:
        pushed = f"Nothing pushed; the head stays the frozen-head {frozen_head}."
    message = [f"Fix-round on pull request {url}, answering the round's reviews "
               f"{review_link}. {pushed}"]
    message += [f"{index}. {finding_place(findings[index - 1])}{' (nit)' if index > len(blocking) else ''}: "
                f"{answers[index]}" for index in answers]
    if leftovers:
        message += ["Files the fix commit changes that no blocking finding or nit names: "
                    + ", ".join(leftovers) + ". Why each belongs: <fill in>"]
    recorded_suites = suites_failing_at_frozen_head_too_recorded_for(commit) if commit != frozen_head else []
    if recorded_suites:
        message += ["nn-test-suites that fail at the frozen-head too, so not because of this round: "
                    + ", ".join(recorded_suites) + "."]
    if commit == frozen_head and unrecorded_review_ids:
        gh(["api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "-f", "body=" + ROUND_RECORD_FORMAT.format(
            frozen_head=frozen_head, review_ids=" ".join(map(str, unrecorded_review_ids)),
            program=f"scripts/{Path(PROGRAM).name}")])
    lines += ["", f"Send {merge_lane} this message with SendMessage:", "", *message]
    print("\n".join(lines))


def worktree_root():
    return Path(git(["rev-parse", "--show-toplevel"]).strip())


def move_state_path():
    return Path(git(["rev-parse", "--absolute-git-dir"]).strip()) / MOVE_STATE_FILE_NAME


def current_branch():
    branch = git(["branch", "--show-current"]).strip()
    if not branch:
        raise Refused("HEAD is detached, so there is no branch to move a change from or back to.\n"
                      "Switch to the pull request's branch, and run this again.")
    return branch


def push_time_limit_seconds():
    """The pre-push hook's own time budgets, as scripts/ghi-issue-write.py sizes its pushes."""
    # Loaded here, not at import, so that only a move's push pays for loading that program and its hooks.
    spec = importlib.util.spec_from_file_location("ghi_issue_write", Path(__file__).resolve().parent / "ghi-issue-write.py")
    ghi_issue_write = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ghi_issue_write)
    return ghi_issue_write.push_time_limit_seconds(os.environ)


def local_branch_exists(branch):
    return bool(git(["branch", "--list", branch]).strip())


def move_start(number, reviewer_login, new_branch, whole_file_paths):
    (_url, _head, pull_request_branch, _review_link, frozen_head, _findings, _nits,
     _fix_round_number, _unrecorded_review_ids, _review_submitted_at, _round_review_id,
     _frozen_head_review_ids, _merge_lane) = round_facts(number, reviewer_login)
    state_path = move_state_path()
    if state_path.exists():
        state = json.loads(state_path.read_text())
        raise Refused(f"A move to {state['new_branch']} is already under way in this worktree.\n"
                      "Finish it with this command before you start another:\n"
                      f"{program_command(number, reviewer_login, '--move-change-to-own-pull-request-finish')} "
                      "--title <title> --body-file <description file>")
    if current_branch() != pull_request_branch:
        raise Refused(f"--move-change-to-own-pull-request-cut-new-topic-branch runs on the pull request's branch {pull_request_branch}, but this worktree is on "
                      f"{current_branch()}.\n"
                      f"Switch to {pull_request_branch} and run this again.")
    if git(["rev-parse", "HEAD"]).strip() == frozen_head:
        raise Refused("The round has no commit on top of the frozen-head yet, so nothing has undone the change "
                      "this branch is to lose.\n"
                      "Make step 4's one commit first, undoing the moved change in it, then run this again.")
    if local_branch_exists(new_branch):
        raise Refused(f"A local branch {new_branch} already exists.\n"
                      "Name a new topic branch that does not exist yet, and run this again.")
    missing = [path for path in whole_file_paths if not file_exists_at(frozen_head, path)]
    if missing:
        raise Refused(f"The frozen-head {frozen_head[:12]} has no file {', '.join(missing)}.\n"
                      "Name each path as the frozen-head holds it, relative to the worktree's root, and run this again.")
    root = worktree_root()
    answers_name = ANSWERS_FILE_NAME_FORMAT.format(number=number)
    changed = [entry for entry in git_output.nul_separated_fields(
                   git(["status", "--porcelain", "-z", "--untracked-files=all"]))
               if entry[3:] != answers_name]
    if changed:
        raise Refused(f"This worktree has changes outside the round's commit: {', '.join(changed)}.\n"
                      "Put each one in the round's commit, or remove it, and run this again; the new topic "
                      "branch must start with nothing but the moved change.")
    answers = root / answers_name
    set_aside = state_path.parent / ANSWERS_SET_ASIDE_DIRECTORY_NAME / answers_name
    git(["switch", "-q", "--no-overwrite-ignore", "-c", new_branch, "origin/main"])
    if whole_file_paths:
        git(["checkout", frozen_head, "--", *whole_file_paths])
    state_path.write_text(json.dumps({"new_branch": new_branch, "return_branch": pull_request_branch,
                                      "answers": str(answers), "set_aside": str(set_aside)}))
    if answers.exists():
        set_aside.parent.mkdir(exist_ok=True)
        shutil.move(answers, set_aside)
    print(f"On {new_branch}, cut from origin/main, with {len(whole_file_paths)} whole file(s) copied from the "
          f"frozen-head {frozen_head[:12]}.\n"
          "Make by hand the moved part of each file that is only partly moved, and leave it uncommitted: the "
          "finish step runs the tests and commits it. Write the new pull request's description in a file outside "
          "this worktree, then run:\n"
          f"{program_command(number, reviewer_login, '--move-change-to-own-pull-request-finish')} --title <title> "
          "--body-file <description file>")


def move_finish(number, reviewer_login, title, body_file):
    state_path = move_state_path()
    if not state_path.exists():
        raise Refused("No move is under way in this worktree.\n"
                      "Start one with this command:\n"
                      f"{program_command(number, reviewer_login, '--move-change-to-own-pull-request-cut-new-topic-branch')} "
                      "<new topic branch> [<path> ...]")
    state = json.loads(state_path.read_text())
    new_branch, return_branch = state["new_branch"], state["return_branch"]
    answers, set_aside = Path(state["answers"]), Path(state["set_aside"])
    if current_branch() != new_branch:
        raise Refused(f"--move-change-to-own-pull-request-finish runs on {new_branch}, which "
                      "--move-change-to-own-pull-request-cut-new-topic-branch made, but this worktree is on "
                      f"{current_branch()}.\n"
                      f"Switch to {new_branch} and run this again.")
    root = worktree_root()
    if Path(body_file).resolve().is_relative_to(root):
        raise Refused(f"The description file {body_file} is inside this worktree, so the commit would carry it.\n"
                      "Move it outside the worktree and run this again.")
    if answers.exists():
        raise Refused(f"An answers file {answers} is in this worktree, so the commit would carry it to "
                      f"{new_branch}.\n"
                      f"Move it to {set_aside} and run this again; it comes back when the move ends.")
    if git(["rev-list", "--count", "origin/main..HEAD"]).strip() != "0":  # pragma: no mutate, a count has no leading zero, so `>` matches every count but "0" as `!=` does, and so does `is not`, as CPython keeps one "0" string
        head = git(["rev-parse", "HEAD"]).strip()
        base = git(["merge-base", "HEAD", "origin/main"]).strip()
        raise Refused(f"{new_branch} already holds commit {head[:12]} beside origin/main, and this step must make "
                      "the moved change's only commit itself, after its test run.\n"
                      "If an earlier run of this step made the commit and then failed, do by hand the steps still "
                      "to do that its message listed, instead of running it again.\n"
                      f"Otherwise undo the commit, keeping its changes staged, with git reset --soft {base}, then "
                      "run this again: it runs the tests and commits the moved change.")
    git(["add", "-A"])
    if not git(["diff", "--cached", "--name-only"]).strip():
        raise Refused(f"{new_branch} holds no change beside origin/main, so there is nothing to move.\n"
                      "Bring the moved change onto it, by hand or by naming whole files to "
                      "--move-change-to-own-pull-request-cut-new-topic-branch, and run this again.")
    # The guard above leaves HEAD an ancestor of origin/main, so HEAD is the merge base.
    test_command = ready_command.selective_test_run_command(root, git(["rev-parse", "HEAD"]).strip())
    tests = subprocess.run(test_command, cwd=root, stdin=subprocess.DEVNULL)
    if tests.returncode:
        raise Refused(f"The test command exited {tests.returncode} on {new_branch}: {shlex.join(test_command)}\n"
                      f"Fix the moved change on {new_branch} and run this again; nothing is committed yet.")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as message:
        message.write(title + "\n\n" + Path(body_file).read_text())
    try:
        git(["commit", "-q", "-F", message.name])
    finally:
        os.unlink(message.name)
    commit = git(["rev-parse", "HEAD"]).strip()
    created = {}
    hook_output = []

    def push():
        # git() shows stderr only on failure, and the pre-push hook writes to stderr, with exit 0, on a
        # push it checked and on one it let through without a check alike.
        try:
            pushed = subprocess.run(["git", "push", "-q", "origin", new_branch], capture_output=True, text=True,
                                    stdin=subprocess.DEVNULL, timeout=push_time_limit_seconds())
        except subprocess.TimeoutExpired:
            raise StepFailed(f"git push origin {new_branch} ran past {push_time_limit_seconds()} seconds") from None
        if pushed.returncode:
            raise StepFailed(f"git push origin {new_branch} failed: {pushed.stderr.strip()}")
        hook_output.extend(line for line in pushed.stderr.splitlines() if line.strip())

    def open_pull_request():
        created["url"] = gh(["pr", "create", "--base", "main", "--head", new_branch, "--title", title,
                             "--body-file", body_file]).strip().splitlines()[-1]

    def restore_answers():
        if set_aside.exists():
            shutil.move(set_aside, answers)

    def delete_branch():
        git(["branch", "-D", new_branch])
        if local_branch_exists(new_branch):
            raise StepFailed(f"git branch -D {new_branch} left the branch in place")

    steps = [(f"push {new_branch} with git push origin {new_branch}", push),
             (f"open its pull request with gh pr create --base main --head {new_branch}, if gh pr list --head "
              f"{new_branch} shows none", open_pull_request),
             (f"git switch {return_branch}", lambda: git(["switch", "-q", return_branch])),
             (f"move {set_aside} back to {answers} if it is there", restore_answers),
             (f"git branch -D {new_branch}", delete_branch),
             (f"delete {state_path}", state_path.unlink)]
    def labelled_hook_output():
        if not hook_output:
            return ""
        return ("\n\nThe pre-push hook, scripts/git-client-side-hooks/pre-push, printed the lines below on stderr "
                "during the push. If they say a check did not run, as in \"was not checked\", \"goes ahead "
                "without\" or \"lets the push through without checking\", run the check they name, as they say. "
                "When the check that did not run is the one for mutation-testing worktrees or the one for open pull "
                "requests' head branches, there is nothing to run: this push came from the pull request's own "
                "worktree and pushed a new branch, so neither check would have refused it. Either way, tell the "
                "user, as those lines say:\n" + "\n".join(hook_output))

    for index, (_description, step) in enumerate(steps):
        try:
            step()
        except (StepFailed, OSError) as failure:
            done = "".join(f"; {description}" for description, _step in steps[:index])
            still_to_do = "; ".join(description for description, _step in steps[index:])
            raise StepFailed(f"{failure}. Nothing was rolled back. Done: the moved change is committed on {new_branch} as "
                             f"{commit[:12]}{done}. Still to do, in order: {still_to_do}. Do these by hand; running "
                             "the program again refuses, because the branch already holds the commit."
                             + labelled_hook_output()) from None
    url = created["url"]
    print(f"Moved to {url}; you are back on {return_branch}.\n"
          f"Answer each finding whose change you moved in the answers file, {answers}, with an entry that starts "
          f"with that finding's number, as every entry does: <n>. {MOVED_TO_PULL_REQUEST_PREFIX}{url}"
          + labelled_hook_output())


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print a pull request author's fix-round brief from merge-lane-2's blocking "
                    "findings, or with --check, check the round against it.")
    parser.add_argument("number", type=int, help="the pull request's number")
    parser.add_argument("--check", action="store_true",
                        help="check the round in this checkout instead of printing the brief")
    parser.add_argument("--abort-merge", action="store_true",
                        help="abort the merge under way in the pull request's topic-worktree, when both changes cannot "
                             "be made to work, and record it, so that the next run at that frozen-head prints the steps "
                             "for replacing the pull request")
    parser.add_argument("--answers",
                        help="with --check: the answers file, one \"<n>. \" entry per finding "
                             "(default: " + ANSWERS_FILE_NAME_FORMAT.format(number="<number>")
                             + " at the root of this worktree)")
    parser.add_argument("--commit", default="HEAD",
                        help="with --check: the round's last commit (default: HEAD)")
    parser.add_argument(new_shared_names_lister.CONFIRM_DISPATCHING_AGENT_CHECKED_NEW_SHARED_NAMES_COMMAND_LINE_FLAG, action="store_true",
                        help="with --check: the agent that dispatched the round has checked the shared names "
                             "the round's commit adds, and its renames are in that commit")
    parser.add_argument("--overview-write-architecture-overview-claim-check-report-directory", type=Path,
                        help="with --check: where the nn-architecture-overview claim-check reports are (default: "
                             f"{review_plan.overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_REPORT_DIRECTORY})")
    parser.add_argument("--reviewer-login", default=MERGE_LANE_2_REVIEWER_LOGIN,
                        help=f"merge-lane-2's GitHub account (default: {MERGE_LANE_2_REVIEWER_LOGIN})")
    parser.add_argument("--move-change-to-own-pull-request-cut-new-topic-branch", dest="move_start", nargs="+",
                        metavar=("NEW_TOPIC_BRANCH", "PATH"),
                        help="after the round's commit: cut NEW_TOPIC_BRANCH from origin/main and copy each "
                             "PATH, a file whose every change moves, whole from the frozen-head")
    parser.add_argument("--move-change-to-own-pull-request-finish", dest="move_finish", action="store_true",
                        help="test, commit, push and open the moved change's pull request, then switch back")
    parser.add_argument("--title", help="with --move-change-to-own-pull-request-finish: the new pull request's title")
    parser.add_argument("--body-file",
                        help="with --move-change-to-own-pull-request-finish: the new pull request's description file")
    arguments = parser.parse_args(argv)
    if arguments.move_finish and not (arguments.title and arguments.body_file):
        parser.error("--move-change-to-own-pull-request-finish needs --title and --body-file")
    try:
        if arguments.move_start:
            move_start(arguments.number, arguments.reviewer_login, arguments.move_start[0],
                       arguments.move_start[1:])
        elif arguments.move_finish:
            move_finish(arguments.number, arguments.reviewer_login, arguments.title, arguments.body_file)
        elif arguments.abort_merge:
            abort_merge(arguments.number, arguments.reviewer_login)
        elif arguments.check:
            # A stop by SIGTERM or SIGHUP still removes the scratch worktree.
            with ready_command.stop_signals.stop_signals_raise_system_exit_so_cleanup_runs():
                check_round(arguments.number, arguments.reviewer_login, arguments.answers,
                            arguments.commit,
                            arguments.confirm_dispatching_agent_checked_new_shared_names,
                            arguments.overview_write_architecture_overview_claim_check_report_directory)
        else:
            print_brief(arguments.number, arguments.reviewer_login)
    except Refused as refusal:
        print(f"REFUSED: {refusal}", file=sys.stderr)
        return 1
    except StepFailed as failure:
        print(f"FAILED: {failure}\n"
              "This program stopped at the step named above.\n"
              "If the failure above names a commit or ref this checkout does not have, run git "
              "fetch origin and run this again.\n"
              "If gh is not logged in, tell the user: only the user can log gh in.\n"
              "Otherwise, tell the user this whole message.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
