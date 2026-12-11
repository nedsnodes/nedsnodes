#!/usr/bin/env python3
"""Compute the review tier and facts the merge-lane puts in a pull request's review brief.

Rule 1: tiers follow content. Tests, Python changes limited to docstrings,
comments and tool-message-to-agent strings, and fenced code in a Markdown file
that a `#pull_request_review_plan_markdown_file_code_codex_review_tier_request <path>` line of the description names get
codex-review-and-head-tests-tier; the rest of a Markdown file is prose, because
the review scope has reviewers review code inside Markdown only on such a request.
A tool-message-to-agent string is one that tool_message_to_agent_string_nodes_in_source,
in nn-systems/general-tools/python_source_tool_message_to_agent_string_collector__common.py, finds;
any other string, such as a regular expression, a command's argument or a path,
carries behaviour, so a change to it is a behaviour change; so does any string in the value of
an assignment at module level, such as MODE's in MODE = "fast" with print(MODE), even when the
collector lists it for its cold-read-fast-read, because the program may also compare or look up
that value elsewhere.
Python behaviour changes and other code get claude-and-codex-review-and-head-tests-tier. Prose gets
no-reviewer-tier. Settings, Bash guards and registered hooks always get
claude-and-codex-review-and-head-tests-tier; all of .claude/guard-hooks/ does too,
including test files there. A pull request gets the strictest tier that any of
its changed files gets; from least to most strict, the tiers are
no-reviewer-tier, codex-review-and-head-tests-tier and
claude-and-codex-review-and-head-tests-tier.

Rule 2: a fix round is reviewed by its new commits alone, at the tier those
commits need, and the merge-lane, not this program, runs again on the new head
each check whose result made the earlier round request changes. The round
number is one more than the number of distinct heads reviewed before the
current head, so a review already posted on the current head does not start
another round. To it is added, for each pull request this one replaces, by its
description's #replaces lines followed through replacements of replacements as
scripts/pull_request_description_replaces_line_replaced_pull_request_chain_reader__common.py
reads them, the number of distinct heads reviewed on that pull request. A
#replaces line that reader cannot follow is refused. Only this pull request's own
earlier reviewed heads make a fix round, so a replacement with no reviews of its
own is reviewed whole even though its round number is above 1. The earlier reviewed head is the head of the most recently
submitted review on a head other than the current one.
A fix round is reviewed whole, at the pull request's tier, in three cases, and
the plan lists every case that holds, not only the first:
- The earlier reviewed head is not in the local repository. No delta is
  computed, and the plan prints "delta tier: not available".
- The delta holds a merge: a merge commit on the first-parent history from the
  earlier reviewed head to the current head, which counts as merging main.
- The history was rewritten: the earlier reviewed head is not an ancestor of
  the current head.
In the last two cases the plan still prints a delta tier, for information
only. It is computed only from files the pull request itself changes: those
changed from the base branch to the current head, and those changed from the
base branch to the earlier reviewed head, each measured from its merge base;
main's unrelated files should not decide it.

Rule 3: list changed tool-message-to-agent strings, with their context and old text.
nn-systems/general-tools/python_source_tool_message_to_agent_string_collector__common.py
decides which strings are tool-messages-to-agent and which files are tests. Tool-message-to-agent
strings are printed, written or raised strings; strings assigned to names
ending in _ADVICE, _INSTRUCTION, _LINE, _MESSAGE, _NOTICE, _REASON, _REFUSAL
or _TEMPLATE, or in one of those followed by S, such as _MESSAGES; string
values of a hook's tool-message-to-agent JSON output keys in a dict literal; a module
docstring printed through __doc__; and the strings a function returns when a
call of that function stands where one of these strings would, as
print(stopped_line(...)) does. Test files are those ending in
-test.py or under a tests directory, and are excluded: a test's copy of an
expected message is not handed to an agent. F-string
placeholders survive in the listing. Beside each listed string is its
cold-read-fast-read command, whose target file holds the string's new text as
the agent reads it, with each placeholder shown as <filled in: its source>, or as its value
when it names a module-level string constant, as the collector's
text_as_agent_reads_it_with_placeholder_stand_ins says; --json gives that text
as new_text_as_agent_reads_it_with_placeholder_stand_ins. The
target file is written as
nn-systems/general-tools/python-edit-changed-tool-message-to-agent-strings-check-reminder-hook.py
writes it: in the directory tool-message-to-agent-fast-read-targets under the
system temporary directory, named after the source file and a digest of the
text. A listed string whose cold-read-record the pull request's description names, and whose text matches that record's target file, gets the record's path instead of a cold-read-fast-read command; every other string keeps its command.
The description names a record by an absolute path that ends
/cold-read-records/<record name>, as in
nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/<record name>;
the program drops any text before the path's first slash and reads the path on
the machine it runs on, so a record kept on ned-box is used only when the
program runs on ned-box. A string's new text as the agent reads it, the text its
cold-read-fast-read target file would hold, matches when it equals the contents
of a file under the record's target/ directory once each run of whitespace in both is made one space and the ends
are stripped; a text that is only part of such a file does not match. A
record is used only when it holds its cold-read-fast-read report, because a
read that failed leaves target/ and no report. A named record that is not a
directory, holds no report or no target file, or cannot be read is listed in
the plan with the reason, and its strings keep their commands; such a record
does not change the exit code. A target that cannot be
written is marked in the plan, which leaves its message with no
cold-read-fast-read command, so the program exits 3 after printing the plan.
A string the collector's kind calls a prompt, text a program hands an agent as
its instructions, gets one of two labels; a printed message gets neither. The
cosmetic-change label, with cosmetic_change_needs_no_approval set in --json,
goes to a changed prompt whose old and new text, as the agent receives it, are
identical once whitespace at line ends is removed, each run of blank lines
becomes one, and blank lines at the start or end are dropped; for an f-string,
each field's source must also match exactly. A prompt that is an f-string on one
side only gets the needs-approval label, and so does one whose placeholders, the
f-string fields and non-literal operands of a + chain, differ in source or order:
a literal {path} that becomes a field is a change the agent receives. Every other prompt gets the
needs-approval label, with needs_user_approval set in --json, including an added
prompt and one the plan lists with no old text, such as a prompt moved into
another string.

Rule 4: a pull request that adds or changes an nn-architecture-overview, a
file at the path scripts/architecture_overview_path_template_and_checked_against_commit_reader__common.py
gives for a directory under nn-systems/ at the head, is refused, with exit 4
and no plan, until the newest claim-check report for the overview's text at
the head says every claim is supported, or that no must-fix claim remains.
nn-systems/skills/overview-write/overview-write-architecture-overview-claim-check-by-fresh-agent.py
writes the reports, keyed by the overview's blob, under
--overview-write-architecture-overview-claim-check-report-directory, the log-store's
overview-write-architecture-overview-claim-check-reports by default.

The code an overview describes is every path its Components section names in
backticks, whatever the path's extension, and every file under
nn-systems/<system>/ other than a .md file. Rule 4 also refuses such a pull
request in either of these cases:
  1. The commit the overview's **Checked against:** line names is on
     origin/main, and the pull request changes code the overview describes.
     Code that main changed after that commit is left to an overview refresh.
  2. That commit is not on origin/main, and one or more of these hold:
     - that commit is not an ancestor of the head commit;
     - a commit after that commit, up to the head commit, changes code the
       overview describes.
When Rule 4 refuses this way, the claim check read code other than the code at
the head commit. A merged pull request is not refused.

Merged pull requests use the merge commit's first parent as the diff base:
the current base branch already contains the head and would hide the change.
No rename detection is used: moving a program changes behaviour for callers,
so a rename is a deletion and an addition. Markdown anywhere is
no-reviewer-tier, unless the description names it for a review of its code,
because the review scope leaves it out otherwise.

The merged tree is the head merged into origin/main by git merge-tree. Its
merge_into_main_conflict_check_result says whether the head merges into main:
CONFLICT when git merge-tree exits 1 or GitHub's mergeable reports a conflict;
otherwise CLEAN when GitHub reports MERGEABLE, UNKNOWN when GitHub still
answers UNKNOWN after scripts/branch-conflict-check.py's github_mergeable has
read it again, and UNREADABLE when gh fails on one of those later reads or the
head or base branch changed between reads; a failure of the first read refuses
the whole plan.
GitHub decides the merge, and git merge-tree follows a rename that GitHub does
not, so a head git merges cleanly can still conflict on GitHub. GitHub's
mergeable is read in the call that reads the head, and read again only for an
open pull request in which git merge-tree finds no conflict; for a closed or
merged pull request GitHub is not read again. When git merge-tree cannot compute
the merged tree, the result is GitHub's alone. For a pull request whose base
branch is not main, GitHub's mergeable is about that branch, so the result is
git merge-tree's alone, and UNREADABLE when git merge-tree cannot compute it.

Reads the pull request, reviews, inline comments and live base tip through
four read-only gh calls, the pull request again while GitHub's mergeable
answers UNKNOWN, and each replaced pull request and its reviews through
two more. Reads commits, refs and diffs from the local repository,
the cold-read-records the description names, and, under rule 4, the
claim-check reports. For a reviewing merge-lane, it also runs the lane's list
program, as below.
Never fetches, pushes or writes refs. git merge-tree --write-tree may write
tree objects. Writes no file except the cold-read-fast-read target files, the
optional --brief-skeleton file, a reviewing merge-lane's review-under-way
record, as below, and, when markdown-it-py is missing, what
nn-systems/general-tools/markdown_commonmark_parser_with_tables__common.py
writes to install it: an install lock, a record of a failed attempt, and the
pinned packages. The program refuses, with exit 1 and no
plan, to write --brief-skeleton over an existing file, because a rerun must not
erase the checks the merge-lane wrote into it by hand.
Exit 0: success. Exit 1: refusal, including malformed arguments or unavailable
inputs, except a refusal for the pull request's content, which exits 4. Exit 2: program defect, with exception and traceback on stderr.
Exit 3: the plan is printed, but a listed message has neither a
cold-read-fast-read command nor a cold-read-record, so that a caller notices
the missing reads. Exit 4: refusal because the pull request itself must change:
an nn-architecture-overview's Rule 4 check, a requested Markdown path it does
not change, or a #replaces line that cannot be followed.

When GIT_AUTHOR_NAME, which the agent-seat launchers set, names merge-lane-1
or merge-lane-3, the merge-lanes that review, and --github-repository is
nedsnodes/nedsnodes, its default, the program
plans only the pull request that the NEXT: line of
`scripts/merge-lane-open-prs-watch-and-reviewer-assign.py
--merge-lane-pr-review-assignments-list-for <lane>` names, and refuses any
other with exit 1, so that the lane reviews in the order that program sets.
When that program fails, the plan is computed as without the check, and its
exit status and error output are printed. Once it has computed the plan of an
open pull request for such a lane, it records the review as the lane's review
under way, in the file that
scripts/merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common.py
names, and refuses with exit 1 when that record cannot be written.

--pull-request may be given more than once, as in --pull-request 5238
--pull-request 5309: each pull request's plan is computed and printed, in the
order given, under a line `==> --pull-request <number> <==`, the others still
run when one is refused or stops on a defect, and the exit code is the highest
any pull request gave. The line is printed with --json too, so standard output
is then not one JSON document. With one --pull-request there is no such line.
--brief-skeleton names one file, so it is refused with more than one
--pull-request, with no plan.

Usage:
  scripts/pull-request-review-plan.py --pull-request N [--pull-request N ...]
      [--repository DIR]
      [--github-repository OWNER/NAME] [--json] [--brief-skeleton PATH]
      [--overview-write-architecture-overview-claim-check-report-directory DIR]
"""

import argparse
import ast
import difflib
import functools
import html
import importlib.util
import json
import os
import posixpath
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.parse import quote

_git_output_spec = importlib.util.spec_from_file_location(
    "git_machine_readable_output_runner_and_parser__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git_machine_readable_output_runner_and_parser__common.py")
git_output = importlib.util.module_from_spec(_git_output_spec)
_git_output_spec.loader.exec_module(git_output)
_dispatcher_spec = importlib.util.spec_from_file_location(
    "bash_guard_hooks_dispatcher",
    Path(__file__).resolve().parents[1] / ".claude" / "guard-hooks" / "bash-guard-hooks-dispatcher.py")
bash_guard_hooks_dispatcher = importlib.util.module_from_spec(_dispatcher_spec)
_dispatcher_spec.loader.exec_module(bash_guard_hooks_dispatcher)
_git_redirecting_removal_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_variables_removal__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git_redirecting_environment_variables_removal__common.py")
git_redirecting_removal = importlib.util.module_from_spec(_git_redirecting_removal_spec)
_git_redirecting_removal_spec.loader.exec_module(git_redirecting_removal)

_tool_message_to_agent_string_collector_spec = importlib.util.spec_from_file_location(
    "python_source_tool_message_to_agent_string_collector__common",
    Path(__file__).resolve().parent.parent / "nn-systems" / "general-tools"
    / "python_source_tool_message_to_agent_string_collector__common.py")
_tool_message_to_agent_string_collector = importlib.util.module_from_spec(_tool_message_to_agent_string_collector_spec)
_tool_message_to_agent_string_collector_spec.loader.exec_module(_tool_message_to_agent_string_collector)
path_is_test_file = _tool_message_to_agent_string_collector.path_is_test_file
f_string_field_text = _tool_message_to_agent_string_collector.f_string_field_text
tool_message_to_agent_string_nodes_in_source = _tool_message_to_agent_string_collector.tool_message_to_agent_string_nodes_in_source
addition_chain_operands = _tool_message_to_agent_string_collector.addition_chain_operands
helper_printers_in_tree = _tool_message_to_agent_string_collector.helper_printers_in_tree
PRINTING_CALL_NAMES = _tool_message_to_agent_string_collector.PRINTING_CALL_NAMES
STR_METHODS_THAT_RETURN_THE_TEXT = _tool_message_to_agent_string_collector.STR_METHODS_THAT_RETURN_THE_TEXT
_message_reminder_hook_spec = importlib.util.spec_from_file_location(
    "python_edit_changed_tool_message_to_agent_strings_check_reminder_hook",
    Path(__file__).resolve().parent.parent / "nn-systems" / "general-tools"
    / "python-edit-changed-tool-message-to-agent-strings-check-reminder-hook.py")
_message_reminder_hook = importlib.util.module_from_spec(_message_reminder_hook_spec)
_message_reminder_hook_spec.loader.exec_module(_message_reminder_hook)
_many_inputs_spec = importlib.util.spec_from_file_location(
    "repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "repeatable_command_line_option_each_input_run_with_its_output_under_input_name_header_and_highest_exit_code__common.py")
many_inputs = importlib.util.module_from_spec(_many_inputs_spec)
_many_inputs_spec.loader.exec_module(many_inputs)
_replaces_reader_spec = importlib.util.spec_from_file_location(
    "pull_request_description_replaces_line_replaced_pull_request_chain_reader__common",
    Path(__file__).resolve().with_name("pull_request_description_replaces_line_replaced_pull_request_chain_reader__common.py"))
replaces_reader = importlib.util.module_from_spec(_replaces_reader_spec)
_replaces_reader_spec.loader.exec_module(replaces_reader)
_next_review_spec = importlib.util.spec_from_file_location(
    "merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common",
    Path(__file__).resolve().with_name(
        "merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common.py"))
next_review = importlib.util.module_from_spec(_next_review_spec)
_next_review_spec.loader.exec_module(next_review)
fast_read_target_written = _message_reminder_hook.fast_read_target_written
fast_read_target_file_name = _message_reminder_hook.fast_read_target_file_name
cold_read_fast_read_review_command_line_for_target_file = _message_reminder_hook.cold_read_fast_read_review_command_line_for_target_file
FAST_READ_COMMAND = _message_reminder_hook.FAST_READ_COMMAND
PLAN_PRINTED_WITH_MESSAGES_MISSING_FAST_READ_COMMAND_EXIT_STATUS = 3
PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS = 4
MERGE_LANE_OPEN_PRS_WATCH_AND_REVIEWER_ASSIGN_PROGRAM = Path(__file__).resolve().with_name("merge-lane-open-prs-watch-and-reviewer-assign.py")
# The list program may run this program for each pull request it skips, each within 300 s.
MERGE_LANE_OPEN_PRS_WATCH_AND_REVIEWER_ASSIGN_PROGRAM_TIMEOUT_SECONDS = 900
NEXT_LINE_CHECKED_GITHUB_REPOSITORY = "nedsnodes/nedsnodes"
_cold_read_record_names_spec = importlib.util.spec_from_file_location(
    "cold_read_record_names__common",
    Path(__file__).resolve().parent.parent / "nn-systems" / "cold-read" / "cold_read_record_names__common.py")
cold_read_record_names = importlib.util.module_from_spec(_cold_read_record_names_spec)
_cold_read_record_names_spec.loader.exec_module(cold_read_record_names)
_overview_claim_check_spec = importlib.util.spec_from_file_location(
    "overview_write_architecture_overview_claim_check_by_fresh_agent",
    Path(__file__).resolve().parent.parent / "nn-systems" / "skills" / "overview-write"
    / "overview-write-architecture-overview-claim-check-by-fresh-agent.py")
overview_claim_check = importlib.util.module_from_spec(_overview_claim_check_spec)
_overview_claim_check_spec.loader.exec_module(overview_claim_check)
_overview_path_reader_spec = importlib.util.spec_from_file_location(
    "architecture_overview_path_template_and_checked_against_commit_reader__common",
    Path(__file__).resolve().parent / "architecture_overview_path_template_and_checked_against_commit_reader__common.py")
overview_path_reader = importlib.util.module_from_spec(_overview_path_reader_spec)
_overview_path_reader_spec.loader.exec_module(overview_path_reader)
_branch_conflict_check_spec = importlib.util.spec_from_file_location(
    "branch_conflict_check", Path(__file__).resolve().with_name("branch-conflict-check.py"))
branch_conflict_check = importlib.util.module_from_spec(_branch_conflict_check_spec)
_branch_conflict_check_spec.loader.exec_module(branch_conflict_check)

REVIEW_TIER_ORDER = {"no-reviewer-tier": 0, "codex-review-and-head-tests-tier": 1, "claude-and-codex-review-and-head-tests-tier": 2}
GITHUB_PULL_REQUEST_FIELDS = "number,title,url,state,author,headRefOid,baseRefName,mergeCommit,body,mergeable"
GITHUB_MERGEABLE_TO_MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT = {"MERGEABLE": "CLEAN", "CONFLICTING": "CONFLICT", "UNKNOWN": "UNKNOWN"}
MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT_FIELD = "merge_into_main_conflict_check_result"
GIT_MERGE_TREE_FOUND_CONFLICT_FIELD = "git_merge_tree_found_conflict"
GIT_FULL_HASH_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
DIFF_HUNK_HEADER_PATTERN = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
REGISTERED_HOOK_PATH_PATTERN = re.compile(r'\$CLAUDE_PROJECT_DIR"?/([^"\s]+)')
MARKDOWN_SECTION_HEADING_PATTERN = re.compile(r"^##\s")
# A request starts a line of inline text; one in a block quote, a code span or a code block only shows the line.
MARKDOWN_CODE_REVIEW_REQUEST_HASHTAG = "#pull_request_review_plan_markdown_file_code_codex_review_tier_request"
MARKDOWN_CODE_REVIEW_REQUEST_LINE_PATTERN = re.compile(re.escape(MARKDOWN_CODE_REVIEW_REQUEST_HASHTAG) + r"\b(.*)$")
MARKDOWN_BACKSLASH_ESCAPE_PATTERN = re.compile(r"\\([!-/:-@\[-`{-~])")
MARKDOWN_PARSER_MODULE = (Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
                          / "markdown_commonmark_parser_with_tables__common.py")
COLD_READ_RECORD_PATH_IN_DESCRIPTION_PATTERN = re.compile(
    r"(/[^\s`'\"<>()\[\],;:]*/" + cold_read_record_names.RECORDS_DIRECTORY_NAME + r"/[^\s/`'\"<>()\[\],;:]+)")
COMPONENTS_SECTION_HEADING_PATTERN = re.compile(r"^##\s+Components\s*$")
BACKTICKED_TEXT_PATTERN = re.compile(r"`([^`]+)`")
# A component path is relative to the repository; this leaves out
# `<placeholder>`s, ~ and absolute paths, and globs. A name with no slash that
# is not a path, such as `claude`, is kept but matches no changed path.
REPOSITORY_RELATIVE_COMPONENT_PATH_PATTERN = re.compile(r"[A-Za-z0-9_.][^\s<>*?\[\]]*")
PROSE_DIRECTORY_CODE_EXTENSIONS = {".py", ".sh", ".json", ".yaml", ".yml", ".toml", ".js"}


class ReviewPlanRefusal(Exception):
    """An unavailable input or invalid request prevents a review plan."""


class ReviewPlanPullRequestContentRefusal(ReviewPlanRefusal):
    """The pull request itself must change before it can be reviewed, as its author's fix says."""


class BashGuardHooksDispatcherGuardListUnreadableAtRevision(ReviewPlanRefusal):
    """A revision that runs the Bash guard hooks dispatcher has a guard list the dispatcher cannot read."""

    def __init__(self, repository, revision, problem):
        self.repository, self.revision, self.problem = repository, revision, problem
        list_path = bash_guard_hooks_dispatcher.BASH_GUARD_HOOKS_DISPATCHER_GUARD_LIST_REPOSITORY_PATH
        self.reason = (
            f"{list_path} at revision {revision} could not be read ({problem}), and .claude/settings.json there runs "
            "the Bash guard hooks dispatcher, so which files are registered hooks is not known and no plan can be "
            "computed.")
        # A program that imports the planner shows this text, so its next step names the planner, never
        # the importing program's own command line.
        super().__init__(
            f"{self.reason}\nTo learn who fixes it, and to try again once it is fixed: run "
            f"`{shlex.join(['python3', str(Path(__file__).resolve()), '--pull-request'])} <the pull request's number> "
            f"--repository {shlex.quote(str(Path(repository).resolve()))}`.")


class RefusingArgumentParser(argparse.ArgumentParser):
    """Reserve exit 2 for program defects rather than malformed arguments."""

    def error(self, message):
        raise ReviewPlanRefusal(
            f"the command line is malformed, so no plan was computed: {message}.\n"
            "To correct the command line: read --help, then run this again with valid arguments.")


def first_output_line(text):
    return next(iter(text.splitlines()), "no diagnostic was given")


def run_git_in_repository(repository, *arguments, text=True):
    # -C must select the stated repository even in a seat with ambient GIT_DIR.
    environment = git_redirecting_removal.environment_without_git_redirecting_variables()
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    decoding = {"text": True, "encoding": "utf-8", "errors": "replace"} if text else {}
    try:
        return subprocess.run(["git", "-C", str(repository), *arguments],
                              capture_output=True, env=environment, timeout=60, **decoding)
    except (OSError, subprocess.TimeoutExpired) as failure:
        raise ReviewPlanRefusal(
            f"git could not read the repository, so no plan was computed: {failure}.\n"
            "If git is unavailable or timed out: fix the cause, then run this again.") from failure


def git_result_or_refuse(repository, *arguments, accepted_exit_codes=(0,), text=True):
    result = run_git_in_repository(repository, *arguments, text=text)
    if result.returncode not in accepted_exit_codes:
        stderr = result.stderr if text else result.stderr.decode("utf-8", errors="replace")
        raise ReviewPlanRefusal(
            f"`{shlex.join(['git', '-C', str(repository), *arguments])}` failed, "
            f"so no plan was computed: {first_output_line(stderr)}.\n"
            "If git says it cannot find a revision: run "
            f"`{shlex.join(['git', '-C', str(repository), 'fetch', 'origin'])}`, then run this again.\n"
            "Otherwise: tell the user what git said.")
    return result


def required_git_output(repository, *arguments):
    return git_result_or_refuse(repository, *arguments).stdout.strip()


def commit_is_in_repository(repository, revision):
    # With --quiet, git exits 1 when there is no such commit.
    return git_result_or_refuse(repository, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}",
                                accepted_exit_codes=(0, 1)).returncode == 0


def commit_is_ancestor_of(repository, earlier, later):
    result = run_git_in_repository(repository, "merge-base", "--is-ancestor", earlier, later)
    if result.returncode not in (0, 1):
        raise ReviewPlanRefusal(
            f"git could not compare commit ancestry, so no plan was computed: "
            f"{first_output_line(result.stderr)}.\n"
            "If git says it cannot find a revision: run "
            f"`{shlex.join(['git', '-C', str(repository), 'fetch', 'origin'])}`, then run this again.\n"
            "Otherwise: tell the user what git said.")
    return result.returncode == 0


def paths_present_at_revision(repository, revision, paths):
    # git show and git cat-file -e exit 128 both for a missing path and for a
    # failure; ls-tree prints nothing for a missing path and fails only on a failure.
    if not paths:
        return set()
    listed = git_result_or_refuse(repository, "ls-tree", "-z", "--name-only", revision, "--", *paths).stdout
    return set(listed.split("\0")) - {""}


def read_revision_blob_or_none(repository, revision, path, text=True):
    if path not in paths_present_at_revision(repository, revision, [path]):
        return None
    return git_result_or_refuse(repository, "show", f"{revision}:{path}", text=text).stdout


def read_github_json_or_refuse(arguments, expected_shape):
    command = ["gh", *arguments]
    instructions = (
        "If gh says the pull request was not found: check the number and --github-repository.\n"
        "If gh says it is not logged in or its token was rejected: tell the user what gh said; "
        "this program needs gh to read the pull request.\n"
        "Otherwise: run this again once the cause is fixed.")
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as failure:
        raise ReviewPlanRefusal(f"`{shlex.join(command)}` could not run, so no plan "
                                f"was computed: {failure}.\n{instructions}") from failure
    if result.returncode:
        raise ReviewPlanRefusal(f"`{shlex.join(command)}` failed with exit {result.returncode}: "
                                f"{first_output_line(result.stderr)}.\n{instructions}")
    try:
        payload = json.loads(result.stdout)
        if not expected_shape(payload):
            raise ValueError("the JSON does not have the expected fields and types")
        return payload
    except (ValueError, TypeError, KeyError) as failure:
        raise ReviewPlanRefusal(
            f"`{shlex.join(command)}` returned unexpected JSON, so no plan was computed: {failure}.\n"
            "To proceed: tell the user which gh call returned unexpected JSON and what was wrong with it; "
            "no plan can be computed without it.") from failure


def is_nonempty_string(value):
    return isinstance(value, str) and bool(value)


def is_full_commit_hash(value):
    return isinstance(value, str) and GIT_FULL_HASH_PATTERN.fullmatch(value) is not None


def github_pull_request_has_expected_shape(payload):
    return (isinstance(payload, dict) and type(payload.get("number")) is int
            and payload["number"] > 0 and isinstance(payload.get("title"), str)
            and is_nonempty_string(payload.get("url"))
            and payload.get("state") in ("OPEN", "CLOSED", "MERGED")
            and isinstance(payload.get("author"), dict)
            and is_nonempty_string(payload["author"].get("login"))
            and is_full_commit_hash(payload.get("headRefOid"))
            and is_nonempty_string(payload.get("baseRefName"))
            and payload.get("mergeable") in GITHUB_MERGEABLE_TO_MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT
            and "mergeCommit" in payload
            and (payload["mergeCommit"] is None
                 or (isinstance(payload["mergeCommit"], dict)
                     and is_full_commit_hash(payload["mergeCommit"].get("oid")))))


def github_review_has_expected_shape(review):
    return (isinstance(review, dict) and type(review.get("id")) is int
            and is_nonempty_string(review.get("node_id"))
            and isinstance(review.get("user"), dict)
            and is_nonempty_string(review["user"].get("login"))
            and is_nonempty_string(review.get("state"))
            and (review["state"] == "PENDING"
                 or (is_full_commit_hash(review.get("commit_id"))
                     and is_nonempty_string(review.get("submitted_at")))))


def github_comment_has_expected_shape(comment):
    return (isinstance(comment, dict) and "pull_request_review_id" in comment
            and (comment["pull_request_review_id"] is None
                 or type(comment["pull_request_review_id"]) is int))


def replaced_pull_requests_with_reviewed_head_counts(number, github_repository, description):
    """{"number", "url", "reviewed_heads"} of each pull request this one replaces, oldest first."""
    replaced_facts = {}

    def read_description(replaced):
        if replaced == number:
            return description
        replaced_facts[replaced] = read_github_json_or_refuse(
            ["pr", "view", str(replaced), "--repo", github_repository, "--json", "url,body"],
            lambda payload: isinstance(payload, dict) and is_nonempty_string(payload.get("url"))
            and isinstance(payload.get("body"), (str, type(None))))
        return replaced_facts[replaced]["body"]
    try:
        chain = replaces_reader.replaced_pull_request_chain_numbers_oldest_first(number, github_repository, read_description)
    except replaces_reader.ReplacedPullRequestChainUnreadable as error:
        raise ReviewPlanPullRequestContentRefusal(str(error)) from None
    replaced = []
    for replaced_number in chain:
        pages = read_github_json_or_refuse(
            ["api", "--paginate", "--slurp", f"repos/{github_repository}/pulls/{replaced_number}/reviews"],
            lambda payload: github_pages_have_expected_shape(payload, github_review_has_expected_shape))
        replaced.append({"number": replaced_number, "url": replaced_facts[replaced_number]["url"],
                         "reviewed_heads": len({review["commit_id"] for page in pages for review in page
                                                if review["state"] != "PENDING"})})
    return replaced


def github_pages_have_expected_shape(payload, item_validator):
    return (isinstance(payload, list)
            and all(isinstance(page, list) and all(item_validator(item) for item in page)
                    for page in payload))


def github_branch_has_expected_shape(payload):
    return (isinstance(payload, dict) and isinstance(payload.get("commit"), dict)
            and is_full_commit_hash(payload["commit"].get("sha")))


def parse_diff_hunk_line_ranges(diff_text):
    """Each tuple is (old start, old count, new start, new count)."""
    return [tuple(int(value) if value is not None else 1 for value in match.groups())
            for match in DIFF_HUNK_HEADER_PATTERN.finditer(diff_text)]


def line_span_intersects_hunk_side(start, end, hunk_start, hunk_count):
    return hunk_count > 0 and start < hunk_start + hunk_count and end >= hunk_start


def fenced_code_block_line_numbers_in_markdown(source):
    inside_lines = set()
    fence_character = None
    fence_length = 0
    for line_number, line in enumerate((source or "").splitlines(), 1):
        if fence_character is None:
            opener = re.match(r"(`{3,}|~{3,})", line.lstrip())
            if opener:
                fence_character = opener[0][0]
                fence_length = len(opener[0])
                inside_lines.add(line_number)
        else:
            inside_lines.add(line_number)
            stripped = line.strip()
            if len(stripped) >= fence_length and set(stripped) == {fence_character}:
                fence_character = None
    return inside_lines


def source_position(node):
    return node.lineno, node.col_offset, node.end_lineno, node.end_col_offset


def literal_piece_positions(node):
    """The positions of the string literals that make up a tool-message-to-agent string node: the node itself,
    an f-string's literal parts, or the literal operands of a + chain. A format spec is left out."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {source_position(node)}
    if isinstance(node, ast.JoinedStr):
        return {source_position(part) for part in node.values if isinstance(part, ast.Constant)}
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return set().union(*(literal_piece_positions(operand) for operand in addition_chain_operands(node)))
    return set()


def passes_its_text_up(child, parent):
    """True when parent's value holds child's text as it is: an f-string part, an operand of a +
    chain, a keyword argument, or a branch of a conditional expression. A comparison, a
    subscript or any other expression turns the text into something else, such as a Boolean."""
    return (isinstance(parent, (ast.JoinedStr, ast.FormattedValue, ast.keyword))
            or (isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Add))
            or (isinstance(parent, ast.IfExp) and child is not parent.test))


def nearest_call_prints_its_argument(node, parents, helper_printers):
    """True when node's text reaches, unchanged, a statement or the argument of a printing call or
    helper printer, or the exception a raise statement builds. A str method that returns the text,
    as .format does, passes its result on up; one such as .startswith or .count turns the text into
    a value it steers, as a comparison does. The collector also counts a string inside any call nested
    in a printed argument, such as the pattern in print(re.sub("a", "b", text)), but such a string
    steers the call, not the text; and one inside a comparison, as in print(x == "yes") or
    print(x == "yes".upper()), which prints only a Boolean."""
    child = node
    parent = parents.get(child)
    while True:
        while passes_its_text_up(child, parent):
            child, parent = parent, parents.get(parent)
        call = parents.get(parent)
        if not (isinstance(parent, ast.Attribute) and parent.value is child
                and parent.attr in STR_METHODS_THAT_RETURN_THE_TEXT
                and isinstance(call, ast.Call) and call.func is parent):
            break
        child, parent = call, parents.get(call)
    if isinstance(parent, ast.stmt):
        return True
    if not isinstance(parent, ast.Call) or child is parent.func:
        return False
    call_name = ast.unparse(parent.func)
    return (call_name in PRINTING_CALL_NAMES
            or (isinstance(parent.func, ast.Name) and parent.func.id in helper_printers)
            or (isinstance(parents.get(parent), ast.Raise) and parents[parent].exc is parent))


def tool_message_to_agent_string_literal_positions(tree, source):
    """The positions of the literal pieces of each tool-message-to-agent string whose change is graded
    as a message change. A string in the value of an assignment at module level is left out, so a change
    to it is a behaviour change: the program may also compare or look up a module constant's value."""
    entry_positions = {(entry["line"], entry["column"], entry["end_line"], entry["end_column"])
                       for entry in tool_message_to_agent_string_nodes_in_source(source)}
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    helper_printers = helper_printers_in_tree(tree)
    module_constant_value_node_ids = module_level_assignment_value_node_ids(tree)
    return set().union(*(literal_piece_positions(node) for node in ast.walk(tree)
                         if isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp))
                         and id(node) not in module_constant_value_node_ids
                         and source_position(node) in entry_positions
                         and nearest_call_prints_its_argument(node, parents, helper_printers)))


def module_level_assignment_value_node_ids(tree):
    """The ids of every node inside the value of an assignment, annotated assignment or += made in the
    module's own scope, outside any function or class body, as in MODE = "fast"."""
    ids = set()
    pending = list(tree.body)
    while pending:
        statement = pending.pop()
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and statement.value is not None:
            ids.update(id(node) for node in ast.walk(statement.value))
        pending.extend(child for child in ast.iter_child_nodes(statement)
                       if isinstance(child, (ast.stmt, ast.excepthandler, ast.match_case)))
    return ids


class SyntaxTreeWithoutDocstringsOrToolMessageToAgentStringValues(ast.NodeTransformer):
    """Preserve code structure while ignoring the text allowed at a lower tier."""

    def __init__(self, tool_message_to_agent_positions):
        self.tool_message_to_agent_positions = tool_message_to_agent_positions

    def visit(self, node):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                node.body = node.body[1:]
        return super().visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and source_position(node) in self.tool_message_to_agent_positions:
            node.value = ""
        return node


def normalized_syntax_tree_dump_without_docstrings_or_tool_message_to_agent_strings(source):
    tree = ast.parse(source)
    tool_message_to_agent_positions = tool_message_to_agent_string_literal_positions(tree, source)
    return ast.dump(SyntaxTreeWithoutDocstringsOrToolMessageToAgentStringValues(tool_message_to_agent_positions).visit(tree))


def registered_hook_paths_at_revision(repository, revision):
    source = read_revision_blob_or_none(repository, revision, ".claude/settings.json")
    try:
        settings = json.loads(source) if source is not None else {}
    except ValueError:
        return set()
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks", {}), dict):
        return set()
    registered_paths = set()
    for event_entries in settings.get("hooks", {}).values():
        if not isinstance(event_entries, list):
            continue
        for event_entry in event_entries:
            hook_entries = event_entry.get("hooks", []) if isinstance(event_entry, dict) else []
            if not isinstance(hook_entries, list):
                continue
            for hook_entry in hook_entries:
                command = hook_entry.get("command") if isinstance(hook_entry, dict) else None
                if isinstance(command, str):
                    registered_paths.update(REGISTERED_HOOK_PATH_PATTERN.findall(command))
    if bash_guard_hooks_dispatcher.BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH in registered_paths:
        # The dispatcher runs each guard its guard list names, so each is a registered hook too.
        registered_paths.update(bash_guard_hooks_dispatcher_guard_paths_at_revision(repository, revision))
    return registered_paths


def bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision(repository, revision):
    """Return (guard paths, None) when the dispatcher reads the revision's guard list, else (None, why not)."""
    list_path = bash_guard_hooks_dispatcher.BASH_GUARD_HOOKS_DISPATCHER_GUARD_LIST_REPOSITORY_PATH
    # Bytes, so the dispatcher's reader decodes the list as it decodes the file on disk.
    listed = read_revision_blob_or_none(repository, revision, list_path, text=False)
    if listed is None:
        return None, "that revision has no such file"
    with tempfile.TemporaryDirectory() as directory:
        # The dispatcher's reader reads a file, and a revision's list is not one.
        list_file = Path(directory) / Path(list_path).name
        list_file.write_bytes(listed)
        try:
            return [path for path, _ in
                    bash_guard_hooks_dispatcher.bash_guard_hooks_dispatcher_guard_list_read(list_file)], None
        except bash_guard_hooks_dispatcher.BashGuardHooksDispatcherGuardListUnreadable as error:
            return None, f"the dispatcher refuses it: {str(error).replace(str(list_file), list_path)}"


def bash_guard_hooks_dispatcher_guard_paths_at_revision(repository, revision):
    guard_paths, problem = bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision(repository, revision)
    if guard_paths is not None:
        return guard_paths
    raise BashGuardHooksDispatcherGuardListUnreadableAtRevision(repository, revision, problem)


def pull_request_review_plan_refusal_message_for_unreadable_bash_guard_hooks_dispatcher_guard_list(error, rerun):
    """The planner's refusal for `error`: its reason, then who fixes the list, by whether origin/main's copy reads."""
    list_path = bash_guard_hooks_dispatcher.BASH_GUARD_HOOKS_DISPATCHER_GUARD_LIST_REPOSITORY_PATH
    try:
        _, main_problem = bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision(
            error.repository, "refs/remotes/origin/main")
    except ReviewPlanRefusal as main_read_failure:
        main_problem = str(main_read_failure)
    if main_problem is not None:
        next_step = (
            f"origin/main's copy of {list_path} cannot be read either ({main_problem}), so no Bash guard runs.\n"
            "Send agent-controls-master, which owns the Bash guards, an agent message holding this whole message.\n"
            f"Once its fix is on origin/main and in the pull request's branch: run `{rerun}` again.")
    else:
        next_step = (
            f"origin/main's copy of {list_path} can be read, so only the pull request's branch holds this list.\n"
            "Send the pull request's author an agent message holding this whole message; the author fixes that file, "
            "or merges main on the pull request's branch.\n"
            f"Once the author has pushed the new head: run `{rerun}` again.")
    return f"{error.reason}\n{next_step}"


def hook_path_rule_reason(path, registered_paths):
    if path.startswith(".claude/guard-hooks/"):
        return f"{path} is under .claude/guard-hooks/; every file there always gets claude-and-codex-review-and-head-tests-tier"
    if path in registered_paths:
        return f"{path} is registered as a hook in .claude/settings.json; a change to it always gets claude-and-codex-review-and-head-tests-tier"
    return None


def markdown_parser_or_refusal():
    """The project's CommonMark parser; a ReviewPlanRefusal when markdown-it-py cannot be loaded."""
    specification = importlib.util.spec_from_file_location(
        "markdown_commonmark_parser_with_tables__common", MARKDOWN_PARSER_MODULE)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    try:
        return module.markdown_parser()
    except module.MarkdownParserMissing as error:
        raise ReviewPlanRefusal(
            "the Markdown parser could not be loaded to read the description's review requests, so which Markdown "
            f"files ask for a review of their code is not known:\n{error.install_output}\n"
            "Install nn-systems/general-tools/python-libraries-pinned-requirements.txt for this python3, "
            "then run this again.") from error


def description_may_hold_markdown_code_review_request(description):
    """Whether the hashtag's letters and digits appear in the description in order, with anything between them,
    once escapes and character references are undone. Markup can only add characters between the letters, so
    this is never false for a spelling the parser reads as the hashtag."""
    remaining = iter(html.unescape(MARKDOWN_BACKSLASH_ESCAPE_PATTERN.sub(r"\1", description or "")).lower())
    return all(character in remaining
               for character in MARKDOWN_CODE_REVIEW_REQUEST_HASHTAG.lower() if character.isalnum())


def description_text_lines_outside_block_quotes(description, parser):
    """Each line of the description's inline text outside block quotes, in any block, as the parser reads it:
    list markers and indentation removed, and each code span kept whole as `its text`, so a line holding or
    continuing a code span shows it from its opening backquote."""
    lines = []
    block_quote_depth = 0
    for token in parser.parse(description or ""):
        if token.type == "blockquote_open":
            block_quote_depth += 1
        elif token.type == "blockquote_close":
            block_quote_depth -= 1
        elif token.type == "inline" and block_quote_depth == 0:
            line = ""
            for child in token.children or []:
                if child.type in ("softbreak", "hardbreak"):
                    lines.append(line.strip())
                    line = ""
                elif child.type == "code_inline":
                    line += f"`{child.content}`"
                elif child.type == "text":
                    line += child.content
            lines.append(line.strip())
    return lines


def markdown_paths_whose_code_the_description_asks_to_review(description):
    """The repository-relative .md paths, in git's spelling, that the description's request lines name."""
    if not description_may_hold_markdown_code_review_request(description):
        return set()
    parser = markdown_parser_or_refusal()
    paths = set()
    for line in description_text_lines_outside_block_quotes(description, parser):
        match = MARKDOWN_CODE_REVIEW_REQUEST_LINE_PATTERN.match(line)
        if match is None:
            continue
        written = match[1].strip().strip("`").strip()
        path = posixpath.normpath(written)
        if (not written.endswith(".md") or " " in written or "," in written
                or path.startswith(("/", "../"))):
            raise ReviewPlanRefusal(
                f"the description's line {line!r} names no Markdown file.\n"
                "Write it as `#pull_request_review_plan_markdown_file_code_codex_review_tier_request <repository-relative path ending in .md>`, "
                "one file per line, and run this again.")
        paths.add(path)
    return paths


def requested_markdown_paths_not_changed_refusal_message(requested_paths, changed_files):
    """None when each requested path is a changed .md path; else the refusal, since that review would be lost unseen."""
    changed_markdown_paths = {entry["path"] for entry in changed_files if entry["path"].endswith(".md")}
    unchanged = sorted(set(requested_paths) - changed_markdown_paths)
    if not unchanged:
        return None
    return (f"the description asks for a review of the code in {', '.join(unchanged)}, which this pull request does not change, "
            "so that review would never happen.\n"
            "Edit the pull request's description so that each such line names one Markdown file the pull request changes, "
            "spelled as `git diff --name-only` lists it (docs/a.md, not ./docs/a.md), or remove the line; then run this again.")


# Passed as code_review_markdown_paths, asks for the code of every changed Markdown file to be classed.
PULL_REQUEST_REVIEW_PLAN_EVERY_CHANGED_MARKDOWN_FILE_CODE_CODEX_REVIEW_TIER_REQUEST = object()


def classify_changed_file_into_class_tier_and_reason(repository, old_revision, new_revision,
                                                      path, status, registered_paths,
                                                      code_review_markdown_paths=frozenset()):
    if path == ".claude/settings.json":
        return ("settings", "claude-and-codex-review-and-head-tests-tier", ".claude/settings.json registers the hooks; a change to it always gets claude-and-codex-review-and-head-tests-tier")
    hook_reason = hook_path_rule_reason(path, registered_paths)
    if hook_reason:
        return "hook", "claude-and-codex-review-and-head-tests-tier", hook_reason
    if path_is_test_file(path):
        return "test", "codex-review-and-head-tests-tier", f"{path} is a test file"
    if path.endswith(".md"):
        if code_review_markdown_paths is not PULL_REQUEST_REVIEW_PLAN_EVERY_CHANGED_MARKDOWN_FILE_CODE_CODEX_REVIEW_TIER_REQUEST and path not in code_review_markdown_paths:
            return "prose", "no-reviewer-tier", f"{path} is Markdown, and the description does not ask for a review of its code"
        old_lines = fenced_code_block_line_numbers_in_markdown(read_revision_blob_or_none(repository, old_revision, path))
        new_lines = fenced_code_block_line_numbers_in_markdown(read_revision_blob_or_none(repository, new_revision, path))
        diff_text = required_git_output(repository, "diff", "-U0", "--no-ext-diff", "--no-textconv",
                                        "--no-color", old_revision, new_revision, "--", path)
        changes_code = any(
            any(start <= line < start + count for line in inside)
            for old_start, old_count, new_start, new_count in parse_diff_hunk_line_ranges(diff_text)
            for start, count, inside in ((old_start, old_count, old_lines), (new_start, new_count, new_lines)))
        if changes_code:
            return "code", "codex-review-and-head-tests-tier", f"{path} changes lines inside fenced code blocks, and the description asks for their review"
        return "prose", "no-reviewer-tier", f"{path} changes only prose outside fenced code blocks"
    if (path.startswith(("docs/", "nn-queue/"))
            and Path(path).suffix not in PROSE_DIRECTORY_CODE_EXTENSIONS):
        return "prose", "no-reviewer-tier", f"{path} is prose under docs/ or nn-queue/"
    if path.endswith(".py"):
        if status == "A":
            return "code", "claude-and-codex-review-and-head-tests-tier", f"{path} is a new program"
        if status == "D":
            return "code", "claude-and-codex-review-and-head-tests-tier", f"{path} is deleted"
        syntax_dumps = []
        for side, revision in (("old side", old_revision), ("new side", new_revision)):
            source = read_revision_blob_or_none(repository, revision, path)
            try:
                if source is None:
                    raise SyntaxError("no source blob")
                syntax_dumps.append(normalized_syntax_tree_dump_without_docstrings_or_tool_message_to_agent_strings(source))
            except (SyntaxError, ValueError):
                return "code", "claude-and-codex-review-and-head-tests-tier", f"{path} does not parse at {side}"
        if syntax_dumps[0] == syntax_dumps[1]:
            return "code", "codex-review-and-head-tests-tier", f"{path} changes only docstrings, comments and tool-message-to-agent strings"
        return "code", "claude-and-codex-review-and-head-tests-tier", f"{path} changes its syntax tree beyond docstrings, comments and tool-message-to-agent strings"
    return "code", "claude-and-codex-review-and-head-tests-tier", f"{path} is not Python or Markdown, so no check shows its change leaves behaviour alone"


def changed_file_statuses_and_paths(repository, old_revision, new_revision):
    """(status, path) for each file git diff --no-renames lists between the revisions, in git's order."""
    # Keep NUL separators: paths can contain spaces, tabs and newlines.
    output = run_git_in_repository(repository, "diff", "--no-renames", "--name-status", "-z", old_revision, new_revision)
    if output.returncode:
        raise ReviewPlanRefusal(
            f"git could not read changed files, so no plan was computed: {first_output_line(output.stderr)}.\n"
            "Once both revisions can be read: run this again.")
    fields = output.stdout.split("\0")
    if fields[-1] == "":
        fields.pop()
    if len(fields) % 2:
        raise ValueError("git's NUL-separated name-status output has an incomplete entry")
    return list(zip(fields[::2], fields[1::2]))


def changed_files_with_classes_and_tiers(repository, old_revision, new_revision,
                                        hook_registration_old_revision=None,
                                        code_review_markdown_paths=frozenset()):
    statuses_and_paths = changed_file_statuses_and_paths(repository, old_revision, new_revision)
    # Include hooks present when the branch was cut, as well as registrations
    # added on main or the branch since then.
    registered_paths = (registered_hook_paths_at_revision(repository, old_revision)
                        | registered_hook_paths_at_revision(repository, new_revision))
    if hook_registration_old_revision is not None:
        registered_paths |= registered_hook_paths_at_revision(repository, hook_registration_old_revision)
    changed_files = []
    for status, path in statuses_and_paths:
        file_class, tier, reason = classify_changed_file_into_class_tier_and_reason(
            repository, old_revision, new_revision, path, status, registered_paths,
            code_review_markdown_paths)
        changed_files.append({"path": path, "status": status, "class": file_class,
                              "tier": tier, "reason": reason})
    return sorted(changed_files, key=lambda entry: entry["path"])


def review_tier_and_deciding_reason(changed_files):
    if not changed_files:
        return "no-reviewer-tier", "the pull request changes no file"
    deciding_file = min(changed_files, key=lambda entry: (
        -REVIEW_TIER_ORDER[entry["tier"]], entry["class"] not in ("hook", "settings"),
        path_is_test_file(entry["path"]), entry["path"]))
    return deciding_file["tier"], deciding_file["reason"]


F_STRING_FIELD_STAND_IN = "\x00{index}\x00"


def prompt_text_handed_to_agent(text):
    """(is_f_string, text, fields): the collector gives an f-string as its source, quoted and with \\n as two
    characters; its text then holds a stand-in for each field, and fields each field's source, compared exactly."""
    try:
        expression = ast.parse(text, mode="eval").body
    except SyntaxError:
        return False, text, ()
    if not isinstance(expression, ast.JoinedStr):
        return False, text, ()
    fields = tuple(f_string_field_text(part) for part in expression.values if not isinstance(part, ast.Constant))
    pieces, index = [], 0
    for part in expression.values:
        if isinstance(part, ast.Constant):
            pieces.append(part.value)
        else:
            pieces.append(F_STRING_FIELD_STAND_IN.format(index=index))
            index += 1
    return True, "".join(pieces), fields


def prompt_text_lines_without_trailing_whitespace_or_extra_blank_lines(text):
    lines = []
    for line in text.split("\n"):
        line = line.rstrip()
        if line or (lines and lines[-1]):
            lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def prompt_texts_differ_only_in_trailing_whitespace_or_blank_lines(old_text, new_text, old_placeholders=(),
                                                                   new_placeholders=()):
    """A + chain's text shows a placeholder as {source}, as a plain literal shows its own braces, so the
    placeholders the collector found are compared too: a literal {path} that becomes a field is not cosmetic."""
    if old_placeholders != new_placeholders:
        return False
    old_is_f_string, old_prose, old_fields = prompt_text_handed_to_agent(old_text)
    new_is_f_string, new_prose, new_fields = prompt_text_handed_to_agent(new_text)
    if old_is_f_string != new_is_f_string or old_fields != new_fields:
        return False
    return (prompt_text_lines_without_trailing_whitespace_or_extra_blank_lines(old_prose)
            == prompt_text_lines_without_trailing_whitespace_or_extra_blank_lines(new_prose))


def approval_fields_for_agent_text(kind, old_node, new_node):
    old_text = old_node["text"] if old_node else None
    cosmetic = (kind == "prompt" and old_text is not None
                and prompt_texts_differ_only_in_trailing_whitespace_or_blank_lines(
                    old_text, new_node["text"],
                    old_node["placeholder_value_source_code_texts"],
                    new_node["placeholder_value_source_code_texts"]))
    return {"needs_user_approval": kind == "prompt" and not cosmetic, "cosmetic_change_needs_no_approval": cosmetic}


def same_text_and_placeholders(old_node, new_node):
    return (old_node["text"] == new_node["text"]
            and old_node["placeholder_value_source_code_texts"]
            == new_node["placeholder_value_source_code_texts"])


def changed_tool_message_to_agent_text_entries(repository, old_revision, new_revision, changed_files):
    entries = []
    for changed_file in changed_files:
        path = changed_file["path"]
        if (not path.endswith(".py") or path_is_test_file(path)
                or not path.startswith(("scripts/", ".claude/guard-hooks/", "nn-systems/"))
                or changed_file["status"] == "D"):
            continue
        new_nodes = tool_message_to_agent_string_nodes_in_source(read_revision_blob_or_none(repository, new_revision, path))
        if changed_file["status"] == "A":
            entries.extend({"path": path, "line": node["line"], "label": node["label"],
                            "old_text": None, "new_text": node["text"],
                            "new_text_as_agent_reads_it_with_placeholder_stand_ins":
                                node["text_as_agent_reads_it_with_placeholder_stand_ins"],
                            **approval_fields_for_agent_text(node["kind"], None, node)} for node in new_nodes)
            continue
        old_nodes = tool_message_to_agent_string_nodes_in_source(read_revision_blob_or_none(repository, old_revision, path))
        diff_text = required_git_output(repository, "diff", "-U0", "--no-ext-diff", "--no-textconv", "--no-color",
                                        old_revision, new_revision, "--", path)
        listed_new_nodes = set()
        used_old_nodes = set()
        for old_start, old_count, new_start, new_count in parse_diff_hunk_line_ranges(diff_text):
            old_candidates = [(index, node) for index, node in enumerate(old_nodes)
                              if line_span_intersects_hunk_side(node["line"], node["end_line"], old_start, old_count)]
            for new_index, new_node in enumerate(new_nodes):
                if new_index in listed_new_nodes or not line_span_intersects_hunk_side(
                        new_node["line"], new_node["end_line"], new_start, new_count):
                    continue
                if any(same_text_and_placeholders(node, new_node) for _, node in old_candidates):
                    continue
                old_match = next(((index, node) for index, node in old_candidates
                                  if index not in used_old_nodes and node["label"] == new_node["label"]
                                  and not same_text_and_placeholders(node, new_node)), None)
                if old_match:
                    used_old_nodes.add(old_match[0])
                listed_new_nodes.add(new_index)
                old_text = old_match[1]["text"] if old_match else None
                entries.append({"path": path, "line": new_node["line"], "label": new_node["label"],
                                "old_text": old_text, "new_text": new_node["text"],
                                "new_text_as_agent_reads_it_with_placeholder_stand_ins":
                                    new_node["text_as_agent_reads_it_with_placeholder_stand_ins"],
                                **approval_fields_for_agent_text(new_node["kind"], old_match[1] if old_match else None,
                                                                 new_node)})
    return sorted(entries, key=lambda entry: (entry["path"], entry["line"], entry["label"]))


def text_with_whitespace_runs_as_one_space(text):
    return " ".join(text.split())


def named_cold_read_records_with_target_texts(description):
    """Each cold-read-record path the description names, once, with the
    whitespace-normalised text of each file under its target/ directory, or,
    as problem, why the record cannot be used."""
    records = []
    for path in dict.fromkeys(match.rstrip(".")
                              for match in COLD_READ_RECORD_PATH_IN_DESCRIPTION_PATTERN.findall(description or "")):
        record = Path(path)
        target_texts, problem = set(), None
        try:
            report = cold_read_record_names.cold_read_record_file_path_prefixed_name_else_name_before_prefix(
                record, cold_read_record_names.COLD_READ_FAST_READ_REPORT_FILE_NAME)
            if not record.is_dir():
                problem = "it is not a directory on this machine"
            elif not report.is_file():
                problem = f"it holds no {report.name}, so its cold-read-fast-read did not finish"
            else:
                targets = sorted(file for file in (record / cold_read_record_names.FROZEN_TARGET_DIRECTORY_NAME).rglob("*")
                                 if file.is_file())
                if not targets:
                    problem = f"its {cold_read_record_names.FROZEN_TARGET_DIRECTORY_NAME}/ directory holds no file"
                target_texts = {text_with_whitespace_runs_as_one_space(target.read_text(encoding="utf-8"))
                                for target in targets}
        except (OSError, UnicodeDecodeError) as failure:
            target_texts, problem = set(), f"it could not be read: {type(failure).__name__}: {failure}"
        records.append({"path": path, "target_texts": target_texts, "problem": problem})
    return records


def entries_with_fast_read_commands(entries, named_records=()):
    """Give each entry its target file's name and either the path of a named
    record whose target file holds its new text as the agent reads it, or the
    cold-read-fast-read command for that text, written to that file the way the
    message reminder hook writes it, or the reason the file could not be written."""
    for entry in entries:
        text = entry["new_text_as_agent_reads_it_with_placeholder_stand_ins"]
        entry["fast_read_target_file_name"] = fast_read_target_file_name(entry["path"], text)
        normalised = text_with_whitespace_runs_as_one_space(text)
        entry["cold_read_record"] = next(
            (record["path"] for record in named_records if normalised in record["target_texts"]), None)
        if entry["cold_read_record"] is not None:
            entry["fast_read_command"] = None
            entry["fast_read_target_error"] = None
            continue
        try:
            target = fast_read_target_written(entry["path"], text)
        except OSError as failure:
            entry["fast_read_command"] = None
            entry["fast_read_target_error"] = f"{type(failure).__name__}: {failure}"
        else:
            entry["fast_read_command"] = cold_read_fast_read_review_command_line_for_target_file(target)
            entry["fast_read_target_error"] = None
    return entries


def fast_read_line_for_agent_text_entry(entry):
    if entry["cold_read_record"] is not None:
        return "cold-read-record named in the description: " + entry["cold_read_record"]
    if entry["fast_read_command"] is not None:
        return "cold-read-fast-read: " + entry["fast_read_command"]
    return ("cold-read-fast-read: none, because this message's text could not be written to a file: "
            + entry["fast_read_target_error"])


def plan_entries_missing_fast_read_command(plan):
    """Each listed message without a command, once, though the whole pull
    request's list and the delta's may both list it."""
    missing, seen = [], set()
    for entry in plan["tool_message_to_agent_text_whole_pull_request"] + plan["tool_message_to_agent_text_delta"]:
        key = (entry["path"], entry["line"], entry["new_text"])
        if entry["fast_read_target_error"] is not None and key not in seen:
            seen.add(key)
            missing.append(entry)
    return missing


def review_plan_rerun_command_line(arguments):
    """This run's command line for its one pull request, as json_rerun_command_line's docstring says, keeping --json."""
    words = shlex.split(json_rerun_command_line(arguments))
    return shlex.join(words if arguments.json else [word for word in words if word != "--json"])


def json_rerun_command_line(arguments):
    """This run's command line with --json and without --brief-skeleton: a
    skeleton file this run wrote already exists, and a run naming it is refused.
    The repository is absolute because the message says to run the command from
    the top of the checkout, which a relative --repository may not be relative to."""
    return shlex.join(["python3", "scripts/pull-request-review-plan.py",
                       "--pull-request", str(arguments.pull_request), "--repository", str(arguments.repository.resolve()),
                       "--github-repository", arguments.github_repository, "--json",
                       "--overview-write-architecture-overview-claim-check-report-directory",
                       str(arguments.overview_write_architecture_overview_claim_check_report_directory.resolve())])


def missing_fast_read_commands_message(missing, json_rerun_command=None):
    """json_rerun_command is None when this run already printed its plan as JSON."""
    listing = "\n".join(f"  {entry['path']}:{entry['line']}  label: {entry['label']}  file name: "
                        f"{entry['fast_read_target_file_name']}"
                        for entry in missing)
    if len(missing) == 1:
        count = "1 listed tool-message-to-agent has no cold-read-fast-read command, because its text"
    else:
        count = f"{len(missing)} listed tool-messages-to-agent have no cold-read-fast-read command, because their text"
    if json_rerun_command is None:
        get_json = "1. Use the plan this run printed as JSON on stdout.\n"
    else:
        get_json = ("1. Get the plan as JSON by running this command from the top of your checkout:\n"
                    "     " + json_rerun_command + "\n"
                    "   That command prints the same plan as JSON and exits 3 again. That command has no "
                    "--brief-skeleton, even if this run had one, because a run naming a skeleton file that already "
                    "exists is refused.\n")
    return (f"pull-request-review-plan: {count} could not be written to a file. The rest of the plan is complete; "
            "use it as printed. Exit status 3 says only that each message listed below needs its file written by "
            "hand, in these steps.\n"
            + get_json
            + "2. For each file name listed below, find an entry whose fast_read_target_file_name is that file name, "
            "in either the tool_message_to_agent_text_whole_pull_request list or the tool_message_to_agent_text_delta list. Entries "
            "with the same file name hold the same new_text_as_agent_reads_it_with_placeholder_stand_ins, so the first "
            "one you find will do.\n"
            "3. Write that entry's new_text_as_agent_reads_it_with_placeholder_stand_ins to a file of that name, in a "
            "directory outside your checkout, such as one "
            "made with mktemp -d. Write the decoded text, not the JSON string: read the plan with a JSON parser, such as "
            "Python's json.load, so that each escape, such as \\n or \\\", becomes the character it stands for.\n"
            "4. For each file you wrote, run " + FAST_READ_COMMAND.format(target="<that file's full path>")
            + " from the top of your checkout, and handle its report as you handle the reports of the plan's other "
            "cold-read-fast-read commands.\n"
            "The messages with no cold-read-fast-read command, each with the file name to write:\n"
            + listing)


@functools.lru_cache(maxsize=None)
def directory_file_names_at_revision(repository, revision, directory):
    # Several changed files in one directory share one listing.
    listed = required_git_output(repository, "ls-tree", "-z", "--name-only", revision, "--",
                                 directory + "/" if directory else ".")
    return tuple(path for path in listed.split("\0") if path)


def program_suites_in_directory_at_revision(repository, revision, directory, program_stem):
    """The files at revision in directory named <program_stem>-test.py or <program_stem>__test.py, or, for a
    program whose suite is split by topic and keeps the program's name in front of each part's,
    <program_stem>-<anything>-test.py or <program_stem>_<anything>__test.py."""
    return {path for path in directory_file_names_at_revision(repository, revision, directory)
            if (os.path.basename(path).startswith(program_stem + "-") and path.endswith("-test.py"))
            or (os.path.basename(path).startswith(program_stem + "_") and path.endswith("__test.py"))}


# A test of x.py is x-test.py, or x__test.py once its kind is set off with a double underscore.
PYTHON_NN_TEST_SUITE_FILE_NAME_ENDINGS = ("-test.py", "__test.py")


def test_files_to_run_for_changed_files(repository, head, changed_files):
    candidate_paths = set()
    for changed_file in changed_files:
        path = Path(changed_file["path"])
        if path.name.endswith(PYTHON_NN_TEST_SUITE_FILE_NAME_ENDINGS):
            candidate_paths.add(path.as_posix())
        elif path.suffix == ".py" and not path_is_test_file(path.as_posix()):
            for directory in (path.parent, path.parent / "tests", path.parent / ".." / "tests"):
                # posix normpath collapses '..' before asking git for a listing.
                normalized = os.path.normpath(directory.as_posix())
                if normalized != ".." and not normalized.startswith("../"):
                    candidate_paths.update(program_suites_in_directory_at_revision(
                        repository, head, "" if normalized == "." else normalized, path.stem))
    return sorted(paths_present_at_revision(repository, head, sorted(candidate_paths)))


def posting_rule_and_reason_for_author(author):
    if author == "mac-claude":
        return ("the reviewer posts a COMMENT whose first line is APPROVE or REQUEST_CHANGES",
                "reviewers post as mac-claude, and GitHub refuses an approving review from a pull request's author")
    if author == "ned-review-merge":
        return ("mac-claude posts a normal review, and its approval is the one the merge needs",
                "ned-review-merge, the seat's account, cannot approve a pull request it opened")
    return "a normal review", None


def github_mergeable_reread_runner_bound_to_repository_factory(github_repository):
    """Return a runner for branch_conflict_check.github_mergeable that runs its gh read in `github_repository`."""
    def runner(command):
        try:
            result = subprocess.run([*command, "--repo", github_repository], capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return 1, ""
        return result.returncode, result.stdout.strip()
    return runner


def merged_tree_against_origin_main(repository, pull_request, read_mergeable_again, sleep=time.sleep):
    """`read_mergeable_again` is the runner branch_conflict_check.github_mergeable calls for each read after the first."""
    head = pull_request["headRefOid"]
    result = run_git_in_repository(repository, "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", "origin/main", head)
    if result.returncode in (0, 1):
        tree = result.stdout.split("\0", 1)[0]
        if not is_full_commit_hash(tree):
            raise ValueError("git merge-tree did not return a tree hash")
        conflicting_paths = git_output.merge_tree_conflicted_names(result.stdout) if result.returncode == 1 else []
        # Exit 1 is git's conflict answer; some directory-rename conflicts name no conflicted path.
        merged_tree = {"tree": tree, "conflicting_paths": conflicting_paths, "error": None,
                       GIT_MERGE_TREE_FOUND_CONFLICT_FIELD: result.returncode == 1}
    else:
        merged_tree = {"tree": None, "conflicting_paths": [], "error": first_output_line(result.stderr),
                       GIT_MERGE_TREE_FOUND_CONFLICT_FIELD: False}
    # GitHub's mergeable is about merging into the base branch, so it says nothing about main
    # when the pull request targets another branch; then git's answer is the only one.
    if pull_request["baseRefName"] == "main":
        mergeable = pull_request["mergeable"]
    else:
        mergeable = "MERGEABLE" if merged_tree["error"] is None else None
    if mergeable == "UNKNOWN" and pull_request["state"] == "OPEN" and not merged_tree[GIT_MERGE_TREE_FOUND_CONFLICT_FIELD]:
        first_read_answers = [(0, json.dumps({field: pull_request[field]
                                              for field in branch_conflict_check.GITHUB_MERGEABLE_READ_FIELDS.split(",")}))]

        def first_read_then_read_again(command):
            return first_read_answers.pop() if first_read_answers else read_mergeable_again(command)
        mergeable, _reads = branch_conflict_check.github_mergeable(
            pull_request["number"], head, pull_request["baseRefName"], runner=first_read_then_read_again, sleep=sleep)
    merged_tree[MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT_FIELD] = (
        "CONFLICT" if merged_tree[GIT_MERGE_TREE_FOUND_CONFLICT_FIELD]
        else "UNREADABLE" if mergeable in (None, branch_conflict_check.GITHUB_PULL_REQUEST_CHANGED_BETWEEN_READS)
        else GITHUB_MERGEABLE_TO_MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT[mergeable])
    return merged_tree


def changed_architecture_overview_paths_and_systems(repository, head, changed_files):
    """(path, system) for each nn-architecture-overview the pull request adds or
    changes whose system has a directory under nn-systems/ at head."""
    overviews = []
    for entry in changed_files:
        system = overview_claim_check.nn_architecture_overview_described_system_name_from_page_path(entry["path"])
        if entry["status"] == "D" or system is None:
            continue
        if not git_result_or_refuse(repository, "ls-tree", "-d", "--name-only", head, f"nn-systems/{system}").stdout.strip():
            continue
        overviews.append((entry["path"], system))
    return overviews


def architecture_overview_component_paths(overview_text):
    """The repository paths the overview's Components section names in backticks."""
    paths, in_components = set(), False
    for line in overview_text.splitlines():
        if MARKDOWN_SECTION_HEADING_PATTERN.match(line):
            in_components = bool(COMPONENTS_SECTION_HEADING_PATTERN.match(line))
        elif in_components:
            for text in BACKTICKED_TEXT_PATTERN.findall(line):
                if REPOSITORY_RELATIVE_COMPONENT_PATH_PATTERN.fullmatch(text):
                    paths.add(text.rstrip("/"))
    return paths


def path_is_architecture_overview_described_code(path, system, component_paths):
    if path.startswith(f"nn-systems/{system}/") and not path.endswith(".md"):
        return True
    return any(path == component or path.startswith(component + "/") for component in component_paths)


def architecture_overview_checked_against_commit_problems(repository, head, changed_files):
    """For each nn-architecture-overview the pull request adds or changes, why
    its **Checked against:** commit does not hold the code the overview
    describes at head; an empty list lets the plan go on."""
    problems = []
    for path, system in changed_architecture_overview_paths_and_systems(repository, head, changed_files):
        text = required_git_output(repository, "show", f"{head}:{path}")
        named = overview_path_reader.checked_against_commit(text)
        # An overview with no such line is refused by the claim check, which names the fix.
        if named is None:
            continue
        component_paths = architecture_overview_component_paths(text)
        named_is_present = commit_is_in_repository(repository, named)
        if named_is_present and commit_is_ancestor_of(repository, named, "refs/remotes/origin/main"):
            # Main's own commits after the named one are a refresh's concern; only this pull request's are checked.
            changed_here = sorted(entry["path"] for entry in changed_files
                                  if path_is_architecture_overview_described_code(entry["path"], system, component_paths))
            if changed_here:
                problems.append({"path": path, "named": named, "named_is_on_main": True, "later_changed_paths": changed_here})
            continue
        if not named_is_present or not commit_is_ancestor_of(repository, named, head):
            problems.append({"path": path, "named": named, "named_is_on_main": False, "later_changed_paths": None})
            continue
        # Without --no-renames, a component renamed away lists only its new path.
        changed_since = git_result_or_refuse(repository, "diff", "--no-renames", "--name-only", "-z",
                                             named, head).stdout.split("\0")
        later = sorted(changed for changed in changed_since
                       if changed and path_is_architecture_overview_described_code(changed, system, component_paths))
        if later:
            problems.append({"path": path, "named": named, "named_is_on_main": False, "later_changed_paths": later})
    return problems


def architecture_overview_checked_against_commit_refusal_message_lines_one_per_overview(head, problems):
    """One indented line per problem architecture_overview_checked_against_commit_problems found."""
    lines = []
    for problem in problems:
        if problem["named_is_on_main"]:
            lines.append(f"  {problem['path']} names commit {problem['named']} of main, and this pull request "
                         f"changes code the overview describes: {', '.join(problem['later_changed_paths'])}.")
        elif problem["later_changed_paths"] is None:
            lines.append(f"  {problem['path']} names commit {problem['named']}, which is not in the history of head {head[:12]}.")
        else:
            lines.append(f"  {problem['path']} names commit {problem['named']}, and later commits of the pull request "
                         f"change code the overview describes: {', '.join(problem['later_changed_paths'])}.")
    return lines


def architecture_overview_checked_against_commit_refusal_message(number, head, problems):
    lines = [f"pull request {number} adds or changes {len(problems)} nn-architecture-overview(s) whose "
             "**Checked against:** commit does not hold the code the overview describes at "
             f"head {head[:12]}, so no plan was computed. The claim check read the code at that commit, so its "
             "report does not cover the code this pull request would merge."]
    lines.extend(architecture_overview_checked_against_commit_refusal_message_lines_one_per_overview(head, problems))
    lines.append("Send this whole message to the pull request's author. The author clears it on ned-box, in a checkout "
                 "of the pull request's branch, for each overview listed:")
    lines.append("  1. Commit every change to the code the overview describes, then make the overview's "
                 "**Checked against:** line name the last of those commits, or a commit of main when the pull request "
                 "no longer changes that code, as the section \"Keeping an overview true\" of "
                 "docs/nedsnodes-wiki/nedsnodes-how-to-write-an-architecture-overview.md says, and commit the overview.")
    lines.extend(f"  2. Run the claim check again: python3 nn-systems/skills/overview-write/"
                 f"overview-write-architecture-overview-claim-check-by-fresh-agent.py --overview {shlex.quote(problem['path'])}"
                 for problem in problems)
    lines.append("  3. Do what the claim check prints, and push once its report shows no must-fix claim remains.")
    lines.append(f"Once the author says this is done: run scripts/pull-request-review-plan.py --pull-request {number} again.")
    return "\n".join(lines)


def architecture_overview_claim_check_shortfalls(repository, head, changed_files, report_directory):
    """For each nn-architecture-overview the pull request adds or changes, the
    newest claim-check report for the overview's text at head, when that report
    shows a must-fix claim remaining, or is missing or malformed; an empty list
    lets the plan go on."""
    shortfalls = []
    for path, _system in changed_architecture_overview_paths_and_systems(repository, head, changed_files):
        blob = required_git_output(repository, "rev-parse", f"{head}:{path}")
        newest = overview_claim_check.find_newest_architecture_overview_claim_check_report_path_and_result_for_overview_git_blob(report_directory, path, blob)
        if newest is None or newest[1] not in (
                overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_ALL_CLAIMS_SUPPORTED,
                overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_NO_MUST_FIX_CLAIM_REMAINS):
            shortfalls.append({"path": path, "blob": blob, "newest_report": newest})
    return shortfalls


def architecture_overview_claim_check_refusal_message_lines_one_per_overview(shortfalls, report_directory):
    """One indented line per shortfall architecture_overview_claim_check_shortfalls found, naming where it looked."""
    lines = []
    for shortfall in shortfalls:
        looked_for = overview_claim_check.overview_write_architecture_overview_claim_check_report_directory_for_overview(report_directory, shortfall["path"]) / f"{shortfall['blob']}-*.md"
        newest = shortfall["newest_report"]
        lines.append(f"  {shortfall['path']} (git blob {shortfall['blob'][:12]} at head): looked on {socket.gethostname()} for "
                     f"{looked_for}; newest report found: "
                     + (f"{newest[0]}, whose result is: {newest[1]}" if newest else "none, so the check has not run on this text"))
    return lines


def architecture_overview_claim_check_refusal_message(number, head, shortfalls, report_directory):
    lines = [f"pull request {number} adds or changes {len(shortfalls)} nn-architecture-overview(s), and for each one "
             f"listed below no claim-check report on the overview's text at head {head[:12]} shows that no "
             "must-fix claim remains, so no plan was computed."]
    lines.extend(architecture_overview_claim_check_refusal_message_lines_one_per_overview(shortfalls, report_directory))
    lines.append("Send this whole message to the pull request's author. The author clears it on ned-box, in a checkout "
                 "of the pull request's branch at its head, by running for each overview listed:")
    lines.extend(f"     python3 nn-systems/skills/overview-write/overview-write-architecture-overview-claim-check-by-fresh-agent.py "
                 f"--overview {shlex.quote(shortfall['path'])}" for shortfall in shortfalls)
    lines.append("If the command fails to run, the author does what it prints.")
    lines.append("If its report shows a must-fix claim remaining, the author fixes the overview as the section "
                 "\"Checking an overview\" of docs/nedsnodes-wiki/nedsnodes-how-to-write-an-architecture-overview.md "
                 "says, commits, runs the command again, and pushes once the report shows no must-fix claim remains.")
    lines.append(f"Once the author says each listed overview's newest report shows no must-fix claim remains: run "
                 f"scripts/pull-request-review-plan.py --pull-request {number} again.")
    return "\n".join(lines)


def compute_pull_request_review_plan(arguments):
    repository = arguments.repository.resolve()
    # Git reads pathspecs relative to the -C directory, but every path here is
    # relative to the top level, so a subdirectory would silently empty the
    # path-limited diffs and ls-tree. --show-toplevel also fails outside any
    # work tree, which covers a .git directory and a bare repository.
    top_level = run_git_in_repository(repository, "rev-parse", "--show-toplevel")
    if top_level.returncode:
        raise ReviewPlanRefusal(f"{repository} is not inside a git repository, so no plan can be read from it.\n"
                                "To select a repository: pass its directory with --repository, then run this again.")
    repository = Path(top_level.stdout.strip())
    fetch_command = shlex.join(["git", "-C", str(repository), "fetch", "origin"])
    github_repository = arguments.github_repository
    number = arguments.pull_request
    api_prefix = f"repos/{github_repository}"
    pull_request = read_github_json_or_refuse(
        ["pr", "view", str(number), "--repo", github_repository, "--json", GITHUB_PULL_REQUEST_FIELDS],
        lambda payload: github_pull_request_has_expected_shape(payload) and payload["number"] == number)
    review_pages = read_github_json_or_refuse(
        ["api", "--paginate", "--slurp", f"{api_prefix}/pulls/{number}/reviews"],
        lambda payload: github_pages_have_expected_shape(payload, github_review_has_expected_shape))
    comment_pages = read_github_json_or_refuse(
        ["api", "--paginate", "--slurp", f"{api_prefix}/pulls/{number}/comments"],
        lambda payload: github_pages_have_expected_shape(payload, github_comment_has_expected_shape))
    base_branch = pull_request["baseRefName"]
    live_branch = read_github_json_or_refuse(
        ["api", f"{api_prefix}/branches/{quote(base_branch, safe='')}"], github_branch_has_expected_shape)
    head = pull_request["headRefOid"]
    if not commit_is_in_repository(repository, head):
        head_fetch = shlex.join(["git", "-C", str(repository), "fetch", "origin", f"pull/{number}/head"])
        raise ReviewPlanRefusal(f"the head of pull request {number}, {head}, is not in the repository at {repository}, "
                                f"so no plan can be read from it.\nTo make it available: run `{head_fetch}`, then run this again.")
    for branch in dict.fromkeys((base_branch, "main")):
        if not commit_is_in_repository(repository, f"refs/remotes/origin/{branch}"):
            raise ReviewPlanRefusal(f"origin/{branch} is missing from the repository at {repository}, so no plan can be computed.\n"
                                    f"To make the base available: run `{fetch_command}`, then run this again.")
    diff_base = required_git_output(repository, "rev-parse", f"refs/remotes/origin/{base_branch}")
    diff_base_reason = f"the local base branch origin/{base_branch}, because the pull request is not merged"
    if pull_request["state"] == "MERGED" and pull_request["mergeCommit"] is not None:
        merge_commit = pull_request["mergeCommit"]["oid"]
        if not commit_is_in_repository(repository, merge_commit):
            raise ReviewPlanRefusal(f"merge commit {merge_commit} is not in the repository at {repository}, so the merged pull request's diff cannot be read.\n"
                                    f"To make the merge available: run `{fetch_command}`, then run this again.")
        diff_base = required_git_output(repository, "rev-parse", f"{merge_commit}^1")
        diff_base_reason = f"the first parent of merge commit {merge_commit}, because the pull request is merged"
    merge_base = required_git_output(repository, "merge-base", diff_base, head)
    origin_main = required_git_output(repository, "rev-parse", "refs/remotes/origin/main")
    live_base = live_branch["commit"]["sha"]
    warning = None
    if (not commit_is_in_repository(repository, live_base)
            or not commit_is_ancestor_of(repository, live_base, f"origin/{base_branch}")):
        warning = f"local origin/{base_branch} is behind GitHub's; run `{fetch_command}` and run this again"
    code_review_markdown_paths = markdown_paths_whose_code_the_description_asks_to_review(pull_request.get("body"))
    changed_files = changed_files_with_classes_and_tiers(
        repository, merge_base, head, hook_registration_old_revision=diff_base,
        code_review_markdown_paths=code_review_markdown_paths)
    unchanged_request_refusal = requested_markdown_paths_not_changed_refusal_message(code_review_markdown_paths, changed_files)
    if unchanged_request_refusal:
        raise ReviewPlanPullRequestContentRefusal(unchanged_request_refusal)
    # A merged pull request is past the gate; its plan is read only to see what it changed.
    if pull_request["state"] != "MERGED":
        checked_against_problems = architecture_overview_checked_against_commit_problems(repository, head, changed_files)
        if checked_against_problems:
            raise ReviewPlanPullRequestContentRefusal(architecture_overview_checked_against_commit_refusal_message(
                number, head, checked_against_problems))
        shortfalls = architecture_overview_claim_check_shortfalls(
            repository, head, changed_files, arguments.overview_write_architecture_overview_claim_check_report_directory)
        if shortfalls:
            raise ReviewPlanPullRequestContentRefusal(architecture_overview_claim_check_refusal_message(
                number, head, shortfalls, arguments.overview_write_architecture_overview_claim_check_report_directory))
    tier, tier_reason = review_tier_and_deciding_reason(changed_files)
    posted_reviews = [review for page in review_pages for review in page if review["state"] != "PENDING"]
    inline_counts = {}
    for page in comment_pages:
        for comment in page:
            review_id = comment["pull_request_review_id"]
            inline_counts[review_id] = inline_counts.get(review_id, 0) + 1
    earlier_reviews = [review for review in posted_reviews if review["commit_id"] != head]
    earlier_heads = {review["commit_id"] for review in earlier_reviews}
    earlier = max(earlier_reviews, key=lambda review: (review["submitted_at"], review["id"]))["commit_id"] if earlier_reviews else None
    replaced_pull_requests = replaced_pull_requests_with_reviewed_head_counts(
        number, github_repository, pull_request.get("body"))
    posting_rule, posting_reason = posting_rule_and_reason_for_author(pull_request["author"]["login"])
    named_records = named_cold_read_records_with_target_texts(pull_request.get("body"))
    plan = {
        "pull_request": number, "title": pull_request["title"], "url": pull_request["url"], "state": pull_request["state"],
        "head": head, "base_branch": base_branch, "diff_base": diff_base, "diff_base_reason": diff_base_reason,
        "merge_base": merge_base, "origin_main": origin_main, "base_branch_behind_github_warning": warning,
        "merged_tree": merged_tree_against_origin_main(
            repository, pull_request, github_mergeable_reread_runner_bound_to_repository_factory(github_repository)),
        "author": pull_request["author"]["login"],
        "posting_rule": posting_rule, "posting_rule_reason": posting_reason, "tier": tier, "tier_decided_by": tier_reason,
        "round": len(earlier_heads) + 1 + sum(replaced["reviewed_heads"] for replaced in replaced_pull_requests),
        "replaced_pull_requests": replaced_pull_requests, "fix_round": bool(earlier_heads), "earlier_reviewed_head": earlier,
        "delta_range": f"{earlier}..{head}" if earlier else None, "delta_tier": None, "delta_tier_decided_by": None,
        "delta_files_restricted_to_pull_request_files": False, "delta_only_review_applies": None,
        "delta_only_review_reasons": [], "reviews": [
            {"id": review["id"], "node_id": review["node_id"], "author": review["user"]["login"], "state": review["state"],
             "head": review["commit_id"], "head_relation": "current head" if review["commit_id"] == head else "earlier head",
             "inline_comments": inline_counts.get(review["id"], 0)} for review in posted_reviews],
        "changed_files": changed_files, "delta_files": [],
        "test_files_to_run": test_files_to_run_for_changed_files(repository, head, changed_files),
        "tool_message_to_agent_text_whole_pull_request": entries_with_fast_read_commands(
            changed_tool_message_to_agent_text_entries(repository, merge_base, head, changed_files), named_records),
        "named_cold_read_records": [{"path": record["path"], "problem": record["problem"]} for record in named_records],
        "tool_message_to_agent_text_delta": [],
    }
    if earlier:
        plan["delta_only_review_applies"] = False
        if not commit_is_in_repository(repository, earlier):
            plan["delta_only_review_reasons"] = [f"the earlier reviewed head {earlier} is not in this repository: the branch was force-pushed, or it was not fetched"]
        else:
            merge_commits = required_git_output(repository, "rev-list", "--merges", "--first-parent", f"{earlier}..{head}").splitlines()
            rewritten = not commit_is_ancestor_of(repository, earlier, head)
            earlier_merge_base = (required_git_output(repository, "merge-base", diff_base, earlier)
                                  if merge_commits or rewritten else None)
            reasons = plan["delta_only_review_reasons"]
            if merge_commits:
                reasons.append("the delta holds merge commit(s): " + ", ".join(commit[:12] for commit in merge_commits))
            if rewritten:
                reasons.append("the branch's history was rewritten")
            try:
                delta_files = changed_files_with_classes_and_tiers(
                    repository, earlier, head, hook_registration_old_revision=diff_base,
                    code_review_markdown_paths=code_review_markdown_paths)
                earlier_files = (changed_files_with_classes_and_tiers(
                    repository, earlier_merge_base, earlier, code_review_markdown_paths=code_review_markdown_paths)
                                 if earlier_merge_base else [])
            # The head and the base were read above, so only the earlier head's side can be unreadable here, and
            # no fix on the branch changes a commit already reviewed; the whole pull request is reviewed instead.
            except BashGuardHooksDispatcherGuardListUnreadableAtRevision as error:
                reasons.append(
                    f"the Bash guard hooks dispatcher's guard list at {error.revision}, on the earlier reviewed head's "
                    f"side, could not be read ({error.problem}), so which files were registered hooks there is not known")
                return plan
            if merge_commits or rewritten:
                own_paths = {entry["path"] for entry in changed_files + earlier_files}
                delta_files = [entry for entry in delta_files if entry["path"] in own_paths]
                plan["delta_files_restricted_to_pull_request_files"] = True
            plan["delta_files"] = delta_files
            plan["tool_message_to_agent_text_delta"] = entries_with_fast_read_commands(
                changed_tool_message_to_agent_text_entries(repository, earlier, head, delta_files), named_records)
            plan["delta_tier"], plan["delta_tier_decided_by"] = review_tier_and_deciding_reason(delta_files)
            plan["delta_only_review_applies"] = not reasons
    return plan


def merged_tree_summary(merged_tree, base_branch):
    verdict = merged_tree[MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT_FIELD]
    if merged_tree["error"]:
        git_answer = "git merge-tree could not compute the merged tree: " + merged_tree["error"]
    elif merged_tree["conflicting_paths"]:
        return f"{verdict} with origin/main in: " + ", ".join(merged_tree["conflicting_paths"])
    elif merged_tree[GIT_MERGE_TREE_FOUND_CONFLICT_FIELD]:
        return f"{verdict} with origin/main: git merge-tree exits 1 but names no conflicted path"
    else:
        git_answer = "git merge-tree merges cleanly into tree " + merged_tree["tree"]
    github_answer = (f"GitHub not asked, since its mergeable is about merging into {base_branch}, not main"
                     if base_branch != "main" else
                     {"CLEAN": "GitHub reports MERGEABLE", "CONFLICT": "GitHub reports CONFLICTING",
                      "UNKNOWN": "GitHub reports UNKNOWN",
                      "UNREADABLE": "gh could not read GitHub's mergeable again"}[verdict])
    return f"{verdict}: {github_answer}; {git_answer}"


def review_summary_line(review):
    return (f"{review['id']} {review['author']} {review['state']} on {review['head'][:12]} "
            f"({review['head_relation']}), {review['inline_comments']} inline comments; node id {review['node_id']}")


def plan_fact_lines(plan):
    lines = [f"head: {plan['head']}", f"base branch: {plan['base_branch']}",
             f"diff base: {plan['diff_base']} ({plan['diff_base_reason']})", f"merge base: {plan['merge_base']}",
             f"origin/main: {plan['origin_main']}" + (f"; WARNING: {plan['base_branch_behind_github_warning']}" if plan['base_branch_behind_github_warning'] else ""),
             f"merged tree: {merged_tree_summary(plan['merged_tree'], plan['base_branch'])}", f"author: {plan['author']}",
             f"posting rule: {plan['posting_rule']}" + (f" ({plan['posting_rule_reason']})" if plan['posting_rule_reason'] else ""),
             f"tier: {plan['tier']}", f"  decided by: {plan['tier_decided_by']}",
             f"round: {plan['round']}" + (" (a fix round)" if plan['fix_round'] else "")]
    lines.extend(f"  carried over by #replaces: {replaced['reviewed_heads']} reviewed heads of {replaced['url']}"
                 for replaced in plan["replaced_pull_requests"])
    lines.extend(f"named cold-read-record not used: {record['path']}, because {record['problem']}; "
                 "the strings it would cover keep their cold-read-fast-read commands"
                 for record in plan["named_cold_read_records"] if record["problem"])
    if plan["fix_round"]:
        lines.extend([f"  earlier reviewed head: {plan['earlier_reviewed_head']}", f"  delta range: {plan['delta_range']}"
                      + (" (files restricted to the pull request's own files)" if plan['delta_files_restricted_to_pull_request_files'] else ""),
                      f"  delta tier: {plan['delta_tier'] or 'not available'}"])
        if plan["delta_tier_decided_by"]:
            lines.append(f"    decided by: {plan['delta_tier_decided_by']}")
        if plan["delta_only_review_applies"]:
            lines.append(f"  delta-only review: applies: review only {plan['delta_range']}")
        else:
            lines.append("  delta-only review: does not apply:")
            lines.extend(f"    - {reason}" for reason in plan["delta_only_review_reasons"])
    return lines


def changed_lines_for_agent_text_entry(entry):
    if entry["old_text"] is None or entry["new_text"] is None:
        return None
    old_lines = entry["old_text"].splitlines()
    new_lines = entry["new_text"].splitlines()
    if max(len(old_lines), len(new_lines)) <= 8:
        return None
    return list(difflib.unified_diff(old_lines, new_lines, lineterm="", n=2))[2:]


PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE = "needs the user's approval unless it is a cosmetic-change, as `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md` defines one: this is a prompt, text the program hands an agent as its instructions"
PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_WITH_COSMETIC_CHANGE_NEEDING_NO_APPROVAL_LINE = "cosmetic-change, needs no approval: this prompt changed only in whitespace at line ends or in the number of blank lines between its paragraphs"


def approval_label_for_agent_text_entry(entry):
    if entry["cosmetic_change_needs_no_approval"]:
        return PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_WITH_COSMETIC_CHANGE_NEEDING_NO_APPROVAL_LINE
    if entry["needs_user_approval"]:
        return PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE
    return None


def render_text_agent_entries(entries):
    lines = []
    for entry in entries:
        lines.append(f"  {entry['path']}:{entry['line']} {entry['label']}")
        lines.append("    " + fast_read_line_for_agent_text_entry(entry))
        if approval_label_for_agent_text_entry(entry):
            lines.append("    " + approval_label_for_agent_text_entry(entry))
        changed_lines = changed_lines_for_agent_text_entry(entry)
        if changed_lines is not None:
            lines.append("    changed lines:")
            lines.extend("      " + line for line in changed_lines)
            continue
        for field, label in (("old_text", "old"), ("new_text", "new")):
            text_lines = (entry[field] if entry[field] is not None else "none").split("\n")
            lines.append(f"    {label}: {text_lines[0]}")
            lines.extend("         " + line for line in text_lines[1:])
    return lines or ["  none"]


def render_pull_request_review_plan_text(plan):
    lines = [f"pull request {plan['pull_request']}: {plan['title']} ({plan['state']})", f"url: {plan['url']}", *plan_fact_lines(plan), "reviews:"]
    lines.extend(["  " + review_summary_line(review) for review in plan["reviews"]] or ["  none"])
    for heading, files in [("changed files", plan["changed_files"])] + ([("delta files", plan["delta_files"])] if plan["fix_round"] else []):
        lines.append(heading + ":")
        lines.extend([f"  {entry['class']:<8} {entry['tier']:<15} {entry['path']} ({entry['status']}): {entry['reason']}" for entry in files] or ["  none"])
    lines.append("test files to run:")
    lines.extend(["  " + path for path in plan["test_files_to_run"]] or ["  none"])
    lines.append(f"tool-message-to-agent text, whole pull request ({plan['merge_base'][:12]}..{plan['head'][:12]}):")
    lines.extend(render_text_agent_entries(plan["tool_message_to_agent_text_whole_pull_request"]))
    if plan["fix_round"]:
        lines.append(f"tool-message-to-agent text, this round's delta ({plan['earlier_reviewed_head'][:12]}..{plan['head'][:12]}):")
        lines.extend(render_text_agent_entries(plan["tool_message_to_agent_text_delta"]))
    return "\n".join(lines) + "\n"


def markdown_fenced_text_lines(text, info_string=""):
    text = "none" if text is None else text
    longest_backtick_run = max((len(match[0]) for match in re.finditer(r"`+", text)), default=0)
    fence = "`" * max(3, longest_backtick_run + 1)
    return [fence + info_string, text, fence]


def render_pull_request_brief_skeleton(plan):
    lines = [f"## Pull request {plan['pull_request']}: {plan['title']}", "", plan["url"], ""]
    lines.extend("- " + line.strip().removeprefix("- ") for line in plan_fact_lines(plan))
    lines.extend(["", "### Reviews", ""])
    lines.extend(["- " + review_summary_line(review) for review in plan["reviews"]] or ["none"])
    for heading, entries in [("Changed files", plan["changed_files"])] + ([("Delta files", plan["delta_files"])] if plan["fix_round"] else []):
        lines.extend(["", "### " + heading, ""])
        lines.extend([f"- {entry['path']} ({entry['status']}): {entry['class']}, {entry['tier']}; {entry['reason']}" for entry in entries] or ["none"])
    lines.extend(["", "### Test files to run", ""])
    lines.extend(["- " + path for path in plan["test_files_to_run"]] or ["none"])
    lines.extend(["", "### Tool-message-to-agent text", ""])
    groups = [("Whole pull request", plan["merge_base"], plan["tool_message_to_agent_text_whole_pull_request"])]
    if plan["fix_round"]:
        groups.append(("This round's delta", plan["earlier_reviewed_head"], plan["tool_message_to_agent_text_delta"]))
    for heading, old_revision, entries in groups:
        lines.extend([f"#### {heading} ({old_revision[:12]}..{plan['head'][:12]})", ""])
        if not entries:
            lines.extend(["none", ""])
        for entry in entries:
            lines.extend([f"{entry['path']}:{entry['line']} {entry['label']}", "",
                          *markdown_fenced_text_lines(fast_read_line_for_agent_text_entry(entry)), ""])
            if approval_label_for_agent_text_entry(entry):
                lines.extend([approval_label_for_agent_text_entry(entry), ""])
            changed_lines = changed_lines_for_agent_text_entry(entry)
            if changed_lines is not None:
                lines.extend(["changed lines:", *markdown_fenced_text_lines("\n".join(changed_lines), "diff"), ""])
            else:
                lines.extend(["Old:", *markdown_fenced_text_lines(entry["old_text"]), "", "New:",
                              *markdown_fenced_text_lines(entry["new_text"]), ""])
    return "\n".join(lines + ["### What to check", "", ""])


def write_brief_skeleton_exclusively(path, text):
    try:
        with open(path, "x", encoding="utf-8") as handle:
            handle.write(text)
    except FileExistsError as failure:
        raise ReviewPlanRefusal(f"the brief skeleton at {path} already exists, so writing it was stopped to preserve the seat's checks.\n"
                                "To write another skeleton: choose a new --brief-skeleton path.") from failure
    except OSError as failure:
        raise ReviewPlanRefusal(f"the brief skeleton at {path} could not be written: {failure.strerror}.\n"
                                "If the directory is missing or unwritable: choose an existing writable directory, then run this again.") from failure


def build_review_plan_argument_parser():
    parser = RefusingArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    many_inputs.repeatable_command_line_option_add(
        parser, "--pull-request", type=int, required=True, metavar="N",
        help="the pull request to plan; give it once for each of several to plan them in turn")
    parser.add_argument("--repository", type=Path, default=Path.cwd(), metavar="DIR")
    parser.add_argument("--github-repository", default="nedsnodes/nedsnodes", metavar="OWNER/NAME")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--brief-skeleton", type=Path, metavar="PATH")
    parser.add_argument("--overview-write-architecture-overview-claim-check-report-directory", type=Path, metavar="DIR",
                        default=overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_REPORT_DIRECTORY)
    return parser


def merge_lane_planning_a_review():
    """The reviewing merge-lane that runs this program, which the agent-seat launchers name in
    GIT_AUTHOR_NAME, or None."""
    lane = os.environ.get("GIT_AUTHOR_NAME")
    return lane if lane in next_review.MERGE_LANE_PULL_REQUEST_REVIEW_ASSIGNEE_AGENT_SEATS_IN_TIE_ORDER else None


def next_line_refusal_message(lane, number):
    """The refusal when pull request `number` is not the one the lane's NEXT: line names, else None.
    When the list program fails, print its failure and return None, so that the plan refuses only
    what it refuses without the NEXT: line."""
    command = [sys.executable, str(MERGE_LANE_OPEN_PRS_WATCH_AND_REVIEWER_ASSIGN_PROGRAM), "--merge-lane-pr-review-assignments-list-for", lane]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False,
                                timeout=MERGE_LANE_OPEN_PRS_WATCH_AND_REVIEWER_ASSIGN_PROGRAM_TIMEOUT_SECONDS)
        failure = (f"exited {result.returncode}: {(result.stderr or result.stdout).strip() or 'with no output'}"
                   if result.returncode else None)
        if failure is None:
            next_number = next_review.next_pull_request_to_review_number_parsed_from_merge_lane_review_assignments_list_output(result.stdout)
            if next_number == number:
                return None
            return (f"pull request {number} is not the one {lane} reviews next: the NEXT: line of "
                    f"`{shlex.join(command)}` names {'no pull request' if next_number is None else f'pull request {next_number}'}, "
                    f"so no plan was computed.\n"
                    f"Run that command, and review the pull request its NEXT: line names; when it names none, "
                    f"no pull request of yours is ready for review.")
    except (OSError, subprocess.SubprocessError) as error:
        failure = f"did not finish: {type(error).__name__}: {error}"
    except ValueError as error:
        failure = f"exited 0, but {error}"
    print(f"pull-request-review-plan: {lane}'s NEXT: line, which names the pull request {lane} reviews next, could "
          f"not be read, because `{shlex.join(command)}` {failure}\nThis plan was computed without checking that pull "
          f"request {number} is that one; go on with it.\nSend merge-lane-2, which runs the open pull request watcher, "
          f"this whole message with the SendMessage tool.", file=sys.stderr)
    return None


def review_under_way_recorded(lane, number, head, rerun):
    """Record the lane's review of pull request `number` at `head` as under way; raise ReviewPlanRefusal
    when the record cannot be written. rerun is the command that runs this plan again."""
    path = next_review.review_under_way_record_path(next_review.MERGE_LANE_PULL_REQUEST_REVIEW_ASSIGNMENTS_DEFAULT_FILE, lane)
    try:
        next_review.review_under_way_record_write(
            path, number, head, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except OSError as error:
        raise ReviewPlanRefusal(
            f"{lane}'s review of pull request {number} could not be recorded as under way in {path} ({error}), so "
            f"no plan is printed. The record keeps pull request {number} as {lane}'s NEXT: line until the review is "
            f"posted; without it, a fix-round or high-priority pull request arriving mid-review would move the NEXT: "
            f"line, and the posting program, which plans the review again, would be refused.\n"
            f"Send merge-lane-2, which owns that directory, this whole message with the SendMessage tool, and start no "
            f"review until it answers.\n"
            f"Once merge-lane-2 says the record can be written, run `{rerun}` again.") from error


def review_plan_of_one_pull_request_print(arguments, number):
    """Print the plan of pull request `number`, as the module docstring says; its exit code."""
    arguments = argparse.Namespace(**{**vars(arguments), "pull_request": number})
    try:
        if arguments.pull_request <= 0:
            raise ReviewPlanRefusal(f"--pull-request is not positive ({arguments.pull_request}), so no plan was computed.\n"
                                    "To select a pull request: use a positive integer, then run this again.")
        if arguments.brief_skeleton is not None:
            if os.path.lexists(arguments.brief_skeleton):
                raise ReviewPlanRefusal(f"the brief skeleton at {arguments.brief_skeleton} already exists, so writing it was stopped to preserve the seat's checks.\n"
                                        "To write another skeleton: choose a new --brief-skeleton path.")
            if not arguments.brief_skeleton.parent.is_dir():
                raise ReviewPlanRefusal(f"the directory for brief skeleton {arguments.brief_skeleton} does not exist, so no skeleton was written.\n"
                                        "To write a skeleton: choose an existing directory, then run this again.")
        lane = (merge_lane_planning_a_review()
                if arguments.github_repository.lower() == NEXT_LINE_CHECKED_GITHUB_REPOSITORY else None)
        if lane is not None:
            refusal = next_line_refusal_message(lane, arguments.pull_request)
            if refusal is not None:
                raise ReviewPlanRefusal(refusal)
        plan = compute_pull_request_review_plan(arguments)
        if lane is not None and plan["state"] == "OPEN":
            review_under_way_recorded(lane, arguments.pull_request, plan["head"], review_plan_rerun_command_line(arguments))
        if arguments.brief_skeleton is not None:
            write_brief_skeleton_exclusively(arguments.brief_skeleton, render_pull_request_brief_skeleton(plan))
        sys.stdout.write(json.dumps(plan, indent=2) + "\n" if arguments.json else render_pull_request_review_plan_text(plan))
        missing = plan_entries_missing_fast_read_command(plan)
        if missing:
            print(missing_fast_read_commands_message(
                missing, None if arguments.json else json_rerun_command_line(arguments)), file=sys.stderr)
            return PLAN_PRINTED_WITH_MESSAGES_MISSING_FAST_READ_COMMAND_EXIT_STATUS
        return 0
    except BashGuardHooksDispatcherGuardListUnreadableAtRevision as refusal:
        print("pull-request-review-plan: " + pull_request_review_plan_refusal_message_for_unreadable_bash_guard_hooks_dispatcher_guard_list(
            refusal, review_plan_rerun_command_line(arguments)), file=sys.stderr)
        return 1
    except ReviewPlanPullRequestContentRefusal as refusal:
        print(f"pull-request-review-plan: {refusal}", file=sys.stderr)
        return PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS
    except ReviewPlanRefusal as refusal:
        print(f"pull-request-review-plan: {refusal}", file=sys.stderr)
        return 1


def main(argv=None):
    try:
        arguments = build_review_plan_argument_parser().parse_args(argv)
        if re.fullmatch(r"[^/\s]+/[^/\s]+", arguments.github_repository) is None:
            raise ReviewPlanRefusal("--github-repository is not OWNER/NAME, so no plan was computed.\n"
                                    "To select a GitHub repository: pass OWNER/NAME, then run this again.")
        if arguments.brief_skeleton is not None and len(arguments.pull_request) > 1:
            raise ReviewPlanRefusal("--brief-skeleton names one file, and more than one --pull-request was given, so no plan was computed.\n"
                                    "To write a skeleton: run this again for one --pull-request at a time, each with its own --brief-skeleton path.\n"
                                    "To print the plans without a skeleton: run this again without --brief-skeleton.")
    except ReviewPlanRefusal as refusal:
        print(f"pull-request-review-plan: {refusal}", file=sys.stderr)
        return 1
    return many_inputs.each_input_run_in_turn_output_under_input_name_header_and_highest_exit_code(
        "--pull-request", arguments.pull_request,
        lambda number: review_plan_of_one_pull_request_print(arguments, number),
        exit_code_when_input_did_not_finish=2)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as defect:
        print(f"pull-request-review-plan: program defect: {type(defect).__name__}: {defect}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        sys.exit(2)
