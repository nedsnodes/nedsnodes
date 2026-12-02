#!/usr/bin/env python3
"""Post a pull request review, the Claude reviewer's as mac-claude or merge-lane-2's as ned-review-merge, then read it back from GitHub.

Did the review get posted on the named nn-head-commit, as the review file
says? Exits 0 if the review was posted and read back as expected, and with it any
review the same run posts as mac-claude, as below; 2 otherwise.

Usage:
  scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py
      --pull-request N --head-commit SHA
      [--github-account mac-claude|ned-review-merge]
      [--merge-lane-worktrees-and-outputs-directory DIR]
      [--pull-request-review-plan-program PATH]
      [--findings-record-codex-finding-match-program PATH] <review file>

The review file is one JSON object with exactly "verdict", APPROVE or
REQUEST_CHANGES; "body", the review's text; and "comments", a list of inline
comments. A COULD_NOT_REVIEW verdict is refused: nothing is posted for a
review that did not finish.

With --github-account mac-claude, the default, the file is the Claude
reviewer's answer without its "note", which is for merge-lane-2 and never
posted: the shape of merge-lane-pull-request-claude-reviewer-review-schema.json
less "note", each comment with exactly "path", "line" and "body". A file that
still carries "note" is refused, like any other extra key. It is posted with
the token in ~/.config/nedsnodes/mac-claude.token, with the file's verdict.
Its event is the verdict when the pull request's author is ned-review-merge,
because GitHub refuses an approving review from a pull request's author and
merge-lane-2 approves as that account; for any other author the event is
COMMENT, and merge-lane-2 records the verdict itself.

With --github-account ned-review-merge, the file is merge-lane-2's own review,
which restates every finding the round's reviewers raised, each comment with
exactly "path", "line", "body" and "finding_category", one of FINDING_CATEGORIES, the
two grades of merge-lane-2's seat-brief, and may carry "nit": true, which marks a
fix-later finding as a nit; "nit" with any other value, or on a comment of any other grade, is
refused. A comment may instead carry "dropped": true in place of "finding_category", which marks a
finding that merge-lane-2's seat-brief drops: it carries no grade and no one is asked to fix it, so
neither the fix-round program nor the follow-up program lists it. "dropped" with any other value,
beside "finding_category", or beside "nit" is refused. A dropped comment
may also carry "harm": "negligible", saying question 3 of merge-lane-2's seat-brief, which rates the harm
if the finding's failure happens, rates it negligible; "harm" with any other value, or on a comment that
is not dropped, is refused. So a comment carries at most "nit" alone, or "dropped" with or without
"harm"; "nit" never goes with either of the other two. A dropped
comment naming a Codex finding whose hashtag lines in Codex's report answer
`#false_report_of_success_on_failure` yes is refused, since such a failure is never dropped, and so is
one naming a finding whose lines answer `#defect_evidence` record, since its failure has happened,
unless the comment carries "harm": "negligible". It is posted with the merge
account's token, read as
merge-lane-pull-request-helpers-common-options-paths-and-token.py reads it.
Its event is the verdict, except on a pull request ned-review-merge opened,
where GitHub refuses an approving or changes-requesting review from the
author: there the event is COMMENT, the body still opens with the verdict line
and carries every mark below, and the fix-round program reads such a review
that opens with REQUEST_CHANGES as a round. When the review tier of that pull
request's commit runs no Claude reviewer, the same run then posts that verdict
as mac-claude, as the paragraph that starts "The verdict as mac-claude" says. For this file, this
program alone writes what the fix-round program,
pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py,
reads blocking findings by, using that program's BLOCKING_MARKER_PATTERN,
and nits by, using its NIT_MARK, and the category marks that
pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py
reads non-blocking findings by:
- each comment is posted opening with review_comment_opening_mark_for_finding_category() of its
  category: "**Blocks** " for fix-now, the fix-round program's FIX_LATER_FINDING_REVIEW_COMMENT_MARK, "**fix-later** ",
  for fix-later, its NIT_MARK, "**fix-later, nit** ", for a nit, and DROPPED_MARK, "**dropped** ",
  for a dropped finding; a comment whose body already opens with a blocking mark, a category mark,
  the nit mark or the dropped mark, or such a mark under a retired grade name, is refused. A posted review's marks
  of a retired grade name, which reviews already posted carry, are read too: each as the fix-round program's
  RETIRED_FINDING_GRADES_READ_AS_FIX_NOW_OR_FIX_LATER maps it, and RETIRED_FIX_IN_MAINTENANCE_DROPPED_FINDING_REVIEW_COMMENT_MARK as dropped;
- a comment with the same path, line and posted body as an earlier one is
  dropped, since the fix-round program counts such a repost once;
- when N comments are fix-now, N at least 1, the body carries
  "**Blocking: N**" alone on its line, after the verdict line and a blank
  line, the only place the fix-round program's BLOCKING_COUNT_PATTERN reads
  it, and only on merge-lane-2's reviews. No count is written when N is 0;
- after the count, a blank line and the fix-round program's REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_FORMAT
  naming the merge-lane that posts the review, the agent-seat GIT_AUTHOR_NAME names, which
  the fix-round program sends the round's messages to. Every merge-lane posts as
  ned-review-merge, so nothing else on GitHub tells them apart. A review that requests
  changes is refused when GIT_AUTHOR_NAME is not a merge-lane's name, such as merge-lane-1;
- the posted verdict is REQUEST_CHANGES when any comment is fix-now and
  APPROVE otherwise. A file whose verdict is REQUEST_CHANGES with no
  fix-now comment is refused rather than posted as an approval.

merge-lane-2's verdict review answers for every Codex finding on the reviewed
commit. The program reads each codex-review-run-record.json under
<--merge-lane-worktrees-and-outputs-directory>/cx/pr<n>-*/ whose "head_commit"
is --head-commit, as merge-lane-code-review-codex-cell-run-on-pull-request-head.py
writes it, and each finding heading, "- [Codex priority Pn (P0 highest)] ..." or
the older "- [Pn] ...", of the report of each run that exited 0. A report that
is Codex's review object, which a Codex cell older than its conversion wrote, is
read through scripts/code-review-codex-cell.py's conversion first, so its
findings get the ids they would have had in prose; one the conversion refuses is
refused here, with the command that runs the cell again. A report with no finding
heading is refused the same way when it holds text such as '"findings": [{', as
Codex's review object does whether or not it is valid JSON, or when some JSON
value in it decodes to an object with a non-empty "findings" list, as one with
escaped keys does. Not handled: a clean report that quotes such text or such an
object is refused too; the agent then asks merge-lane-2. Then:
- the file's optional "merge_lane_codex_review_finding_grades" lists one
  {"finding": <the id the refusal prints>, "grade": <grade>} per finding, the grade one
  of CODEX_FINDING_GRADES: a grade of FINDING_CATEGORIES, DROPPED_CODEX_FINDING_GRADE for a finding
  merge-lane-2 drops, or "does-not-hold", which alone also takes a one-line "reason".
  The program refuses a finding with no grade, a grade for no finding on this commit, and
  a fix-now or fix-later grade with no comment of that finding_category, or a dropped grade with
  no dropped comment, whose body names the finding as "Codex finding <id>", since the fix-round program and the
  after-merge follow-up program read findings only from comments. It adds the grades to
  the posted body under a heading. Two findings of one report with the same priority and
  heading text get one id, and one grade answers both;
- before the grades are checked, each Codex finding whose text answers `#defect_already_on_main` yes
  goes to
  scripts/findings-record-codex-finding-match-and-row-add-or-decide.py match, which
  answers SAME with the findings record row already holding the finding, or NEW. A SAME
  finding whose text answers `#pull_request_triggers_the_defect` no needs no grade; one
  that answers yes is graded like any other. For each SAME finding, the posted
  body quotes its row's state, grade and decision under a heading, and calls it a possible
  regression when the row is fixed; the row's grade is left out when the body lists the finding
  with a grade of its own. Once every
  grade is accepted, the same program's add adds each NEW finding, with its grade, to the
  findings record, before the review is posted. The success line counts the findings held
  and added, and names each possible regression and possible miss. When either
  subcommand exits nonzero or prints an answer this program cannot read, nothing is
  posted. Only once merge-lane-2's review is confirmed to stand on GitHub does the same
  program's decide record each row a dropped comment names as dropped, while the row is
  still in state new and no comment that is not dropped names its finding;
- a finding with no grade in the file and no findings record row needing none needs no grade
  when a review the merge-lane account posted earlier on the same commit graded it, as when
  a description edit settles a fix-now finding and the next round has no new commit;
  body_with_codex_answers() says when the program reads the pull request's reviews for
  those grades, a retired grade name read as RETIRED_FINDING_GRADES_READ_AS_FIX_NOW_OR_FIX_LATER maps it. A file
  may grade such a finding again, and its grade replaces the earlier one.
  Such a finding that the match answers NEW with no row is added with its earlier grade, and
  the program refuses one that has no grade at all.
  For each one the earlier review graded fix-now, the file's optional
  "merge_lane_codex_review_earlier_fix_now_finding_answers" lists
  {"finding": <id>, "answer": "settled" or "still-open"}: the program refuses a file that
  answers neither, an answer for any other finding, and an APPROVE file that answers
  still-open; a still-open finding is then held open as a fix-now grade is, with its
  comment. The posted body lists each earlier-graded finding under the graded-findings
  heading with its earlier grade and review, and for fix-now its answer, so that only
  a comment, never that list, holds a finding open;
- a run that found nothing, or exited nonzero, needs no grade, and the review posts as
  it would without this check;
- when no run record names the commit, the program reads the commit's review tier from
  pull-request-review-plan.py --json, the delta tier when the plan says a delta-only
  review applies. At no-reviewer-tier no Codex run belongs to the review, and it posts
  as it would without this check, unless the file grades Codex findings, which it then
  refuses. At any other tier the program refuses until the Codex cell has run on the
  commit, with or without grades in the file, and prints the command that runs it from
  the plan's base, the earlier reviewed head when a delta-only review applies, the merge
  base otherwise, naming the commit so the run refuses a pr<n>-head worktree at another one.
  A plan that fails, or does not give a known tier for this
  commit, also refuses, since the program then cannot tell whether a run belongs.

merge-lane-2's review file may instead be exactly {"body": ...}, a review with
no verdict, posted as COMMENT with the body as written, for the review
scripts/merge-gate.sh asks for when the pull request has activity after
reviewed-since: one saying what merge-lane-2 read. The program asks the gate's
own check, merge-gate.sh --print-new-activity-count-after-reviewed-since-bound,
how much was posted or edited after reviewed-since, which the gate works out
itself, and refuses the file when the answer is nothing, since a verdict
review is then what is due.

GitHub refuses a whole review when one inline comment is on a line outside the
pull request's diff, so each comment whose path and line are not on the new
side of the diff GitHub reports for the pull request is moved into the body,
under a heading, as `path:line: comment`, each line of the comment after its
first indented, so that no line of a comment's text can be read back as the
start of another; the success line ends with how many were moved. A file whose diff GitHub does not show, such as a binary
file, takes no inline comments. A fix-now comment moved into the body
still counts in N but carries no inline mark; the fix-round program refuses a
round whose review's body holds one, instead of missing the finding.

The verdict as mac-claude: merge-lane-2's verdict review on a pull request
ned-review-merge opened is a COMMENT, so the verdict GitHub counts must come
from mac-claude. Once the Codex checks above pass, the program reads the
commit's review tier from pull-request-review-plan.py --json, the delta tier
when a delta-only review applies. At a tier that runs a Claude reviewer, that
reviewer posts the verdict. At any other, the program posts merge-lane-2's
review and then, with mac-claude's token, the same verdict as an approval or a
request for changes whose body is the verdict line and one line, which names
the merge-lane GIT_AUTHOR_NAME names and the review it posted, and says no
Claude reviewer ran; it has no inline comments, so the fix-round program reads
each finding once. The plan, mac-claude's token and GIT_AUTHOR_NAME are checked
before anything is posted. merge-lane-2's review there ends with the review
file's SHA-256 in an HTML comment. When the latest ned-review-merge verdict
review on the commit carries the review file's SHA-256, the run is a rerun: it
posts no second copy, and posts as mac-claude only when no approval or request
for changes by mac-claude there, whichever gives the same verdict, names that
review. When posting as mac-claude fails, the message says that
ned-review-merge's review stands, and the program exits 2. A case not handled:
activity posted between ned-review-merge's review and a mac-claude approval that
a rerun posts later. merge-gate.sh works out reviewed-since as the later
approval's time, both for its activity count and when the merge batch runs it,
so it misses that activity: a review with no verdict that answers it is refused
when no activity came after the later approval, and the merge is not refused for it. The remedy is a fresh verdict review:
change the review file, then run this program again, so that both are posted anew.

The body starts with a line APPROVE or REQUEST_CHANGES, so the verdict shows
even when the review is posted as a comment.

For a review with a verdict, the success line also counts the reviewer's findings
that lack, or leave unanswered, one of the hashtag lines docs/agents/pr-reviewer-instructions.md asks
each finding on code to end with, FINDING_FACT_LINE_HASHTAGS, and names each such finding and the hashtags it
lacks; a line that starts with the older label a hashtag replaced, from FINDING_FACT_LINE_OLDER_LABELS, counts
as that hashtag's line. The findings are the comments of the
Claude reviewer's file, and for merge-lane-2's review, the Codex findings on the
commit, each finding's text running from its heading to the next one. The posted review is then read
back by the id GitHub returned, and its state and commit must be the ones
asked for.

An interrupt or SIGTERM during the post or the read-back kills gh and exits 2,
saying the review may or may not be posted if it came during the post, and
that review <id> was posted if it came after GitHub returned the id.
"""

import argparse
import functools
import hashlib
import importlib.util
import json
import os
import re
import shlex
import signal
import subprocess
import sys
from pathlib import Path


def load_program(file_name, module_name):
    spec = importlib.util.spec_from_file_location(
        module_name, Path(__file__).resolve().with_name(file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = load_program("merge-lane-pull-request-helpers-common-options-paths-and-token.py",
                      "merge_lane_pull_request_helpers_common")
codex_cell = load_program("code-review-codex-cell.py", "code_review_codex_cell")
fix_round = load_program(
    "pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-"
    "answered-check.py", "pull_request_fix_round_author_brief")

REPOSITORY = "nedsnodes/nedsnodes"
MAC_CLAUDE_ACCOUNT = "mac-claude"
MERGE_LANE_ACCOUNT = "ned-review-merge"
POSTED_VERDICTS = ("APPROVE", "REQUEST_CHANGES")
MERGE_GATE = Path(__file__).resolve().with_name("merge-gate.sh")
NEW_ACTIVITY_COUNT_OPTION = "--print-new-activity-count-after-reviewed-since-bound"
# The two grades of a finding; only the first blocks. A program after the post reads each grade only from
# comments, so a Codex finding graded with either needs one.
BLOCKING_CATEGORY = "fix-now"
FIX_LATER_CATEGORY = "fix-later"
FINDING_CATEGORIES = (BLOCKING_CATEGORY, FIX_LATER_CATEGORY)
# The only grade a finding marked "nit" may have.
NIT_CATEGORY = FIX_LATER_CATEGORY
DROPPED_MARK = "**dropped** "
RETIRED_FIX_IN_MAINTENANCE_DROPPED_FINDING_REVIEW_COMMENT_MARK = "**fix-in-maintenance, dropped** "
# The findings record row state a dropped finding's row is decided as, one of the findings record program's
# FINDINGS_RECORD_ROW_STATES.
DROPPED_FINDINGS_RECORD_ROW_STATE = "decided-not-worth-fixing"
# A Codex finding whose fact lines give one of these answers is not dropped: a failure reports success, or it
# has happened. Answers are read as codex_finding_fact_line_answers() normalizes them, by their start,
# since a record answer goes on to cite the record.
DROPPED_FINDING_REFUSING_FACT_LINE_ANSWERS = (("#false_report_of_success_on_failure", "yes"),
                                              ("#defect_evidence", "record"))
# The refusing answers a dropped comment's "harm": NEGLIGIBLE_HARM lifts: a failure that has happened may still
# be dropped when its harm is negligible.
NEGLIGIBLE_HARM = "negligible"
DROPPED_FINDING_FACT_LINE_ANSWERS_NEGLIGIBLE_HARM_ALLOWS = (("#defect_evidence", "record"),)
BLOCKING_MARK = "**Blocks** "
BLOCKING_COUNT_FORMAT = "**Blocking: {count}**"
DOES_NOT_HOLD_GRADE = "does-not-hold"
DROPPED_CODEX_FINDING_GRADE = "dropped"
CODEX_FINDING_GRADES = (*FINDING_CATEGORIES, DROPPED_CODEX_FINDING_GRADE, DOES_NOT_HOLD_GRADE)
CODEX_FINDING_GRADES_KEY = "merge_lane_codex_review_finding_grades"
MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY = "merge_lane_codex_review_earlier_fix_now_finding_answers"
SETTLED_ANSWER, STILL_OPEN_ANSWER = "settled", "still-open"
NO_REVIEWER_TIER = "no-reviewer-tier"
REVIEW_TIER_THAT_RUNS_CLAUDE_REVIEWER = "claude-and-codex-review-and-head-tests-tier"
REVIEW_TIERS_THAT_RUN_CODEX = ("codex-review-and-head-tests-tier", REVIEW_TIER_THAT_RUNS_CLAUDE_REVIEWER)
REVIEW_PLAN_PROGRAM = Path(__file__).resolve().with_name("pull-request-review-plan.py")
# The plan prints its JSON and exits 3 when a message in it has no fast-read command; its tier still holds.
REVIEW_PLAN_EXIT_CODES_WITH_A_PLAN = (0, 3)
# The plan makes several GitHub reads and a diff of the pull request.
REVIEW_PLAN_TIMEOUT_SECONDS = 300
CODEX_FINDING_HEADING = re.compile(r"^- \[(?:Codex priority )?(P[0-3])(?: \(P0 highest\))?\] (.+)$")
# The review worktree's own path differs between runs on the same commit.
CODEX_FINDING_WORKTREE_PATH = re.compile(r"\S*/pr\d+-head/")
CODEX_REPORT_PROVENANCE_COMMENT = re.compile(r"\A<!--.*?-->\n?", re.DOTALL)
CODEX_REVIEW_OBJECT_NON_EMPTY_FINDINGS_LIST_REGEX = re.compile(r'"findings"\s*:\s*\[\s*\{')
CODEX_GRADES_BODY_HEADING = "**Codex findings graded:**"
FINDINGS_RECORD_BODY_HEADING = "**Codex findings the findings record already holds:**"
FINDINGS_RECORD_CODEX_FINDING_MATCH_PROGRAM = Path(__file__).resolve().with_name(
    "findings-record-codex-finding-match-and-row-add-or-decide.py")
# docs/agents/pr-reviewer-instructions.md asks a reviewer to end each finding on code with these hashtag lines.
FINDING_FACT_LINE_HASHTAGS = ("#defect_already_on_main", "#pull_request_triggers_the_defect",
                              "#false_report_of_success_on_failure", "#defect_evidence")
# Reviewers may still write the labels the hashtags replaced, each followed by a colon.
FINDING_FACT_LINE_OLDER_LABELS = {"Main has it": "#defect_already_on_main",
                                  "This pull request makes it happen": "#pull_request_triggers_the_defect",
                                  "Reports success on failure": "#false_report_of_success_on_failure",
                                  "Shown by": "#defect_evidence"}
# A hashtag, with or without its closing `#`, or a label may open a list item of any kind and sit inside code or bold marks, and a label's colon
# may sit inside or outside them.
FINDING_FACT_LINE = re.compile(
    r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?[`*_]*(?:("
    + "|".join(re.escape(hashtag) for hashtag in FINDING_FACT_LINE_HASHTAGS)
    + r")#?(?!\w)|("
    + "|".join(re.escape(label) for label in FINDING_FACT_LINE_OLDER_LABELS)
    + r")[`*_]*:)(.*)$", re.MULTILINE)
FINDING_FACT_LINE_MARKS_AND_SPACE = re.compile(r"[`*_\s]")
OUTSIDE_THE_DIFF_HEADING = fix_round.OUTSIDE_THE_DIFF_HEADING
OUTSIDE_THE_DIFF_LINE_FORMAT = "- `{path}:{line}`: {body}"
OUTSIDE_THE_DIFF_LINE_PATTERN = fix_round.OUTSIDE_THE_DIFF_LINE_PATTERN
# Two spaces also keep a continuation line inside its list item when GitHub renders the body.
OUTSIDE_THE_DIFF_CONTINUATION_INDENT = fix_round.OUTSIDE_THE_DIFF_CONTINUATION_INDENT
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
# The state GitHub gives a review posted with each event.
EVENT_STATES = {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED",
                "COMMENT": "COMMENTED"}
# Ends merge-lane-2's review when a mac-claude review of its verdict follows, so that a rerun finds it.
REVIEW_FILE_SHA256_BODY_LINE_FORMAT = "<!-- review file SHA-256: {sha256} -->"
# The part of the mac-claude review's line that a rerun finds it by; the ";" ends the review id.
MAC_CLAUDE_VERDICT_REVIEW_NAMES_MERGE_LANE_REVIEW_FORMAT = "gave this verdict in ned-review-merge's review {review_id};"
MAC_CLAUDE_REVIEW_BODY_LINE_NAMING_MERGE_LANE_FORMAT = (
    "{merge_lane} {names_review} no Claude reviewer ran, because the review tier, {tier}, calls for none.")
EXIT_POSTED = 0
EXIT_NOT_POSTED = 2

REVIEW_FILE_UNUSABLE = (
    "review not posted: the review file {path} {reason}.\n"
    "Do not post the review any other way.\n"
    "If the file came from a reviewer's run, "
    "scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py, which ran "
    "the reviewer, should have refused this file instead of handing it to the posting script.\n"
    "In that case, do not run "
    "scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py again, for "
    "any pull request, until the user answers.\n"
    "Tell the user this whole message.")
NO_NEW_ACTIVITY = (
    "review not posted: the review file {path} holds a review with no verdict, which answers only the "
    "gate's refusal for activity after reviewed-since, and scripts/merge-gate.sh finds nothing posted or "
    "edited on pull request {number} after {account}'s latest review or the pin.\n"
    "Do not post the review any other way.\n"
    "If you have reviewed the nn-head-commit, give the file your verdict and findings, in the form this "
    "program's docstring describes, and run the same command again.\n"
    "If the gate refused for new activity, run the gate again: what it counted may have been your own "
    "review.")
NOT_A_MERGE_LANE = (
    "review not posted: {why}, so this program must name the merge-lane that posts the review, "
    "which it takes from GIT_AUTHOR_NAME, but GIT_AUTHOR_NAME is {name!r}, not a merge-lane's name "
    "such as merge-lane-1.\n"
    "Do not post the review any other way.\n"
    "If you are a merge-lane, run the same command again with your agent-seat's name before it, as in "
    "GIT_AUTHOR_NAME=merge-lane-1 python3 scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py ...\n"
    "Otherwise tell the user this message.")
CHANGES_REQUESTED_REVIEW_NAMES_MERGE_LANE = (
    "the review requests changes, and the fix-round program sends the pull request author's messages to the "
    "merge-lane the review's body names")
MAC_CLAUDE_VERDICT_REVIEW_NAMES_MERGE_LANE = (
    "ned-review-merge opened pull request {number} and the review tier runs no Claude reviewer, and the "
    "review this program then posts as mac-claude says which merge-lane gave the verdict")
DROPPED_ROWS_UNTIL_DECIDED_READ_AS_OPEN = (
    "Until the findings record holds a row as dropped, a later review that matches its finding reads the finding "
    "as open.")
DROPPED_ROWS_DECIDE_COMMANDS_FAIL_TWICE = (
    "If one of these commands exits nonzero, run it once more; if it fails again, its row stays open: tell the "
    "user which row, and what the command printed.")
DROPPED_ROWS_NOT_DECIDED_THOUGH_REVIEW_STANDS = (
    "Review {review_id} stands on pull request {number}, but the findings record is not confirmed to hold these "
    "rows as dropped by it:\n{rows}\n"
    + DROPPED_ROWS_UNTIL_DECIDED_READ_AS_OPEN + "\n"
    "Run the command for each row below. Running one for a row already decided is safe, since it records the same "
    "decision again:\n{commands}\n"
    + DROPPED_ROWS_DECIDE_COMMANDS_FAIL_TWICE)
DROPPED_ROWS_NOT_DECIDED_REVIEW_NOT_CONFIRMED = (
    "The findings record does not hold these rows as dropped by this review, because a row is decided only once "
    "the review is confirmed to stand, and this one was not:\n{rows}\n"
    + DROPPED_ROWS_UNTIL_DECIDED_READ_AS_OPEN + "\n"
    "If the message above leads you to find the review on pull request {number}, submitted and not pending, run "
    "the command for each row below:\n{commands}\n"
    + DROPPED_ROWS_DECIDE_COMMANDS_FAIL_TWICE + "\n"
    "If the review is not on pull request {number}, or is there but pending, run none of these commands: the rows "
    "stay open, as the rows of findings no review dropped do.")
DROPPED_ROWS_REVIEW_NOT_TO_BE_POSTED_AGAIN = (
    "Do not post the review again: review {review_id} is on pull request {number}, and a second post adds a "
    "second review.")
DROPPED_ROWS_RERUN_POSTS_ONLY_MAC_CLAUDE_REVIEW = (
    "mac-claude's review with the same verdict is not posted yet. Once the commands above have run, run this "
    "posting program again with the same arguments and the review file unchanged: it finds review {review_id} "
    "standing on pull request {number}, decides no row, and posts only mac-claude's review.")
# The findings record row state of a row that awaits a decision; a dropped finding's row is decided only from it.
FINDINGS_RECORD_ROW_AWAITING_DECISION_STATE = "new"
NOT_POSTED = (
    "review not posted: {reason}.\n"
    "Do not post the review any other way.\n"
    "If the cause above is one you can fix, fix it and run the same command again; otherwise, "
    "tell the user this message.")
POST_FAILED = (
    "review may or may not be posted: posting the review failed: {reason}\n"
    "GitHub may have made the review before the failure, and a second post would add a second "
    "review.\n"
    "Before running this command again, list {account}'s reviews on commit {head} of pull "
    "request {number}:\n"
    "  gh api --paginate 'repos/{repository}/pulls/{number}/reviews' --jq "
    "'.[] | select(.user.login == \"{account}\" and .commit_id == \"{head}\") "
    "| [.id, .state, .html_url] | @tsv'\n"
    "If it lists nothing, run the posting command that printed this message again.\n"
    "If it lists one or more reviews, do not post again: {account} already has a review on this "
    "commit, whether this command's post or an earlier one, and the list gives each one's id and "
    "link.")
POST_FAILED_AND_RERUN_POSTS_ONLY_WHAT_IS_MISSING = (
    "review may or may not be posted: posting the review as {account} failed: {reason}\n"
    "GitHub may have made the review before the failure.\n"
    "Do not post the review any other way.\n"
    "Run the same command again, once, with the review file unchanged: it finds on GitHub what is already "
    "posted and posts only what is missing.\n"
    "If that run fails too, tell the user both messages.")
MERGE_LANE_REVIEW_STANDS_THOUGH_MAC_CLAUDE_REVIEW_FAILED = (
    "review {review_id} by ned-review-merge stands on pull request {number}; the failure below is only of "
    "mac-claude's review with the same verdict.\n")
CODEX_FINDINGS_NOT_GRADED = (
    "review not posted: {count} Codex finding(s) on commit {head} have no grade in the review file "
    "{path}:\n{findings}\n"
    "Add one entry per finding to the file's \"merge_lane_codex_review_finding_grades\" list, as "
    "{{\"finding\": \"<id>\", \"grade\": \"<grade>\"}}, the grade one of {grades}.\n"
    "When a finding does not hold, use the grade does-not-hold and add a one-line \"reason\".\n"
    "Then run the same command again.")
NO_CODEX_RUN_RECORD = (
    "review not posted: no Codex run record under {directory} names commit {head}, and "
    "scripts/pull-request-review-plan.py gives this review {tier}, which runs Codex.\n"
    "Run the Codex cell on this commit from {base_reason}, the base the review plan gives:\n"
    "  {codex_cell_command}\n"
    "Then run this posting command again.")
CODEX_GRADE_WITH_NO_COMMENT = (
    "review not posted: the review file {path} grades {count} Codex finding(s) fix-now, fix-later or dropped, but "
    "has no comment of that \"finding_category\", or for dropped no comment with \"dropped\": true, whose \"body\" "
    "names the finding as \"Codex finding <id>\":\n{findings}\n"
    "The programs that act on such findings, "
    "scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py "
    "and scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py, read findings "
    "only from comments, so the grade alone would leave the finding unacted on.\n"
    "For each finding listed, add to \"comments\" an entry like the others, with \"path\", \"line\", "
    "\"body\" and \"finding_category\", the category being the grade, or \"dropped\": true in place of "
    "\"finding_category\" for a dropped finding, and the body naming the finding anywhere as "
    "\"Codex finding <id>\", such as \"... (Codex finding <id>)\".\n"
    "If the finding does not hold after all, change its grade to does-not-hold with a one-line \"reason\" "
    "instead.\n"
    "Then run this posting command again.\n"
    "From now on, give every Codex finding you grade fix-now, fix-later or dropped a comment of that grade "
    "naming it as \"Codex finding <id>\".")
# How a comment names the Codex finding it carries, the only form the grade check accepts; restated findings are
# compared without it, because a finding's id changes when its line range does.
CODEX_FINDING_ID_MARK_IN_REVIEW_COMMENT_PATTERN = re.compile(r" ?\(?Codex finding ([0-9a-f]{12})\)?")
REVIEW_TIER_UNREADABLE = (
    "review not posted: the review tier of commit {head} could not be read from {program}: {reason}\n"
    "Without the tier, this program cannot tell which reviewers' runs belong to this review.\n"
    "If the text above gives a step, do it, then run the same command again.\n"
    "Otherwise, tell the user this message.")
READ_BACK_FAILED = (
    "review {review_id} was posted, but reading it back failed: {reason}\n"
    "Do not post the review again: it is on the pull request.\n"
    "Check review {review_id} on pull request {number} yourself.")
READ_BACK_FAILED_AND_MAC_CLAUDE_REVIEW_MISSING = (
    READ_BACK_FAILED
    + "\nThen run the same command again with the review file unchanged: mac-claude's review with the same "
      "verdict is not posted yet, and that run posts only it.")
READ_BACK_DIFFERS = (
    "review {review_id} was posted on pull request {number}, but GitHub's copy differs from what "
    "was asked for: {differences}.\n"
    "The review is on the pull request as GitHub kept it: in each difference above, the first "
    "value is what GitHub kept and the second is what was asked for.\n"
    "Do not post the review again: a second post adds a second review and leaves this one as "
    "it is.\n"
    "Look at the review with:\n"
    "  gh api 'repos/{repository}/pulls/{number}/reviews/{review_id}' --jq "
    "'[.state, .commit_id, .html_url] | @tsv'\n"
    "Then tell the user this whole message and what that command printed, and do nothing more "
    "with this review or this pull request's merge until the user answers.")


class ReviewFileUnusable(Exception):
    pass


class GhFailed(Exception):
    pass


class CodexRunRecordUnusable(Exception):
    pass


def codex_grades_of_earlier_reviews_on_commit(reviews, head):
    """{finding id: (grade, review id)} for each Codex finding a review the merge-lane account posted on this
    commit graded under CODEX_GRADES_BODY_HEADING; a later review's grade replaces an earlier one's, since
    GitHub lists reviews oldest first. Only the grades below a body's last line that is exactly
    CODEX_GRADES_BODY_HEADING are read, the ones this program appended, since the reviewer's own text, or a graded
    finding's heading, may quote the heading; a PENDING review, which GitHub shows its author unposted, is skipped.
    Not handled: a body that quotes the heading line after the grades this program appended, or in a review it
    appended none to, as in a Markdown fence; the read starts at the quoted heading, so every grade this program
    appended to that review is skipped, and a grade line quoted right below the heading is read as real.
    A grade's third item is the rest of its line, from which earlier_grade_reason() reads a does-not-hold reason.
    A retired grade name is read as fix_round.RETIRED_FINDING_GRADES_READ_AS_FIX_NOW_OR_FIX_LATER maps it."""
    graded_line = re.compile(r"- ([0-9a-f]{12}) \(P[0-3]\): (" + "|".join(
        map(re.escape, (*CODEX_FINDING_GRADES, *fix_round.RETIRED_FINDING_GRADES_READ_AS_FIX_NOW_OR_FIX_LATER))) + r")(?=[,:])")
    grades = {}
    for review in reviews:
        lines = (review.get("body") or "").splitlines()
        headings = [index for index, line in enumerate(lines) if line == CODEX_GRADES_BODY_HEADING]
        if (review.get("commit_id") != head or (review.get("user") or {}).get("login") != MERGE_LANE_ACCOUNT
                or review.get("state") == "PENDING" or not headings):
            continue
        for line in lines[headings[-1] + 1:]:
            graded = graded_line.match(line)
            if not graded:
                break
            grade = fix_round.RETIRED_FINDING_GRADES_READ_AS_FIX_NOW_OR_FIX_LATER.get(graded[2], graded[2])
            grades[graded[1]] = (grade, review["id"], line[graded.end():])
    return grades


EARLIER_GRADE_LINE_REVIEW_SUFFIX = re.compile(
    rf", graded in review \d+(?:, (?:{SETTLED_ANSWER}|{STILL_OPEN_ANSWER}) in this round)?$")


def earlier_grade_reason(rest, heading):
    """The reason an earlier review's grade line gives before the finding's heading, as a does-not-hold grade
    has one, from the rest of the line after its grade; None when it gives none. A reason that itself ends
    ", graded in review <digits>" loses that ending, because an inherited grade's line ends the same way."""
    return EARLIER_GRADE_LINE_REVIEW_SUFFIX.sub("", rest.removesuffix(f": {heading}")).removeprefix(", ") or None


def pull_request_reviews_read(token, number):
    """The pull request's reviews, oldest first, as GitHub lists them."""
    pages = gh_json(token, ["--paginate", "--slurp", f"repos/{REPOSITORY}/pulls/{number}/reviews?per_page=100"])
    return [review for page in pages for review in page]


def merge_lane_review_posted_from_review_file_id_or_none(reviews, head, sha256_line):
    """The id of the review an earlier run posted as ned-review-merge on this commit from the same review file,
    on a pull request that account opened; None when its latest verdict review there is not that one, since a
    later review replaced its verdict."""
    verdict_reviews = [
        review for review in reviews
        if review["commit_id"] == head and (review["user"] or {}).get("login") == MERGE_LANE_ACCOUNT
        and fix_round.merge_lane_review_verdict_from_review_state_or_comment_review_first_line(
            review, MERGE_LANE_ACCOUNT, MERGE_LANE_ACCOUNT)]
    if verdict_reviews and sha256_line in verdict_reviews[-1]["body"].splitlines():
        return verdict_reviews[-1]["id"]
    return None


def mac_claude_verdict_review_of_merge_lane_review_id_or_none(reviews, head, merge_lane_review_id, verdict):
    """The id of the review an earlier run posted as mac-claude for this ned-review-merge review, giving the
    same verdict; a dismissed one no longer counts on GitHub, so it is missing."""
    names_review = MAC_CLAUDE_VERDICT_REVIEW_NAMES_MERGE_LANE_REVIEW_FORMAT.format(review_id=merge_lane_review_id)
    return next((review["id"] for review in reviews
                 if review["commit_id"] == head and (review["user"] or {}).get("login") == MAC_CLAUDE_ACCOUNT
                 and review["state"] == EVENT_STATES[verdict] and names_review in (review["body"] or "")), None)


def codex_grades_of_earlier_reviews_read(account, number, head):
    """Read the pull request's reviews and return codex_grades_of_earlier_reviews_on_commit's answer, or raise
    CodexRunRecordUnusable naming why they could not be read."""
    try:
        return codex_grades_of_earlier_reviews_on_commit(pull_request_reviews_read(read_token(account), number), head)
    except (GhFailed, KeyError, TypeError, AttributeError) as error:
        raise CodexRunRecordUnusable(
            f"reading pull request {number}'s reviews, to find the Codex findings an earlier review on commit "
            f"{head} graded, failed: {reason_of(error)}")


def read_review_file(path, account):
    """Return (verdict, body, comments, Codex answers, the SHA-256 of the bytes read) from the account's review
    file, verdict None for merge-lane-2's review with no verdict, or raise ReviewFileUnusable. The Codex answers are the file's
    grades of Codex findings and its answers on earlier fix-now ones, as a dict holding
    CODEX_FINDING_GRADES_KEY and MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY when the file has them."""
    try:
        content = path.read_bytes()
        review = json.loads(content.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise ReviewFileUnusable(f"could not be read: {error}")
    except ValueError as error:
        raise ReviewFileUnusable(f"is not JSON: {error}")
    sha256 = hashlib.sha256(content).hexdigest()
    if account == MERGE_LANE_ACCOUNT and isinstance(review, dict) and set(review) == {"body"}:  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        if not isinstance(review["body"], str) or not review["body"].strip():
            raise ReviewFileUnusable("has no \"body\" text")
        return None, review["body"], [], {}, sha256
    codex_answers = {}
    if account == MERGE_LANE_ACCOUNT and isinstance(review, dict):  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        review = dict(review)
        for key in (CODEX_FINDING_GRADES_KEY, MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY):
            if key in review:
                codex_answers[key] = review.pop(key)
        codex_answers_check(codex_answers)
    if not isinstance(review, dict) or set(review) != {"verdict", "body", "comments"}:
        raise ReviewFileUnusable(
            "must hold one JSON object with exactly \"verdict\", \"body\" and \"comments\""
            + (", or, for a review with no verdict, exactly \"body\"" if account == MERGE_LANE_ACCOUNT else ""))
    verdict, body, comments = review["verdict"], review["body"], review["comments"]
    if verdict not in POSTED_VERDICTS:
        raise ReviewFileUnusable(
            f"has the verdict {verdict!r}; only {' and '.join(POSTED_VERDICTS)} are posted")
    if not isinstance(body, str) or not body.strip():
        raise ReviewFileUnusable("has no \"body\" text")
    categorized = account == MERGE_LANE_ACCOUNT  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
    keys = {"path", "line", "body"}
    if not isinstance(comments, list) or not all(
            isinstance(comment, dict) and (set(comment) == keys if not categorized else keys < set(comment) <= keys | {
                "finding_category", "nit", "dropped", "harm"} and ("finding_category" in comment or "dropped" in comment))
            and isinstance(comment["path"], str)
            and isinstance(comment["line"], int) and not isinstance(comment["line"], bool)
            and isinstance(comment["body"], str)
            for comment in comments):
        raise ReviewFileUnusable(
            "has a \"comments\" entry that is not exactly a text \"path\", a number \"line\" and "
            "a text \"body\"" + (", and either a \"finding_category\" with an optional \"nit\": true, or "
                                   "\"dropped\": true with, when the harm is negligible, \"harm\": "
                                   f"\"{NEGLIGIBLE_HARM}\"," if categorized else ",")
            + " with no other keys")
    if not categorized:
        return verdict, body, comments, codex_answers, sha256
    for comment in comments:
        where = f"{comment['path']}:{comment['line']}"
        if "dropped" in comment and "finding_category" in comment:
            raise ReviewFileUnusable(
                f"has a comment on {where} with both \"dropped\": true and a \"finding_category\"; a dropped "
                f"finding carries no grade, so delete whichever of the two keys does not hold")
        if "finding_category" in comment and comment["finding_category"] not in FINDING_CATEGORIES:
            raise ReviewFileUnusable(
                f"has a comment on {where} whose \"finding_category\" is {comment['finding_category']!r}, not one "
                f"of {', '.join(FINDING_CATEGORIES)}")
        if "nit" in comment and comment["nit"] is not True:
            raise ReviewFileUnusable(
                f"has a comment on {where} whose \"nit\" is {comment['nit']!r}; give \"nit\" only as "
                f"the JSON value true, on a nit, a small fix that names no failure, such as a misspelt name, "
                f"and omit the \"nit\" key from any other comment")
        if "nit" in comment and comment.get("finding_category", NIT_CATEGORY) != NIT_CATEGORY:
            raise ReviewFileUnusable(
                f"has a comment on {where} with \"nit\": true whose \"finding_category\" is "
                f"{comment['finding_category']!r}; only a {NIT_CATEGORY} finding can be a nit, so make its "
                f"category {NIT_CATEGORY} or omit the \"nit\" key")
        if "dropped" in comment and comment["dropped"] is not True:
            raise ReviewFileUnusable(
                f"has a comment on {where} whose \"dropped\" is {comment['dropped']!r}; give \"dropped\" only "
                f"as the JSON value true, on a finding your seat-brief drops, and delete the \"dropped\" key from "
                f"any other comment")
        if "harm" in comment and (comment["harm"] != NEGLIGIBLE_HARM or "dropped" not in comment):
            raise ReviewFileUnusable(
                f"has a comment on {where} whose \"harm\" is {comment['harm']!r}"
                + ("" if "dropped" in comment else " and that has no \"dropped\": true")
                + f"; give \"harm\" only as \"{NEGLIGIBLE_HARM}\", on a dropped comment whose finding's harm "
                  f"your seat-brief's question 3, which rates the harm if the failure happens, rates negligible, "
                  f"and delete the \"harm\" key from any other comment")
        if "dropped" in comment and "nit" in comment:
            raise ReviewFileUnusable(
                f"has a comment on {where} with both \"nit\": true and \"dropped\": true; the fix-round fixes a "
                f"nit, and no one is asked to fix a dropped finding, so delete whichever of the two keys does not "
                f"hold")
        mark = fix_round.BLOCKING_MARKER_PATTERN.match(comment["body"].lstrip())
        if mark:
            raise ReviewFileUnusable(
                f"has a comment on {where} whose body already opens with the blocking mark "
                f"{mark.group(0)}; this program writes that mark for each {BLOCKING_CATEGORY} "
                f"comment, so remove the mark from the start of its \"body\"")
        marked = finding_category_and_text_read_from_review_comment_opening_mark(comment["body"])
        if marked:
            raise ReviewFileUnusable(
                f"has a comment on {where} whose body already opens with the category mark "
                f"{review_comment_opening_mark_for_finding_category(marked[0], marked[2], marked[3]).strip()}, or "
                f"its retired grade name's, the "
                f"bold opening that names the finding's grade; this program writes that mark from the comment's "
                f"\"finding_category\", \"nit\" and \"dropped\", so remove the mark from the start of its \"body\"")
    if verdict == "REQUEST_CHANGES" and not any(  # pragma: no mutate, the verdict is APPROVE or REQUEST_CHANGES by now, and APPROVE sorts first, so >= gives what == gives
            comment.get("finding_category") == BLOCKING_CATEGORY for comment in comments):
        raise ReviewFileUnusable(
            f"has the verdict 'REQUEST_CHANGES' but no comment whose \"finding_category\" is "
            f"{BLOCKING_CATEGORY}; this program posts REQUEST_CHANGES only for a fix-now "
            f"comment, so it refuses the file rather than post it as an approval. Give the "
            f"category {BLOCKING_CATEGORY} to each comment that blocks the merge; if no comment "
            f"blocks it, make the verdict APPROVE")
    return verdict, body, comments, codex_answers, sha256


def one_line_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value.splitlines()) == 1


def codex_answers_check(answers):
    """Raise ReviewFileUnusable when the review file's Codex answers are malformed."""
    earlier = answers.get(MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY, [])
    if not isinstance(earlier, list) or not all(
            isinstance(entry, dict) and set(entry) == {"finding", "answer"} and isinstance(entry["finding"], str)
            and entry["answer"] in (SETTLED_ANSWER, STILL_OPEN_ANSWER) for entry in earlier):
        raise ReviewFileUnusable(
            f"has a \"{MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY}\" that is not a list of {{\"finding\": \"<id>\", "
            f"\"answer\": \"{SETTLED_ANSWER}\" or \"{STILL_OPEN_ANSWER}\"}} entries")
    if len({entry["finding"] for entry in earlier}) != len(earlier):
        raise ReviewFileUnusable(f"answers a Codex finding more than once in \"{MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY}\"")
    grades = answers.get(CODEX_FINDING_GRADES_KEY, [])
    if not isinstance(grades, list):
        raise ReviewFileUnusable(f"has a \"{CODEX_FINDING_GRADES_KEY}\" that is not a list")
    seen = set()
    for entry in grades:
        if not isinstance(entry, dict) or not isinstance(entry.get("finding"), str):
            raise ReviewFileUnusable(f"has a \"{CODEX_FINDING_GRADES_KEY}\" entry with no text \"finding\"")
        finding, grade = entry["finding"], entry.get("grade")
        if finding in seen:
            raise ReviewFileUnusable(f"grades Codex finding {finding} more than once")
        seen.add(finding)
        if grade not in CODEX_FINDING_GRADES:
            raise ReviewFileUnusable(f"gives Codex finding {finding} the grade {grade!r}, not one of "
                                     f"{', '.join(CODEX_FINDING_GRADES)}")
        keys = {"finding", "grade", "reason"} if grade == DOES_NOT_HOLD_GRADE else {"finding", "grade"}
        if set(entry) != keys or (grade == DOES_NOT_HOLD_GRADE and not one_line_text(entry["reason"])):
            raise ReviewFileUnusable(
                f"has a grade for Codex finding {finding} that is not exactly \"finding\" and \"grade\", "
                f"with a one-line \"reason\" only for {DOES_NOT_HOLD_GRADE}")


def finding_fact_lines_lacking(text):
    """The hashtags of the lines that end a finding on code which a finding's text lacks or leaves unanswered,
    in FINDING_FACT_LINE_HASHTAGS order; empty when every one is there with an answer."""
    answered = {hashtag or FINDING_FACT_LINE_OLDER_LABELS[label]
                for hashtag, label, answer in FINDING_FACT_LINE.findall(text)
                if FINDING_FACT_LINE_MARKS_AND_SPACE.sub("", answer)}
    return tuple(hashtag for hashtag in FINDING_FACT_LINE_HASHTAGS if hashtag not in answered)


def codex_findings_in_report(report):
    """{finding id: (priority, heading text, [the fact-line hashtags each entry lacks], [each entry's text])} for
    each finding heading of a Codex report; a finding's text runs from its heading line to the next heading.
    Entries with the same priority and heading share an id, so each list holds one item per entry."""
    findings, finding_id, finding_lines = {}, None, []

    def close_finding():
        if finding_id is not None:
            findings[finding_id][2].append(finding_fact_lines_lacking("\n".join(finding_lines)))
            findings[finding_id][3].append("\n".join(finding_lines).strip())
    for line in report.splitlines():
        heading = CODEX_FINDING_HEADING.match(line)
        if heading:
            close_finding()
            text = CODEX_FINDING_WORKTREE_PATH.sub("", heading[2])
            identity = f"{heading[1]}\0{text}".encode("utf-8")
            finding_id = hashlib.sha256(identity).hexdigest()[:12]
            finding_lines = [CODEX_FINDING_WORKTREE_PATH.sub("", line)]
            findings.setdefault(finding_id, (heading[1], text, [], []))
        elif finding_id is not None:
            finding_lines.append(line)
    close_finding()
    return findings


def codex_cell_command(number, base, head, outputs_directory):
    """Return the command that runs the Codex cell on this pull request's head, refusing unless
    pr<number>-head still holds head, so the run reviews the commit being posted for."""
    directory_option = (
        "" if outputs_directory == common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY
        else f" --merge-lane-worktrees-and-outputs-directory {shlex.quote(str(outputs_directory))}")
    return (f"scripts/merge-lane-code-review-codex-cell-run-on-pull-request-head.py {number} {base} "
            f"--expected-head-commit {head}{directory_option}")


def report_holds_json_object_with_non_empty_findings_list(report):
    """Whether the report holds text such as '"findings": [{', as Codex's review object does whether or not
    it is valid JSON and whatever text wraps it, or a JSON value starting at a "{" that decodes to an object
    whose "findings" is a non-empty list, which also catches a review object whose keys are escaped. A clean
    report that quotes such text is refused too."""
    if CODEX_REVIEW_OBJECT_NON_EMPTY_FINDINGS_LIST_REGEX.search(report):
        return True
    decoder = json.JSONDecoder()
    for start in (index for index, character in enumerate(report) if character == "{"):
        try:
            value, _ = decoder.raw_decode(report, start)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("findings"), list) and value["findings"]:
            return True
    return False


def codex_findings_on_commit(outputs_directory, number, head):
    """Return the findings of the Codex runs recorded for this commit, {} when they found nothing or
    failed, or None when no run record names it; raise CodexRunRecordUnusable when one cannot be read, or
    when a successful run's report is Codex's review object that the Codex cell's converter cannot turn
    into finding lines."""
    findings, recorded = {}, False
    for record_file in sorted((outputs_directory / "cx").glob(
            f"pr{number}-*/{common.CODEX_REVIEW_RUN_RECORD_FILE_NAME}")):
        try:
            record = json.loads(record_file.read_text(encoding="utf-8"))
            record_head, exit_code, report_file = record["head_commit"], record["exit_code"], record["report_file"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise CodexRunRecordUnusable(f"the Codex run record {record_file} could not be read: {error!r}")
        if not isinstance(exit_code, int) or isinstance(exit_code, bool) or not isinstance(report_file, str):
            raise CodexRunRecordUnusable(f"the Codex run record {record_file} holds a field of the wrong type")
        if record_head != head:
            continue
        recorded = True
        if exit_code not in (0, codex_cell.left_running_kill.CODEX_RESULT_VALID_BUT_LEFTOVER_PROCESS_SURVIVED_KILL_EXIT_STATUS):
            continue
        try:
            report = Path(report_file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise CodexRunRecordUnusable(
                f"the Codex run record {record_file} says the run succeeded, but its report could not "
                f"be read: {error}")
        def unusable(what):
            base = record.get("base_commit") or "<the commit after base= in the report's first line>"
            return CodexRunRecordUnusable(
                f"review not posted: the Codex report {report_file} {what}.\n"
                f"Do not post the review any other way: the review would carry none of this run's findings.\n"
                f"Run the Codex cell on commit {head} again, from the same base; the new run replaces that "
                f"report, whose text is at the end of this message:\n"
                f"  {codex_cell_command(number, base, head, outputs_directory)}\n"
                f"If that command exits 0, run this posting command again:\n"
                f"  {review_posting_program_rerun_command_line_with_git_author_name()}\n"
                f"Otherwise do what that command prints.\n"
                f"The report's text:\n{report}")
        # A cell older than the conversion wrote Codex's review object as the report.
        review_object_text = codex_cell.codex_review_object_json_text_from_report_or_none_when_prose(
            CODEX_REPORT_PROVENANCE_COMMENT.sub("", report, count=1))
        if review_object_text is not None:
            try:
                report = codex_cell.codex_review_object_as_prose_report(review_object_text)
            except codex_cell.CodexReviewObjectNotConvertible as error:
                raise unusable(
                    f"is Codex's review as a JSON object, which this program cannot turn into finding lines, "
                    f"the \"- [Pn] <title> — <path>:<lines>\" lines it reads findings from: {error}")
        report_findings = codex_findings_in_report(report)
        if not report_findings and report_holds_json_object_with_non_empty_findings_list(report):
            raise unusable(
                "has no finding line, the \"- [Pn] <title> — <path>:<lines>\" lines this program reads "
                "findings from, but holds a JSON \"findings\" list that is not empty: it is likely Codex's "
                "review as a JSON object, written in a form neither the Codex cell nor this program "
                "recognizes, such as with text before its ```json fence")
        # Runs on one commit share ids; each run's entries are kept, so the fact-line count sees them all.
        for finding_id, (priority, text, entries, texts) in report_findings.items():
            kept = findings.setdefault(finding_id, (priority, text, [], []))
            kept[2].extend(entries)
            kept[3].extend(texts)
    return findings if recorded else None


def review_posting_program_rerun_command_line_with_git_author_name():
    """This posting command as it was run, with the GIT_AUTHOR_NAME that names the merge-lane posting
    the review, which a command line copied from sys.argv alone would leave out."""
    merge_lane = os.environ.get("GIT_AUTHOR_NAME")
    prefix = f"GIT_AUTHOR_NAME={shlex.quote(merge_lane)} " if merge_lane else ""
    return prefix + shlex.join(sys.argv)


def review_tier_of_commit(plan_program, number, head):
    """Return (tier, base commit, what the base is) the plan gives this commit's review, the base the one
    its Codex run starts from, or raise CodexRunRecordUnusable with the refusal."""
    def unreadable(reason):
        return CodexRunRecordUnusable(REVIEW_TIER_UNREADABLE.format(head=head, program=plan_program, reason=reason))
    try:
        token = read_token(MERGE_LANE_ACCOUNT)
    except GhFailed as error:
        raise unreadable(error)
    # The plan reads the pull request with gh, which a session with no gh login of its own cannot do.
    try:
        completed = subprocess.run(
            [sys.executable, str(plan_program), "--pull-request", str(number), "--json",
             "--repository", str(Path(__file__).resolve().parents[1])],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=REVIEW_PLAN_TIMEOUT_SECONDS,
            env={**common.run_all_test_suites.environment_without_git_redirecting_variables(), "GH_TOKEN": token})
    except (OSError, subprocess.TimeoutExpired) as error:
        raise unreadable(f"it could not be run: {error}")
    if completed.returncode not in REVIEW_PLAN_EXIT_CODES_WITH_A_PLAN:
        raise unreadable(f"it exited {completed.returncode}: {completed.stderr.strip()}")
    try:
        plan = json.loads(completed.stdout)
        plan_head, delta_only = plan["head"], plan["delta_only_review_applies"]
        tier = plan["delta_tier"] if delta_only is True else plan["tier"]
        base, base_reason = ((plan["earlier_reviewed_head"], "the head reviewed before, since a delta-only "
                              "review applies") if delta_only is True else (plan["merge_base"], "the merge base"))
    except (ValueError, KeyError, TypeError) as error:
        raise unreadable(f"its output is not a plan: {error!r}")
    if plan_head != head:
        raise unreadable(f"the pull request's head is now {plan_head}, so review that commit instead")
    if tier != NO_REVIEWER_TIER and tier not in REVIEW_TIERS_THAT_RUN_CODEX:
        raise unreadable(f"it gives the unknown tier {tier!r}")
    return tier, base, base_reason


def body_with_codex_answers(body, comments, answers, findings, plan, number, head, review_file, outputs_directory,
                            recorded=None, needing_no_grade=None, earlier_grades_read=None, verdict=None):
    """Return the body with the Codex grades, and with the findings record rows of the findings in recorded,
    without the row's grade for a finding the Codex grades list, or raise CodexRunRecordUnusable with the whole refusal when an answer is missing or does not fit the run
    records. plan, review_tier_of_commit()'s answer, is None unless findings is None. recorded holds, by
    finding id, the match program's SAME answer for each finding the findings record already holds;
    needing_no_grade is the part of it that findings_record_rows_needing_no_grade() gives, whose findings need
    no grade unless an earlier review on this commit graded them fix-now. earlier_grades_read, called
    only when a finding has no grade in the file or the file answers an earlier fix-now finding, returns
    codex_grades_of_earlier_reviews_on_commit's answer; a finding an earlier review on this commit graded needs no
    grade either, since a later round on the same commit, such as one settled by a description edit, has no new
    Codex run to grade; for one graded fix-now, the file answers whether this round settled it, and a
    still-open one is held open as a fix-now grade is. verdict is the file's verdict."""
    recorded, needing_no_grade = recorded or {}, needing_no_grade or {}
    grades = {entry["finding"]: entry for entry in answers.get(CODEX_FINDING_GRADES_KEY, [])}
    settled_or_open = {entry["finding"]: entry["answer"]
                       for entry in answers.get(MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY, [])}
    if findings is None:
        tier, base, base_reason = plan
        if (grades or settled_or_open) and tier == NO_REVIEWER_TIER:
            raise CodexRunRecordUnusable(
                f"review not posted: the review file {review_file} grades Codex findings, but no Codex run "
                f"record names commit {head}, and the review plan gives {tier}, which runs no Codex.\n"
                f"Remove \"{CODEX_FINDING_GRADES_KEY}\" and run the same command again.")
        if tier != NO_REVIEWER_TIER:
            raise CodexRunRecordUnusable(NO_CODEX_RUN_RECORD.format(
                directory=outputs_directory / "cx", head=head, tier=tier, base_reason=base_reason,
                codex_cell_command=codex_cell_command(number, base, head, outputs_directory)))
        return body
    unknown = sorted(set(grades) - set(findings))
    if unknown:
        raise CodexRunRecordUnusable(
            f"review not posted: the review file {review_file} grades {', '.join(unknown)}, which no Codex "
            f"report on commit {head} holds.\nRemove or correct each, then run the same command again.")
    not_droppable = codex_findings_named_by_dropped_comments_that_cannot_be_dropped(comments, findings)
    if not_droppable:
        raise CodexRunRecordUnusable(
            f"review not posted: the review file {review_file} has \"dropped\": true on a comment naming Codex "
            f"finding(s) that cannot be dropped, since Codex's report gives, for each, the answer below:\n"
            + "\n".join(f"- {finding}: {hashtag} {answer}: {findings[finding][1]}"
                        for finding, (hashtag, answer) in not_droppable.items())
            + "\nFor a finding whose #false_report_of_success_on_failure answer is yes: delete the \"dropped\" key "
              "from its comment, since a failure reported as success is never dropped.\n"
              "For a finding whose #defect_evidence answer is record: when your seat-brief's question 3, which "
              f"rates the harm if the failure happens, rates it negligible, add \"harm\": \"{NEGLIGIBLE_HARM}\" to its dropped comment; otherwise delete the "
              "\"dropped\" key from its comment, since a failure that has happened is dropped only for negligible "
              "harm.\n"
              "Then run the same command again.")
    ungraded = [finding for finding in findings if finding not in grades]
    earlier = earlier_grades_read() if (ungraded or settled_or_open) and earlier_grades_read else {}
    graded_before = {finding: earlier[finding] for finding in ungraded if finding in earlier
                     and (finding not in needing_no_grade or earlier[finding][0] == BLOCKING_CATEGORY)}
    missing = [finding for finding in ungraded if finding not in needing_no_grade and finding not in graded_before]
    fix_now_before = [finding for finding, (grade, _, _) in graded_before.items()
                           if grade == BLOCKING_CATEGORY]
    not_asked = sorted(set(settled_or_open) - set(fix_now_before))
    if not_asked:
        raise CodexRunRecordUnusable(
            f"review not posted: the review file {review_file} answers {', '.join(not_asked)} in "
            f"\"{MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY}\", but no earlier review on commit {head} graded it "
            f"{BLOCKING_CATEGORY}, or this file grades it again.\n"
            f"Remove each such answer, then run the same command again.")
    unanswered = [finding for finding in fix_now_before if finding not in settled_or_open]
    if unanswered:
        raise CodexRunRecordUnusable(
            f"review not posted: {len(unanswered)} Codex finding(s) an earlier review on commit {head} graded "
            f"{BLOCKING_CATEGORY} have no answer in the review file {review_file}:\n"
            + "\n".join(f"- {finding}: graded in review {graded_before[finding][1]}: {findings[finding][1]}"
                        for finding in unanswered)
            + f"\nAdd one entry per finding to the file's \"{MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY}\" list, as "
              f"{{\"finding\": \"<id>\", \"answer\": \"{SETTLED_ANSWER}\"}} when this round settled it, or with "
              f"\"{STILL_OPEN_ANSWER}\" when it still blocks the merge, with a {BLOCKING_CATEGORY} comment naming it.\n"
              f"Then run the same command again.")
    def comments_naming(finding, grade):
        return [comment for comment in comments
                if (comment.get("dropped", False) if grade == DROPPED_CODEX_FINDING_GRADE
                    else comment.get("finding_category") == grade)
                and finding in CODEX_FINDING_ID_MARK_IN_REVIEW_COMMENT_PATTERN.findall(comment["body"])]
    settled_yet_blocking = [finding for finding in fix_now_before
                            if settled_or_open[finding] == SETTLED_ANSWER and comments_naming(finding, BLOCKING_CATEGORY)]
    if settled_yet_blocking:
        def comment_places(finding):
            return ", ".join(f"{comment['path']}:{comment['line']}"
                             for comment in comments_naming(finding, BLOCKING_CATEGORY))
        raise CodexRunRecordUnusable(
            f"review not posted: the review file {review_file} answers {SETTLED_ANSWER} for each Codex finding "
            f"below, but a comment in it whose \"finding_category\" is {BLOCKING_CATEGORY} names the finding, and "
            f"such a comment holds it open, so the two disagree:\n"
            + "".join(f"- {finding}: named by the comment(s) on {comment_places(finding)}\n"
                      for finding in settled_yet_blocking)
            + f"For each finding above that still blocks the merge, change its \"answer\" in "
              f"\"{MERGE_LANE_CODEX_REVIEW_EARLIER_FIX_NOW_FINDING_ANSWERS_KEY}\" to {STILL_OPEN_ANSWER}.\n"
              f"For each finding above that no longer blocks but is not settled, remove that answer and add its grade to "
              f"\"{CODEX_FINDING_GRADES_KEY}\".\n"
              f"For each finding above that is settled, remove from each comment listed beside it the text about that "
              f"finding and the finding's id.\n"
              f"If a listed comment then describes no defect, remove the comment.\n"
              f"If it describes only defects that do not block the merge, change its \"finding_category\" to the first "
              f"of {', '.join(category for category in FINDING_CATEGORIES if category != BLOCKING_CATEGORY)} that one of "
              f"them has.\n"
              f"If it names findings whose new grades differ, split it into one comment per grade, each naming only "
              f"the findings of that grade and with that grade as its \"finding_category\", since one comment holds "
              f"one category and each finding needs a comment with its own grade.\n"
              f"If any finding still blocks the merge, from Codex or not, make the file's \"verdict\" "
              f"REQUEST_CHANGES; otherwise make it APPROVE.\n"
              f"Then run the same command again.")
    still_open = [finding for finding in fix_now_before if settled_or_open[finding] == STILL_OPEN_ANSWER]
    if still_open and verdict == "APPROVE":
        raise CodexRunRecordUnusable(
            f"review not posted: the review file {review_file} has the verdict APPROVE but answers "
            f"{STILL_OPEN_ANSWER} for Codex finding(s) {', '.join(still_open)}, each a {BLOCKING_CATEGORY} finding "
            f"that blocks the merge.\n"
            f"For each finding that still blocks, make the verdict REQUEST_CHANGES with a {BLOCKING_CATEGORY} comment "
            f"naming it; for each finding this round settled, answer {SETTLED_ANSWER}. Then run the same command again.")
    if missing:
        raise CodexRunRecordUnusable(CODEX_FINDINGS_NOT_GRADED.format(
            count=len(missing), head=head, path=review_file,
            findings="\n".join(f"- {finding}: {findings[finding][0]} {findings[finding][1]}" for finding in missing),
            grades=", ".join(CODEX_FINDING_GRADES))
            + findings_record_rows_already_holding_lines(needing_no_grade, "\nThese Codex findings need no grade, since "
                                                                  "the findings record already holds each:"))
    if not findings:
        return body
    graded = [finding for finding in findings if finding in grades]
    # A still-open finding is held open as a fix-now grade is, so it needs that grade's comment.
    needing_comment = {finding: grades[finding]["grade"] for finding in graded} | dict.fromkeys(
        still_open, BLOCKING_CATEGORY)
    uncommented = [finding for finding, grade in needing_comment.items()
                   if grade != DOES_NOT_HOLD_GRADE and not comments_naming(finding, grade)]
    if uncommented:
        raise CodexRunRecordUnusable(CODEX_GRADE_WITH_NO_COMMENT.format(
            path=review_file, count=len(uncommented),
            findings="\n".join(f"- {finding}: {needing_comment[finding]}: {findings[finding][1]}"
                               for finding in uncommented)))
    lines = [f"- {finding} ({findings[finding][0]}): {grades[finding]['grade']}"
             + (f", {grades[finding]['reason']}" if "reason" in grades[finding] else "")
             + f": {findings[finding][1]}" for finding in graded]
    for finding, (grade, review_id, rest) in graded_before.items():
        reason = earlier_grade_reason(rest, findings[finding][1])
        lines.append(f"- {finding} ({findings[finding][0]}): {grade}" + (f", {reason}" if reason else "")
                     + f", graded in review {review_id}"
                     + (f", {settled_or_open[finding]} in this round" if finding in settled_or_open else "")
                     + f": {findings[finding][1]}")
    if lines:
        body = "\n".join((f"{body}\n\n{CODEX_GRADES_BODY_HEADING}", *lines))
    return body + findings_record_rows_already_holding_lines(recorded, f"\n\n{FINDINGS_RECORD_BODY_HEADING}",
                                                             listed_with_own_grade={*grades, *graded_before})


def indented_continuation_lines(text):
    """text with each line after the first indented two spaces, so that a quoted line such as
    CODEX_GRADES_BODY_HEADING is not read as the heading codex_grades_of_earlier_reviews_on_commit() looks for."""
    # The reader splits with str.splitlines(), so indent on the same line boundaries, \r and U+2028 included.
    return "\n  ".join(text.splitlines())


def findings_record_rows_already_holding_lines(recorded, heading, listed_with_own_grade=()):
    """The heading and one line per Codex finding the findings record already holds, quoting its row's state,
    grade and decision, but not the grade of a finding in listed_with_own_grade, so that a reader never sees two
    grades for one finding; empty when it holds none of them."""
    if not recorded:
        return ""
    lines = []
    for finding, answer in recorded.items():
        row = answer["record"]
        lines.append(f"- {finding}: the same defect as findings record row {row['record_id']}, state {row['state']}"
                     + (f", grade {row['grade']}" if finding not in listed_with_own_grade else "")
                     + (f", decision: {indented_continuation_lines(row['decision'])}" if row["decision"] else "")
                     + ("; a possible regression, since the row is fixed" if answer["possible_regression"] else ""))
    return "\n".join((heading, *lines))


def findings_record_summary(matched, added):
    """The success line's account of the findings record match and add, empty when no finding was matched."""
    if not matched:
        return ""
    same = [finding for finding, answer in matched.items() if answer["answer"] == "SAME"]
    notes = [f"possible regression: {finding} matches fixed row {answer['record']['record_id']}"
             for finding, answer in matched.items() if answer["answer"] == "SAME" and answer["possible_regression"]]
    notes += [f"possible miss: {finding} cites the same line as row(s) "
              f"{', '.join(map(str, answer['possible_miss_of']))}, logged for review"
              for finding, answer in added.items() if answer["possible_miss_of"]]
    rows = ", ".join(f"{finding} as row {answer['record_id']}" for finding, answer in added.items())
    return (f"; findings record: {len(same)} already held, {len(added)} added" + (f" ({rows})" if rows else "")
            + "".join(f"; {note}" for note in notes))


def codex_findings_named_by_comments(comments, findings):
    """The ids of the Codex findings in findings that the comments name, each once."""
    return list(dict.fromkeys(finding for comment in comments
                              for finding in CODEX_FINDING_ID_MARK_IN_REVIEW_COMMENT_PATTERN.findall(comment["body"])
                              if finding in findings))


def codex_findings_named_by_dropped_comments(comments, findings):
    """The ids of the Codex findings in findings that a dropped comment names, each once."""
    return codex_findings_named_by_comments([comment for comment in comments if comment.get("dropped")], findings)


def codex_findings_named_by_dropped_comments_that_cannot_be_dropped(comments, findings):
    """{finding id: (hashtag, refusing answer)} for each Codex finding a dropped comment names whose entries answer a
    line of DROPPED_FINDING_REFUSING_FACT_LINE_ANSWERS with its refusing answer, other than an answer of
    DROPPED_FINDING_FACT_LINE_ANSWERS_NEGLIGIBLE_HARM_ALLOWS on a comment rating the harm NEGLIGIBLE_HARM."""
    refused = {}
    for comment in comments:
        negligible = comment.get("harm") == NEGLIGIBLE_HARM
        for finding in codex_findings_named_by_dropped_comments([comment], findings):
            for hashtag, refusing in DROPPED_FINDING_REFUSING_FACT_LINE_ANSWERS:
                if negligible and (hashtag, refusing) in DROPPED_FINDING_FACT_LINE_ANSWERS_NEGLIGIBLE_HARM_ALLOWS:
                    continue
                if finding not in refused and any(answer.startswith(refusing) for answer in
                                                  codex_finding_fact_line_answers(findings[finding][3], hashtag)):
                    refused[finding] = (hashtag, refusing)
    return refused


def codex_finding_fact_line_answers(texts, hashtag_wanted):
    """Every answer the entries of a Codex finding give its hashtag_wanted line, or the older label's, lowercased with
    marks and spaces removed, so that "not checked" reads as "notchecked", never as "no"."""
    return [FINDING_FACT_LINE_MARKS_AND_SPACE.sub("", answer).lower()
            for text in texts for hashtag, label, answer in FINDING_FACT_LINE.findall(text)
            if (hashtag or FINDING_FACT_LINE_OLDER_LABELS[label]) == hashtag_wanted]


def codex_finding_says_main_has_it(texts):
    """Whether any entry of a Codex finding answers its `#defect_already_on_main` line yes."""
    return codex_finding_entry_saying_main_has_it(texts) is not None


def codex_finding_entry_saying_main_has_it(texts):
    """The first entry of a Codex finding that answers its `#defect_already_on_main` line yes, the one that puts
    the finding in the findings record; None when no entry does."""
    return next((text for text in texts
                 if "yes" in codex_finding_fact_line_answers([text], "#defect_already_on_main")), None)


def findings_record_same_answers(matched):
    """The SAME answers, by finding id, of the matched findings: those whose defect the findings record holds."""
    return {finding: answer for finding, answer in matched.items() if answer["answer"] == "SAME"}


def findings_record_rows_needing_no_grade(matched, findings):
    """The SAME answers, by finding id, of the matched findings that need no grade: those whose every entry answers
    `#pull_request_triggers_the_defect` no. One that answers yes, not checked, or yes in one entry and no in another
    is still graded, since this pull request may bring the defect back, and the earlier row's grade is for main."""
    def every_entry_answers_no(texts):
        answers = codex_finding_fact_line_answers(texts, "#pull_request_triggers_the_defect")
        return bool(answers) and all(answer == "no" for answer in answers)
    return {finding: answer for finding, answer in findings_record_same_answers(matched).items()
            if every_entry_answers_no(findings[finding][3])}


def findings_record_program_answers(program, subcommand, number, head, request, answer_is_readable):
    """Run the findings record program's subcommand on the request; return its answer by finding id, or raise
    CodexRunRecordUnusable when it exits nonzero or answers other than answer_is_readable accepts for each
    finding sent."""
    completed = subprocess.run(
        [sys.executable, str(program), subcommand, "--pull-request", str(number), "--head-commit", head],
        input=json.dumps(request), capture_output=True, text=True)
    if completed.returncode != 0:
        raise CodexRunRecordUnusable(
            f"the findings record program {program} {subcommand} exited {completed.returncode}, so the review cannot "
            f"say which Codex findings the findings record holds; it printed:\n{completed.stderr.strip()}")
    try:
        answers = json.loads(completed.stdout)
        if set(answers) != {entry["finding_id"] for entry in request} or not all(
                answer_is_readable(answer) for answer in answers.values()):
            raise ValueError("it does not give a readable answer for exactly the findings sent")
    except (ValueError, TypeError, KeyError) as error:
        raise CodexRunRecordUnusable(f"the findings record program {program} {subcommand} printed an answer this "
                                     f"program cannot read ({error}): {completed.stdout.strip()[:300]}")
    return answers


def findings_record_match(program, number, head, findings):
    """The findings record program's match answer for each Codex finding that says main has it, by finding id."""
    request = [{"finding_id": finding, "priority": priority, "heading": heading,
                "text": codex_finding_entry_saying_main_has_it(texts)}
               for finding, (priority, heading, _, texts) in findings.items() if codex_finding_says_main_has_it(texts)]
    if not request:
        return {}
    return findings_record_program_answers(
        program, "match", number, head, request,
        lambda answer: answer["answer"] == "NEW" and {"record_id", "state"} <= set(answer)
        or answer["answer"] == "SAME" and isinstance(answer["possible_regression"], bool)
        and {"record_id", "state", "grade", "decision"} <= set(answer["record"]))


def findings_record_add(program, number, head, findings, matched, answers, earlier_grades_read):
    """Add each matched NEW Codex finding to the findings record, with the file's accepted grade; return the
    program's add answer by finding id. A NEW finding the file does not grade is one an earlier review on this
    commit graded, since body_with_codex_answers() has refused any other: it is skipped when the match names its
    row, and otherwise added with that review's grade and reason, since the earlier posting may have added no row,
    as when its report answered `#defect_already_on_main` no."""
    grades = {entry["finding"]: entry for entry in answers.get(CODEX_FINDING_GRADES_KEY, [])}
    unrecorded = [finding for finding, answer in matched.items()
                  if answer["answer"] == "NEW" and finding not in grades and answer["record_id"] is None]
    earlier = earlier_grades_read() if unrecorded else {}
    for finding in unrecorded:
        grade, _, rest = earlier[finding]
        reason = earlier_grade_reason(rest, findings[finding][1])
        grades[finding] = {"grade": grade, **({"reason": reason} if reason else {})}
    request = [{"finding_id": finding, "priority": findings[finding][0], "heading": findings[finding][1],
                "text": codex_finding_entry_saying_main_has_it(findings[finding][3]),
                "grade": grades[finding]["grade"],
                **({"reason": grades[finding]["reason"]} if "reason" in grades[finding] else {})}
               for finding, answer in matched.items() if answer["answer"] == "NEW" and finding in grades]
    added = findings_record_program_answers(
        program, "add", number, head, request,
        lambda answer: isinstance(answer["record_id"], int) and isinstance(answer["possible_miss_of"], list)
        and isinstance(answer["state"], str)
    ) if request else {}
    return added


def findings_record_dropped_rows_to_decide(matched, added, comments):
    """The (record id, finding id) of each row to decide as dropped once the review stands: the row of a Codex
    finding a dropped comment names, whether this run added it, the match named the row this finding added, or
    the match found it SAME as a row an earlier finding added, when no comment that is not dropped names that
    finding and the row is still in state new. A row with another state keeps its decision, such as fixed, which
    a later match reads as a possible regression."""
    rows = {finding: (answer["record"]["record_id"], answer["record"]["state"]) for finding, answer in matched.items()
            if answer["answer"] == "SAME"}
    rows.update({finding: (answer["record_id"], answer["state"]) for finding, answer in matched.items()
                 if answer["answer"] == "NEW" and answer["record_id"] is not None})
    rows.update({finding: (answer["record_id"], answer["state"]) for finding, answer in added.items()})
    still_asked = set(codex_findings_named_by_comments(
        [comment for comment in comments if not comment.get("dropped")], rows))
    return [(rows[finding][0], finding) for finding in codex_findings_named_by_dropped_comments(comments, rows)
            if finding not in still_asked and rows[finding][1] == FINDINGS_RECORD_ROW_AWAITING_DECISION_STATE]


def findings_record_dropped_row_decide_command(program, number, head, record_id):
    return shlex.join([sys.executable, str(program), "decide", str(record_id),
                       "--state", DROPPED_FINDINGS_RECORD_ROW_STATE,
                       "--decision", f"dropped by merge-lane-2's review of pull request {number} at {head}"])


def findings_record_dropped_rows_decide(program, number, head, rows):
    """Decide each row as dropped; return (record id, finding id, what went wrong) for each row whose decide is
    not confirmed, and whether this command was interrupted. A decide that exits nonzero may still have stored
    its write, as when the service's reply is lost, so such a row is unconfirmed, not open."""
    unconfirmed = []
    for index, (record_id, finding) in enumerate(rows):
        try:
            completed = subprocess.run(shlex.split(findings_record_dropped_row_decide_command(
                program, number, head, record_id)), stdin=subprocess.DEVNULL, capture_output=True, text=True)
        except (KeyboardInterrupt, SystemExit):
            return unconfirmed + [(record_id, finding, "this command was interrupted")
                                  for record_id, finding in rows[index:]], True
        if completed.returncode != 0:
            unconfirmed.append((record_id, finding, f"decide exited {completed.returncode} and printed: "
                                                    f"{' '.join(completed.stderr.split()) or 'nothing'}"))
    return unconfirmed, False


def findings_record_dropped_rows_not_decided_message(template, program, number, head, rows, review_id=None):
    """The template, one of the DROPPED_ROWS_NOT_DECIDED_ messages, for rows of (record id, finding id[, what went
    wrong])."""
    return template.format(
        review_id=review_id, number=number,
        rows="\n".join(f"- row {row[0]} (Codex finding {row[1]}){': ' + row[2] if len(row) > 2 else ''}"
                       for row in rows),
        commands="\n".join(f"  {findings_record_dropped_row_decide_command(program, number, head, row[0])}"
                           for row in rows))


def review_comment_opening_mark_for_finding_category(category, nit=False, dropped=False):
    """The mark a comment of this finding_category opens with when posted, the nit mark for a nit and the
    dropped mark for a dropped finding."""
    if nit:
        return fix_round.NIT_MARK
    if dropped:
        return DROPPED_MARK
    if category == BLOCKING_CATEGORY:  # pragma: no mutate, every caller passes one of FINDING_CATEGORIES, and the other sorts before fix-now, so >= gives what == gives
        return BLOCKING_MARK
    return fix_round.FIX_LATER_FINDING_REVIEW_COMMENT_MARK


def finding_category_and_text_read_from_review_comment_opening_mark(body):
    """(finding_category, text, nit, dropped) of a posted merge-lane-2 comment, read by the mark it opens with,
    a mark of a retired grade name included, nit True only for a nit mark, and dropped True only for a dropped mark; or
    None when it opens with none. A dropped finding carries no grade, but reads as fix-later, so that a later
    review's drop pairs with the finding an earlier review graded fix-later. A blocking mark is read as the
    fix-round program reads it. A mark counts when its bold label is followed by any whitespace or ends the body,
    so a mark written by hand with its text on the next line is read too."""
    stripped = body.lstrip()
    blocking = fix_round.BLOCKING_MARKER_PATTERN.match(stripped)
    if blocking:
        return BLOCKING_CATEGORY, stripped[blocking.end():].strip(), False, False

    def text_after(mark):
        label = mark.rstrip()
        rest = stripped[len(label):]
        return rest.strip() if stripped.startswith(label) and (not rest or rest[0].isspace()) else None
    for mark in (DROPPED_MARK, RETIRED_FIX_IN_MAINTENANCE_DROPPED_FINDING_REVIEW_COMMENT_MARK):
        if text_after(mark) is not None:
            return FIX_LATER_CATEGORY, text_after(mark), False, True
    fix_later = fix_round.review_comment_text_after_its_fix_later_finding_mark(stripped)
    if fix_later is None:
        return None
    nit = any(text_after(mark) is not None for mark in (fix_round.NIT_MARK, fix_round.RETIRED_FIX_IN_MAINTENANCE_NIT_REVIEW_COMMENT_MARK))
    return FIX_LATER_CATEGORY, fix_later, nit, False


outside_the_diff_comments_read_back_from_review_body = fix_round.outside_the_diff_comments_read_back_from_review_body


def outside_the_diff_line(comment):
    """A moved comment as written into the body: each line after its first indented, so no line of
    its text can start another comment when outside_the_diff_comments_read_back_from_review_body()
    reads it back."""
    first, *rest = comment["body"].split("\n")
    return "\n".join([OUTSIDE_THE_DIFF_LINE_FORMAT.format(path=comment["path"], line=comment["line"], body=first),
                      *(OUTSIDE_THE_DIFF_CONTINUATION_INDENT + line for line in rest)])


def with_finding_category_marks(body, comments, merge_lane):
    """Return (verdict, body, comments) as posted for categorized comments: each opened with its
    category's mark, or the nit mark for a nit and the dropped mark for a dropped finding, no finding_category,
    nit or dropped key left, a comment repeating an earlier one's path, line
    and posted body dropped, as the fix-round program counts it once, and the verdict, the body's
    count and its merge-lane name line set by the fix-now ones left."""
    comments = fix_round.without_reposts([
        {"path": comment["path"], "line": comment["line"],
         "body": review_comment_opening_mark_for_finding_category(
             comment.get("finding_category"), comment.get("nit", False), comment.get("dropped", False))
         + comment["body"]}
        for comment in comments])
    count = len(fix_round.marked(comments))
    verdict = "REQUEST_CHANGES" if count else "APPROVE"
    if count:
        body = (BLOCKING_COUNT_FORMAT.format(count=count) + "\n\n"
                + fix_round.REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_FORMAT.format(merge_lane=merge_lane) + "\n\n" + body)
    return verdict, body, comments


def posted_verdict_review_missing_review_posting_program_marks_reason_or_none(review, comments):
    """Why a verdict review GitHub holds, a dict with "state" and "body", lacks the marks this program
    writes into a review it posts as ned-review-merge, or None when it has them; comments are the
    review's inline comments as GitHub returns them. Any state but APPROVED and CHANGES_REQUESTED has
    no verdict to mark, and returns None."""
    body = review.get("body") or ""
    if review.get("state") == "APPROVED":
        if body.split("\n", 1)[0] != "APPROVE":
            return "its body does not open with the line APPROVE"
        return None
    if review.get("state") != "CHANGES_REQUESTED":
        return None
    count = fix_round.BLOCKING_COUNT_PATTERN.match(body)
    if not count:
        return ("its body does not open with the line REQUEST_CHANGES, a blank line and the line "
                + BLOCKING_COUNT_FORMAT.format(count="N"))
    stated = int(count.group(1))
    found = len(fix_round.marked(comments)) + len(
        fix_round.marked(outside_the_diff_comments_read_back_from_review_body(body)))
    if found != stated:
        return (f"its body states {BLOCKING_COUNT_FORMAT.format(count=stated)}, but {found} of its comments "
                f"open with {BLOCKING_MARK.strip()}")
    return None


def commentable_lines(files):
    """Map each path to the new-side line numbers its diff shows, from GitHub's pull request files."""
    lines = {}
    for entry in files:
        shown = lines.setdefault(entry["filename"], set())
        line = None
        for patch_line in (entry.get("patch") or "").split("\n"):
            header = HUNK_HEADER.match(patch_line)
            if header:
                line = int(header.group(1))
            elif line is not None and patch_line[:1] in ("+", " "):
                shown.add(line)
                line += 1
    return lines


def with_outside_comments_in_body(body, comments, lines):
    """Return (body, comments) with every comment GitHub would refuse moved into the body."""
    inside = [comment for comment in comments if comment["line"] in lines.get(comment["path"], ())]
    outside = [comment for comment in comments if comment not in inside]
    if outside:
        body = (body.rstrip("\n") + "\n\n" + OUTSIDE_THE_DIFF_HEADING + "\n"
                + "\n".join(outside_the_diff_line(comment) for comment in outside))
    return body, inside


def read_token(account):
    """Return the account's token, or raise GhFailed naming why it cannot be used."""
    if account == MERGE_LANE_ACCOUNT:  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        try:
            return common.read_merge_account_token()
        except common.MergeAccountTokenUnusable as error:
            raise GhFailed(str(error))
    token_file = Path.home() / ".config" / "nedsnodes" / "mac-claude.token"
    try:
        token = token_file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as error:
        raise GhFailed(f"could not read mac-claude's token at {token_file}: {error}")
    # An empty GH_TOKEN makes gh fall back to its stored account, which is not mac-claude.
    if not token:
        raise GhFailed(f"mac-claude's token file {token_file} is empty")
    return token


def reason_of(error):
    if isinstance(error, GhFailed):
        return str(error)
    return f"GitHub's reply was not in the expected shape: {type(error).__name__}: {error}"


def new_activity_count_after_reviewed_since_bound(number):
    """What scripts/merge-gate.sh counts as posted or edited on the pull request after
    reviewed-since, or raise GhFailed naming why the gate could not count it."""
    completed = subprocess.run(["bash", str(MERGE_GATE), NEW_ACTIVITY_COUNT_OPTION, str(number)],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if completed.returncode != 0 or not completed.stdout.strip().isdigit():
        raise GhFailed(f"{MERGE_GATE} {NEW_ACTIVITY_COUNT_OPTION} {number} exited {completed.returncode}, "
                       f"printing {completed.stdout.strip()!r} and on standard error: {completed.stderr.strip()}")
    return int(completed.stdout)


def gh_json(token, arguments, input_text=None):
    completed = subprocess.run(
        ["gh", "api", *arguments], input=input_text, capture_output=True, text=True,
        env={**os.environ, "GH_TOKEN": token},
        stdin=None if input_text is not None else subprocess.DEVNULL)
    if completed.returncode != 0:
        raise GhFailed(f"gh exited {completed.returncode}: {completed.stderr.strip()}")
    try:
        return json.loads(completed.stdout)
    except ValueError as error:
        raise GhFailed(f"gh printed no JSON: {error}")


def is_merge_lane_name(name):
    """Whether the fix-round program would read name back from a posted review as the merge-lane that posted it."""
    line = fix_round.REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_FORMAT.format(merge_lane=name)
    return bool(fix_round.REVIEW_BODY_POSTED_BY_MERGE_LANE_LINE_PATTERN.match(
        f"REQUEST_CHANGES\n\n{BLOCKING_COUNT_FORMAT.format(count=1)}\n\n{line}"))


def review_post_and_read_back(token, account, number, head, event, body, comments,
                              post_failed=POST_FAILED, read_back_failed=READ_BACK_FAILED):
    """Post the review and read it back; return (its id, None when posting failed, and the message saying what
    failed, None when nothing did)."""
    review_id = None
    try:
        try:
            posted = gh_json(token, ["-X", "POST", f"repos/{REPOSITORY}/pulls/{number}/reviews",
                                     "--input", "-"],
                             input_text=json.dumps({"commit_id": head, "event": event, "body": body,
                                                    "comments": comments}))
            review_id = posted["id"]
        except (GhFailed, KeyError, TypeError) as error:
            return None, post_failed.format(reason=reason_of(error), number=number, head=head,
                                            repository=REPOSITORY, account=account)
        try:
            copy = gh_json(token, [f"repos/{REPOSITORY}/pulls/{number}/reviews/{review_id}"])
            differences = [f"{field} is {copy.get(field)!r}, not {wanted!r}"
                           for field, wanted in (("state", EVENT_STATES[event]),
                                                 ("commit_id", head))
                           if copy.get(field) != wanted]
        except (GhFailed, AttributeError) as error:
            return review_id, read_back_failed.format(review_id=review_id, reason=reason_of(error), number=number)
        if differences:
            return review_id, READ_BACK_DIFFERS.format(
                review_id=review_id, differences="; ".join(differences), number=number, repository=REPOSITORY)
        return review_id, None
    except (KeyboardInterrupt, SystemExit):
        # gh_json's subprocess.run has killed gh before this runs, so nothing more is sent.
        reason = "this command was interrupted"
        if review_id is None:
            return None, post_failed.format(reason=reason, number=number, head=head, repository=REPOSITORY,
                                            account=account)
        return review_id, read_back_failed.format(review_id=review_id, reason=reason, number=number)


def posted_review_line(review_id, number, account, event, verdict, head):
    return (f"review {review_id} posted on pull request {number} by {account} as {event}, "
            f"{f'verdict {verdict}' if verdict else 'no verdict'}, on commit {head}; "
            f"GitHub's copy reads back as {EVENT_STATES[event]}")


def parse_arguments(argv):
    parser = argparse.ArgumentParser(
        description="Post a pull request review, the Claude reviewer's as mac-claude or "
                    "merge-lane-2's as ned-review-merge, then read it back. Exits 0 if the review was posted and read back as "
                    "expected, 2 otherwise.")
    parser.add_argument("--pull-request", type=int, required=True,
                        help="the pull request's number")
    parser.add_argument("--head-commit", required=True,
                        help="the full hash of the nn-head-commit the review is on")
    parser.add_argument("--github-account", choices=(MAC_CLAUDE_ACCOUNT, MERGE_LANE_ACCOUNT),
                        default=MAC_CLAUDE_ACCOUNT,
                        help="the GitHub account the review is posted as, which also sets the "
                             "review file's format (default: mac-claude)")
    parser.add_argument("--merge-lane-worktrees-and-outputs-directory", type=Path,
                        default=common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY,
                        help="holds cx/, the Codex run records (default: "
                             f"{common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY})")
    parser.add_argument("--pull-request-review-plan-program", type=Path, default=REVIEW_PLAN_PROGRAM,
                        help="the program that gives the review tier when no Codex run record names the "
                             "commit (default: this checkout's pull-request-review-plan.py)")
    parser.add_argument("--findings-record-codex-finding-match-program", type=Path, default=FINDINGS_RECORD_CODEX_FINDING_MATCH_PROGRAM,
                        help="the program that matches each Codex finding on main's code against the findings "
                             "record (default: this checkout's "
                             "findings-record-codex-finding-match-and-row-add-or-decide.py)")
    parser.add_argument("review_file", type=Path,
                        help="the review: a JSON object with verdict, body and comments")
    return parser.parse_args(argv)


def exit_on_sigterm(signal_number, frame):
    raise SystemExit(128 + signal_number)


def main(argv=None):
    """Post the review; return EXIT_POSTED or EXIT_NOT_POSTED."""
    # SIGTERM must raise, as an interrupt does, so the post and the read-back can report
    # what they leave on GitHub.
    signal.signal(signal.SIGTERM, exit_on_sigterm)
    arguments = parse_arguments(argv)
    number, head, account = arguments.pull_request, arguments.head_commit, arguments.github_account
    try:
        verdict, body, comments, codex_answers, review_file_sha256 = read_review_file(arguments.review_file, account)
    except ReviewFileUnusable as error:
        # merge-lane-2 writes its own file, so no reviewer's run is to blame and it can fix the file.
        print(NOT_POSTED.format(reason=f"the review file {arguments.review_file} {error}")
              if account == MERGE_LANE_ACCOUNT  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
              else REVIEW_FILE_UNUSABLE.format(path=arguments.review_file, reason=error),
              file=sys.stderr)
        return EXIT_NOT_POSTED
    # The reviewer's findings are its comments, or for merge-lane-2's verdict review, Codex's findings.
    fact_line_lacks = [(f"{comment['path']}:{comment['line']}", finding_fact_lines_lacking(comment["body"]))
                       for comment in comments]
    matched, added, plan, dropped_rows = {}, {}, None, []
    program = arguments.findings_record_codex_finding_match_program
    if verdict is not None and account == MERGE_LANE_ACCOUNT:  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        outputs_directory = arguments.merge_lane_worktrees_and_outputs_directory
        try:
            findings = codex_findings_on_commit(outputs_directory, number, head)
            fact_line_lacks = [(finding_id, lacking) for finding_id, finding in (findings or {}).items()
                               for lacking in finding[2]]
            plan = (review_tier_of_commit(arguments.pull_request_review_plan_program, number, head)
                    if findings is None else None)
            matched = findings_record_match(program, number, head, findings) if findings else {}
            earlier_grades = functools.cache(lambda: codex_grades_of_earlier_reviews_read(account, number, head))
            body = body_with_codex_answers(
                body, comments, codex_answers, findings, plan, number, head, arguments.review_file,
                outputs_directory, findings_record_same_answers(matched),
                findings_record_rows_needing_no_grade(matched, findings), earlier_grades, verdict)
            # Added only once the grades are accepted, since a row keeps the grade it was added with.
            added = findings_record_add(program, number, head, findings, matched, codex_answers, earlier_grades)
            # Decided only once the review stands, so a drop is never recorded for a review GitHub lacks.
            dropped_rows = findings_record_dropped_rows_to_decide(matched, added, comments)
        except CodexRunRecordUnusable as error:
            refusal = str(error)
            print(refusal if refusal.startswith("review not posted:") else NOT_POSTED.format(reason=refusal),
                  file=sys.stderr)
            return EXIT_NOT_POSTED
    try:
        token = read_token(account)
    except GhFailed as error:
        print(NOT_POSTED.format(reason=error), file=sys.stderr)
        return EXIT_NOT_POSTED
    try:
        author = gh_json(token, [f"repos/{REPOSITORY}/pulls/{number}"])["user"]["login"]
    except (GhFailed, KeyError, TypeError) as error:
        print(NOT_POSTED.format(reason=f"reading the pull request's author failed: {reason_of(error)}"),
              file=sys.stderr)
        return EXIT_NOT_POSTED
    try:
        pages = gh_json(token, ["--paginate", "--slurp",
                                f"repos/{REPOSITORY}/pulls/{number}/files?per_page=100"])
        lines = commentable_lines(entry for page in pages for entry in page)
    except (GhFailed, KeyError, TypeError, AttributeError) as error:
        print(NOT_POSTED.format(reason=f"reading the pull request's diff failed: {reason_of(error)}"),
              file=sys.stderr)
        return EXIT_NOT_POSTED
    if verdict is None:
        try:
            new_activity = new_activity_count_after_reviewed_since_bound(number)
        except GhFailed as error:
            print(NOT_POSTED.format(reason=f"counting the pull request's activity failed: {error}"),
                  file=sys.stderr)
            return EXIT_NOT_POSTED
        if not new_activity:
            print(NO_NEW_ACTIVITY.format(path=arguments.review_file, number=number, account=account),
                  file=sys.stderr)
            return EXIT_NOT_POSTED
    elif account == MERGE_LANE_ACCOUNT:  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        merge_lane = os.environ.get("GIT_AUTHOR_NAME", "")
        verdict, body, comments = with_finding_category_marks(body, comments, merge_lane)
        if verdict == "REQUEST_CHANGES" and not is_merge_lane_name(merge_lane):
            print(NOT_A_MERGE_LANE.format(why=CHANGES_REQUESTED_REVIEW_NAMES_MERGE_LANE, name=merge_lane),
                  file=sys.stderr)
            return EXIT_NOT_POSTED
    body, inline_comments = with_outside_comments_in_body(body, comments, lines)
    moved_count = len(comments) - len(inline_comments)
    comments = inline_comments
    # GitHub refuses an approving or changes-requesting review from the pull request's author.
    if verdict is None:
        event = "COMMENT"
    elif account == MERGE_LANE_ACCOUNT:  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        event = "COMMENT" if author == MERGE_LANE_ACCOUNT else verdict
    else:
        event = verdict if author == MERGE_LANE_ACCOUNT else "COMMENT"
    body = f"{verdict}\n\n{body}" if verdict else body
    review_id, mac_claude_token, mac_claude_review_id = None, None, None
    post_failed, read_back_failed = POST_FAILED, READ_BACK_FAILED
    # A verdict ned-review-merge posts as a COMMENT, since it opened the pull request.
    if (verdict and event == "COMMENT"
            and account == MERGE_LANE_ACCOUNT):  # pragma: no mutate, --github-account allows only mac-claude and ned-review-merge, and mac-claude sorts before ned-review-merge, so >= gives what == gives
        try:
            tier = (plan or review_tier_of_commit(arguments.pull_request_review_plan_program, number, head))[0]
        except CodexRunRecordUnusable as error:
            print(error, file=sys.stderr)
            return EXIT_NOT_POSTED
        if tier != REVIEW_TIER_THAT_RUNS_CLAUDE_REVIEWER:
            if not is_merge_lane_name(merge_lane):
                print(NOT_A_MERGE_LANE.format(
                    why=MAC_CLAUDE_VERDICT_REVIEW_NAMES_MERGE_LANE.format(number=number), name=merge_lane),
                    file=sys.stderr)
                return EXIT_NOT_POSTED
            post_failed = POST_FAILED_AND_RERUN_POSTS_ONLY_WHAT_IS_MISSING
            read_back_failed = READ_BACK_FAILED_AND_MAC_CLAUDE_REVIEW_MISSING
            sha256_line = REVIEW_FILE_SHA256_BODY_LINE_FORMAT.format(sha256=review_file_sha256)
            body += f"\n\n{sha256_line}"
            try:
                mac_claude_token = read_token(MAC_CLAUDE_ACCOUNT)
            except GhFailed as error:
                print(NOT_POSTED.format(reason=error), file=sys.stderr)
                return EXIT_NOT_POSTED
            try:
                reviews = pull_request_reviews_read(token, number)
                review_id = merge_lane_review_posted_from_review_file_id_or_none(reviews, head, sha256_line)
                if review_id is not None:
                    mac_claude_review_id = mac_claude_verdict_review_of_merge_lane_review_id_or_none(
                        reviews, head, review_id, verdict)
            except (GhFailed, fix_round.StepFailed, KeyError, TypeError, AttributeError) as error:
                print(NOT_POSTED.format(reason=f"reading the reviews already posted failed: {reason_of(error)}"),
                      file=sys.stderr)
                return EXIT_NOT_POSTED
    if review_id is None:
        review_id, failure = review_post_and_read_back(
            token, account, number, head, event, body, comments, post_failed, read_back_failed)
        if failure:
            print(failure, file=sys.stderr)
            if dropped_rows:
                print(findings_record_dropped_rows_not_decided_message(
                    DROPPED_ROWS_NOT_DECIDED_REVIEW_NOT_CONFIRMED, program, number, head, dropped_rows),
                    file=sys.stderr)
            return EXIT_NOT_POSTED
        moved = f"; {moved_count} comment(s) moved into the body" if moved_count else ""
        lacks = [f"{name} lacks {', '.join(repr(hashtag) for hashtag in hashtags)}"
                 for name, hashtags in fact_line_lacks if hashtags]
        lacking = (f"; {len(lacks)} of {len(fact_line_lacks)} "
                   f"{'Codex ' if account == MERGE_LANE_ACCOUNT else ''}finding(s) lack an answered fact line"
                   f"{': ' + ' | '.join(lacks) if lacks else ''}" if fact_line_lacks and verdict else "")
        print(f"{posted_review_line(review_id, number, account, event, verdict, head)}"
              f"{lacking}{moved}{findings_record_summary(matched, added)}", flush=True)
    else:
        print(f"review {review_id}, which an earlier run posted on pull request {number} by {account} from this "
              f"review file, stands and is not posted again", flush=True)
        # The run that posted it decided its rows once it stood, or printed the commands that do; a row
        # reopened, filed or fixed since then keeps that decision.
        dropped_rows = []
    unconfirmed, interrupted = findings_record_dropped_rows_decide(program, number, head, dropped_rows)
    mac_claude_review_missing = mac_claude_token is not None and mac_claude_review_id is None
    if unconfirmed:
        print(findings_record_dropped_rows_not_decided_message(
            DROPPED_ROWS_NOT_DECIDED_THOUGH_REVIEW_STANDS, program, number, head, unconfirmed, review_id)
              + ("\n" + (DROPPED_ROWS_RERUN_POSTS_ONLY_MAC_CLAUDE_REVIEW if interrupted and mac_claude_review_missing
                         else DROPPED_ROWS_REVIEW_NOT_TO_BE_POSTED_AGAIN).format(review_id=review_id, number=number)),
              file=sys.stderr)
        if interrupted:
            return EXIT_NOT_POSTED
    code = EXIT_NOT_POSTED if unconfirmed else EXIT_POSTED
    if mac_claude_token is None:
        return code
    if mac_claude_review_id is not None:
        print(f"review {mac_claude_review_id}, mac-claude's with the same verdict, stands and is not posted again")
        return code
    names_review = MAC_CLAUDE_VERDICT_REVIEW_NAMES_MERGE_LANE_REVIEW_FORMAT.format(review_id=review_id)
    line = MAC_CLAUDE_REVIEW_BODY_LINE_NAMING_MERGE_LANE_FORMAT.format(merge_lane=merge_lane, names_review=names_review, tier=tier)
    mac_claude_review_id, failure = review_post_and_read_back(
        mac_claude_token, MAC_CLAUDE_ACCOUNT, number, head, verdict, f"{verdict}\n\n{line}", [], post_failed)
    if failure:
        print(MERGE_LANE_REVIEW_STANDS_THOUGH_MAC_CLAUDE_REVIEW_FAILED.format(review_id=review_id, number=number) + failure, file=sys.stderr)
        return EXIT_NOT_POSTED
    print(posted_review_line(mac_claude_review_id, number, MAC_CLAUDE_ACCOUNT, verdict, verdict, head))
    return code


if __name__ == "__main__":
    sys.exit(main())
