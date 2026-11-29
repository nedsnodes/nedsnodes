#!/usr/bin/env python3
"""Print, for each agent-seat on ned-box, the idle sweep's verdict: whether the agent-seat is
idle and, when it is, which rule of the idle sweep decides what happens next.

This is the first build-slice of the idle sweep (docs/issues/940-tasks-raise-themselves-when-their-
due-time-passes.md, § The idle sweep). It decides only what code decides, and it acts on nothing:
it sends no message, starts no headless agent-session, writes no alert and keeps no log, so a
verdict here changes nothing on the machine. The second build-slice,
scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py, calls
verdict_for_seat itself, judges the cases marked "judge", sends, and runs on a schedule; before it
escalates a wait a rule 2 message was sent on, it calls
transcript_tool_calls_and_assistant_texts_since for what the agent-seat did since the sentences
that wait's messages named.

What it reads, for each agent-seat that has a handoff-supervisor state file
(`<handoff directory>/<seat>-supervisor-state.json`):
- the agent-session the supervisor launched last, and its transcript under the projects root,
  with every subagent transcript under that agent-session's `subagents/` folder, including those
  under `subagents/workflows/` of the agents a Workflow-tool run starts (Claude Code's Workflow
  tool runs a script that starts several subagents in the background);
- the walk-minutes in the agent-seat's `docs/walk/`, the handoff deferral marker file, the task
  list `<tasks root>/nedsnodes-<seat>-tasks/`, and, for a usage limit, `oauthAccount.accountUuid`
  in `~/.claude.json`;
- for rule 4, the due-task hook's state file for the task list, which says which tasks that hook
  has already raised for a pull request closed without merging;
- GitHub, through `gh`, for the prerequisites of open tasks, only when rule 4 needs the answer.

It prints one JSON object per agent-seat, one per line. Each holds what the later slice needs to
decide the agent-seat's rule without reading anything again: the session id, the transcript path, the last time a token was
spent and the file that showed it, what is running and since when, Workflow-tool runs included, each
subagent with the description of the Agent call that started it, each
background command with the description of the Bash call that started it and, when its command line
starts with coreutils `timeout <duration>` and runs nothing after the timed command except through a
pipe, the time that timeout stops it (a subagent that reported and
stopped while background commands it launched still run gets the time of its report under
`stopped_at` and a list of those commands under `own_running_background_commands`), the matched sentences with the code's reading of each, the agent-seat's last message, the tool calls a judge of the sentences
looks through, each marked failed when its result carried is_error, and the assistant texts it reads,
the id of each idle-sweep reminder the agent-seat marked irrelevant by running
scripts/agent-seat-idle-sweep-received-wake-message-mark-irrelevant-by-message-id.py, the rule that
applies and its decision.

What it does not handle: it keeps no record of earlier runs, so it cannot tell which turn-ending
messages it has already checked; by default it checks only the last one, and
--turn-ending-messages-since widens that. It does not know whether a usage limit ended by an
account change, since that needs the account recorded when the limit was first seen; it reports
the account now logged in; --usage-limit-record-uuid-to-ignore names a limit record rule 1 no
longer applies to, which the second build-slice decides from its log. It runs on ned-box and reads
only ned-box's files, so it does not see the Mac's agent-seats. It does not tell a sentence that
assesses an action from one that promises it: a sentence that opens with an announced-action
phrase and names a time gets the kind `promise_after_event`, as
"Going on with item 2 tomorrow sounds risky." does. With no promise phrase in it, code does not
settle it and the judge decides whether it is backed, but a reminder the judge leads to is worded
for a promise to act after an event.

How it fails: when a file it must read cannot be read, or is not UTF-8 or JSON where a whole line
is expected, or `gh` cannot answer, the agent-seat's line carries the failure under "errors" and
"rule" is null, every other agent-seat is still reported, and the program exits 1. A task file
that does not hold a task with an id is such a failure, when rule 4 reads the task list. A
prerequisite left unasked because the GitHub time budget was spent is not a failure: the line names
it under "github_conditions_skipped_for_budget", and rule 5 applies instead of rule 4. A
failure it does not expect, such as a file that changes between two reads of it, stops the program
with a traceback and exit 1. A transcript's last line that Claude Code is still writing is
skipped, except when it holds the key of a subagent or background-command launch: that is then a
failure as above, under "errors" with exit 1, and the next run reads the finished line. A
transcript whose last line holds such a key and never gets its newline, as when Claude Code died
while writing it, fails every run in the same way. A transcript that does not exist is not a
failure: the line says so under "not_checked".

Run time: it reads whole transcripts, which grow to tens of megabytes, so one run takes seconds.
"""

import argparse
import importlib.util
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _load(module_name, path):
    specification = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


_SCRIPTS = Path(__file__).resolve().parent
threshold_hook = _load("handoff_context_threshold_hook",
                       _SCRIPTS / "handoff-context-threshold-hook.py")
supervisor = _load("handoff_supervisor",
                   _SCRIPTS.parent / "nn-systems" / "handoff" / "handoff-supervisor.py")
deferred_marker_files = _load(
    "handoff_deferred_marker_and_refused_commands_files_common",
    _SCRIPTS.parent / "nn-systems" / "handoff" / "handoff-deferred-marker-and-refused-commands-files-common.py")
due_task_hook = _load("agent_seat_due_task_raise_hook", _SCRIPTS / "agent-seat-due-task-raise-hook.py")
walk_finder = _load("walk_me_through_approval_walk_minutes_and_walk_document_item_finder_common",
                    _SCRIPTS.parent / "nn-systems" / "skills" / "walk-me-through"
                    / "walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py")
fields = _load("agent_seat_idle_sweep_verdict_fields_common",
               _SCRIPTS / "agent-seat-idle-sweep-verdict-fields-common.py")
interim_recognizer = threshold_hook.interim_recognizer
TASK_NOTIFICATION_TASK_ID_PATTERN = threshold_hook.TASK_NOTIFICATION_TASK_ID_PATTERN
transcript_lookup = _load("claude_code_session_transcript_lookup_and_text_search_common",
                          _SCRIPTS / "claude-code-session-transcript-lookup-and-text-search-common.py")
user_messages = _load("search_user_messages_in_transcripts",
                      _SCRIPTS / "search-user-messages-in-transcripts.py")

IDLE_AFTER_SECONDS = 5 * 60
LAUNCHED_SESSION_ID_KEY = "launched_session_id"
# State files older than the key's rename still name the session under this key.
LEGACY_SESSION_ID_KEY = "session_id"
AGENT_EXIT_CODE_KEY = "agent_exit_code"
USAGE_LIMIT_API_ERROR = "usage_limit_reached"
SYNTHETIC_MODEL = "<synthetic>"
TASK_TOOL_NAMES = ("TaskCreate", "TaskUpdate")
# The texts Claude Code's task tools return on success: "Task #<n> created successfully: <subject>"
# and "Updated task #<n> <fields>".
TASK_TOOL_SUCCESS_RESULT_PATTERN = re.compile(
    r"Task #(?P<created>\d+) created successfully\b|Updated task #(?P<updated>\d+)\b")
# The program an agent-seat runs, with a reminder's message_id, to mark that idle-sweep reminder
# irrelevant; the sweep's reminders name it, and this program reads its Bash calls.
AGENT_SEAT_IDLE_SWEEP_RECEIVED_WAKE_MESSAGE_MARK_IRRELEVANT_PROGRAM_PATH = (
    "scripts/agent-seat-idle-sweep-received-wake-message-mark-irrelevant-by-message-id.py")
MARK_IRRELEVANT_CALL_PATTERN = re.compile(
    re.escape(Path(AGENT_SEAT_IDLE_SWEEP_RECEIVED_WAKE_MESSAGE_MARK_IRRELEVANT_PROGRAM_PATH).name)
    + r"['\"]?\s+['\"]?(?P<message_id>[0-9a-f]{32})\b")
# Coreutils `timeout`: its options, then the duration, a number with an optional unit.
TIMEOUT_COMMAND_LINE_START_PATTERN = re.compile(
    r"\s*timeout(?:\s+(?:-[fpv]+|--(?:foreground|preserve-status|verbose)"
    r"|--(?:kill-after|signal)(?:=|\s+)\S+|-[ks]\s*\S+))*"
    r"\s+(?P<number>\d+(?:\.\d*)?|\.\d+)(?P<unit>[smhd]?)\s")
HERE_DOCUMENT_OPERATOR_PATTERN = re.compile(
    r"<<(?!<)(?P<tabs_stripped>-?)[ \t]*(?P<delimiter>'[^'\n]*'|\"[^\"\n]*\"|[^\s;&|<>()]+)")
SECONDS_BY_TIMEOUT_DURATION_UNIT = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
HANDOFF_PUT_OFF_TEXT = ("Your handoff was put off at {time} and nothing is running now. "
                        "Is now a good time to hand off?")

# --- Sentence kinds and the phrase lists that pick sentences out ---
# The one copy of each list, as the design's § Promises and announced actions says: change them here.
ANNOUNCED_ACTION = fields.ANNOUNCED_ACTION
PROMISE_AFTER_EVENT = fields.PROMISE_AFTER_EVENT
STANDING_RULE = fields.STANDING_RULE
HOLD = fields.HOLD
CONDITIONAL_ON_USER = fields.CONDITIONAL_ON_USER

PROMISE_PHRASES = (
    (CONDITIONAL_ON_USER, re.compile(r"\bsay the word,? and I'?ll\b", re.I)),
    (HOLD, re.compile(r"\bI(?:'ll| will) hold\b", re.I)),
    (STANDING_RULE, re.compile(r"\bfrom now on\b|\bgoing forward\b|\bfrom here on\b|^\W*noted\b",
                               re.I)),
    (PROMISE_AFTER_EVENT, re.compile(
        r"\bI(?:'ll| will) (?:bring you|report when|carry|pick up)\b"
        r"|\bI won'?t\b.*\buntil\b"
        r"|\bI(?:'ll| will)\b.*\b(?:when|once)\b", re.I)),
)

_VERBS = (
    "open|file|create|push|commit|run|re-?run|start|dispatch|send|launch|merge|post|"
    "write|edit|fix|check|read|look|review|rebase|update|add|delete|remove|apply|"
    "test|install|restart|kill|spawn|fork|message|tell|ask|reply|draft|make|build|"
    "fetch|pull|clone|grep|search|verify|investigate|record|save|publish|comment|"
    "close|revert|rename|move|copy|land|kick off|fire|queue|retry|rerun|amend|"
    "squash|reopen|resolve|patch|implement|scan|compare|diff|inspect|confirm|"
    "re-?dispatch|re-?push|re-?file|re-?open|relaunch|notify|ping|hand|stage|finish"
)
_GERUNDS = (
    "opening|filing|creating|pushing|committing|running|re-?running|starting|"
    "dispatching|sending|launching|merging|posting|writing|editing|fixing|"
    "checking|reading|looking|reviewing|rebasing|updating|adding|deleting|"
    "removing|applying|testing|installing|restarting|killing|spawning|forking|"
    "messaging|telling|asking|replying|drafting|making|building|fetching|"
    "pulling|cloning|searching|verifying|investigating|recording|saving|"
    "publishing|commenting|closing|reverting|renaming|moving|copying|landing|"
    "kicking off|firing|queueing|queuing|retrying|amending|squashing|"
    "reopening|resolving|patching|implementing|scanning|comparing|inspecting|"
    "confirming|re-?dispatching|re-?pushing|relaunching|notifying|pinging|"
    "handing|staging|finishing|going on with"
)
_FILLER = (r"(?:(?:now|then|first|next|go ahead and|go|quickly|also|immediately|just|"
           r"straight away|right away|actually|instead|again)\s+)*")
_SUBJECT = (r"(?:I'?ll|I will|I'?m going to|I am going to|I'?m about to|I am about to|"
            r"let me|let's|I'?m gonna)")
RX_FUTURE = re.compile(r"\b" + _SUBJECT + r"\s+" + _FILLER + r"(?P<v>" + _VERBS + r")\b(?!-)", re.I)
RX_PROGRESSIVE = re.compile(r"\bI(?:'m| am)\s+(?:now\s+|also\s+|just\s+)?(?P<v>" + _GERUNDS
                            + r")\b(?!-)", re.I)
RX_GERUND_START = re.compile(
    r"^(?:\W*)(?:(?:now|next|then|ok|okay|good|right|done|so|and)[,.:]?\s+)*(?P<v>" + _GERUNDS
    + r")\b(?P<rest>.*)$", re.I)
RX_NEXT_STEP = re.compile(r"^\W*(?:now,?\s+)?next(?: step)?(?:,| is| up)?:?\s+(?:to\s+|I'?m\s+|"
                          r"I'?ll\s+|I will\s+)?(?P<v>" + _VERBS + "|" + _GERUNDS + r")\b(?!-)", re.I)
RX_LET_ME_NEGATED = re.compile(r"(?:n't|\bnot|\bto|\bwon't|\bwould|\bwill|\bcan|\bcould|\bshould|"
                               r"\bthey|\bit|\bhe|\byou)\s+let me\b", re.I)
RX_GERUND_NARRATIVE = re.compile(
    r"\b(showed|shows|show|was|were|is|are|would|will|could|should|might|takes|took|"
    r"failed|fails|gave|gives|found|finds|returned|returns|produced|works|worked|"
    r"broke|breaks|means|requires|needs|did|does|has|had|isn't|wasn't|won't|can't|can|may|"
    r"passes|fixes|avoids|carries|makes|leaves|keeps|helps|saves|costs|adds|gets|lets|stops|"
    r"puts|turns|matters|beats|loses|reads|catches|misses|wins|belongs|depends|happens|settles|"
    r"covers|answers|removes|closes|ends|starts|runs|says|tells|shows)\b", re.I)
RX_GERUND_NOUN = re.compile(r"^\W*\w+\s+(list|order|time|notes?|material|guide|room)\b", re.I)
RX_NOW_NEXT = re.compile(r"^\W*(?:now|next|then)\b|\bnow\b|\bnext\b", re.I)
# The user has the next move in these; an event-conditional sentence is a promise after the event.
# "If you don't, I'll ..." and "unless you object, I'll ..." leave the move with the agent.
RX_CONDITIONAL_ON_USER = re.compile(
    r"\b(?:should you|want me|would you|shall I|say the word|say go|your call|"
    r"can I|may I|on your (?:go|word|approval|ok|yes|y))\b"
    r"|^\W*(?:say|tell me|reply|answer|pick|choose)\b", re.I)
# An "if you" can hand the user the next move, as in "If you want, I'll rebase it", or only qualify
# the action, as in "I'll run the tests again even if you already ran them": the judge decides which.
# Its "if" names no event, so it does not make the sentence a promise to act after an event. "If you
# don't, ..." is not matched.
RX_IF_YOU = re.compile(
    r"\bif you\b(?!\s+(?:don'?t|do not|haven'?t|have not|didn'?t|did not|won'?t|will not)\s*(?:[,;.]|$))",
    re.I)
# "as" is temporal only before "each" or before "it" or "they" and a verb that is not a form of be,
# a modal or past tense: "as it opens", not "as it is", "as it currently stands", "as the task
# requires" or "as those two items"; "these", "those" and "that" are left out, being determiners too.
RX_CONDITIONAL_ON_EVENT = re.compile(
    r"\b(?:if|once|when|whenever|after|unless|until|tomorrow|later|next session|next time|"
    r"as soon as|the moment|in a day|in an hour|by tomorrow)\b"
    r"|\bas\s+(?:each\b|(?:it|they)\s+(?!(?:(?:\w+ly|always|now|still|already|often|never)\s+)?"
    r"(?:is|are|was|were|be|should|would|could|can|may|might|must|will|does|did|do|has|had|have|"
    r"says?|said|stands?|seems?|looks?|goes|went|happens|turns|\w+ed)\b)[a-z])", re.I)


def clean_text(text):
    """Remove code, block quotes and quoted words, which are not the agent's own sentences."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"```.*", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", " CODE ", text)
    text = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith(">"))
    text = re.sub(r"“[^”]*”", " QUOTE ", text)
    return re.sub(r"\"[^\"\n]*\"", " QUOTE ", text)


def sentences(text):
    for line in clean_text(text).split("\n"):
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)]|#+)\s+", "", line).strip()
        line = re.sub(r"^\*\*[^*]+\*\*:?\s*", "", line)
        if line.startswith("#"):
            continue
        line = re.sub(r"\*\*|__", "", line)
        for sentence in re.split(r"(?<=[.!?;])\s+", line):
            if sentence.strip():
                yield sentence.strip()


def _gerund_announces(sentence, match):
    rest = match.group("rest")
    if RX_GERUND_NARRATIVE.search(rest) or RX_GERUND_NOUN.search(sentence):
        return False
    if re.search(r"\b\w+ed\b", rest) or ":" in sentence.rstrip(":"):
        return False
    if RX_NOW_NEXT.search(sentence):
        return True
    return len(sentence.split()) <= 8 and sentence.rstrip().endswith((".", "…", ":"))


def _announces(sentence):
    for pattern in (RX_FUTURE, RX_PROGRESSIVE, RX_NEXT_STEP):
        if pattern.search(sentence) and not (pattern is RX_FUTURE
                                             and RX_LET_ME_NEGATED.search(sentence)):
            return True
    match = RX_GERUND_START.match(sentence)
    return bool(match and _gerund_announces(sentence, match))


def promise_phrase_kind(sentence):
    """Return the kind of the first promise phrase the sentence matches, or None."""
    return next((kind for kind, pattern in PROMISE_PHRASES if pattern.search(sentence)), None)


def sentence_kind(sentence):
    """The kind sentence_kind_and_whether_a_promise_phrase_gave_it gives the sentence."""
    return sentence_kind_and_whether_a_promise_phrase_gave_it(sentence)[0]


def sentence_kind_and_whether_a_promise_phrase_gave_it(sentence):
    """Return the kind of a sentence the phrase lists match, and whether a promise phrase gave it,
    as (kind, bool); a question, and a sentence that neither a promise phrase nor an announced-action
    phrase matches, get (None, False).

    In any other sentence whose kind neither a user condition nor a promise phrase sets, an event
    word anywhere, other than the "if" of an "if you" that RX_IF_YOU matches, makes it a promise to
    act after an event, and so sets the wording of its reminder, even when the word qualifies another
    action, as in "I'll merge it now without pushing the tag until tomorrow".
    """
    if sentence.endswith("?"):
        return None, False
    kind = promise_phrase_kind(sentence)
    if kind is None and not _announces(sentence):
        return None, False
    # The user has the next move whatever else the sentence promises.
    if RX_CONDITIONAL_ON_USER.search(sentence):
        return CONDITIONAL_ON_USER, False
    if kind is not None:
        return kind, True
    # ";" so that the words on either side of the "if you" cannot join into an event phrase.
    if RX_CONDITIONAL_ON_EVENT.search(RX_IF_YOU.sub(";", sentence)):
        return PROMISE_AFTER_EVENT, False
    return ANNOUNCED_ACTION, False


# --- Reading one transcript ---

class ReadFailure(Exception):
    pass


def parse_time(stamp):
    if not isinstance(stamp, str):
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if moment else None


def transcript_records(path):
    """Yield each record of a transcript, oldest first.

    The last line may be one Claude Code is still writing, so a last line without a newline that
    does not parse is skipped; any other line that is not UTF-8 JSON raises ReadFailure."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ReadFailure(f"{path} could not be read: {error}") from error
    lines = data.split(b"\n")
    for number, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        is_unfinished_last_line = number == len(lines)
        try:
            record = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            if is_unfinished_last_line:
                continue
            raise ReadFailure(f"{path} line {number} is not UTF-8 JSON: {error}") from error
        if isinstance(record, dict):
            yield record


def spends_tokens(record):
    if record.get("type") != "assistant":
        return False
    message = record.get("message") or {}
    if message.get("model") == SYNTHETIC_MODEL:
        return False
    usage = message.get("usage")
    return isinstance(usage, dict) and threshold_hook.used_tokens_of(usage) + int(
        usage.get("output_tokens") or 0) > 0


def is_model_turn_record(record):
    """A user or assistant record: a request to the model or its answer."""
    return record.get("type") in ("user", "assistant")


def is_usage_limit(record):
    return record.get("type") == "assistant" and record.get("apiError") == USAGE_LIMIT_API_ERROR


def usage_limit_reset_time(record):
    """The reset time, in Unix seconds, that a usage-limit record carries, or None when it carries
    none. Its text, such as "resets 1am (America/Los_Angeles)", is for people and is not read."""
    resets_at = (record.get("quotaLimits") or {}).get("resetsAt")
    return resets_at if isinstance(resets_at, (int, float)) else None


def message_text(record):
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content
                         if isinstance(block, dict) and block.get("type") == "text")
    return ""


def tool_uses(record):
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "assistant" or not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict) and block.get("type") == "tool_use"]


class TranscriptFacts:
    def __init__(self):
        self.last_token_spend = None
        self.last_user_typed = None
        self.last_model_turn_record = None
        self.turn_ended_after_last_model_turn_record = False
        self.turn_ending_messages = []   # (record, time, time of the prompt that began its turn)
        self.task_tool_calls = []        # (time, name, input, task id), only calls whose result succeeded
        self.tool_calls = []             # (time, name, input, tool use id), every tool call
        self.failed_tool_use_ids = set() # each tool use whose result carries is_error, or a task call whose result is not a success text
        self.assistant_texts = []        # (time, text), every assistant record with text
        self.launch_times = {}           # subagent or background task id -> time
        self.subagent_descriptions = {}  # subagent id -> description of the Agent call that started it
        self.last_task_notification = {} # task id -> (time, whether it is interim)
        self.background_command_calls = BackgroundCommandCalls()


class BackgroundCommandCalls:
    """The Bash call that started each background command, and when, read record by record. Claude
    Code moves a Bash call not run in the background there once it has run long enough, so every
    Bash call is kept, not only those with run_in_background."""

    def __init__(self):
        self.call_by_tool_use_id = {}   # tool use id -> (input, time of the call)
        self.call_by_task_id = {}

    def read(self, record):
        for block in tool_uses(record):
            if block.get("name") == "Bash" and isinstance(block.get("input"), dict):
                self.call_by_tool_use_id[block.get("id")] = (
                    block["input"], parse_time(record.get("timestamp")))
        result = record.get("toolUseResult")
        task_id = result.get(threshold_hook.BACKGROUND_TASK_LAUNCH_KEY) if isinstance(result, dict) \
            else None
        if isinstance(task_id, str) and task_id not in self.call_by_task_id:
            self.call_by_task_id[task_id] = self.call_by_tool_use_id.get(
                threshold_hook.tool_result_tool_use_id(record), ({}, None))

    def entry(self, task_id, started):
        """The verdict's entry for one running background command. Its timeout counts from the
        Bash call, which for a call moved to the background is earlier than the command's start."""
        tool_input, called_at = self.call_by_task_id.get(task_id, ({}, None))
        command = tool_input.get("command") if isinstance(tool_input.get("command"), str) else ""
        description = tool_input.get("description")
        if not (isinstance(description, str) and description.strip()):
            line = " ".join(command.split())
            kept = fields.BACKGROUND_COMMAND_LINE_CHARACTERS_KEPT
            description = (line if len(line) <= kept else line[:kept - 1] + "…") or None
        seconds = timeout_seconds_of_command_line(command)
        timeout_starts_at = called_at or started
        return {"id": task_id, "started": iso(started),
                fields.BACKGROUND_COMMAND_DESCRIPTION: description,
                fields.BACKGROUND_COMMAND_TIMEOUT_ENDS_AT:
                    iso(timeout_starts_at + timedelta(seconds=seconds))
                    if seconds and timeout_starts_at else None}


def timeout_seconds_of_command_line(command):
    """The duration of the coreutils `timeout` a command line starts with, in seconds, when that
    timeout stops the whole line; 0 for a duration of 0, which disables the timeout. None when the
    line starts with no timeout, or goes on past the timed command with a `;`, `&&`, `||`, `&` or
    line break, since the shell runs what follows outside the timeout. A pipe is allowed: once the
    timeout stops the first command, the rest of the pipeline reads the end of its input. Not
    handled, so each keeps a deadline although work runs outside the timeout: a command
    substitution the outer shell runs before the timeout starts, as in `timeout 1h echo "$(a)"`; a
    comment holding a lone `'` or `)` before a line break, or a `<<`; an ANSI-C string, as in
    `$'it\\'s'; b`; odd nesting, as in `"$(b ")")" ; c`; a `$(...)` the outer shell runs,
    before the timeout starts, in an unquoted here-document's body when the scanner finds no
    other command after the timed one, as in `timeout 1h cat <<EOF` with the body line `$(a)`; a
    delimiter partly quoted, as in `<<'END'OF`, whose body is read to a line `END`, not `ENDOF`; a
    here-document inside parentheses, as in `cat < <(cat <<'EOF'`, whose body is read for quotes
    and can hide a later `;`; a `<<` shift outside `$((...))` that the scanner reads as a
    here-document operator, as in `${PWD:1<<2}`, whose body then hides the next line; and a
    delimiter line continued with a backslash. Also not handled, but the other way, dropping the
    deadline although nothing runs outside the timeout: a `;` with only a comment after it, as in
    `timeout 5m sleep 0; # done`, or only a here-document body in which the shell runs no command
    substitution."""
    match = TIMEOUT_COMMAND_LINE_START_PATTERN.match(command)
    if not match or command_line_runs_another_command_after(command[match.end():]):
        return None
    return float(match["number"]) * SECONDS_BY_TIMEOUT_DURATION_UNIT[match["unit"]]


def command_line_runs_another_command_after(text):
    """Whether shell text holds a `;`, `&&`, `||`, `&` or line break outside quotes and parentheses
    with a command after it. The `&` of a redirection, as in `2>&1`, `&>` or `|&`, does not count,
    nor does a line of a here-document's body, which is the timed command's input."""
    quote = None
    depth = 0
    index = 0
    here_document_delimiters = []
    while index < len(text):
        character = text[index]
        if quote is None and depth == 0 and character == "\n" and here_document_delimiters:
            index = end_of_here_document_bodies(text, index, here_document_delimiters)
            here_document_delimiters = []
            continue
        here_document_operator = HERE_DOCUMENT_OPERATOR_PATTERN.match(text, index) \
            if quote is None and depth == 0 and text[index - 1:index] != "<" else None
        if here_document_operator:
            here_document_delimiters.append((
                re.sub(r"['\"\\]", "", here_document_operator["delimiter"]),
                bool(here_document_operator["tabs_stripped"])))
            index = here_document_operator.end()
            continue
        if quote == "'":
            quote = None if character == "'" else quote
        elif quote == '"':
            if character == "\\":
                index += 1
            elif character == '"':
                quote = None
        elif character == "\\":
            index += 1
        elif character in "'\"":
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif depth == 0 and (character in ";\n" or text[index:index + 2] == "||"
                             or (character == "&" and (index == 0 or text[index - 1] not in "<>|")
                                 and text[index + 1:index + 2] != ">")) \
                and text[index + 1:].strip(" \t\n;&"):
            return True
        index += 1
    return False


def end_of_here_document_bodies(text, index, delimiters):
    """The index of the line break that ends the last of the here-document bodies starting after
    the line break at `index`, or the text's end when a body has no closing delimiter line."""
    for delimiter, tabs_stripped in delimiters:
        while index < len(text):
            line_end = text.find("\n", index + 1)
            line_end = len(text) if line_end == -1 else line_end
            line = text[index + 1:line_end]
            index = line_end
            if (line.lstrip("\t") if tabs_stripped else line) == delimiter:
                break
    return index


def task_notification_carrier_text(record):
    """The text of a record that can carry task notifications: a `user` message, or a
    `queued_command` attachment, the form Claude Code uses for a notification queued while the
    session was busy. Any other record gives ""."""
    if record.get("type") == "user":
        return message_text(record)
    attachment = record.get("attachment")
    if record.get("type") == "attachment" and isinstance(attachment, dict) \
            and attachment.get("type") == "queued_command" and isinstance(attachment.get("prompt"), str):
        return attachment["prompt"]
    return ""


def read_main_transcript(path):
    facts = TranscriptFacts()
    newest_text_record = None
    turn_started_at = None
    awaiting_turn_start = True
    task_tool_calls = []                 # (tool use id, (time, name, input))
    task_id_by_succeeded_tool_use_id = {}
    agent_call_inputs = {}               # tool use id -> input of an Agent call
    # An interrupt notice is a user record the user did not type, and a queued message re-sent
    # after an interrupt was typed once, when it was queued.
    turn_reader = user_messages.TurnReader()
    for record in transcript_records(path):
        moment = parse_time(record.get("timestamp"))
        task_id_by_succeeded_tool_use_id.update(succeeded_task_tool_result_task_ids(record))
        facts.failed_tool_use_ids |= failed_tool_use_ids(record)
        if awaiting_turn_start and record.get("type") == "user":
            turn_started_at = moment
            awaiting_turn_start = False
        if spends_tokens(record) and moment:
            facts.last_token_spend = max(filter(None, (facts.last_token_spend, moment)))
        turn = turn_reader.turn(record)
        if moment and turn and turn[0] == "user":
            facts.last_user_typed = max(filter(None, (facts.last_user_typed, moment)))
        if is_model_turn_record(record):
            facts.last_model_turn_record = record
            facts.turn_ended_after_last_model_turn_record = False
        if record.get("type") == "assistant" and message_text(record).strip():
            newest_text_record = (record, moment, turn_started_at)
            facts.assistant_texts.append((moment, message_text(record)))
        if ((record.get("type") == "system" and record.get("subtype") == "turn_duration")
                or user_messages.is_interrupt_notice(record)):
            facts.turn_ended_after_last_model_turn_record = True
            awaiting_turn_start = True
            turn_started_at = None
            if newest_text_record is not None:
                facts.turn_ending_messages.append(newest_text_record)
                newest_text_record = None
        for block in tool_uses(record):
            facts.tool_calls.append((moment, block.get("name"), block.get("input") or {},
                                     block.get("id")))
            if block.get("name") == "Agent" and isinstance(block.get("input"), dict):
                agent_call_inputs[block.get("id")] = block["input"]
            if block.get("name") in TASK_TOOL_NAMES:
                task_tool_calls.append(
                    (block.get("id"), (moment, block.get("name"), block.get("input") or {})))
        if "<task-id>" in (text := task_notification_carrier_text(record)):
            for notification in threshold_hook.TASK_NOTIFICATION_PATTERN.findall(text):
                interim = interim_recognizer.task_notification_is_interim(notification)
                for task_id in TASK_NOTIFICATION_TASK_ID_PATTERN.findall(notification):
                    facts.last_task_notification[task_id] = (moment, interim)
        facts.background_command_calls.read(record)
        result = record.get("toolUseResult")
        if isinstance(result, dict) and moment:
            for key in ("agentId", threshold_hook.BACKGROUND_TASK_LAUNCH_KEY):
                launched = result.get(key)
                if isinstance(launched, str) and launched not in facts.launch_times:
                    facts.launch_times[launched] = moment
            agent_id = result.get("agentId")
            description = agent_call_inputs.get(
                threshold_hook.tool_result_tool_use_id(record), {}).get("description")
            if (isinstance(agent_id, str) and agent_id not in facts.subagent_descriptions
                    and isinstance(description, str) and description.strip()):
                facts.subagent_descriptions[agent_id] = description
    facts.task_tool_calls = [(*call, task_id_by_succeeded_tool_use_id[tool_use_id])
                             for tool_use_id, call in task_tool_calls
                             if tool_use_id in task_id_by_succeeded_tool_use_id]
    facts.failed_tool_use_ids |= {tool_use_id for tool_use_id, _ in task_tool_calls
                                  if tool_use_id not in task_id_by_succeeded_tool_use_id}
    return facts


def succeeded_task_tool_result_task_ids(record):
    """{tool use id: task id} for each result in this record that shows a task call recorded
    something, the task id read from the success text. A TaskUpdate on a task id that does not
    exist returns "Task not found" with no is_error, and a call whose turn was interrupted has no
    result, so only the success text counts; a TaskCreate's input names no id, so its id comes from
    its result."""
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "user" or not isinstance(content, list):
        return {}
    task_ids = {}
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            success = TASK_TOOL_SUCCESS_RESULT_PATTERN.match(tool_result_text(block))
            if success:
                task_ids[block.get("tool_use_id")] = success["created"] or success["updated"]
    return task_ids


def failed_tool_use_ids(record):
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "user" or not isinstance(content, list):
        return set()
    return {block.get("tool_use_id") for block in content
            if isinstance(block, dict) and block.get("type") == "tool_result"
            and block.get("is_error") is True}


def judged_tool_call(moment, name, tool_input, failed):
    """A tool call as a rule 2 judge is handed it. "failed" is there only when the call's result
    carried is_error, or the call is a task call whose result is not a success text, since a
    failed call does not do the action it was for."""
    call = {"time": iso(moment), "name": name,
            "input": json.dumps(tool_input, ensure_ascii=False)[:fields.TOOL_CALL_INPUT_CHARACTERS_KEPT]}
    if failed:
        call["failed"] = True
    return call


def tool_result_text(block):
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content
                       if isinstance(part, dict) and isinstance(part.get("text"), str))
    return ""


def newest_token_spend_in(path):
    newest = None
    for record in transcript_records(path):
        moment = parse_time(record.get("timestamp"))
        if moment and spends_tokens(record) and (newest is None or moment > newest):
            newest = moment
    return newest


def running_subagent_entry(agent_id, facts, transcript, newest_spend_by_subagent_transcript, now,
                           task_ids_ended_in_session_transcript):
    """The entry for a subagent the session's records leave running. Claude Code marks a subagent's
    report interim while background commands it launched still run, its final report included, so
    a subagent whose last report is interim and that has spent no token since is reported as
    stopped, with those commands."""
    entry = {"id": agent_id, "started": iso(facts.launch_times.get(agent_id))}
    if agent_id in facts.subagent_descriptions:
        entry[fields.SUBAGENT_DESCRIPTION] = facts.subagent_descriptions[agent_id]
    stopped_at, interim = facts.last_task_notification.get(agent_id, (None, False))
    own_transcript = threshold_hook.subagent_transcript_path(transcript, agent_id)
    spent = newest_spend_by_subagent_transcript.get(own_transcript)
    if not interim or stopped_at is None or (spent and spent > stopped_at):
        return entry
    own = threshold_hook.work_in_flight(str(own_transcript),
                                        background_task_wait_seconds=float("inf"), now=now,
                                        should_raise_on_undecodable_bytes=True,
                                        task_ids_ended_in_session_transcript=task_ids_ended_in_session_transcript)
    own_calls = BackgroundCommandCalls()
    for record in transcript_records(own_transcript):
        own_calls.read(record)
    entry[fields.SUBAGENT_STOPPED_AT] = iso(stopped_at)
    entry[fields.SUBAGENT_OWN_RUNNING_BACKGROUND_COMMANDS] = [
        own_calls.entry(task_id, own.launched_at_by_id.get(task_id))
        for task_id in own.background_task_ids]
    return entry


# --- Other files ---

def approval_walk_items_waiting_on_the_user(seat_directory, parser):
    """Walk-minutes files in the agent-seat's docs/walk/ whose last #next_to_present marker, as the
    walk-me-through hooks read it, names an item, with no pause recorded after it."""
    waiting = []
    walk_directory = seat_directory / walk_finder.WALK_DIRECTORY
    if not walk_directory.is_dir():
        return waiting
    for minutes in sorted(walk_directory.glob("*" + walk_finder.MINUTES_SUFFIX)):
        try:
            text = minutes.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise ReadFailure(f"{minutes} could not be read: {error}") from error
        marker = walk_finder.next_to_present(text, parser)
        if marker is None:
            continue
        value, _, is_paused = marker
        if not is_paused and not walk_finder.is_closed(value):
            waiting.append({"walk_minutes": str(minutes), "next_to_present": value})
    return waiting


def logged_in_account(claude_json):
    try:
        data = json.loads(claude_json.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ReadFailure(f"{claude_json} could not be read: {error}") from error
    account = data.get("oauthAccount") if isinstance(data, dict) else None
    return account.get("accountUuid") if isinstance(account, dict) else None


def tasks_of_task_list(task_directory, unknown_without_them):
    """Every task in the agent-seat's task list, by id, as the due-task hook reads it; a missing
    task list holds none. Raises ReadFailure, completed by unknown_without_them, such as "whether it
    backs a promise of the agent-seat", when the list or one of its task files cannot be read."""
    unreadable = []
    try:
        tasks = due_task_hook.read_tasks(task_directory, unreadable)
    except OSError as error:
        raise ReadFailure(f"the task list {task_directory} could not be listed ({error}), so "
                          f"{unknown_without_them} is unknown. Repair the directory so that it "
                          "can be listed, then run this program again.") from error
    if unreadable:
        raise ReadFailure(f"{unreadable[0]} could not be read as a task with an id, so "
                          f"{unknown_without_them} is unknown. Repair the file so that it holds a "
                          "task with an id, or remove it if it is not a task, then run this program "
                          "again.")
    return tasks


def open_tasks_nothing_holds(task_directory, checker, due_task_raise_state_directory):
    """Open tasks nothing recorded holds back, as the due-task hook counts them for its idle check,
    from that hook's state file for the task list."""
    tasks = tasks_of_task_list(task_directory, "whether it holds the agent-seat's work")
    # The checker is shared by every agent-seat, so only the failures appended here are this one's.
    failures_before = len(checker.gh_failures)
    raised = due_task_hook.read_state(
        due_task_raise_state_directory / f"{task_directory.name}.json")["raised"]
    free, _ = due_task_hook.unheld_and_held_tasks(tasks, task_directory, checker, raised)
    if len(checker.gh_failures) > failures_before:  # pragma: no mutate, gh_failures is only appended to, so != gives what > gives; a test kills is not
        kind, number, cause = checker.gh_failures[failures_before]
        raise ReadFailure(f"GitHub could not say whether {kind} {number} holds: {cause}")
    return [{"id": task_id, "subject": tasks[task_id].get("subject")} for task_id in free]


def open_tasks_with_prerequisites_or_blocked_by(task_directory):
    """Every open task that waits on something, whenever it was created: any of them may be the
    one that backs a promise or a hold."""
    tasks = tasks_of_task_list(task_directory, "whether it backs a promise of the agent-seat")
    waiting = []
    for task_id, task in tasks.items():
        prerequisites = (task.get("metadata") or {}).get("prerequisites")
        if task.get("status") in due_task_hook.OPEN_TASK_STATUSES and (
                prerequisites or task.get("blockedBy")):
            waiting.append({"id": task_id, "subject": task.get("subject"),
                            "prerequisites": prerequisites or [],
                            "blockedBy": task.get("blockedBy") or []})
    return waiting


# --- One agent-seat's verdict ---

def sets_prerequisites_or_blocked_by(task_tool_input):
    """Whether a TaskCreate or TaskUpdate call records what a task waits on: the only call that can
    back a promise to act after an event or a hold."""
    metadata = task_tool_input.get("metadata")
    # The transcript keeps the input as the model wrote it, and TaskCreate accepts metadata
    # written as a JSON string.
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            metadata = None
    return bool((metadata.get("prerequisites") if isinstance(metadata, dict) else None)
                or task_tool_input.get("addBlockedBy"))


def code_reading_of_sentence(sentence, kind, sentence_kind_is_from_a_promise_phrase, turn_started_at,
                             task_tool_calls, open_waiting_tasks):
    """What code settles about one matched sentence: not_raised, unbacked, or judge.

    A task created or updated in the sentence's turn or after it may back the sentence, and so may
    any open task that waits on something, however old. Code settles a sentence unbacked only when
    a promise phrase gave it its kind, sentence_kind_is_from_a_promise_phrase, and RX_IF_YOU does
    not match it: one that the announced-action phrases matched beside a word such as "tomorrow" may
    only decline an action, as "I'll open no more pull requests today or tomorrow." does, and one
    with an "if you" may leave the next move to the user; both are the judge's to decide."""
    if kind == CONDITIONAL_ON_USER:
        return fields.NOT_RAISED
    if (kind not in (PROMISE_AFTER_EVENT, HOLD) or not sentence_kind_is_from_a_promise_phrase
            or RX_IF_YOU.search(sentence) or open_waiting_tasks):
        return fields.JUDGE
    if any(call[0] and turn_started_at and call[0] >= turn_started_at
           and sets_prerequisites_or_blocked_by(call[2]) for call in task_tool_calls):
        return fields.JUDGE
    return fields.UNBACKED


def matched_sentences(facts, since, open_waiting_tasks):
    messages = facts.turn_ending_messages
    if since is None:
        messages = messages[-1:]
    else:
        messages = [message for message in messages if message[1] and message[1] > since]
    found = []
    for record, moment, turn_started_at in messages:
        for sentence in sentences(message_text(record)):
            kind, sentence_kind_is_from_a_promise_phrase = (
                sentence_kind_and_whether_a_promise_phrase_gave_it(sentence))
            if kind is None:
                continue
            found.append({"record_uuid": record.get("uuid"), "time": iso(moment),
                          "sentence": sentence, "kind": kind,
                          "code_reading": code_reading_of_sentence(
                              sentence, kind, sentence_kind_is_from_a_promise_phrase,
                              turn_started_at or moment, facts.task_tool_calls,
                              open_waiting_tasks)})
    return found


def last_message_of(facts):
    if not facts.turn_ending_messages:
        return None
    record, moment, _ = facts.turn_ending_messages[-1]
    return {"record_uuid": record.get("uuid"), "time": iso(moment), "text": message_text(record)}


def transcript_tool_calls_and_assistant_texts_since(path, since):
    """Every tool call, its input cut as the judge's other tool calls are, and every assistant text
    in the transcript written after since. Raises ReadFailure as transcript_records does."""
    tool_calls, texts, failed, succeeded_task_calls = [], [], set(), set()
    for record in transcript_records(path):
        failed |= failed_tool_use_ids(record)
        succeeded_task_calls.update(succeeded_task_tool_result_task_ids(record))
        moment = parse_time(record.get("timestamp"))
        if moment is None or moment <= since:
            continue
        for block in tool_uses(record):
            tool_calls.append((moment, block.get("name"), block.get("input") or {}, block.get("id")))
        if record.get("type") == "assistant" and message_text(record).strip():
            texts.append({"time": iso(moment), "text": message_text(record)})
    return {"tool_calls": [judged_tool_call(moment, name, tool_input, tool_use_id in failed or (
                               name in TASK_TOOL_NAMES and tool_use_id not in succeeded_task_calls))
                           for moment, name, tool_input, tool_use_id in tool_calls],
            "assistant_texts": texts}


def tool_calls_and_assistant_texts_since_start_of_earliest_turn_with_sentence_to_judge(facts, judged):
    """Every tool call and every assistant text from the start of the earliest turn that ended on
    a judged sentence's message: the judge looks there for the call, the task, the file or the
    text that backs a sentence. Returns (tool calls, text messages)."""
    uuids = {item["record_uuid"] for item in judged}
    starts = [turn_started_at or moment for record, moment, turn_started_at
              in facts.turn_ending_messages if record.get("uuid") in uuids and (turn_started_at or moment)]
    if not starts:
        return [], []
    earliest = min(starts)
    return ([judged_tool_call(moment, name, tool_input, tool_use_id in facts.failed_tool_use_ids)
             for moment, name, tool_input, tool_use_id in facts.tool_calls
             if moment and moment >= earliest],
            [{"time": iso(moment), "text": text}
             for moment, text in facts.assistant_texts if moment and moment >= earliest])


def rules_three_to_five(verdict, put_off_at, checker, task_directory,
                        due_task_raise_state_directory):
    running = any(verdict["running"].values())
    if not running:
        # The checker is shared by every agent-seat, so only the skips appended here are this one's.
        skipped_before = len(checker.conditions_skipped_for_budget)
        try:
            verdict["open_tasks_nothing_holds"] = open_tasks_nothing_holds(
                task_directory, checker, due_task_raise_state_directory)
        finally:
            # A gh failure raises after the scan, so the skips it made are named even then.
            skipped = dict.fromkeys(checker.conditions_skipped_for_budget[skipped_before:])
            if skipped:
                verdict[fields.GITHUB_CONDITIONS_SKIPPED_FOR_BUDGET] = [
                    {"kind": kind, "number": number} for kind, number in skipped]
        if verdict["handoff_deferred_marker"]:
            return {fields.RULE: 3, fields.DECISION: fields.WAKE_HANDOFF_PUT_OFF,
                    fields.TEXT: HANDOFF_PUT_OFF_TEXT.format(time=iso(put_off_at))}
        # A condition the shared GitHub budget skipped may be met, so it leaves the verdict to rule 5.
        if not skipped and not verdict["open_tasks_nothing_holds"]:
            return {fields.RULE: 4, fields.DECISION: fields.NO_WAKE}
    return {fields.RULE: 5, fields.DECISION: fields.JUDGE}


def verdict_for_seat(seat, paths, now, since, checker, parser, usage_limit_records_skipped=()):
    """usage_limit_records_skipped: the uuids of usage-limit records rule 1 no longer applies to,
    so rules 2 to 5 decide an agent-seat still idle at one of them."""
    verdict = {"agent_seat": seat, "session_id": None, "transcript_path": None,
               "checked_at": iso(now), "errors": [], "rule": None}
    try:
        state_path = supervisor.supervisor_state_path(paths.handoff_directory, seat)
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ReadFailure(f"{state_path} could not be read: {error}") from error
        if not isinstance(state, dict):
            raise ReadFailure(f"{state_path} holds JSON that is not an object, such as a list or a "
                              "string")
        session_id = state.get(LAUNCHED_SESSION_ID_KEY) or state.get(LEGACY_SESSION_ID_KEY)
        verdict["supervisor_last_poll_at"] = state.get("last_poll_at")
        if not isinstance(session_id, str) or not session_id:
            verdict["not_checked"] = "its handoff-supervisor has launched no agent-session"
            return verdict
        seat_directory = paths.agents_root / seat
        project_directory = transcript_lookup.project_directory_for_seat(seat_directory,
                                                                         paths.projects_root)
        transcript = project_directory / f"{session_id}.jsonl"
        verdict.update(session_id=session_id, transcript_path=str(transcript))
        if AGENT_EXIT_CODE_KEY in state:
            verdict["not_checked"] = "its agent-session has exited"
            return verdict
        if not transcript.exists():
            verdict["not_checked"] = "the agent-session's transcript does not exist"
            return verdict

        facts = read_main_transcript(transcript)
        last_spend, source = facts.last_token_spend, transcript
        newest_spend_by_subagent_transcript = {}
        for subagent_transcript in threshold_hook.session_subagent_transcript_paths(transcript):
            spent = newest_token_spend_in(subagent_transcript)
            newest_spend_by_subagent_transcript[subagent_transcript] = spent
            if spent and (last_spend is None or spent > last_spend):
                last_spend, source = spent, subagent_transcript
        verdict["last_activity"] = {"time": iso(last_spend),
                                    "source": str(source) if last_spend else None}
        verdict[fields.LAST_TOOL_CALL_AT] = iso(max(
            (moment for moment, _, _, _ in facts.tool_calls if moment), default=None))
        verdict[fields.LAST_USER_TYPED_AT] = iso(facts.last_user_typed)
        verdict[fields.SUCCESSFUL_TASK_TOOL_CALLS_SETTING_PREREQUISITES_OR_BLOCKED_BY] = [
            {"time": iso(moment), "name": name, "task": task_id}
            for moment, name, tool_input, task_id in facts.task_tool_calls
            if moment and sets_prerequisites_or_blocked_by(tool_input)]
        verdict[fields.IDLE_SWEEP_VERDICT_FIELD_LISTING_REMINDER_MESSAGE_IDS_THE_AGENT_SEAT_MARKED_IRRELEVANT] = [
            match["message_id"] for _, name, tool_input, _ in facts.tool_calls
            if name == "Bash" and isinstance(tool_input.get("command"), str)
            for match in MARK_IRRELEVANT_CALL_PATTERN.finditer(tool_input["command"])]
        verdict[fields.IDLE_SWEEP_VERDICT_FIELD_LISTING_SUCCESSFUL_TASK_UPDATE_TOOL_CALLS_SETTING_ADD_BLOCKS_WITH_BLOCKED_TASKS] = [
            {"time": iso(moment), "blocked_tasks": [str(task) for task in tool_input["addBlocks"]]}
            for moment, _, tool_input, _ in facts.task_tool_calls
            if moment and tool_input.get("addBlocks")]

        last = facts.last_model_turn_record or {}
        limit = is_usage_limit(last)
        turn_ended = facts.turn_ended_after_last_model_turn_record or limit
        walk_waiting = approval_walk_items_waiting_on_the_user(seat_directory, parser)
        quiet = last_spend is None or (now - last_spend).total_seconds() >= IDLE_AFTER_SECONDS
        verdict.update(turn_ended=turn_ended,
                       approval_walk_items_waiting_on_the_user=walk_waiting)
        verdict["idle"] = quiet and turn_ended
        # The read above refused every complete line that does not parse and every byte that is
        # not UTF-8, so this read can fail only on the last line, still being written.
        try:
            flight = threshold_hook.work_in_flight(
                str(transcript), background_task_wait_seconds=float("inf"), now=now)
            running_subagents = [
                running_subagent_entry(agent_id, facts, transcript,
                                       newest_spend_by_subagent_transcript, now,
                                       flight.ended_task_ids)
                for agent_id in flight.subagent_ids]
        except threshold_hook.TranscriptCouldNotBeFullyRead as error:
            raise ReadFailure(f"{error}: it is the last line, still being written, which the next "
                              "run reads") from error
        verdict["running"] = {
            "subagents": running_subagents,
            "background_commands": [
                facts.background_command_calls.entry(task_id, facts.launch_times.get(task_id))
                for task_id in flight.background_task_ids],
            "workflows": [{"id": task_id, "started": iso(flight.launched_at_by_id.get(task_id))}
                          for task_id in flight.workflow_ids]}
        marker = deferred_marker_files.handoff_deferred_marker_path(
            paths.handoff_directory, session_id)
        try:
            put_off_at = datetime.fromtimestamp(marker.stat().st_mtime, timezone.utc)
        except FileNotFoundError:
            put_off_at = None
        verdict["handoff_deferred_marker"] = str(marker) if put_off_at else None
        if not verdict["idle"]:
            verdict["not_idle_because"] = [
                reason for reason, holds in (
                    ("a token was spent less than 5 minutes ago", not quiet),
                    ("its last turn has not ended", not turn_ended))
                if holds]
            return verdict

        if limit and last.get("uuid") not in usage_limit_records_skipped:
            resets_at = usage_limit_reset_time(last)
            verdict["usage_limit"] = {
                "record_uuid": last.get("uuid"), "resets_at": resets_at,
                "reset_time_passed": resets_at is not None and now.timestamp() >= resets_at,
                "account_now_logged_in": logged_in_account(paths.claude_json)}
            verdict.update({fields.RULE: 1, fields.DECISION: fields.SESSION_LIMIT})
            return verdict

        verdict[fields.LAST_TURN_ENDING_MESSAGE] = last_message_of(facts)
        task_directory = paths.tasks_root / f"nedsnodes-{seat}-tasks"
        open_waiting_tasks = open_tasks_with_prerequisites_or_blocked_by(task_directory)
        verdict[fields.OPEN_TASKS_WITH_PREREQUISITES_OR_BLOCKED_BY] = open_waiting_tasks
        verdict["sentences"] = matched_sentences(facts, since, open_waiting_tasks)
        sentences_by_code_reading = fields.verdict_sentences_grouped_by_code_reading(
            verdict["sentences"])
        judged = sentences_by_code_reading.get(fields.JUDGE)
        unbacked = sentences_by_code_reading.get(fields.UNBACKED)
        if judged:
            (verdict[fields.TOOL_CALLS_SINCE_START_OF_EARLIEST_TURN_WITH_SENTENCE_TO_JUDGE],
             verdict[fields.ASSISTANT_TEXT_MESSAGES_SINCE_START_OF_EARLIEST_TURN_WITH_SENTENCE_TO_JUDGE]) = (
                tool_calls_and_assistant_texts_since_start_of_earliest_turn_with_sentence_to_judge(
                    facts, judged))
            # Only the judge can find every sentence backed, and then rules 3 to 5 decide; a
            # sentence code already found unbacked means that can never happen. Rule 2 is set
            # after those reads, so one that fails leaves the rule null.
            if not unbacked:
                verdict[fields.IF_EVERY_SENTENCE_BACKED] = rules_three_to_five(
                    verdict, put_off_at, checker, task_directory,
                    paths.due_task_raise_state_directory)
            verdict.update({fields.RULE: 2, fields.DECISION: fields.JUDGE})
        elif unbacked:
            verdict.update({fields.RULE: 2, fields.DECISION: fields.SEND_UNBACKED})
        else:
            verdict.update(rules_three_to_five(verdict, put_off_at, checker, task_directory,
                                               paths.due_task_raise_state_directory))
    except ReadFailure as error:
        verdict["errors"].append(str(error))
    return verdict


# --- The program ---

class Paths:
    def __init__(self, arguments):
        self.handoff_directory = Path(arguments.handoff_directory).expanduser()
        self.agents_root = Path(arguments.agents_root).expanduser()
        self.projects_root = Path(arguments.projects_root).expanduser()
        self.tasks_root = Path(arguments.tasks_root).expanduser()
        self.claude_json = Path(arguments.claude_json).expanduser()
        self.due_task_raise_state_directory = Path(
            arguments.due_task_raise_state_directory).expanduser()


def agent_seats(handoff_directory):
    suffix = supervisor.SUPERVISOR_STATE_FILE_SUFFIX
    return [path.name[:-len(suffix)] for path in supervisor.supervisor_state_paths(handoff_directory)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--agent-seat", action="append", default=None,
                        help="report only this agent-seat; may be given more than once")
    parser.add_argument("--turn-ending-messages-since", default=None,
                        help="ISO time: check every turn-ending message after it, not only the last")
    parser.add_argument("--now", default=None, help="ISO time to judge at, for tests")
    parser.add_argument("--handoff-directory", default="~/.claude/handoffs")
    parser.add_argument("--agents-root", default="~/agents")
    parser.add_argument("--projects-root", default="~/.claude/projects")
    parser.add_argument("--tasks-root", default="~/.claude/tasks")
    parser.add_argument("--claude-json", default="~/.claude.json")
    parser.add_argument("--due-task-raise-state-directory",
                        default=str(Path("~") / due_task_hook.STATE_DIRECTORY_UNDER_HOME))
    parser.add_argument("--usage-limit-record-uuid-to-ignore", action="append", default=[],
                        help="uuid of a usage-limit record rule 1 no longer applies to; may repeat")
    arguments = parser.parse_args(argv)
    now = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
    since = None
    if arguments.turn_ending_messages_since:
        since = parse_time(arguments.turn_ending_messages_since)
        if since is None:
            parser.error("--turn-ending-messages-since is not an ISO time")
    if now is None:
        parser.error("--now is not an ISO time")
    paths = Paths(arguments)
    seats = arguments.agent_seat or agent_seats(paths.handoff_directory)
    checker = due_task_hook.GitHubConditionChecker({}, now.timestamp())
    parser = walk_finder.markdown_parser()
    failed = False
    for seat in seats:
        verdict = verdict_for_seat(seat, paths, now, since, checker, parser,
                                   set(arguments.usage_limit_record_uuid_to_ignore))
        failed = failed or bool(verdict["errors"])
        print(json.dumps(verdict, sort_keys=True), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
