#!/usr/bin/env python3
"""Count each registered hook's rule IDs in both machines' transcripts, and write one report listing
the rules not seen since their IDs were added, and each rule's rate of answers that call it not relevant.

    python3 <this file> [--transcript-directory <directory> ...] [--report-directory <directory>]

The rules are those whose `[rule <id>]` the hooks .claude/settings.json registers write in their
source, in this program's own checkout, as
nn-systems/general-tools/claude-code-registered-hook-rule-id-pattern-hook-files-list-and-source-scan-common.py
finds them. Each is counted in the transcripts under each --transcript-directory, by default the two
copies scripts/transcript-mirror-to-log-store.py keeps in the log-store on ned-box:
/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/mac/projects, the Mac's, and
/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/ned-box/projects, ned-box's. Subagents' transcripts below them are read too.

What counts as a firing: an ID in text a hook handed the agent, and nowhere else, so a transcript in
which an agent reads, tests or quotes a hook's source counts nothing. Within that text, only an ID that
opens the text or one of its lines counts, as a rule's message starts with its ID; a refusal's leading
`<event>... hook error: `, such as `PreToolUse:Bash hook error: `, and any `[command hook <n>]: `
after it are stripped first, so the ID after them opens the text. An ID further into a line, such as
one in a diff of a hook's source that another hook's reminder carries, does not count. That text is the content of an attachment record of type hook_additional_context, the blockingError of one of type
hook_blocking_error, and a tool result whose text starts `<event>... hook error:`, which is how a
PreToolUse refusal reaches the agent. hook_success records and `Stop hook feedback:` messages are not
read at all, since they repeat that text. A firing counts when its record's timestamp is no earlier
than the commit that added its rule's ID, and only transcripts whose file modification time (mtime) is
no earlier than the earliest of all the rules' ID commits are read.

When a rule's ID was added: the oldest commit in this checkout's history whose added lines hold
`[rule <id>]`, searched across every file. A hook file renamed, a constant renamed or a message reworded
after that commit changes nothing here: the later commit is not the oldest, so the ID keeps its date and
its author. The search runs `git log -p` without -m or --cc, which prints a merge commit with no diff,
so a merge commit is never the commit that adds an ID: a line a merge brings in is found in the commit on
the merged branch that added it, and an ID that a merge commit's own change added, such as a conflict
resolution, is found in no commit's diff, so its rule must be listed in the .json file named under
"Who wrote the rule", and every firing of it in the transcripts read is counted, whatever its date.

Who wrote the rule: two kinds of rule are listed in
nn-systems/general-tools/claude-code-registered-hook-rule-id-to-origin-commit-pr-and-agent-seat-of-rules-whose-message-predates-its-id.json,
each with the commit that first wrote its message, the pull request that brought that commit, or null
when the commit went onto main without one, and the agent-seat that wrote it. The first kind are the
rules whose messages were written before their IDs existed, which got their IDs all at once in the pull
request that added the IDs: git cannot find the commit that wrote the message from the ID, which came
after the message, nor from the message's words or its constant's name, which in many hooks were changed
after the message was first written. The second kind are rules whose ID a merge commit's own change
added, as above, as the merge's author need not be who wrote the rule. Any other rule was written with
its ID, so the commit that added the ID wrote the rule, and the pull request and agent-seat come from
that commit:
- A commit on this checkout's first-parent history whose subject ends `(#<number>)` is a pull request
  squash-merged on GitHub: the pull request is that number, and the agent-seat is not known, as the
  commit carries the name of whoever merged it; the report says to read the pull request's description.
- A commit on the first-parent history whose subject does not end so was committed straight to main: no
  pull request, and the agent-seat is the commit's author name.
- A commit a merge commit brought in from another branch was brought by the oldest merge on the
  first-parent history that holds it: the pull request is read
  from that merge's subject `Merge pull request #<number> from ...`, and the agent-seat is the commit's
  author name, the name that agent-seat commits under.

The report goes to <report directory>/<job name>-<YYYY-MM-DD>-report.md, the job name being this
file's name without .py and the date UTC, replacing a report written earlier the same day; the default
report directory is the directory the environment variable NEDSNODES_MAINTENANCE_JOB_REPORTS_DIRECTORY
names when it is set, as the test sets it, and otherwise the log-store's
/home/nedlern/nedsnodes-logs/maintenance-job-reports. The report lists the rules not seen, each
with its hook, the date its ID was added, the agent-seat that wrote it and its pull request, as
candidates to question, not verdicts: a guard against a rare, permanent harm may rightly never fire.
It then gives every rule's count, and the IDs found in transcripts that no registered hook writes. It
keeps no state: each run counts again from each ID's commit. The program prints the report's path.

It runs once a week on ned-box, from the table nn-systems/general-tools/scheduled-jobs-on-each-machine.json,
which nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py installs as this cron line:
    30 5 * * 1 /usr/bin/python3 /home/nedlern/Projects/nedsnodes/nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py >> /home/nedlern/.claude/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.log 2>&1

The agents' ratings: an agent rates a rule's message by writing, at the start of a line of its own text,
`#hint_relevant# <rule ID>: <short reason>` or `#hint_not_relevant# <rule ID>: <short reason>`, as the
question HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE in a hook's text asks it to. A rating counts only when an earlier
hook's text in the same transcript asked that question about that rule; a question with no rating that
counts after it in its transcript counts as unrated. Only text the agent wrote in an assistant record
counts, so a hook's message, a tool's input or output, a user's message and the agent's thinking never
count as a rating. One answer counts per transcript and rule, the first, so a subagent, whose transcript is its own file, answers apart from the
agent-session that started it. An answer is read from the same transcripts as the firings, whatever its
date. Answers and questions about HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID, the rule whose message asks for the ratings,
are left out. The report gives, for each rule with an answer or a question, its answers, how many call
it not relevant, that share, and how many questions went unrated. A rule meets a group of
HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE when it has at least the
group's answers and at least the group's share not relevant; it is listed in the first group it meets, for review by whoever reads
the report and never for automatic removal, with up to SAMPLE_ANSWERS_PER_FLAGGED_RULE of its answers,
each with its transcript and time, spread over its answers oldest first. Only the "review" group is
spot-checked.

The spot-check: the agent a message interrupted is the one rating it, so for each rule flagged
"review" one headless `claude -p --model sonnet` session, with no tools, in the empty working directory
HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY, judges that rule's sample answers. It is given, for each answer, the
rule's message as the agent last got it before the answer in that transcript, the agent's text just
before that message, and the agent's text holding the answer, each cut to HOOK_RULE_HINT_RATING_SPOT_CHECK_TEXT_LAST_CHARACTERS_KEPT.
It answers each with exactly one of HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES; the report gives each state's count and each
sample's state. A session that fails, or that gives an answer a state not listed or no state, is a
spot-check failure: the report says so beside the rule, and the run exits 1.

Not counted: a firing in a transcript the mirror has not copied yet, about a minute behind; a rule
written only in prose, such as in CLAUDE.md; a rule whose message carries no ID, such as text built
outside a message constant.

Exit status: 0 when the report was written and every transcript directory, transcript and git lookup
was read. 1 when a transcript directory, a transcript or a git lookup could not be read: the report is
still written, and says which, since its never-seen list may then be wrong; when a registered hook
writes an ID that no commit's diff in `git log -p` adds and whose rule the .json file named under "Who
wrote the rule" does not list, so who wrote the rule cannot be found: the report is still written, and a
FAILED line on stderr names each such ID; when the spot-check of a rule flagged "review" failed: the
report is still written, says so beside the rule, and a FAILED line on stderr names the rule; or when
the report could not be written, which is printed on stderr. 2 for a bad command line.

What to do about each problem is printed on stderr after the problem lines: one block after all the
`not read:` lines, covering each kind of `not read:` line; and one block after all the FAILED lines that
name an ID, giving for each ID only the case that applies, which the program finds with git in this
checkout: a merge commit's own change added the ID, so the step names no writer and says to ask the user
for the rule's .json entry; or the ID is in
an edit not yet committed, on main, on a detached HEAD, on a branch pushed to origin, or on a branch not
pushed. When a git command that finds the case fails, the block quotes that command and its error
instead. The FAILED line for a report not written says what to do itself.
"""
import argparse
import datetime
import getpass
import importlib.util
import json
import mmap
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
JOB_NAME = Path(__file__).stem
LOG_STORE = Path("/home/nedlern/nedsnodes-logs")
DEFAULT_TRANSCRIPT_DIRECTORIES = (LOG_STORE / "agent-session-files-by-machine" / "mac" / "projects",
                                  LOG_STORE / "agent-session-files-by-machine" / "ned-box" / "projects")
REPORT_DIRECTORY_ENVIRONMENT_VARIABLE = "NEDSNODES_MAINTENANCE_JOB_REPORTS_DIRECTORY"
DEFAULT_REPORT_DIRECTORY = Path(os.environ.get(REPORT_DIRECTORY_ENVIRONMENT_VARIABLE)
                                or LOG_STORE / "maintenance-job-reports")
GIT_TIMEOUT_SECONDS = 60
RULE_ID_BYTES = b"[rule "
HINT_RATING_HASHTAG_BYTE_STRINGS_SEARCHED_IN_TRANSCRIPT_PRESCAN = (b"#hint_relevant#", b"#hint_not_relevant#")
HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID = "hook-rule-firing-relevance-rating-request-to-agent"
# The question the rating hook writes, once per rule per agent-session, into its message.
HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE = ("Rate `[rule {rule_id}]` in your reply, on a line of its own, with `#hint_relevant# {rule_id}: <reason>` or "
                            "`#hint_not_relevant# {rule_id}: <reason>`")
# Claude Code writes each transcript record as compact JSON, with no space after a colon.
ASSISTANT_RECORD_TYPE_BYTE_STRING_SEARCHED_IN_TRANSCRIPT_LINE_PRESCAN = b'"type":"assistant"'
TEXT_CONTENT_BLOCK_BYTE_STRING_SEARCHED_IN_TRANSCRIPT_LINE_PRESCAN = b'"type":"text"'
# Each group, in order: (label, minimum answers, minimum share of them not relevant).
HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE = (
    ("review", 20, 0.90),
    ("worth a look", 20, 0.80),
)
SAMPLE_ANSWERS_PER_FLAGGED_RULE = 10
REPORT_NOTE_FLAGGED_HOOK_RULES_ARE_FOR_REVIEW_NEVER_AUTOMATIC_REMOVAL = (
    "Each rule below is flagged for review, never for automatic removal: a hint may rightly be needed "
    "only now and then, and how much it matters is the reviewer's to weigh.")
REPORT_NOTE_SAYING_REVIEW_FLAGGED_HOOK_RULES_HINT_RATING_SAMPLES_WERE_SPOT_CHECKED_BY_FRESH_HEADLESS_CLAUDE_SESSION = (
    "A fresh headless session spot-checked each rule's sample answers, since the agent a hint interrupted "
    "is the one that rated it.")
HOOK_RULE_HINT_REVIEW_FLAG_GROUP_LABEL_WHOSE_SAMPLES_ARE_SPOT_CHECKED = "review"
HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES = ("RATING_CORRECT", "RATING_INCORRECT", "RATING_CANNOT_BE_JUDGED")
HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_CLAUDE_MODEL_NAME = "sonnet"
HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS = 10 * 60
HOOK_RULE_HINT_RATING_SPOT_CHECK_TEXT_LAST_CHARACTERS_KEPT = 3000
HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY = (Path.home() / ".local" / "state" / "nedsnodes"
                                / "hook-rule-hint-rating-spot-check-headless-session-empty-working-directory")
# Cron's PATH does not hold ~/.local/bin, where claude is installed.
HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_ANSWER_JSON_SCHEMA = {
    "type": "object", "required": ["answers"],
    "properties": {"answers": {"type": "array", "items": {
        "type": "object", "required": ["number", "state", "why"],
        "properties": {"number": {"type": "integer"},
                       "state": {"type": "string", "enum": list(HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES)},
                       "why": {"type": "string"}}}}}}
HOOK_RULE_HINT_RATING_SPOT_CHECK_PROMPT_FIXED_INSTRUCTIONS = """Each numbered answer below is an agent's rating of a message a hook gave it: a hint, a warning or a refusal, which opens with the rule's ID as `[rule <id>]`. The agent wrote `#hint_relevant#` when the message was of use to what it was doing, or `#hint_not_relevant#` when it was not, with a short reason. The agent the message interrupted wrote the rating, so it may have called a message not relevant only to get on with its work.

For each answer, judge from the texts given whether the rating is right. A message that warned of a real problem in what the agent was doing, or that changed what it did next, was relevant. A message about something the agent was not doing, or that told it only what its text before the message shows it already knew, was not relevant. An agent's reason that it already knew holds only where its text before the message shows it.

Give each answer exactly one state:
- RATING_CORRECT: the rating fits the texts.
- RATING_INCORRECT: the rating does not fit the texts.
- RATING_CANNOT_BE_JUDGED: the texts are not enough to judge.
Give each answer's number as it is given here, and one sentence of why.

"""
HOOK_ERROR_TOOL_RESULT_PATTERN = re.compile(r"^[A-Za-z]+(?::\S*)? hook error: ")
HOOK_ERROR_PREFIX_PATTERN = re.compile(r"^[A-Za-z]+(?::\S*)? hook error: (?:\[[^\]\n]*\]: )?")
RULES_WRITTEN_BEFORE_THEIR_IDS_PATH = Path(__file__).with_name(
    "claude-code-registered-hook-rule-id-to-origin-commit-pr-and-agent-seat-of-rules-whose-message-predates-its-id.json")
# What --format=%x00 puts before each commit line, as no diff line starts with it.
COMMIT_LINE_START = "\x00"
MERGE_SUBJECT_PATTERN = re.compile(r"^Merge pull request #(\d+) ")
SQUASH_MERGE_SUBJECT_PATTERN = re.compile(r"\(#(\d+)\)\s*$")
SQUASH_MERGED_AGENT_SEAT_NOTE = "squash-merged, so its agent-seat is in the pull request's description"
REPORT_NOTE_AUTHOR_UNKNOWN_FOR_HOOK_RULE_WHOSE_ID_IS_IN_NO_GIT_COMMIT = (
    "no commit's diff in `git log -p` adds its ID, so who wrote it is not known")
CANDIDATES_NOT_VERDICTS_LINE = (
    "Each rule below is a candidate to question, not a verdict: a guard against a rare, permanent harm "
    "may rightly never fire.")


def _load(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


rule_ids = _load("claude_code_registered_hook_rule_id_pattern_hook_files_list_and_source_scan_common",
                 REPOSITORY / "nn-systems" / "general-tools"
                 / "claude-code-registered-hook-rule-id-pattern-hook-files-list-and-source-scan-common.py")
headless_command_line = _load(
    "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode_common",
    REPOSITORY / "nn-systems" / "general-tools"
    / "claude-code-headless-run-command-line-prefix-with-no-connectors-and-explicit-permission-mode-common.py")
RULE_ID_OPENING_A_LINE_PATTERN = re.compile(r"^[ \t]*" + rule_ids.RULE_ID_PATTERN.pattern, re.MULTILINE)
HOOK_RULE_HINT_RATING_QUESTION_ASKED_RULE_ID_PATTERN = re.compile(
    re.escape(HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.split("{rule_id}")[0]) + "(" + rule_ids.RULE_ID_WORDS + ")"
    + re.escape(HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.split("{rule_id}")[1]))
HOOK_RULE_HINT_RATING_LINE_PATTERN = re.compile(r"^[ \t]*#hint_(relevant|not_relevant)# (" + rule_ids.RULE_ID_WORDS
                                 + r")(?::[ \t]*(.*?))?[ \t]*$", re.MULTILINE)


class GitLookupFailed(Exception):
    pass


def git(repository, *arguments):
    try:
        completed = subprocess.run(["git", "-C", str(repository), *arguments], capture_output=True, text=True,
                                   timeout=GIT_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitLookupFailed(f"`{shlex.join(['git', '-C', str(repository), *arguments])}` failed: {error}") from error
    if completed.returncode != 0:
        raise GitLookupFailed(f"`{shlex.join(['git', '-C', str(repository), *arguments])}` exited {completed.returncode}: "
                              f"{completed.stderr.strip()[:300]}")
    return completed.stdout


def registered_rules(repository):
    """[{id, hook, line}] for each rule ID the registered hooks write, first place only."""
    rules = []
    for hook in rule_ids.registered_hook_paths(repository / ".claude" / "settings.json"):
        try:
            source = (repository / hook).read_text(encoding="utf-8")
        except OSError:
            continue
        for rule_id, lines in sorted(rule_ids.rule_ids_in_source(source).items()):
            rules.append({"id": rule_id, "hook": hook, "line": lines[0]})
    return rules


def commits_adding_each_rule_id(repository):
    """{rule ID: (sha, committer time)} of the oldest commit whose added lines hold the ID, in any file."""
    output = git(repository, "log", "--reverse", "--format=%x00%H %cI", "--unified=0",
                 "-G", r"\[rule ", "-p", "HEAD")
    commits, current = {}, None
    for line in output.splitlines():
        if line.startswith(COMMIT_LINE_START):
            sha, when = line[1:].split(" ", 1)
            current = sha, datetime.datetime.fromisoformat(when)
        elif current and line.startswith("+") and not line.startswith("+++"):
            for rule_id in rule_ids.RULE_ID_PATTERN.findall(line):
                commits.setdefault(rule_id, current)
    return commits


def hook_rule_id_to_origin_commit_pull_request_and_agent_seat_of_rules_whose_message_predates_its_id_json_load(path=None):
    """{rule ID: {commit, pull_request, agent_seat}} from RULES_WRITTEN_BEFORE_THEIR_IDS_PATH."""
    return json.loads((path or RULES_WRITTEN_BEFORE_THEIR_IDS_PATH).read_text(encoding="utf-8"))


def first_parent_merges_oldest_first(repository):
    output = git(repository, "log", "--first-parent", "--merges", "--reverse", "--format=%H %s", "HEAD")
    return [line.split(" ", 1) for line in output.splitlines() if line]


def first_parent_commit_subjects(repository):
    """{sha: subject} of every commit on HEAD's first-parent history."""
    output = git(repository, "log", "--first-parent", "--format=%H %s", "HEAD")
    return dict(line.split(" ", 1) if " " in line else (line, "") for line in output.splitlines() if line)


def pull_request_bringing(repository, sha, merges, first_parent_subjects):
    """The number of the pull request that brought the commit, or None when none did: for a commit on
    the first-parent history, the `(#<number>)` its subject ends with, as GitHub's squash merge writes
    it; for any other, the oldest merge on the first-parent history that holds it."""
    if sha in first_parent_subjects:
        match = SQUASH_MERGE_SUBJECT_PATTERN.search(first_parent_subjects[sha])
        return match.group(1) if match else None
    low, high = 0, len(merges)
    while low < high:
        middle = (low + high) // 2
        holds = subprocess.run(["git", "-C", str(repository), "merge-base", "--is-ancestor", sha, merges[middle][0]],
                               capture_output=True, timeout=GIT_TIMEOUT_SECONDS, check=False).returncode == 0
        if holds:
            high = middle
        else:
            low = middle + 1
    if low == len(merges):
        return None
    match = MERGE_SUBJECT_PATTERN.match(merges[low][1])
    return match.group(1) if match else None


def rule_origins(repository, rules, recorded_origins):
    """Fill each rule's added (time its ID was committed), seat, pull_request and origin_note; return
    the git lookups that failed. A rule whose ID is in no commit and not in recorded_origins gets the
    origin_note REPORT_NOTE_AUTHOR_UNKNOWN_FOR_HOOK_RULE_WHOSE_ID_IS_IN_NO_GIT_COMMIT."""
    failures = []
    try:
        merges = first_parent_merges_oldest_first(repository)
        first_parent_subjects = first_parent_commit_subjects(repository)
        id_commits = commits_adding_each_rule_id(repository)
    except GitLookupFailed as error:
        failures.append(str(error))
        merges, first_parent_subjects, id_commits = [], {}, None
    for rule in rules:
        rule.update(added=None, seat=None, pull_request=None, origin_note="")
        if id_commits is None:
            rule["origin_note"] = "its origin could not be read"
            continue
        id_commit = id_commits.get(rule["id"])
        rule["added"] = id_commit[1] if id_commit else None
        recorded = recorded_origins.get(rule["id"])
        if recorded:
            rule["seat"], rule["pull_request"] = recorded["agent_seat"], recorded["pull_request"]
            if not recorded["pull_request"]:
                rule["origin_note"] = "committed to main without a pull request"
            continue
        if id_commit is None:
            rule["origin_note"] = REPORT_NOTE_AUTHOR_UNKNOWN_FOR_HOOK_RULE_WHOSE_ID_IS_IN_NO_GIT_COMMIT
            continue
        try:
            rule["pull_request"] = pull_request_bringing(repository, id_commit[0], merges, first_parent_subjects)
            if id_commit[0] in first_parent_subjects and rule["pull_request"]:
                rule["origin_note"] = SQUASH_MERGED_AGENT_SEAT_NOTE
            else:
                rule["seat"] = git(repository, "log", "-1", "--format=%an", id_commit[0]).strip()
                if not rule["pull_request"] and id_commit[0] in first_parent_subjects:
                    rule["origin_note"] = "committed to main without a pull request"
        except (GitLookupFailed, subprocess.TimeoutExpired, OSError) as error:
            failures.append(f"{rule['id']}: {error}")
            rule["origin_note"] = "its origin could not be read"
    return failures


def counted_texts(record):
    """The texts in one transcript record that a hook handed the agent."""
    if record.get("type") == "attachment":
        attachment = record.get("attachment") or {}
        if attachment.get("type") == "hook_additional_context":
            content = attachment.get("content")
            return [content] if isinstance(content, str) else [c for c in content or [] if isinstance(c, str)]
        if attachment.get("type") == "hook_blocking_error":
            blocking = attachment.get("blockingError")
            if isinstance(blocking, dict):
                blocking = blocking.get("blockingError")
            return [blocking] if isinstance(blocking, str) else []
        return []
    if record.get("type") != "user":
        return []
    content = (record.get("message") or {}).get("content")
    texts = []
    for item in content if isinstance(content, list) else []:
        if not (isinstance(item, dict) and item.get("type") == "tool_result"):
            continue
        result = item.get("content")
        if isinstance(result, list):
            result = "".join(part.get("text", "") for part in result if isinstance(part, dict))
        if isinstance(result, str) and HOOK_ERROR_TOOL_RESULT_PATTERN.match(result):
            texts.append(result)
    return texts


def firing_rule_ids_in_hook_text(text):
    """The rule IDs that open the text, after any hook-error prefix, or open one of its lines."""
    return RULE_ID_OPENING_A_LINE_PATTERN.findall(HOOK_ERROR_PREFIX_PATTERN.sub("", text, count=1))


def agent_text_in_transcript_assistant_record(record):
    """The text an agent wrote in one assistant record, or "" for any other record."""
    if record.get("type") != "assistant":
        return ""
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(item["text"] for item in content
                     if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str))


def hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(record):
    """[(rule ID, relevant, reason)] for each rating line in the text an agent wrote in one record."""
    return [(rule_id, verdict == "relevant", reason or "")
            for verdict, rule_id, reason in HOOK_RULE_HINT_RATING_LINE_PATTERN.findall(agent_text_in_transcript_assistant_record(record))]


def record_time(record):
    try:
        return datetime.datetime.fromisoformat(str(record.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        return None


def count_in_transcript(path, added_by_id, counts, unknown_counts, ratings):
    """Add the transcript's firings to the counts, and its first rating of each rule to ratings,
    {(transcript, rule ID): {relevant, reason, transcript, timestamp, message, text_before_message,
    text_with_rating}}, or None for a rule asked about and not rated, message being the rule's last message
    before the rating in the transcript, or ""; raise OSError when it cannot be read."""
    markers = (RULE_ID_BYTES, *HINT_RATING_HASHTAG_BYTE_STRINGS_SEARCHED_IN_TRANSCRIPT_PRESCAN)
    with open(path, "rb") as handle:
        if os.fstat(handle.fileno()).st_size == 0:
            return
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            if all(mapped.find(marker) < 0 for marker in markers):
                return
            lines = mapped[:].splitlines()
    # The last line of agent text is kept unparsed, and parsed only when a message fires after it.
    last_agent_line, last_message = b"", {}
    for line in lines:
        if not any(marker in line for marker in markers):
            if ASSISTANT_RECORD_TYPE_BYTE_STRING_SEARCHED_IN_TRANSCRIPT_LINE_PRESCAN in line and TEXT_CONTENT_BLOCK_BYTE_STRING_SEARCHED_IN_TRANSCRIPT_LINE_PRESCAN in line:
                last_agent_line = line
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        when = record_time(record)
        text = agent_text_in_transcript_assistant_record(record)
        for rule_id, relevant, reason in hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(record):
            message, line_before_message = last_message.get(rule_id, ("", b""))
            # Only a rule asked about, and not yet rated, in this transcript takes a rating.
            if (str(path), rule_id) not in ratings or ratings[(str(path), rule_id)] is not None:
                continue
            try:
                text_before_message = agent_text_in_transcript_assistant_record(json.loads(line_before_message)) if line_before_message else ""
            except ValueError:
                text_before_message = ""
            ratings[(str(path), rule_id)] = {
                "relevant": relevant, "reason": reason, "transcript": str(path), "timestamp": record.get("timestamp"),
                "message": message, "text_before_message": text_before_message, "text_with_rating": text}
        if text:
            last_agent_line = line
        for hook_text in counted_texts(record):
            for rule_id in HOOK_RULE_HINT_RATING_QUESTION_ASKED_RULE_ID_PATTERN.findall(hook_text):
                ratings.setdefault((str(path), rule_id), None)
            for rule_id in firing_rule_ids_in_hook_text(hook_text):
                last_message[rule_id] = (hook_text, last_agent_line)
                if rule_id not in added_by_id:
                    unknown_counts[rule_id] = unknown_counts.get(rule_id, 0) + 1
                elif added_by_id[rule_id] is None or (when is not None and when >= added_by_id[rule_id]):
                    counts[rule_id] = counts.get(rule_id, 0) + 1


def count_firings(directories, rules):
    """(counts, unknown_counts, ratings, transcripts_read, problems) over the transcripts changed since
    the earliest ID was added; ratings as count_in_transcript fills them."""
    added_by_id = {rule["id"]: rule["added"] for rule in rules}
    known_times = [when for when in added_by_id.values() if when is not None]
    since = min(known_times).timestamp() if known_times else 0
    counts, unknown_counts, ratings, problems, read = {}, {}, {}, [], 0
    for directory in directories:
        if not Path(directory).is_dir():
            problems.append(f"{directory}: not a directory this program can read, so it was not counted")
            continue
        for root, _, names in os.walk(directory, onerror=lambda error: problems.append(f"{error.filename}: {error}")):
            for name in names:
                if not name.endswith(".jsonl"):
                    continue
                path = os.path.join(root, name)
                try:
                    if os.stat(path).st_mtime < since:
                        continue
                    count_in_transcript(path, added_by_id, counts, unknown_counts, ratings)
                    read += 1
                except (OSError, ValueError) as error:
                    problems.append(f"{path}: {error}")
    return counts, unknown_counts, ratings, read, problems


def hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(ratings):
    """{rule ID: {answers, not_relevant, share, unrated, group, samples}}, group being the label of the first of
    HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE the rule meets, or None, and samples up to SAMPLE_ANSWERS_PER_FLAGGED_RULE of a
    flagged rule's answers, spread over them oldest first."""
    by_rule, unrated = {}, {}
    for (_, rule_id), answer in ratings.items():
        if rule_id == HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID:
            continue
        by_rule.setdefault(rule_id, [])
        if answer is None:
            unrated[rule_id] = unrated.get(rule_id, 0) + 1
        else:
            # A copy, as the spot-check writes its state into each sample.
            by_rule[rule_id].append(dict(answer))
    rates = {}
    for rule_id, answers in by_rule.items():
        answers.sort(key=lambda answer: (str(answer["timestamp"]), answer["transcript"]))
        not_relevant = sum(1 for answer in answers if not answer["relevant"])
        share = not_relevant / len(answers) if answers else 0.0
        group = next((label for label, minimum_answers, minimum_share in HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE
                      if len(answers) >= minimum_answers and share >= minimum_share), None)
        step = max(1, len(answers) / SAMPLE_ANSWERS_PER_FLAGGED_RULE)
        samples = ([answers[int(index * step)] for index in range(min(len(answers), SAMPLE_ANSWERS_PER_FLAGGED_RULE))]
                   if group else [])
        rates[rule_id] = {"answers": len(answers), "not_relevant": not_relevant, "share": share,
                          "unrated": unrated.get(rule_id, 0), "group": group,
                          "samples": samples, "spot_check_failure": None}
    return rates


def hook_rule_hint_rating_spot_check_text_cut_to_last_characters(text):
    return text if len(text) <= HOOK_RULE_HINT_RATING_SPOT_CHECK_TEXT_LAST_CHARACTERS_KEPT else "[...]\n" + text[-HOOK_RULE_HINT_RATING_SPOT_CHECK_TEXT_LAST_CHARACTERS_KEPT:]


def hook_rule_hint_rating_spot_check_prompt_for_rule_samples_build(rule_id, samples):
    parts = [HOOK_RULE_HINT_RATING_SPOT_CHECK_PROMPT_FIXED_INSTRUCTIONS, f"The rule is `{rule_id}`.\n"]
    for number, answer in enumerate(samples, start=1):
        parts.append(f"## Answer {number}\n\n### The agent's text just before the message\n\n"
                     f"{hook_rule_hint_rating_spot_check_text_cut_to_last_characters(answer['text_before_message']) or '(none)'}\n\n### The message\n\n"
                     f"{hook_rule_hint_rating_spot_check_text_cut_to_last_characters(answer['message']) or '(not found in the transcript)'}\n\n"
                     f"### The agent's text holding its rating\n\n{hook_rule_hint_rating_spot_check_text_cut_to_last_characters(answer['text_with_rating'])}\n")
    return "\n".join(parts)


def hook_rule_hint_rating_spot_check_headless_session_run(prompt):
    """(the session's structured answer, None), or (None, why it failed)."""
    command = headless_command_line.claude_code_headless_run_command_line_prefix_build(
        "dontAsk", program=HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH) + [
        "--model", HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_CLAUDE_MODEL_NAME, "--output-format", "stream-json", "--verbose",
        "--json-schema", json.dumps(HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_ANSWER_JSON_SCHEMA), "--tools", ""]
    try:
        HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY.mkdir(parents=True, exist_ok=True)
        process = subprocess.Popen(command, cwd=str(HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    except OSError as error:
        return None, f"could not start `{HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH}`: {error}"
    try:
        stdout, stderr = process.communicate(prompt, timeout=HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return None, f"claude was stopped after {HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS} seconds"
    if process.returncode != 0:
        return None, f"claude exited {process.returncode}: {(stderr or stdout).strip()[-500:]}"
    result = None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            result = event
    if result is None:
        return None, f"claude gave no result event: {stdout.strip()[-500:]!r}"
    if result.get("is_error") or result.get("subtype") != "success":
        return None, f"claude reported an error: {str(result)[-500:]}"
    if not isinstance(result.get("structured_output"), dict):
        return None, "claude gave no structured answer"
    return result["structured_output"], None


def hook_rule_hint_rating_spot_check_answer_to_one_output_state_per_sample_validate(answer, sample_count):
    """([(state, why)] for each sample in order, None) or (None, why the answer is not usable): each
    sample must have exactly one state, one of HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES."""
    given = answer.get("answers") if isinstance(answer, dict) else None
    if not isinstance(given, list):
        return None, "its answer holds no list of answers"
    by_number = {}
    for item in given:
        if not isinstance(item, dict) or item.get("number") not in range(1, sample_count + 1):
            return None, f"it answered for something other than answers 1 to {sample_count}: {str(item)[:200]}"
        if item["number"] in by_number:
            return None, f"it gave answer {item['number']} more than one state"
        if item.get("state") not in HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES:
            return None, f"it gave answer {item['number']} the state {item.get('state')!r}, which is not listed"
        by_number[item["number"]] = (item["state"], str(item.get("why", "")))
    missing = [number for number in range(1, sample_count + 1) if number not in by_number]
    if missing:
        return None, "it gave no state for answer " + ", ".join(str(number) for number in missing)
    return [by_number[number] for number in range(1, sample_count + 1)], None


def hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples(rates):
    """Spot-check the samples of each rule flagged HOOK_RULE_HINT_REVIEW_FLAG_GROUP_LABEL_WHOSE_SAMPLES_ARE_SPOT_CHECKED: set each sample's
    spot_check_state and spot_check_why, or the rule's spot_check_failure; return the failures."""
    failures = []
    for rule_id, rate in sorted(rates.items()):
        if rate["group"] != HOOK_RULE_HINT_REVIEW_FLAG_GROUP_LABEL_WHOSE_SAMPLES_ARE_SPOT_CHECKED:
            continue
        answer, failure = hook_rule_hint_rating_spot_check_headless_session_run(hook_rule_hint_rating_spot_check_prompt_for_rule_samples_build(rule_id, rate["samples"]))
        states = None
        if answer is not None:
            states, failure = hook_rule_hint_rating_spot_check_answer_to_one_output_state_per_sample_validate(answer, len(rate["samples"]))
        if failure:
            rate["spot_check_failure"] = failure
            failures.append(f"{rule_id}: {failure}")
            continue
        for sample, (state, why) in zip(rate["samples"], states):
            sample["spot_check_state"], sample["spot_check_why"] = state, why
    return failures


def hook_rule_hint_rating_report_section_markdown_lines(rules, rates):
    """The report's lines for the ratings, from hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples() after hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples()."""
    hooks = {rule["id"]: rule["hook"] for rule in rules}
    lines = ["", "## Each rule's rating by the agents it was shown to", "",
             "One answer per transcript and rule, `#hint_relevant#` or `#hint_not_relevant#`, counted only after a "
             "hook asked for it there; a question with no answer after it is unrated. "
             + "; ".join(f'"{label}": at least {minimum_answers} answers, {minimum_share:.0%} or more not relevant'
                         + (f", under {upper:.0%}" if upper is not None else "")
                         for (label, minimum_answers, minimum_share), upper in zip(
                             HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE,
                             [None] + [group[2] for group in
                                       HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE[:-1]]))
             + "."]
    rated = [rule["id"] for rule in rules if rule["id"] in rates]
    if rated:
        lines += ["", "| Rule ID | Answers | Not relevant | Share not relevant | Unrated | Flagged | Hook |",
                  "|---|---|---|---|---|---|---|"]
        lines += [f"| `{rule_id}` | {rates[rule_id]['answers']} | {rates[rule_id]['not_relevant']} | "
                  f"{rates[rule_id]['share']:.0%} | {rates[rule_id]['unrated']} | {rates[rule_id]['group'] or ''} | "
                  f"`{hooks[rule_id]}` |" for rule_id in rated]
    lines += ["", f"{len(rules) - len(rated)} of {len(rules)} rules have no answer and no question."]
    for label, _, _ in HOOK_RULE_HINT_REVIEW_FLAG_GROUPS_MINIMUM_RATINGS_AND_NOT_RELEVANT_SHARE:
        flagged = [rule_id for rule_id in [*rated, *sorted(set(rates) - set(rated))]
                   if rates[rule_id]["group"] == label]
        lines += ["", f'## Rules flagged "{label}" ({len(flagged)})', ""]
        if not flagged:
            lines.append("None.")
            continue
        lines.append(REPORT_NOTE_FLAGGED_HOOK_RULES_ARE_FOR_REVIEW_NEVER_AUTOMATIC_REMOVAL
                     + (" " + REPORT_NOTE_SAYING_REVIEW_FLAGGED_HOOK_RULES_HINT_RATING_SAMPLES_WERE_SPOT_CHECKED_BY_FRESH_HEADLESS_CLAUDE_SESSION if label == HOOK_RULE_HINT_REVIEW_FLAG_GROUP_LABEL_WHOSE_SAMPLES_ARE_SPOT_CHECKED else ""))
        for rule_id in flagged:
            rate = rates[rule_id]
            lines += ["", f"### `{rule_id}`, {rate['share']:.0%} of {rate['answers']} answers not relevant", ""]
            if label == HOOK_RULE_HINT_REVIEW_FLAG_GROUP_LABEL_WHOSE_SAMPLES_ARE_SPOT_CHECKED:
                if rate["spot_check_failure"]:
                    lines += [f"Spot-check FAILED: {rate['spot_check_failure']}.", ""]
                else:
                    states = [sample["spot_check_state"] for sample in rate["samples"]]
                    lines += ["Spot-check of the samples: "
                              + ", ".join(f"{state} {states.count(state)}" for state in HOOK_RULE_HINT_RATING_SPOT_CHECK_OUTPUT_STATES) + ".", ""]
            for sample in rate["samples"]:
                state = (f" {sample['spot_check_state']}: {sample['spot_check_why']}"
                         if sample.get("spot_check_state") else "")
                lines.append(f"- {'relevant' if sample['relevant'] else 'not relevant'}: "
                             f"{sample['reason'] or '(no reason given)'} ({sample['transcript']}, "
                             f"{sample['timestamp']}).{state}")
    unknown = sorted(rule_id for rule_id in rates if rule_id not in hooks)
    if unknown:
        lines += ["", "## Rated IDs that no registered hook writes", "",
                  "A rule removed or renamed since, or a hook on a branch that has not merged.", "",
                  "| Rule ID | Answers | Not relevant | Unrated |", "|---|---|---|---|"]
        lines += [f"| `{rule_id}` | {rates[rule_id]['answers']} | {rates[rule_id]['not_relevant']} | "
                  f"{rates[rule_id]['unrated']} |" for rule_id in unknown]
    return lines


def report_text(today, rules, counts, unknown_counts, directories, read, problems, rates=None):
    def origin(rule):
        if rule["pull_request"]:
            pull_request = f"PR {rule['pull_request']}"
        else:
            pull_request = rule["origin_note"] or "no pull request found"
        if rule["seat"]:
            seat = rule["seat"]
        elif rule["pull_request"] and rule["origin_note"]:
            seat = f"unknown: {rule['origin_note']}"
        else:
            seat = "unknown"
        return f"{seat} | {pull_request}"

    def added(rule):
        return rule["added"].date().isoformat() if rule["added"] else "no commit adds it"

    unseen = [rule for rule in rules if not counts.get(rule["id"])]
    lines = [f"# Hook rules not seen in the transcripts since their IDs were added, {today}", "",
             f"Read {read} transcripts changed since the earliest rule ID was added, under: "
             + ", ".join(f"`{directory}`" for directory in directories) + "."]
    if problems:
        lines += ["", f"Not read, so a rule listed as not seen below may have fired there ({len(problems)}):"]
        lines += [f"- {problem}" for problem in problems[:50]]
        if len(problems) > 50:
            lines.append(f"- and {len(problems) - 50} more, in this run's cron log")
    lines += ["", f"## Rules not seen ({len(unseen)} of {len(rules)})", "", CANDIDATES_NOT_VERDICTS_LINE, ""]
    if unseen:
        lines += ["| Rule ID | Hook | ID added | Agent-seat that wrote the rule | Pull request that added it |",
                  "|---|---|---|---|---|"]
        lines += [f"| `{rule['id']}` | `{rule['hook']}` | {added(rule)} | {origin(rule)} |" for rule in unseen]
    else:
        lines.append("Every rule was seen at least once.")
    lines += ["", "## Each rule's count since its ID was added", "", "| Rule ID | Count | Hook |", "|---|---|---|"]
    lines += [f"| `{rule['id']}` | {counts.get(rule['id'], 0)} | `{rule['hook']}` |" for rule in rules]
    if unknown_counts:
        lines += ["", "## IDs seen that no registered hook writes", "",
                  "A rule removed or renamed since, or a hook on a branch that has not merged.", "",
                  "| Rule ID | Count |", "|---|---|"]
        lines += [f"| `{rule_id}` | {count} |" for rule_id, count in sorted(unknown_counts.items())]
    lines += hook_rule_hint_rating_report_section_markdown_lines(rules, rates or {})
    return "\n".join(lines) + "\n"


def unknown_origin_case(repository, rule, branch):
    """Which case holds for a rule whose ID no commit's diff adds: "merge" when HEAD's copy of the hook
    holds the ID, so a merge commit's own change added it; otherwise the ID is in an edit not committed,
    and the case is where HEAD is: "detached", "main", "pushed" for a branch origin also has, or
    "unpushed"."""
    in_head = git(repository, "ls-tree", "--name-only", "HEAD", "--", rule["hook"]).strip()
    if in_head and f"[rule {rule['id']}]" in git(repository, "show", f"HEAD:{rule['hook']}"):
        return "merge"
    if not branch:
        return "detached"
    if branch == "main":
        return "main"
    # for-each-ref matches whole path components, so origin/<branch>/<more> is listed too.
    remote = f"refs/remotes/origin/{branch}"
    if remote in git(repository, "for-each-ref", "--format=%(refname)", remote).splitlines():
        return "pushed"
    return "unpushed"


SETTINGS_PATH = ".claude/settings.json"


def uncommitted_rule_edit(repository, hook):
    """(the paths among the hook and .claude/settings.json that differ from HEAD, the path the hook was
    renamed from in the index or None). A new rule's registration in settings.json is part of the same
    edit, and a move that leaves it behind merges a rule nothing runs."""
    # Not limited to the two paths: a pathspec hides the source of a rename and shows its target as added.
    fields = git(repository, "status", "--porcelain=v1", "-z", "--untracked-files=all").split("\0")
    changed, renamed_from, index = set(), None, 0
    while index < len(fields):
        entry, index = fields[index], index + 1
        if not entry:
            continue
        changed.add(entry[3:])
        if entry[0] in "RC":
            if entry[3:] == hook and entry[0] == "R":
                renamed_from = fields[index]
            index += 1
    return [path for path in (hook, SETTINGS_PATH) if path in changed], renamed_from


def undo_of_uncommitted_edit(repository, path):
    """A command that puts path back as HEAD has it, in the index and the working tree, staged or not:
    restored from HEAD when HEAD holds it, and otherwise taken out of the index and deleted."""
    if git(repository, "ls-tree", "--name-only", "HEAD", "--", path).strip():
        return shlex.join(["git", "-C", str(repository), "restore", "--staged", "--worktree", "--source=HEAD",
                           "--", path])
    return (shlex.join(["git", "-C", str(repository), "rm", "-q", "-f", "--cached", "--ignore-unmatch", "--", path])
            + " && " + shlex.join(["rm", "--", str(Path(repository) / path)]))


def unknown_origin_next_steps(repository, rules, machine, rerun_command):
    """The block printed after the FAILED lines of rules whose writer cannot be found: for each rule,
    the next step of the one case that holds."""
    rerun = f"then run, on {machine}:\n    {rerun_command}"
    lines = [f"What to do for each ID a FAILED line above names, found with git in the checkout {repository} "
             f"on {machine}:"]
    try:
        branch = git(repository, "branch", "--show-current").strip()
        cases = []
        for rule in rules:
            case = unknown_origin_case(repository, rule, branch)
            files, renamed_from = (([], None) if case == "merge"
                                   else uncommitted_rule_edit(repository, rule["hook"]))
            # settings.json is left out: restoring it whole would drop other uncommitted edits to it.
            undo = (" && ".join(undo_of_uncommitted_edit(repository, path)
                                for path in [rule["hook"], *([renamed_from] if renamed_from else [])])
                    if case == "main" else "")
            cases.append((rule, case, files, renamed_from, undo))
    except GitLookupFailed as error:
        return (lines[0] + f"\nNot found: which case holds could not be read, because {error}. Run that git "
                f"command, as it is written there, on {machine}, to see why it failed, and fix that; {rerun}")
    for rule, case, files, renamed_from, undo in cases:
        hook, rule_id = rule["hook"], rule["id"]
        named = " and ".join(files) if files else hook
        if case == "merge":
            step = (f"HEAD's copy of {hook} holds the ID, so a merge commit's own change added it, such as a "
                    f"conflict resolution. Who wrote the rule is not known: the merge's author need not be the "
                    f"writer, and this program does not find the commit that first wrote the rule's message. Ask "
                    f"the user which commit first wrote the rule's message, which pull request brought that commit, "
                    f"and which agent-seat wrote it. Then add the rule, on a topic branch, to "
                    f"nn-systems/general-tools/{RULES_WRITTEN_BEFORE_THEIR_IDS_PATH.name}, keyed \"{rule_id}\", with "
                    f"\"commit\": that commit's full hash, \"pull_request\": the pull request's number as a string, "
                    f"or null when the commit went onto main without one, and \"agent_seat\": that agent-seat. The "
                    f"first run of this program after that change merges into main and reaches this checkout says "
                    f"who wrote the rule.")
        elif case == "main":
            registration = f"any changes that register {hook}" + (f" in place of {renamed_from}" if renamed_from else "")
            step = (f"the ID is in an edit to {named} not committed in this checkout, which is on main. If the edit "
                    f"is your work, move the edit to a topic branch: make a worktree for the branch with "
                    f"`cd {repository} && python3 scripts/agent-seat-worktree-create-with-owner-file.py <topic "
                    f"branch name>`, which prints the worktree's path; copy {repository}/{hook} to the same path "
                    f"in that worktree")
            if renamed_from:
                step += (f", run `git -C <that worktree's path> rm -q -- {renamed_from}`, as the edit renamed it to "
                         f"{hook}")
            if SETTINGS_PATH in files:
                step += (f", and make there, in {SETTINGS_PATH}, {registration}, which `git -C {repository} diff "
                         f"HEAD -- {SETTINGS_PATH}` shows; commit there and open a pull request. Then undo the edit "
                         f"here: run `{undo}`, and undo by hand those changes to {repository}/{SETTINGS_PATH}, "
                         f"keeping its other uncommitted changes, which may be another edit's")
            else:
                step += f", commit there and open a pull request, then undo the edit here with `{undo}`"
            step += (". The first run of this program after the pull request merges into main and main reaches "
                     "this checkout says who wrote the rule.\n  If the edit is not your work, leave it to whoever "
                     "is making it.")
        elif case == "detached":
            step = (f"the ID is in an edit to {named} not committed in this checkout, whose HEAD is detached, so a "
                    f"commit made here would be on no branch. If the edit is your work, put it on a branch with "
                    f"`git -C {repository} switch -c <topic branch name>`, commit it there, {rerun}\n"
                    f"  If the edit is not your work, leave it to whoever is making it.")
        else:
            step = (f"the ID is in an edit to {named} not committed on branch {branch}. If the edit is your work, "
                    f"commit it on {branch}")
            if case == "pushed":
                step += (f" as a new commit, not by amending or rebasing, because {branch} is pushed as "
                         f"origin/{branch}, and once its pull request is marked ready, its nn-head-commit is a "
                         f"frozen-head, which must not be rewritten; {rerun}")
            else:
                step += f", {rerun}"
            step += "\n  If the edit is not your work, leave it to whoever is making it."
        lines.append(f"- `[rule {rule_id}]` in {hook}: {step}")
    return "\n".join(lines)


def write_report(report_directory, today, text):
    report_directory.mkdir(parents=True, exist_ok=True)
    path = report_directory / f"{JOB_NAME}-{today}-report.md"
    temporary = path.with_name(path.name + ".partial")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
    return path


def main(argv=None, now=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--transcript-directory", action="append", type=Path,
                        help="a directory of transcripts to count in; repeatable; default: both machines' "
                             "copies in the log-store")
    parser.add_argument("--report-directory", type=Path, default=DEFAULT_REPORT_DIRECTORY,
                        help=f"where the report goes; default: {DEFAULT_REPORT_DIRECTORY}")
    arguments = parser.parse_args(sys.argv[1:] if argv is None else argv)
    # Absolute, so the commands printed below work from any directory.
    arguments.report_directory = arguments.report_directory.absolute()
    directories = [directory.absolute() for directory in arguments.transcript_directory or []]
    rerun_arguments = [part for directory in directories for part in ("--transcript-directory", str(directory))]
    if arguments.report_directory != DEFAULT_REPORT_DIRECTORY.absolute():
        rerun_arguments += ["--report-directory", str(arguments.report_directory)]
    rerun_command = "python3 " + shlex.join([str(Path(__file__).resolve()), *rerun_arguments])
    machine = socket.gethostname()
    directories = directories or list(DEFAULT_TRANSCRIPT_DIRECTORIES)
    today = (now or datetime.datetime.now(datetime.timezone.utc)).date().isoformat()

    rules = registered_rules(REPOSITORY)
    git_failures = rule_origins(REPOSITORY, rules, hook_rule_id_to_origin_commit_pull_request_and_agent_seat_of_rules_whose_message_predates_its_id_json_load())
    counts, unknown_counts, ratings, read, problems = count_firings(directories, rules)
    problems = [f"git lookup: {failure}" for failure in git_failures] + problems
    rates = hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(ratings)
    spot_check_failures = hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples(rates)
    text = report_text(today, rules, counts, unknown_counts, directories, read, problems, rates)
    try:
        path = write_report(arguments.report_directory, today, text)
    except OSError as error:
        print(f"{JOB_NAME}: FAILED: the report could not be written to {arguments.report_directory}: {error}. "
              f"No report was written, so no list of the rules not seen since their IDs were added was made.\n"
              f"Make {arguments.report_directory} a directory that user {getpass.getuser()}, who ran this program, "
              f"can write to on {machine}: if nothing is at that path, create it with "
              f"`mkdir -p {arguments.report_directory}`; if a file that is not a directory is there, find out "
              f"what wrote it before you move it; if the directory exists, give that user write permission to it.\n"
              f"Then run, on {machine}:\n    {rerun_command}", file=sys.stderr)
        return 1
    print(path)
    for problem in problems:
        print(f"{JOB_NAME}: not read: {problem}", file=sys.stderr)
    if problems:
        print(f"{JOB_NAME}: the report at {path} was still written, but a rule it lists as not seen may have "
              f"fired in what was not read.\n"
              f"For each `not read:` line above that names a transcript or a directory: run `ls -ld <that path>` "
              f"on {machine}, to see whether it exists and user {getpass.getuser()}, who "
              f"ran this program, can read it, and fix what stops the read. A machine's directory that "
              f"scripts/transcript-mirror-to-log-store.py has not made yet needs no fix.\n"
              f"For each `not read: git lookup:` line above: run the git command it quotes, as it is written there, "
              f"to see why it failed, and fix that.\n"
              f"Then run, on {machine}:\n    {rerun_command}", file=sys.stderr)
    unknown_origins = [rule for rule in rules if rule["origin_note"] == REPORT_NOTE_AUTHOR_UNKNOWN_FOR_HOOK_RULE_WHOSE_ID_IS_IN_NO_GIT_COMMIT]
    for rule in unknown_origins:
        print(f"{JOB_NAME}: FAILED: {rule['hook']} writes `[rule {rule['id']}]`, which no commit's diff in "
              f"`git log -p` in the history of this checkout, {REPOSITORY}, adds and "
              f"nn-systems/general-tools/{RULES_WRITTEN_BEFORE_THEIR_IDS_PATH.name} does not list, so the report "
              f"cannot say who wrote the rule; the report was still written, with that rule's agent-seat unknown, "
              f"to {path}. The lines after the last FAILED line say what to do.", file=sys.stderr)
    if unknown_origins:
        print(unknown_origin_next_steps(REPOSITORY, unknown_origins, machine, rerun_command), file=sys.stderr)
    for failure in spot_check_failures:
        print(f"{JOB_NAME}: FAILED: the spot-check of the rule {failure}. The report at {path} was still "
              f"written, with no spot-check for that rule.", file=sys.stderr)
    if spot_check_failures:
        print(f"For each spot-check FAILED line above: when it says claude exited, could not start or was "
              f"stopped, run `{HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH} -p --strict-mcp-config --permission-mode dontAsk "
              f"--model {HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_CLAUDE_MODEL_NAME} hello` on {machine} as user {getpass.getuser()}, who ran this "
              f"program: when it says claude is not logged in, tell the user what it printed, as only he can "
              f"log in; otherwise fix what it shows. When it says the answer named a state not listed, gave no "
              f"state or gave none for an answer, the prompt HOOK_RULE_HINT_RATING_SPOT_CHECK_PROMPT_FIXED_INSTRUCTIONS in {Path(__file__).resolve()} "
              f"is the place to fix.\nThen run, on {machine}:\n    {rerun_command}", file=sys.stderr)
    return 1 if problems or unknown_origins or spot_check_failures else 0


if __name__ == "__main__":
    sys.exit(main())
