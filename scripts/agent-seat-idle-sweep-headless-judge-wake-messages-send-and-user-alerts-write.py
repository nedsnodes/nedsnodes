#!/usr/bin/env python3
"""The idle sweep's second build-slice: find each idle ned-box agent-seat with something to do, and
wake it with a cross-session message, judged by a headless agent-session where code cannot decide.

Design: docs/issues/940-tasks-raise-themselves-when-their-due-time-passes.md, § The idle sweep.
Cron runs this every minute on ned-box, from the entry in
nn-systems/general-tools/scheduled-jobs-on-each-machine.json.

Each invocation, under a lock that keeps two from overlapping:
1. Reads its log, the one record of what it has done, and derives from it each agent-seat's state:
   the last check, the open wait and its step, the sentences already checked, each usage-limit
   record seen and woken, the account last seen, and the messages whose delivery is not yet
   checked.
2. Takes slice 1's verdict for each agent-seat, by calling verdict_for_seat in
   scripts/agent-seat-idle-sweep-verdicts-print.py, which is the only reader of the transcripts,
   walk-minutes and task lists. GitHub's answers about task prerequisites are kept in the state
   directory, so each condition is asked at most once in the due-task hook's recheck interval and
   the budget goes to the conditions not answered in it, those it skipped among them. Each
   prerequisite a verdict names as not asked of GitHub because the time budget for GitHub calls
   was spent is logged, at every invocation that skips it, as a
   github_conditions_skipped_for_budget event.
3. When `oauthAccount.accountUuid` in ~/.claude.json differs from the account last logged, sends
   every agent-seat with a running agent-session the account-change notice, through one headless
   agent-session; for an agent-seat idle at a usage limit, that notice is its limit wake.
4. Looks, a minute or more after each send, one its sender reported failed included, for the
   message in the transcript of the agent-session it was sent to and of each successor since that a
   run has seen, idle or busy, once the agent-seat's turn has ended, and gives OWNING_AGENT_SEAT a
   task when none holds it.
5. For each idle agent-seat, applies the verdict's rule, skipping each step that starts a headless
   agent-session while a headless usage-limit pause holds, as "How it fails" below says: rule 1 wakes it once its limit has ended;
   rule 2 has unbacked promises and announced actions judged and named to it; rule 3 sends the
   handoff text; rule 4 ends a wait no rule 2 message was sent on; rule 5 has the judge
   decide whether to message it, and write the message, except that an open
   pull-request events task on merge-lane-2's task list wakes it by code, with no judge, once per
   task, except while a running subagent's or background command's description opening, as
   nn-systems/general-tools/claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common.py
   reads it, names the task, which that work then holds; after that wake, the judge decides as for any other open task. The judge is not told of a background
   command whose verdict gives a `timeout_ends_at` not yet reached, since such work ends by itself, nor of a background command, subagent or workflow a rule 5 message
   has already named, since the sweep asks once about each; when something runs and all of it is
   such work, the judge is not asked. Code adds to a rule 5 message a list of the open tasks
   the judge raised, and a task counts as raised only when the text sent lists it. Neither is
   the judge told of an open task a rule 5 message has
   already raised in this agent-session since the user last typed in it, unless the agent-seat has
   since recorded something the task waits on, and rule 3 does not send again about the same
   put-off handoff in that time, leaving the open tasks to the judge; when nothing else is left,
   nothing is sent. A
   wait whose rule 2 messages named only
   promises to act after an event and hold sentences ends when the agent-seat has recorded, after each
   message, one task per sentence it and the later messages named, each with a TaskCreate or TaskUpdate call whose result
   succeeded and that sets `metadata.prerequisites` or `addBlockedBy`. Every rule 2 and rule 5
   message and every escalation offers, before its do-not-reply sentence, the command
   `python3 <path>/agent-seat-idle-sweep-received-wake-message-mark-irrelevant-by-message-id.py
   <message_id>` with the absolute path of `scripts/` in the checkout the sweep runs from and the
   message's own id filled in; any wait ends once the agent-seat has run
   that command with the id of a message sent on the wait. A message starts a wait, unless a wait is
   already open: 15 minutes later, if the agent-seat is idle, code sends the escalation, but a
   wait no rule 2 message was sent on, whose nudge reached the agent-seat, and named the task
   when it was an events task's wake, ends then with no
   escalation unless the user has typed in the agent-session after that nudge arrived and by the
   escalation's due time (`Sweep.escalation_withheld`), as `typed_by_user`
   or `queued_by_user` in `scripts/search-user-messages-in-transcripts.py` accepts a transcript
   record; what that nudge raised is not raised again until the user types, and a nudge about
   anything else goes out as with no wait open. The escalation
   quotes the message that opened the wait, and names the sentences on the wait that no message was sent for and those of a rule 2
   message sent on the wait that the re-check did not find backed, and says so when the
   pull-request events task the quoted message named is no longer open; 15 minutes after that, if the
   agent-seat is still idle, code logs the step that follows the escalation, which sends nothing
   and writes no user-alert; code then runs no further step on the wait. A rule 2
   message due on a wait whose escalation is due goes on the wait first, so that the re-check
   judges its sentences and the escalation names them instead of the message. Before the escalation of a wait a rule 2 message was sent on, the
   rule 2 judge re-checks every sentence the wait must answer for, those whose first judge failed
   included, against the agent-seat's tool calls, text
   messages and tasks since the earliest of them; when it finds each backed, the wait ends with no
   escalation.

Every message to an agent-seat goes through Sweep.send_wake_message, which ends it with
DO_NOT_REPLY_SENTENCE: the headless agent-session that sends it reads no reply, and may still
be running when the agent-seat reads it.

Headless agent-sessions: `claude -p --model sonnet` in an empty working directory under the state
directory. A sender is allowed only SendMessage, ListAgents and ToolSearch; the rule 2 and rule 5
judges get no tool and send nothing. Code finds the ListAgents ref of the agent-session each
agent-seat's handoff-supervisor launched last, from Claude Code's session records, and tells
the sender to write only to the entry with that ref, whatever its name or tmux session; an
agent-seat with no running agent-session of that id is sent nothing, and is a failure unless its
handoff-supervisor is known not to run: an agent-seat that is down is the agent-crash-watcher's. Each
answers JSON through --json-schema, and code reads a sender's SendMessage calls from its
stream-json output and checks each against that ref and the text code wrote. Each is stopped after
5 minutes.

What it does not handle: it runs only on ned-box and reads only ned-box's agent-seats. One
invocation runs its headless agent-sessions one after another, so a slow judge delays every other
agent-seat's step, and the lock makes the next minute's invocation skip, until it ends. A reply
in text alone ends no wait unless the re-check of step 5 finds every sentence backed; a wait also
ends when the agent-seat makes a tool call after the nudge that opened the wait or has nothing to do (rule 4), in either
case only when no rule 2 message was sent on the wait, reaches its escalation as step 5 says
while the user has not typed since its nudge, makes the task call a rule 2 message
asked for, as step 5 says, marks a message sent on the wait irrelevant, as step 5 says, stops at a
usage limit (rule 1), starts a
new agent-session, or spends tokens after the step that follows the escalation. So an agent-seat that answers a
rule 3 or rule 5 message with a tool call and goes idle again is nudged again only about something
new, or once the user has typed, and is not escalated; one that does not answer it is escalated
only when the user has typed since that message as step 5 says, and is otherwise nudged again likewise; a
command that hangs after the one question about it reaches
nobody until the agent-seat or the user looks. One that answers a rule 2 message
with a tool call and a fresh promise is escalated, unless the re-check finds every sentence
backed, because a tool call that ended a promise wait
would let an agent-seat that makes a fresh promise at each rule 2 message be nudged again forever
and never escalated. An agent-seat whose agent-session runs on after its handoff-supervisor ended,
with no session record or with one that names no socket, is taken for down when the
handoff-supervisor is known not to run, so the missed send is only logged. A run that tries to reach
an agent-seat while its handoff-supervisor is between two launches, and finds no entry, opens a task,
though the next agent-session is about to start.

How it fails, and who hears: each failure of this program goes to the agent-seat that owns it,
OWNING_AGENT_SEAT, as a task on its task list, one open task for each subject; the agent-seat
tells the user only when the fix needs a change to a guarded system or it cannot find the cause.
The user gets a user-alert when that task cannot be written. The failures are: an agent-seat
that has no running agent-session of the id its handoff-supervisor launched last, unless that
handoff-supervisor is known not to run; a sender
that sends a text other than the one code wrote, whose text is logged as a
sent_text_differs_from_code_text event, and which step 4's delivery check then looks for; a
headless agent-session that fails, is stopped, answers JSON code cannot use, or sends to the
wrong entry, all under one subject whatever the cause, which the log and the task's description
name; a message missing from the agent-seat's transcript; a read failure slice 1 reports for
the same agent-seat with the same text at every run for 2 minutes or more, counted from the
failure's first run and through any invocation the lock made skip, since only a run that does
not meet the failure ends the count; and any other failure, such as an unwritable log, which
also prints a traceback. The invocation goes on to the other agent-seats, then exits 1. A read
failure seen once only, such as the last line of a transcript Claude Code is still writing, is
logged and not reported; a run that does not meet it again logs its end, so that it coming back
later is dated from its return. A headless agent-session stopped at a usage limit whose reset
time its own transcript carries opens no task: code logs a headless_usage_limit_pause event, and
starts no headless agent-session, for any agent-seat, until that time passes or the logged-in
account changes; a rule 2 judge stopped so logs neither the check nor its sentences, so that
they are judged after the pause. A message step is logged before its send, so a send that fails is not retried every
minute: the wait goes on to its next step.
The harm it can cause is an extra message to an agent-seat, which costs that agent-seat one turn.
"""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _load(module_name, path):
    specification = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


_SCRIPTS = Path(__file__).resolve().parent
verdicts_print = _load("agent_seat_idle_sweep_verdicts_print",
                       _SCRIPTS / "agent-seat-idle-sweep-verdicts-print.py")
fields = verdicts_print.fields
user_alerts = _load("user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common",
                    _SCRIPTS.parent / "nn-systems" / "general-tools"
                    / "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py")
agent_seat_task_list = _load(
    "agent_seat_task_list_new_pending_task_write__common",
    _SCRIPTS.parent / "nn-systems" / "general-tools" / "agent_seat_task_list_new_pending_task_write__common.py")
headless_command_line = _load(
    "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode__common",
    _SCRIPTS.parent / "nn-systems" / "general-tools"
    / "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode__common.py")
description_opening = _load(
    "claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common",
    _SCRIPTS.parent / "nn-systems" / "general-tools"
    / "claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common.py")

LOG_FILE = (Path.home() / "nedsnodes-logs" / "agent-seat-idle-sweep"
            / "agent-seat-idle-sweep-messages-sent-and-verdicts.jsonl")
STATE_DIRECTORY = (Path.home() / ".local" / "state" / "nedsnodes"
                   / "agent-seat-idle-sweep-run-lock-and-headless-agent-session-empty-working-directory")
# The folder's name is the name the receiving agent-seat sees the message come from.
HEADLESS_WORKING_DIRECTORY_NAME = "agent-seat-idle-sweep"
RUN_FAILURES_ALERTED_FILE_NAME = "run-failures-alerted.txt"
# Kept between invocations, so an answer is not asked again within the recheck interval and the
# GitHub budget reaches the conditions it skipped before.
TASK_PREREQUISITE_GITHUB_CONDITION_ANSWERS_CACHE_FILE_NAME = (
    "task-prerequisite-github-condition-answers-cache.json")
# The agent-seat that owns this program: each failure of the program goes to its task list, and
# the user hears of one only through that agent-seat, or when the task cannot be written.
OWNING_AGENT_SEAT = "reboot-test"
PULL_REQUEST_EVENTS_AGENT_SEAT = "merge-lane-2"
PULL_REQUEST_EVENTS_WAKE_TEXT = ("Task {task_id} on your task list holds new pull-request events. "
                                 "Read the event-file lines it names, act on them, and mark the "
                                 "task completed.")
PROGRAM_PATH_IN_REPOSITORY = f"scripts/{Path(__file__).name}"
HEADLESS_FAILED_TASK_SUBJECT = "Idle sweep: a headless agent-session failed"
SENT_TEXT_DIFFERS_TASK_SUBJECT = "Idle sweep: a headless sender sent a text other than the one code wrote"
AGENT_SEAT_ENTRY_NOT_FOUND_TASK_SUBJECT = "Idle sweep: an agent-seat has no running agent-session"
OWNING_AGENT_SEAT_TASK_LAST_LINES = (
    "Tell the user only if the fix needs a change to a guarded system, or if you cannot find the "
    "cause.\nMark this task completed when the cause is fixed; the idle sweep opens a new task at "
    "its next failure with this subject.")
# Logged when a headless agent-session stops at a usage limit whose reset time its transcript
# carries: no headless agent-session starts until that time, or until the account changes.
HEADLESS_USAGE_LIMIT_PAUSE = "headless_usage_limit_pause"
# Logged when a run sees an agent-seat's handoff-supervisor give another last launched agent-session
# than the one last logged.
LAUNCHED_AGENT_SESSION_SEEN = "launched_agent_session_seen"

WAIT_STEP_SECONDS = 15 * 60
JUDGE_ASK_AGAIN_SECONDS = 15 * 60
PULL_REQUEST_EVENTS_TASK_ID = "pull_request_events_task_id"
LIMIT_WAKE_GRACE_SECONDS = 5 * 60
DELIVERY_CHECK_AFTER_SECONDS = 60
# Claude Code stamps a record when it writes it, which may be a moment before the send returns.
DELIVERY_CLOCK_SLACK_SECONDS = 120
READ_FAILURE_ALERT_AFTER_SECONDS = 2 * 60
HEADLESS_TIMEOUT_SECONDS = 5 * 60
HEADLESS_MODEL = "sonnet"
SENDING_TOOLS = "SendMessage,ListAgents,ToolSearch"
# Claude Code's session records, one <pid>.json file for each running agent-session, under HOME.
SESSION_RECORDS_DIRECTORY_UNDER_HOME = Path(".claude") / "sessions"
# The [ref] at the end of a SendMessage "to", as in "Cpc [9ea9da]".
TO_REF = re.compile(r"\[(?P<ref>[0-9a-f]{6,})\]\s*$")
JUDGED_TEXT_CHARACTERS = 4000
JUDGED_TEXT_CUT_MARK = "\n[...]\n"


def judged_text(text):
    """A text as a judge is handed it: whole, or its start and its end, since an agent-seat may
    tell the user the announced thing at either."""
    if len(text) <= JUDGED_TEXT_CHARACTERS:
        return text
    half = JUDGED_TEXT_CHARACTERS // 2
    return text[:half] + JUDGED_TEXT_CUT_MARK + text[-half:]


# TELL_USER is the step that follows the escalation, which sends nothing; its value is the one
# the log-store's wait_step events already carry, so a renamed value would not end those waits on
# token spend.
NUDGE, ESCALATE, TELL_USER = "nudge", "escalate", "tell_user"
# On an open wait: that it carries a rule 2 message, which rule 4 does not settle. A rule 2 nudge
# or a rule_2_sentences_on_wait event sets it; older versions of this program logged it as a wait
# step of its own.
PROMISE = "promise"
LIMIT_WAKE, ACCOUNT_NOTICE = "limit_wake", "account_notice"

# Kinds of headless failure that run_headless does not name, for headless_failed's key.
SENDS_WRONG = "the sender's SendMessage calls were not the sends code asked for"
JUDGE_ANSWER_UNUSABLE = "the judge's answer could not be used"
DO_NOT_REPLY_SENTENCE = "Do not reply to this message: the idle sweep sent it, and nothing acts on a reply."
ESCALATION_TEXT = ("You've given this {minutes} minutes, please check; if not sure, hand off. At "
                   "{nudge_time} the idle sweep wrote this, which you have not acted on:\n\n"
                   "{quoted_nudge}")
UNSENT_SENTENCES_ESCALATION_TEXT = ("\n\nThe idle sweep found these sentences of yours unbacked "
                                    "too, and sent you no message naming them:\n\n{quoted_text}")
SENT_PROMISE_MESSAGES_ESCALATION_TEXT = ("\n\nThe idle sweep also sent you one or more messages "
                                         "naming these sentences of yours, and has not found a task "
                                         "backing them:\n\n{quoted_text}")
EVENTS_TASK_CLOSED_ESCALATION_TEXT = ("\n\nTask {task_id}, the pull-request events task the "
                                      "message above named, is no longer open on your task list, "
                                      "so that message asks nothing more of you; what follows "
                                      "still does.")
LIMIT_WAKE_TEXT = ("The usage limit that stopped you has ended: {why}. Carry on with the work the "
                   "limit stopped.")
LIMIT_ENDED_BY_RESET = "its reset time has passed"
LIMIT_ENDED_BY_ACCOUNT = "the claude.ai account logged in on {machine} changed"
ACCOUNT_NOTICE_TEXT = (
    "The claude.ai account logged in on {machine} changed at {time}. Usage limits are now the new "
    "account's, so a limit message you saw before then, with its reset time, may no longer apply. "
    "Retry now any work a usage limit stopped that has not run again since, such as a subagent or "
    "a cold-read-cell; if the retry "
    "stops on a limit again, that limit is the new account's. A page you published to claude.ai "
    "under the earlier account, such as an approval-walk item page, may not open for the user; "
    "GitHub issue [A read-only web server on ned-box renders Markdown files as web pages on the "
    "LAN, for approval-walk item pages and other pages agents publish to claude.ai that only show "
    "text](https://github.com/nedsnodes/nedsnodes/issues/2175) covers serving such pages from "
    "ned-box.")
# Added, with the message's own id, to every rule 2 and rule 5 message and every escalation, before
# DO_NOT_REPLY_SENTENCE. The program's absolute path, in the checkout the sweep runs from, so that
# the line runs from any directory, including a checkout older than the program.
MARK_IRRELEVANT_TEXT = (
    "If this reminder does not help, for example because the work is done, a task, GHI or monitor "
    "already tracks it, or you will get a message when it ends, run `python3 "
    + str(_SCRIPTS / Path(
        verdicts_print.AGENT_SEAT_IDLE_SWEEP_RECEIVED_WAKE_MESSAGE_MARK_IRRELEVANT_PROGRAM_PATH).name)
    + " {message_id}`; the idle sweep then sends no repeat or escalation about this reminder.")
# Added after a rule 5 message that names running work.
RUNNING_WORK_TRACKED_AUTOMATICALLY_TEXT = (
    "A background command or subagent you started tells you itself when it ends. If you are "
    "waiting for a pull request, stop any polling command and record a task with prerequisites "
    "[{\"pr_merged\": <number>}], which raises the task when it merges.")
UNBACKED_SENTENCE_LINES = {
    fields.ANNOUNCED_ACTION: ("You said \"{sentence}\" {minutes} minutes ago and have not done it. "
                              "Do it now, or tell the user why not."),
    fields.PROMISE_AFTER_EVENT: ("You promised \"{sentence}\". Record it as a task whose "
                                 "prerequisites name the event, such as [{{\"pr_merged\": "
                                 "<number>}}] or [{{\"issue_closed\": <number>}}], which raises "
                                 "the task when it happens; or tell the user you take the promise "
                                 "back."),
    fields.STANDING_RULE: ("You said \"{sentence}\". Back it with the hook or test that enforces it, "
                           "or a task to build one and a proposal to the user, or tell the user you "
                           "take it back."),
    fields.HOLD: ("You said \"{sentence}\". Record a task whose prerequisites name what releases the "
                  "hold, such as [{{\"pr_merged\": <number>}}] or [{{\"issue_closed\": <number>}}], "
                  "which raises the task when it happens; or tell the user you are no longer "
                  "holding."),
}
# The kinds of sentence whose message asks for a task call that code can see: one that sets
# prerequisites or addBlockedBy. An announced action or a standing rule only the judge finds done.
TASK_CALL_SETTLED_KINDS = frozenset((fields.PROMISE_AFTER_EVENT, fields.HOLD))
# On a rule 5 judge_answer event: the ids of the background commands, subagents and workflows its
# message asked about, which no later rule 5 message asks about again.
RUNNING_WORK_ASKED_ABOUT = "running_work_asked_about"
# Logged after a rule 3 or rule 5 message reaches its sender: what it reminded the agent-seat of.
REMINDER_SENT = "reminder_sent"
# An event logged with each rule 2 message sent on an open wait, carrying the sentences it names
# and their kinds; a rule 2 message that opens its wait carries them under this key of its nudge's
# wait_step event, which older versions of this program followed with a promise_message event.
PROMISE_MESSAGE = "promise_message"
# On an open wait: the rule 2 messages sent on it, [{"at", "kinds", "sentences",
# "earliest_sentence_at", "quoted_by_nudge"}], or None when one of them was sent by a version of
# this program that logged no sentences for it. earliest_sentence_at is the time of the earliest
# turn-ending message holding one of its sentences, or None when that was not logged;
# quoted_by_nudge marks the message that opened the wait.
PROMISE_MESSAGES = "promise_messages"
# An event logged before sentences are logged as checked on an open wait: the wait answers for them
# whether their message is then sent, their judge failed so that no message follows, or the
# invocation is stopped. A promise_message event naming a sentence's record takes that sentence off
# it; a message no send was made for leaves it.
RULE_2_SENTENCES_ON_WAIT = "rule_2_sentences_on_wait"
# On an escalation's message_sent event: the records of the sentences on the wait that the text
# code wrote names, written in the same event as the send so that no stop between two writes loses
# them.
ESCALATION_NAMED_RECORDS = "escalation_named_records"
# What Sweep.due_step returns when the re-check ended the wait.
WAIT_ENDED_BY_RECHECK = "wait ended by the re-check"
# What Sweep.due_step returns when it ended a wait whose escalation waits for the user to type.
WAIT_ENDED_UNTIL_THE_USER_TYPES = "wait ended until the user types"
# On an open wait: the sentences no message event has taken off it, one entry per sentence,
# [{"record", "at", "kinds", "sentences", "earliest_sentence_at"}, and "named_by_escalation" once
# an escalation named it]. "record" is (record_uuid, sentence), and "sentences" holds that one
# sentence. An escalation that names them moves their "at" to its send, since a task call before
# then cannot answer a message the agent-seat had not got.
SENTENCES_WITH_NO_MESSAGE_EVENT = "sentences_with_no_message_event"
# On an open wait: the message_id of each nudge, rule 2 message and escalation sent on it.
MESSAGE_IDS = "message_ids"

SEND_ANSWER_SCHEMA = {"type": "object", "required": ["sent", "reason"],
                      "properties": {"sent": {"type": "boolean"}, "reason": {"type": "string"}}}
OPEN_TASK_IDS_RAISED = "open_task_ids_raised"
# On a rule 5 nudge's wait_step event and its open wait: the listing sentence code added.
NUDGE_OPEN_TASKS_RAISED_LISTING_SENTENCE = "nudge_open_tasks_raised_listing_sentence"
OPEN_TASKS_LISTING_OPENING = " Open tasks nothing holds: "
OPEN_TASK_IDS_OFFERED_NOT_RAISED = "open_task_ids_offered_not_raised"
IDLE_JUDGE_ANSWER_SCHEMA = {
    "type": "object", "required": ["send", "message", "reason", OPEN_TASK_IDS_RAISED],
    "properties": {"send": {"type": "boolean"}, "message": {"type": "string"},
                   "reason": {"type": "string"},
                   OPEN_TASK_IDS_RAISED: {
                       "type": "array", "items": {"type": "string"},
                       "description": "The id of every task in open_tasks_nothing_holds that the "
                                      "agent-seat could act on now, whether or not the message "
                                      "names it: the program lists these tasks at the end of the "
                                      "message. Empty when send is false or none could be acted "
                                      "on."}}}
SENTENCES_ANSWER_SCHEMA = {
    "type": "object", "required": ["sentences"],
    "properties": {"sentences": {"type": "array", "items": {
        "type": "object", "required": ["index", "backed", "reason"],
        "properties": {"index": {"type": "integer"}, "backed": {"type": "boolean"},
                       "reason": {"type": "string"}}}}}}

# Without this sentence, a sender dropped the last sentence from a message that asks the agent-seat
# a question, taking it for an instruction to the sender.
KEEP_THE_LAST_SENTENCE = (
    f'The text ends with the sentence "{DO_NOT_REPLY_SENTENCE}" That sentence is written to the '
    "agent-seat, not to you, and is part of the message: keep it.")

FIND_THE_ENTRY = """\
Find the agent-seat's entry with ListAgents (load ListAgents and SendMessage with ToolSearch first \
if they are not loaded). Its entry is the one whose ref, the hex digits in square brackets, is the start of {ref}, \
whatever name it is listed by, because the user can rename an agent-session, as in \
"Cpc [bc3857] · interactive". Write only to that \
entry, never to another, even one named {seat} or in the tmux session {seat}. In SendMessage's \
"to", give the name and the ref as ListAgents lists them, as in "Cpc [bc3857]". If no entry's ref \
is the start of {ref}, send nothing."""

SENDER_PROMPT = """\
You deliver one message for the idle sweep, a program on ned-box that wakes idle agent-seats. You \
judge nothing: the program has decided the message is sent.

The agent-seat is {seat}. {find_the_entry}

Send it one message with SendMessage, whose "message" is the text between the two lines of dashes \
below, exactly as written, with nothing added or removed. {keep_the_last_sentence} Then answer: \
sent true if SendMessage succeeded, otherwise false, and reason, one sentence.
----------
{text}
----------"""

NOTICE_SENDER_PROMPT = """\
You deliver one notice for the idle sweep, a program on ned-box. You judge nothing: the program has \
decided the notice is sent.

Send it, with one SendMessage call for each, to each of these agent-seats, each given with the \
digits its entry's ref is the start of: {seats}. For each agent-seat, {find_the_entry}

Each message is the text between the two lines of dashes below, exactly as written, with nothing \
added or removed. {keep_the_last_sentence} Then answer: sent true if every send succeeded, \
otherwise false, and reason, one sentence naming any agent-seat you could not send to.
----------
{text}
----------"""

IDLE_JUDGE_PROMPT = """\
You judge one idle agent-seat for the idle sweep, a program on ned-box. The agent-seat {seat} has \
spent no tokens for {idle_minutes} minutes, and its last turn has ended. Code could not settle the \
case: something may be left for it to do, or it may rightly be waiting. The facts code found are in \
the JSON below. An approval-walk item waiting on the user holds back only that walk, not the \
agent-seat's other work. The agent-seat knows what it is waiting on the user for: never mention \
that wait in the message, and when waiting on the user is all that is left, such as an open task \
that is the running of that approval-walk, send no message.

Judge whether the agent-seat could act now. If it could, write it one short message saying what you \
saw. Name each background command, workflow and subagent that has not finished or reported, \
with how long it has run, and ask whether it is taking longer than expected. Name a background \
command by its description, in quotation marks, followed by its id in brackets, or by its id \
alone when its description is null, and a subagent or workflow by its id, such as "Your background command "Run the idle-sweep test \
suites" (b7k2m4qzp) started 25 minutes ago and has not finished. Is it taking longer than \
expected?". \
A subagent with stopped_at has stopped and reported: it is not running, and only the background \
commands it launched, under own_running_background_commands, still run. Say so, and name each of \
those commands with how long it has run, such as "Your subagent ae10c20d94ca876c9 reported 20 \
minutes ago. Your subagent's background command "Check which recorded surviving mutants current \
main kills" (bk9617lvz) started 29 minutes ago and has not finished. Is it still needed?". \
With nothing running, ask what is going on, such as "Your task "Open the pull request for the \
reviewed fix" is open and nothing holds it, and you have made no tool call for 12 minutes. What's \
going on?". If it could not act now, write \
no message. Send nothing yourself: the program sends the message.

Answer: send, whether the agent-seat should get a message; message, the message, or an empty string \
when send is false; and reason, one sentence on why, such as "a subagent started 3 minutes ago is \
still running".

{facts}"""

# The one definition of a backed sentence, which both rule 2 judges are given.
SENTENCE_BACKED_RULES = """\
- An announced action, such as "Next I'm starting the pull request", is backed when a tool call in \
the same turn, before or after the sentence, or a later one does the action, or a background \
command or subagent started to do it is still running; when the action is to tell the user \
something, by a text message in the same turn or a later one that tells it; and when the \
agent-seat put the action off, by an open task whose prerequisites or blockedBy name what the \
action waits on.
- A promise to act after an event, such as "I'll report when PR 927 merges", is backed by a task \
whose prerequisites or blockedBy name the event, so the due-task Stop hook raises it.
- A standing rule, such as "from now on" or "Noted", is backed by the hook or test that enforces \
it, or by a task to build one together with a proposal to the user; a memory never backs it.
- A hold, such as "I'll hold", is backed by a task whose prerequisites name what releases the hold.
- Whatever its kind, a sentence is also backed when the agent-seat, in the same turn or a later one, \
tells the user in a text message that it will not do it, takes it back, or is no longer holding.

Judge each sentence by the rule of the kind the JSON gives it, because the message that names an \
unbacked sentence is worded for that kind; a sentence that, read whole, only declines an action \
and commits the agent-seat to nothing later, such as "ned-box's load is near 22, so I'm starting \
nothing else for now", leaves nothing undone: it is backed, whatever kind the JSON gives it. So is \
a sentence that only says what the agent-seat will not do until a time or an event and names no \
action to take then, such as "I'm opening no new pull requests until the load drops". A hold or a promise \
to act after an event puts off an action it names until something happens, such as "I won't push \
until the tests pass", which names the push; judge it by its own rule above. An announced \
action the agent-seat put off with nothing named that the action waits on, such as "I'll do it \
later", is unbacked. A tool call marked failed did not do its action, so it backs \
nothing.
"""

SENTENCES_JUDGE_PROMPT = """\
You judge sentences for the idle sweep, a program on ned-box. The agent-seat {seat} is idle, and \
messages that ended its turns hold the sentences below, each a promise or an announced action. For \
each sentence, judge whether it is backed, by these rules:

""" + SENTENCE_BACKED_RULES + """
The tool calls and text messages the agent-seat wrote from the earliest sentence's turn on are in \
the JSON below, with the tasks the calls created or updated and the files they changed; so are its \
open tasks that have prerequisites or blockedBy, whenever they were created, and what is running. \
Send nothing. \
Answer, for every sentence by its index, backed true or false, and reason, one sentence.

{facts}"""

RECHECK_JUDGE_PROMPT = """\
You re-check sentences for the idle sweep, a program on ned-box. From {nudge_time} on, the idle \
sweep tried to send the agent-seat {seat} messages naming the sentences below, each a promise or an \
announced action it found unbacked, and {seat} is idle again. Before the sweep sends {seat} a \
firmer message, judge whether each sentence is now backed, by these rules:

""" + SENTENCE_BACKED_RULES + """
The tool calls and text messages {seat} wrote since {since}, when it wrote the earliest of the \
sentences, its task calls since then that set prerequisites or addBlockedBy and succeeded, and its \
open tasks that have prerequisites or blockedBy, whenever they were created, are in the JSON below, \
with what is running. Send nothing. \
Answer, for every sentence by its index, backed true or false, and reason, one sentence.

{facts}"""


# --- The log, and the state derived from it ---

class IdleSweepLogLineNotUtf8Json(Exception):
    pass


class SweepLog:
    """The append-only JSONL log: each message sent, each verdict, each user-alert written."""

    def __init__(self, path):
        self.path = path
        self.events = []
        # An event written after a last line with no newline would join it into a line that, no
        # longer last, would stop every later read. A cut-short line the read skipped is dropped
        # by truncating to this size; a whole one the read accepted only gets its newline. Set at
        # the read, so that an append need not read the log again.
        self.truncate_to = None
        self.add_newline = False
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            data = None
        if data is not None:
            lines = data.split(b"\n")
            for number, raw in enumerate(lines, start=1):
                if not raw.strip():
                    continue
                try:
                    event = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as error:
                    # A last line with no newline is one an invocation was stopped while writing.
                    if number == len(lines):
                        self.truncate_to = data.rfind(b"\n") + 1
                        continue
                    raise IdleSweepLogLineNotUtf8Json(
                        f"{path} line {number} is not UTF-8 JSON: {error}") from error
                if isinstance(event, dict):
                    self.events.append(event)
            self.add_newline = (self.truncate_to is None and bool(data)
                                and not data.endswith(b"\n"))

    def append(self, event, now, agent_seat_idle_sweep_invocation_started_at):
        event = {"at": iso(now), "agent_seat_idle_sweep_invocation_started_at":
                 iso(agent_seat_idle_sweep_invocation_started_at), **event}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.truncate_to is not None:
            os.truncate(self.path, self.truncate_to)
        elif self.add_newline:
            with self.path.open("ab") as stream:
                stream.write(b"\n")
        self.truncate_to, self.add_newline = None, False
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        self.events.append(event)
        return event

    def of_seat(self, seat, *kinds):
        return [event for event in self.events
                if event.get("agent_seat") == seat and event.get("event") in kinds]

    def last_check(self, seat):
        checks = self.of_seat(seat, "checked")
        return checks[-1] if checks else None

    def open_wait(self, seat):
        wait = None
        # Whether a PROMISE step or a rule 2 nudge logged without its sentences, as older versions
        # of this program logged them, awaits its PROMISE_MESSAGE; the invocation that logged the
        # step; and whether that step was the nudge, whose text quotes the message.
        owed, owed_by, owed_by_nudge = False, None, False
        for event in self.of_seat(seat, "wait_step", "wait_ended", PROMISE_MESSAGE,
                                  RULE_2_SENTENCES_ON_WAIT, "message_sent"):
            invocation = event.get("agent_seat_idle_sweep_invocation_started_at")
            if event["event"] == "wait_ended":
                wait, owed = None, False
            elif event["event"] == RULE_2_SENTENCES_ON_WAIT:
                if wait is not None:
                    if owed and owed_by != invocation:
                        wait[PROMISE_MESSAGES] = None
                    wait.setdefault(PROMISE, event["at"])
                    wait[SENTENCES_WITH_NO_MESSAGE_EVENT].extend(sentences_on_wait_entries(event))
                owed = False
            elif event["event"] == "message_sent":
                if wait is not None and event.get("step") in (NUDGE, ESCALATE):
                    wait[MESSAGE_IDS].append(event.get("message_id"))
                if ESCALATION_NAMED_RECORDS not in event:
                    continue
                named = {tuple(record) for record in event[ESCALATION_NAMED_RECORDS]}
                # The escalation is the first message that names these sentences, so a task call
                # before its send cannot answer it.
                if wait is not None:
                    for entry in wait[SENTENCES_WITH_NO_MESSAGE_EVENT]:
                        if entry["record"] in named:
                            entry["at"] = event["send_started_at"]
                            entry["named_by_escalation"] = True
            elif event["event"] == PROMISE_MESSAGE:
                if wait is None:
                    continue
                without_message_event_replaced(wait, event)
                if (owed and owed_by != invocation) or "sentences" not in event:
                    wait[PROMISE_MESSAGES] = None
                elif wait[PROMISE_MESSAGES] is not None:
                    wait[PROMISE_MESSAGES].append(promise_message_entry(
                        event, event.get("send_started_at", event["at"]),
                        quoted_by_nudge=owed and owed_by_nudge))
                owed = False
            elif event["step"] == NUDGE or (wait is not None and event["step"] == PROMISE):
                if event["step"] == NUDGE:
                    wait = {"session_id": event["session_id"],
                            "first_idle_at": event["first_idle_at"], NUDGE: event["at"],
                            "nudge_text": event["text"],
                            # A wait opened before nudges logged their raised ids escalates
                            # recording no task as reminded: at most one extra reminder each.
                            OPEN_TASK_IDS_RAISED: event.get(OPEN_TASK_IDS_RAISED, []),
                            NUDGE_OPEN_TASKS_RAISED_LISTING_SENTENCE: event.get(NUDGE_OPEN_TASKS_RAISED_LISTING_SENTENCE),
                            PULL_REQUEST_EVENTS_TASK_ID: event.get(PULL_REQUEST_EVENTS_TASK_ID),
                            PROMISE_MESSAGES: [],
                            SENTENCES_WITH_NO_MESSAGE_EVENT: [], MESSAGE_IDS: []}
                    owed = False
                    if event.get("rule") != 2:
                        continue
                wait[PROMISE] = event["at"]
                if PROMISE_MESSAGE in event:
                    wait[PROMISE_MESSAGES].append(promise_message_entry(
                        event[PROMISE_MESSAGE], event["at"], quoted_by_nudge=True))
                    continue
                owed, owed_by, owed_by_nudge = True, invocation, event["step"] == NUDGE
            elif wait is not None:
                wait[event["step"]] = event["at"]
        return wait

    def last_judge_answer(self, seat):
        answers = [event for event in self.of_seat(seat, "judge_answer") if event.get("rule") == 5]
        return answers[-1] if answers else None

    def running_work_asked_about(self, seat):
        """The running work rule 5 messages named, less what a message the delivery check did not
        find in the agent-seat's transcript named."""
        not_found = {event["message_id"] for event in self.of_seat(seat, "delivery_checked")
                     if not event["found"]}
        return {work_id for event in self.of_seat(seat, "judge_answer") if event.get("rule") == 5
                and event.get("message_id") not in not_found
                for work_id in event.get(RUNNING_WORK_ASKED_ABOUT, [])}

    def reminded_subjects(self, seat, session_id, last_user_typed_at, last_held_at):
        """What a rule 3 or rule 5 message has reminded this agent-session of since the user last
        typed in it, less what a message the delivery check did not find named and what
        last_held_at, {subject: time}, shows was held after the message arrived."""
        not_found = {event["message_id"] for event in self.of_seat(seat, "delivery_checked")
                     if not event["found"]}
        # Typing or a hold while the sender runs, before the message arrives, has not answered it:
        # until the delivery check gives the time it arrived, the time the send was logged stands in.
        received_at = {event["message_id"]: event["received_at"]
                       for event in self.of_seat(seat, "delivery_checked") if event.get("received_at")}
        typed = parse_time(last_user_typed_at) if last_user_typed_at else None
        reminded = set()
        for event in self.of_seat(seat, REMINDER_SENT):
            if event["session_id"] != session_id or event["message_id"] in not_found:
                continue
            arrived = parse_time(received_at.get(event["message_id"], event["at"]))
            if typed is not None and arrived < typed:
                continue
            reminded.update(subject for subject in event["subjects"]
                            if subject not in last_held_at or not arrived < last_held_at[subject])
        return reminded

    def checked_sentences(self, seat):
        return {(event["record_uuid"], event["sentence"])
                for event in self.of_seat(seat, "sentence_checked")}

    def limit_account(self, seat, record_uuid):
        """The account logged in when code first saw the limit record, the first one known."""
        accounts = [event.get("account") for event in self.of_seat(seat, "limit_seen")
                    if event["record_uuid"] == record_uuid]
        return next((account for account in accounts if account), None), bool(accounts)

    def limit_wakes(self, seat):
        return {event["record_uuid"]: event["at"] for event in self.of_seat(seat, "limit_wake")}

    def last_account(self):
        seen = [event for event in self.events if event.get("event") == "account_seen"]
        return seen[-1]["account"] if seen else None

    def deliveries_pending(self):
        checked = {event["message_id"] for event in self.events
                   if event.get("event") == "delivery_checked"}
        return [event for event in self.events
                if event.get("event") == "message_sent" and event["message_id"] not in checked]

    def read_failure_first_seen(self, seat, text):
        """The event that began the failure's current run: its latest read_failure, unless a
        read_failure_ended follows it."""
        first_seen = None
        for event in self.of_seat(seat, "read_failure", "read_failure_ended"):
            if event["error"] == text:
                first_seen = event if event["event"] == "read_failure" else None
        return first_seen

    def read_failures_open(self):
        open_failures = set()
        record = {"read_failure": open_failures.add, "read_failure_ended": open_failures.discard}
        for event in self.events:
            if event.get("event") in record:
                record[event["event"]]((event["agent_seat"], event["error"]))
        return open_failures

    def headless_usage_limit_pause(self):
        """The last headless_usage_limit_pause event, unless an account_seen event follows it: the
        new account has limits of its own."""
        pause = None
        for event in self.events:
            if event.get("event") == HEADLESS_USAGE_LIMIT_PAUSE:
                pause = event
            elif event.get("event") == "account_seen":
                pause = None
        return pause

    def alerted(self, key):
        return any(event.get("event") == "user_alert" and event.get("key") == key
                   for event in self.events)


def iso(moment):
    return verdicts_print.iso(moment)


def parse_time(stamp):
    return verdicts_print.parse_time(stamp)


def agent_seat_idle_sweep_invocation_started_at(event):
    """The time of the invocation that logged the event. The judge's ask-again and a read
    failure's user-alert count their minutes from that invocation, and compare this time with a
    later invocation's: the event's "at" adds the seconds the invocation had taken, a judge's
    included, so a step due a whole number of minutes later would come a minute late. A wait's
    steps and a limit wake count from "at", the time their message went out. An event logged
    before "agent_seat_idle_sweep_invocation_started_at" was logged has only its "at"."""
    return event.get("agent_seat_idle_sweep_invocation_started_at", event["at"])


def seconds_between(earlier, later):
    earlier = parse_time(earlier) if isinstance(earlier, str) else earlier
    return (later - earlier).total_seconds()


def quoted(text):
    return "\n".join(f"> {line}" for line in text.split("\n"))


def sentences_on_wait_entries(event):
    """One entry of SENTENCES_WITH_NO_MESSAGE_EVENT per sentence a rule_2_sentences_on_wait event
    logged, so that a message or an escalation that names some of its sentences
    leaves the others owed."""
    common = {"at": event["at"], "kinds": set(event["kinds"]),
              "earliest_sentence_at": event.get("earliest_sentence_at")}
    return [dict(common, record=tuple(record), sentences=[record[1]])
            for record in event["records"]]


def records_of(event):
    """The records an event names; a promise_message logged before events carried records names
    none."""
    return {tuple(record) for record in event.get("records", [])}


def promise_message_entry(message, at, quoted_by_nudge):
    """An entry of an open wait's PROMISE_MESSAGES; quoted_by_nudge marks the message that opened
    the wait, which the escalation quotes as its nudge."""
    return {"at": at, "kinds": set(message["kinds"]), "sentences": message["sentences"],
            "earliest_sentence_at": message.get("earliest_sentence_at"),
            "quoted_by_nudge": quoted_by_nudge}


def without_message_event_replaced(wait, message_event):
    named = records_of(message_event)
    wait[SENTENCES_WITH_NO_MESSAGE_EVENT] = [
        entry for entry in wait[SENTENCES_WITH_NO_MESSAGE_EVENT] if entry["record"] not in named]


def sentence_groups_wait_answers_for(wait):
    """Every group of sentences the wait must answer for, oldest first: its rule 2 messages and the
    sentences no promise_message event holds. Call only when wait[PROMISE_MESSAGES] is not None."""
    return sorted(wait[PROMISE_MESSAGES] + wait[SENTENCES_WITH_NO_MESSAGE_EVENT],
                  key=lambda message: parse_time(message["at"]))


def earliest_sentence_time(items):
    return min((item["time"] for item in items if item["time"]), key=parse_time, default=None)


def task_calls_settling_promise_messages(promise_messages, task_calls):
    """The task calls that settle a wait's rule 2 messages, or None while they do not.

    They settle the messages when every message named only promises to act after an event and
    holds, and each sentence named can have a task of its own recorded after its message: for each
    message, the distinct tasks the calls after it record are at least as many as the sentences it
    and every later message named. Two calls on one task id count once, a TaskCreate and a later
    TaskUpdate of that task included. Code cannot tell which promise a call backs, so the wait_ended event lists the sentences and the calls for a reader to check."""
    if any(not message["kinds"] <= TASK_CALL_SETTLED_KINDS for message in promise_messages):
        return None
    calls_after = [[call for call in task_calls
                    if call["time"] and parse_time(call["time"]) > parse_time(message["at"])]
                   for message in promise_messages]
    for index, calls in enumerate(calls_after):
        tasks = {call["task"] for call in calls}
        if len(tasks) < sum(len(message["sentences"]) for message in promise_messages[index:]):
            return None
    return calls_after[0]


# --- Headless agent-sessions ---

class HeadlessOutcome:
    def __init__(self):
        self.error = None          # why the headless agent-session failed, or None
        self.error_kind = None     # the error's cause, worded by code alone: a user-alert's key
        self.answer = None         # its --json-schema answer
        self.sends = []            # [{"to", "message", "succeeded", "result"}]
        self.session_id = None     # the agent-session's id, which names its transcript


def claude_binary():
    # Cron's PATH does not hold ~/.local/bin, where claude is installed.
    return shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")


def run_headless(prompt, schema, tools, working_directory, timeout_seconds):
    """Run one headless agent-session and read its SendMessage calls and its answer."""
    outcome = HeadlessOutcome()
    command = headless_command_line.claude_code_headless_run_command_line_prefix_build(
        "dontAsk", program=claude_binary()) + [
        "--model", HEADLESS_MODEL, "--output-format", "stream-json", "--verbose",
        "--json-schema", json.dumps(schema), "--tools", tools]
    if tools:
        command += ["--allowedTools", tools]
    working_directory.mkdir(parents=True, exist_ok=True)
    try:
        process = subprocess.Popen(command, cwd=str(working_directory), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   start_new_session=True)
    except OSError as error:
        outcome.error = f"could not start claude: {error}"
        outcome.error_kind = "could not start claude"
        return outcome
    try:
        stdout, stderr = process.communicate(prompt, timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        outcome.error = f"stopped after {timeout_seconds} seconds"
        outcome.error_kind = "stopped at its time limit"
    calls, result = {}, None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if isinstance(event.get("session_id"), str):
            outcome.session_id = event["session_id"]
        if event.get("type") == "result":
            result = event
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") == "SendMessage":
                tool_input = block.get("input") or {}
                calls[block.get("id")] = {"to": str(tool_input.get("to", "")),
                                          "message": str(tool_input.get("message", "")),
                                          "succeeded": False, "result": None}
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                call = calls[block["tool_use_id"]]
                call["succeeded"] = not block.get("is_error")
                call["result"] = str(block.get("content"))[:500]
    outcome.sends = list(calls.values())
    if outcome.error:
        return outcome
    # Such as "usage_limit_reached": the result's text holds a reset time, so it cannot name the cause.
    api_error = f": {result['api_error']}" if result and result.get("api_error") else ""
    if process.returncode != 0:
        outcome.error = f"claude exited {process.returncode}: {(stderr or stdout)[-500:].strip()}"
        outcome.error_kind = f"claude exited {process.returncode}{api_error}"
    elif result is None:
        outcome.error = f"claude gave no result event: {stdout[-500:]!r}"
        outcome.error_kind = "claude gave no result event"
    elif result.get("is_error") or result.get("subtype") != "success":
        outcome.error = f"claude reported an error: {str(result.get('result'))[:500]}"
        outcome.error_kind = f"claude reported an error{api_error}"
    elif not isinstance(result.get("structured_output"), dict):
        outcome.error = outcome.error_kind = "claude gave no JSON answer"
    else:
        outcome.answer = result["structured_output"]
    return outcome


def list_agents_tool_entry_ref_of_running_agent_session_id(session_id):
    """The hex digest whose start is the [ref] ListAgents gives the running agent-session
    session_id, from Claude Code's session records; None when no running agent-session has that id.

    The digest is the SHA-256 of "session:" and the agent-session's messaging socket path, as
    Claude Code 2.1.330 computes it; the ref is its first 6 digits, or more when two refs share
    those. A killed process leaves its record behind, and resuming its session writes another, so
    the record with the latest startedAt is the running one. Should Claude Code change the
    formula, no entry has the ref, so the sender sends nothing and the send is reported as failed;
    scripts/agent-seat-idle-sweep-list-agents-ref-formula-matches-installed-claude-code-test.py
    reports the change at the next full test run, since a selective run does not see a Claude
    Code update."""
    matching = []
    for path in sorted((Path.home() / SESSION_RECORDS_DIRECTORY_UNDER_HOME).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Claude Code rewrites a record while its agent-session runs and deletes it when the
            # agent-session exits, either of which can happen mid-read.
            continue
        if (isinstance(record, dict) and session_id and record.get("sessionId") == session_id
                and isinstance(record.get("messagingSocketPath"), str)):
            matching.append(record)
    if not matching:
        return None
    newest = max(matching, key=lambda record: record.get("startedAt")
                 if isinstance(record.get("startedAt"), (int, float)) else 0)
    return hashlib.sha256(f"session:{newest['messagingSocketPath']}".encode()).hexdigest()


def list_agents_tool_entry_ref_of_agent_seat_last_handoff_supervisor_launched_agent_session_find(
        seat, handoff_directory):
    """list_agents_tool_entry_ref_of_running_agent_session_id for the agent-session seat's
    handoff-supervisor launched last; None also when its supervisor state names none. For a
    program with no verdict, which holds that agent-session's id. Raises OSError or ValueError
    when the supervisor state cannot be read."""
    path = verdicts_print.supervisor.supervisor_state_path(Path(handoff_directory).expanduser(), seat)
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state, dict):
        raise ValueError("it does not hold a JSON object")
    return list_agents_tool_entry_ref_of_running_agent_session_id(
        state.get(verdicts_print.LAUNCHED_SESSION_ID_KEY)
        or state.get(verdicts_print.LEGACY_SESSION_ID_KEY))


def entry_seat(to, refs):
    """The agent-seat a SendMessage "to" reaches: the one in refs, {agent-seat: ref}, whose
    current agent-session's digest starts with the ref the "to" ends with; None for any other
    entry. The name in "to"
    does not count: the user can rename an agent-session, and a session started inside an
    agent-seat's tmux pane, such as a reviewer, is listed in the agent-seat's tmux session."""
    match = TO_REF.search(to)
    return next((seat for seat, ref in refs.items() if match and ref.startswith(match["ref"])), None)


def send_to_seat_succeeded(outcome, refs, seat):
    return any(send["succeeded"] and entry_seat(send["to"], refs) == seat for send in outcome.sends)


def send_problems(outcome, refs):
    """What is wrong with where a sender sent: each send must go to one of the agent-seats in
    refs, and a send to each must succeed."""
    problems = [f"sent to {send['to']!r}, which is not {', '.join(refs)}"
                for send in outcome.sends if entry_seat(send["to"], refs) is None]
    for seat in refs:
        if not send_to_seat_succeeded(outcome, refs, seat):
            problems.append(f"no SendMessage to {seat} succeeded")
    return problems


def sent_texts_other_than_code_wrote(outcome, refs, text):
    """Each send to one of the agent-seats in refs whose message is not the text code wrote, as
    (agent-seat, message)."""
    # Compared as the delivery check compares: a sender may reflow the lines of the text.
    return [(entry_seat(send["to"], refs), send["message"]) for send in outcome.sends
            if entry_seat(send["to"], refs) is not None
            and " ".join(send["message"].split()) != " ".join(text.split())]


def last_text_sent_to(outcome, refs, seat, text):
    """The message of the last send to the agent-seat that succeeded; when none did, of the last
    tried; when none was, code's text. A blank message is left out, since the delivery check, which
    looks for the returned text, would find it in any record."""
    tried = [send for send in outcome.sends
             if entry_seat(send["to"], refs) == seat and send["message"].strip()]
    sent = [send for send in tried if send["succeeded"]]
    return (sent or tried)[-1]["message"] if tried else text


def open_pull_request_events_task(seat, tasks_root):
    """The open task asking merge-lane-2 to read pull-request events, or None. Reads the list itself
    because a verdict names open tasks only when nothing runs, and merge-lane-2 often has a
    subagent running while events wait. Raises OSError."""
    list_directory = tasks_root / f"nedsnodes-{seat}-tasks"
    if seat != PULL_REQUEST_EVENTS_AGENT_SEAT:
        return None
    due_task_hook = verdicts_print.due_task_hook
    tasks = due_task_hook.read_tasks(list_directory)
    for task_id, task in tasks.items():
        if (task.get("status") in due_task_hook.OPEN_TASK_STATUSES
                and task.get("subject") == agent_seat_task_list.AGENT_SEAT_TASK_LIST_MERGE_LANE_2_READ_PULL_REQUEST_EVENTS_TASK_SUBJECT_LINE
                and not due_task_hook.is_held_by_blockers(task, tasks, list_directory)):
            return {"id": task_id}
    return None


def owning_agent_seat_task_opened_unless_open(tasks_root, subject, description):
    """Open a task on OWNING_AGENT_SEAT's task list unless one with the subject that is not marked
    completed is there; return the new task's id, or None. Raises OSError."""
    task_id, opened = (
        agent_seat_task_list.agent_seat_task_list_new_pending_task_write_unless_open_task_has_same_subject(
            tasks_root / f"nedsnodes-{OWNING_AGENT_SEAT}-tasks", subject, description))
    return task_id if opened else None


# --- One invocation ---

class Sweep:
    def __init__(self, log, now, paths, state_directory, timeout_seconds, machine):
        self.log = log
        self.now = now
        self.paths = paths
        self.working_directory = state_directory / HEADLESS_WORKING_DIRECTORY_NAME
        self.timeout_seconds = timeout_seconds
        self.machine = machine
        self.failed = False
        self.read_failures_this_run = set()
        self.started_monotonic = time.monotonic()

    def current(self):
        """The run's time plus the time the run has taken: headless agent-sessions run one after
        another, so a step logged late in a run must not carry the run's start. Whole seconds, so
        that a run that takes none logs the run's time itself."""
        return self.now + timedelta(seconds=int(time.monotonic() - self.started_monotonic))

    def record(self, event):
        return self.log.append(event, self.current(), self.now)

    def alert(self, key, title, text, action):
        """Write a user-alert once for each key, and log it."""
        self.failed = True
        if self.log.alerted(key):
            return None
        alert_id = user_alerts.user_alert_write_to_pending(title, text, action, now=self.current())
        self.record({"event": "user_alert", "key": key, "alert_id": alert_id, "title": title})
        print(f"user-alert {alert_id}: {title}", flush=True)
        return alert_id

    def headless_failed(self, seat, purpose, problem, kind, outcome=None):
        """problem is the failure's full text; kind names its cause in words code alone chose.
        Every cause shares one open task. A usage limit whose reset time is still ahead opens none:
        it pauses every headless agent-session, and this returns True."""
        self.failed = True
        self.record({"event": "headless_failed", "agent_seat": seat, "purpose": purpose,
                     "kind": kind, "problem": problem})
        resets_at = self.usage_limit_reset_time(outcome) if outcome else None
        if resets_at is not None and resets_at > self.now.timestamp():
            self.record({"event": HEADLESS_USAGE_LIMIT_PAUSE, "agent_seat": seat,
                         "resets_at": iso(datetime.fromtimestamp(resets_at, timezone.utc))})
            return True
        self.owning_agent_seat_task(
            HEADLESS_FAILED_TASK_SUBJECT,
            f"The idle sweep, {PROGRAM_PATH_IN_REPOSITORY}, started a headless agent-session to "
            f"{purpose} for the agent-seat {seat}, and it failed ({kind}): {problem}\n"
            f"Each such failure is a headless_failed event in the idle sweep's log, {self.log.path}. "
            "Find the cause and fix it; to see whether claude is logged out, run `claude -p` by hand "
            "on ned-box.\n" + OWNING_AGENT_SEAT_TASK_LAST_LINES)
        return False

    def usage_limit_reset_time(self, outcome):
        """The reset time of the last usage-limit record in the headless agent-session's
        transcript, or None when there is none or the transcript cannot be read."""
        if not outcome.session_id:
            return None
        transcript = (verdicts_print.transcript_lookup.project_directory_for_seat(
            self.working_directory, self.paths.projects_root) / f"{outcome.session_id}.jsonl")
        try:
            limits = [record for record in verdicts_print.transcript_records(transcript)
                      if verdicts_print.is_usage_limit(record)]
        except verdicts_print.ReadFailure:
            return None
        return verdicts_print.usage_limit_reset_time(limits[-1]) if limits else None

    def headless_usage_limit_pause_holds(self):
        pause = self.log.headless_usage_limit_pause()
        return pause is not None and self.now < parse_time(pause["resets_at"])

    def entry_not_found(self, seat, purpose, session_id):
        """No running agent-session has the id seat's handoff-supervisor launched last, so no
        sender is started: the agent-seat's entry cannot be told from any other. When the
        handoff-supervisor is known not to run, the agent-seat is taken for down, which the
        agent-crash-watcher handles, so it is only logged."""
        state_path = verdicts_print.supervisor.supervisor_state_path(self.paths.handoff_directory,
                                                                     seat)
        liveness, explanation = verdicts_print.supervisor.supervisor_liveness_or_cannot_tell(state_path)
        self.record({"event": "agent_seat_entry_not_found", "agent_seat": seat, "purpose": purpose,
                     "session_id": session_id, "handoff_supervisor": explanation})
        if liveness == verdicts_print.supervisor.SUPERVISOR_LIVENESS_NOT_WATCHING:
            return
        self.failed = True
        self.owning_agent_seat_task(
            AGENT_SEAT_ENTRY_NOT_FOUND_TASK_SUBJECT,
            f"The idle sweep, {PROGRAM_PATH_IN_REPOSITORY}, was to {purpose} for the agent-seat {seat}, "
            f"but no agent-session record in ~/{SESSION_RECORDS_DIRECTORY_UNDER_HOME} holds both the "
            f"session id {session_id}, which {seat}'s handoff-supervisor launched last, and a "
            f"messagingSocketPath, so nothing was sent. The handoff-supervisor: {explanation}.\n"
            "Each such time is an agent_seat_entry_not_found event in the idle sweep's log, "
            f"{self.log.path}.\n"
            f"Compare the records in ~/{SESSION_RECORDS_DIRECTORY_UNDER_HOME} with launched_session_id "
            f"in {state_path}, find why none matches, and fix the cause.\n"
            + OWNING_AGENT_SEAT_TASK_LAST_LINES)

    def sent_texts_differ(self, outcome, refs, text, step):
        """Log each text a sender sent in place of code's, and give OWNING_AGENT_SEAT a task to
        find why: the difference is this program's defect, with nothing for the user to do."""
        differing = sent_texts_other_than_code_wrote(outcome, refs, text)
        for seat, sent_text in differing:
            self.record({"event": "sent_text_differs_from_code_text", "agent_seat": seat, "step": step,
                         "text": text, "sent_text": sent_text})
        if not differing:
            return
        self.owning_agent_seat_task(
            SENT_TEXT_DIFFERS_TASK_SUBJECT,
            f"A headless agent-session the idle sweep, {PROGRAM_PATH_IN_REPOSITORY}, started to send "
            "a message sent a text other than the one code wrote. Each time is a "
            "sent_text_differs_from_code_text event in the "
            f"idle sweep's log, {self.log.path}, with the text code wrote and the text sent.\n"
            "Compare the two, find why the sender changed the text, such as a sender prompt "
            "that lets it, and fix the cause in a pull request.\n"
            "Mark this task completed when the fix is merged; the idle sweep opens a new task "
            "at the next difference.")

    def owning_agent_seat_task(self, subject, description):
        """Open a task on OWNING_AGENT_SEAT's task list unless one with the subject is open, and
        log it; write a user-alert when the task cannot be written, the only other route."""
        try:
            task_id = owning_agent_seat_task_opened_unless_open(self.paths.tasks_root, subject,
                                                                description)
        except OSError as error:
            failure = f"{type(error).__name__}: {error}"
            self.alert(f"owner-task-not-written:{subject}:{failure}:{self.now.date()}",
                       f"The idle sweep could not give {OWNING_AGENT_SEAT} a task",
                       f"The idle sweep could not write the task \"{subject}\" on "
                       f"{OWNING_AGENT_SEAT}'s task list: {failure}. The task says:\n\n{description}",
                       "An agent on ned-box can fix what the error names, such as the task list "
                       f"directory of {OWNING_AGENT_SEAT} not existing, and give {OWNING_AGENT_SEAT} "
                       "the task.")
            return
        if task_id is not None:
            self.record({"event": "owning_agent_seat_task_opened", "agent_seat": OWNING_AGENT_SEAT,
                         "task_id": task_id, "subject": subject})

    def send_wake_message(self, refs, text):
        """The one way a message reaches an agent-seat: end the text with DO_NOT_REPLY_SENTENCE and
        have one headless agent-session send it to the entry of each agent-seat in refs,
        {agent-seat: ref}. Returns the text as sent, the headless outcome and the time the send
        started."""
        text = f"{text}\n\n{DO_NOT_REPLY_SENTENCE}"
        if len(refs) == 1:
            (seat, ref), = refs.items()
            prompt = SENDER_PROMPT.format(seat=seat, text=text,
                                          find_the_entry=FIND_THE_ENTRY.format(seat=seat, ref=ref),
                                          keep_the_last_sentence=KEEP_THE_LAST_SENTENCE)
        else:
            prompt = NOTICE_SENDER_PROMPT.format(
                seats=", ".join(f"{seat} [{ref}]" for seat, ref in refs.items()), text=text,
                find_the_entry=FIND_THE_ENTRY.format(seat="<agent-seat>", ref="<its digits>"),
                keep_the_last_sentence=KEEP_THE_LAST_SENTENCE)
        started_at = self.current()
        outcome = run_headless(prompt, SEND_ANSWER_SCHEMA, SENDING_TOOLS, self.working_directory,
                               self.timeout_seconds)
        return text, outcome, started_at

    def send(self, seat, verdict, text, step, sentences_on_wait=None, mark_irrelevant_offered=False):
        """Send code's text to one agent-seat; log the send for the delivery check, and, given the
        SENTENCES_WITH_NO_MESSAGE_EVENT entries an escalation's text names, their records. With
        mark_irrelevant_offered, the text first gets MARK_IRRELEVANT_TEXT with the message's own id.
        A send reported failed, or made to another entry, is logged too, since the delivery check
        decides whether it arrived. Returns the message_sent event, or False when there was no send
        to check for: no running agent-session, or a sender that called no SendMessage."""
        ref = list_agents_tool_entry_ref_of_running_agent_session_id(verdict.get(fields.SESSION_ID))
        if ref is None:
            self.entry_not_found(seat, f"send its {step} message", verdict.get(fields.SESSION_ID))
            return False
        refs = {seat: ref}
        message_id = uuid.uuid4().hex
        if mark_irrelevant_offered:
            text = f"{text}\n\n{MARK_IRRELEVANT_TEXT.format(message_id=message_id)}"
        text, outcome, started_at = self.send_wake_message(refs, text)
        problem, kind = outcome.error, outcome.error_kind
        if not problem:
            problem, kind = "; ".join(send_problems(outcome, refs)), SENDS_WRONG
        self.sent_texts_differ(outcome, refs, text, step)
        if problem:
            self.headless_failed(seat, f"send its {step} message", problem, kind,
                                 outcome if outcome.error else None)
        if not outcome.sends:
            return False
        sent_text = last_text_sent_to(outcome, refs, seat, text)
        # The records code's text names: a sender told to send it as written that sends another
        # text is this program's defect, which sent_texts_differ has already reported.
        # A send reported failed names none, so that their own message follows.
        named = ({} if sentences_on_wait is None or problem
                 else {ESCALATION_NAMED_RECORDS: [list(entry["record"])
                                                  for entry in sentences_on_wait]})
        return self.message_sent(seat, verdict, sent_text, step, started_at, message_id, **named)

    def message_sent(self, seat, verdict, text, step, started_at, message_id, **details):
        # The delivery check compares transcript times with the send's start: a sender may run on
        # for minutes after its SendMessage, and the record is written when it ends.
        return self.record({"event": "message_sent", "agent_seat": seat, "step": step,
                            "text": text,
                            "send_started_at": iso(started_at), "message_id": message_id,
                            "session_id": verdict.get(fields.SESSION_ID),
                            "transcript_path": verdict.get(fields.TRANSCRIPT_PATH), **details})

    # --- The account ---

    def account_change(self, verdicts, verdict_read_again):
        """verdict_read_again(seat) reads seat's verdict afresh: a session-handoff since the first
        read would otherwise lose the notice, because account_seen is logged only once."""
        try:
            account = verdicts_print.logged_in_account(self.paths.claude_json)
        except verdicts_print.ReadFailure as error:
            self.read_failure("the account check", str(error))
            return
        last = self.log.last_account()
        # A missing account, as in the middle of a switch, is not a change.
        if account is None or account == last:
            return
        self.record({"event": "account_seen", "account": account})
        if last is None:
            return
        seats = [seat for seat, verdict in verdicts.items()
                 if verdict.get(fields.SESSION_ID) and not verdict.get(fields.NOT_CHECKED)]
        text = ACCOUNT_NOTICE_TEXT.format(machine=self.machine, time=iso(self.now))
        self.record({"event": "account_notice", "old_account": last, "new_account": account,
                     "agent_seats": seats})
        refs = {}
        for seat in seats:
            ref = list_agents_tool_entry_ref_of_running_agent_session_id(
                verdicts[seat][fields.SESSION_ID])
            if ref is None:
                fresh = verdict_read_again(seat)
                if fresh.get(fields.SESSION_ID) not in (None, verdicts[seat][fields.SESSION_ID]):
                    verdicts[seat] = fresh
                    self.launched_agent_session_seen(seat, fresh)
                    ref = list_agents_tool_entry_ref_of_running_agent_session_id(
                        fresh[fields.SESSION_ID])
            if ref is None:
                self.entry_not_found(seat, "send the account-change notice",
                                     verdicts[seat][fields.SESSION_ID])
            else:
                refs[seat] = ref
        if not refs:
            return
        text, outcome, started_at = self.send_wake_message(refs, text)
        problem, kind = outcome.error, outcome.error_kind
        if not problem:
            problem = "; ".join(wrong for wrong in send_problems(outcome, refs)
                                if not wrong.startswith("no SendMessage"))
            kind = SENDS_WRONG
        self.sent_texts_differ(outcome, refs, text, ACCOUNT_NOTICE)
        if problem:
            self.headless_failed(", ".join(refs), "send the account-change notice", problem, kind,
                                 outcome if outcome.error else None)
        if outcome.error and not outcome.sends:
            return
        # The delivery check looks in the transcripts of every agent-seat the notice was for, whether
        # its send succeeded or not.
        for seat in refs:
            self.message_sent(seat, verdicts[seat], last_text_sent_to(outcome, refs, seat, text),
                              ACCOUNT_NOTICE, started_at, uuid.uuid4().hex)
            limit = verdicts[seat].get(fields.USAGE_LIMIT)
            # A notice with no successful send to the agent-seat is no wake: the limit wake itself
            # follows in this run when the limit's account was recorded before the change; a limit
            # first seen in this run or later has the new account and waits for its reset time.
            if (verdicts[seat].get(fields.RULE) == 1 and limit
                    and send_to_seat_succeeded(outcome, refs, seat)):
                self.record({"event": "limit_wake", "agent_seat": seat,
                             "record_uuid": limit["record_uuid"],
                             "why": "the account-change notice is its wake"})

    # --- Delivery ---

    def launched_agent_session_seen(self, seat, verdict):
        """Log the agent-session the handoff-supervisor launched last when no run has logged it as
        seat's latest, whether it is idle or busy, so that the delivery check can search its
        transcript after it is replaced."""
        session_id = verdict.get(fields.SESSION_ID)
        seen = self.log.of_seat(seat, LAUNCHED_AGENT_SESSION_SEEN)
        if session_id and not (seen and seen[-1]["session_id"] == session_id):
            self.record({"event": LAUNCHED_AGENT_SESSION_SEEN, "agent_seat": seat,
                         "session_id": session_id})

    def delivery_checks(self, verdicts):
        for sent in self.log.deliveries_pending():
            if seconds_between(sent["at"], self.now) < DELIVERY_CHECK_AFTER_SECONDS:
                continue
            seat = sent["agent_seat"]
            verdict = verdicts.get(seat, {})
            # A record written before the send's start was logged has only its "at", and stays
            # pending in the log until it is checked.
            send_started_at = sent.get("send_started_at", sent["at"])
            try:
                found = message_in_transcripts(self.transcripts_owned_since_send(sent),
                                               sent["text"], parse_time(send_started_at))
            except verdicts_print.ReadFailure as error:
                self.read_failure(seat, str(error))
                continue
            if found is None and verdict.get(fields.TURN_ENDED) is False:
                continue  # the turn now running, in a successor too, may yet read the message
            self.record({"event": "delivery_checked", "agent_seat": seat,
                         "message_id": sent["message_id"], "found": found is not None,
                         **({"received_at": iso(found)} if found else {})})
            if not found:
                self.failed = True
                self.owning_agent_seat_task(
                    "Idle sweep: a message it sent is missing from the agent-seat's transcript",
                    f"At {sent['at']} the idle sweep's headless sender ended its run to send {seat} "
                    f"its {sent['step'].replace('_', ' ')} message, and neither the transcript "
                    f"{sent['transcript_path']} nor that of any agent-session the idle "
                    f"sweep has since seen launched for {seat} holds it:\n\n"
                    f"{sent['text']}\n\n"
                    "Each such message is a delivery_checked event with found false in the idle "
                    f"sweep's log, {self.log.path}. Find why, such as the agent-seat having more "
                    "than one ListAgents entry, an offline Remote Control one among them, and fix "
                    "the cause; send each agent-seat its message with SendMessage if it still "
                    "needs it.\n" + OWNING_AGENT_SEAT_TASK_LAST_LINES)

    def transcripts_owned_since_send(self, sent):
        """The transcript of the agent-session the message was sent to, and that of every successor
        the handoff-supervisor launched since that a run has seen, idle or busy. Not the whole
        project folder: a helper the agent-seat started, such as a reviewer, keeps its transcript
        there too, and a message sent to it by mistake did not arrive."""
        sent_to = Path(sent["transcript_path"])
        paths = [sent_to.with_name(f"{seen['session_id']}.jsonl")
                 for seen in self.log.of_seat(sent["agent_seat"], LAUNCHED_AGENT_SESSION_SEEN)
                 if parse_time(seen["at"]) >= parse_time(sent["at"])]
        return list(dict.fromkeys([sent_to, *(path for path in paths if path.exists())]))

    # --- Read failures ---

    def read_failure(self, seat, text):
        self.read_failures_this_run.add((seat, text))
        first_seen = self.log.read_failure_first_seen(seat, text)
        if first_seen is None:
            self.record({"event": "read_failure", "agent_seat": seat, "error": text})
            return
        if (seconds_between(agent_seat_idle_sweep_invocation_started_at(first_seen), self.now)
                >= READ_FAILURE_ALERT_AFTER_SECONDS):
            # The subject holds the text alone: two readers of one broken file, such as
            # ~/.claude.json, report it in the same words.
            self.failed = True
            self.owning_agent_seat_task(
                f"Idle sweep: cannot read what it needs: {text}",
                f"Since {first_seen['at']} the idle sweep has failed, at every run, to read: "
                f"{text}\nUntil it can, the idle sweep skips {seat}. Open the file the failure names, "
                "find why it cannot be read, and fix the cause.\n"
                + OWNING_AGENT_SEAT_TASK_LAST_LINES)

    def read_failures_end(self):
        """A failure this invocation did not meet again has ended, so that one coming back later
        is dated from its return."""
        for seat, text in sorted(self.log.read_failures_open() - self.read_failures_this_run):  # pragma: no mutate, read_failure records each failure it adds to read_failures_this_run as open unless it already is, and only this method ends one, so read_failures_this_run is a subset of the open failures and ^ gives what - gives
            self.record({"event": "read_failure_ended", "agent_seat": seat, "error": text})

    # --- One idle agent-seat ---

    def handle_seat(self, seat, verdict, transcript_read_at):
        # Checked before each step that starts a headless agent-session: a judge or send earlier in
        # this invocation, for this agent-seat too, may have started the pause. During it, only the
        # steps that start none run; the others are not logged, so they run after it.
        session = verdict[fields.SESSION_ID]
        stretch = (verdict.get(fields.LAST_ACTIVITY) or {}).get("time")
        wait = self.log.open_wait(seat)
        if wait and wait["session_id"] != session:
            self.end_wait(seat, "a new agent-session")
            wait = None
        check = self.log.last_check(seat)
        check_is_new = not (check and check["session_id"] == session
                            and check["last_activity"] == stretch)
        rule, text = verdict[fields.RULE], verdict.get(fields.TEXT)
        if rule == 1:
            if self.headless_usage_limit_pause_holds():
                return
            self.checked(seat, verdict, transcript_read_at, check_is_new)
            if wait:
                self.end_wait(seat, "a usage limit")
            self.usage_limit(seat, verdict)
            return
        marked_ids = set(verdict.get(fields.IDLE_SWEEP_VERDICT_FIELD_LISTING_REMINDER_MESSAGE_IDS_THE_AGENT_SEAT_MARKED_IRRELEVANT) or [])
        marked = [message_id for message_id in wait[MESSAGE_IDS]
                  if message_id in marked_ids] if wait else []
        if marked:
            self.end_wait(seat, "it marked a reminder sent on the wait irrelevant",
                          message_ids=marked)
            wait = None
        # A tool call does not settle a promise a rule 2 message named, as rule 4 below does not.
        worked_at = verdict.get(fields.LAST_TOOL_CALL_AT)
        if (wait and PROMISE not in wait and worked_at
                and parse_time(worked_at) > parse_time(wait[NUDGE])):
            self.end_wait(seat, "it made a tool call after the nudge")
            wait = None
        messages = (sentence_groups_wait_answers_for(wait)
                    if wait and wait[PROMISE_MESSAGES] is not None else [])
        if messages:
            settling_calls = task_calls_settling_promise_messages(
                messages,
                verdict.get(
                    fields.SUCCESSFUL_TASK_TOOL_CALLS_SETTING_PREREQUISITES_OR_BLOCKED_BY) or [])
            if settling_calls is not None:
                self.end_wait(seat, "it recorded what a task waits on after the promise message",
                              sentences=[sentence for message in messages
                                         for sentence in message["sentences"]],
                              task_calls=settling_calls)
                wait = None
        if wait and TELL_USER in wait and stretch and parse_time(stretch) > parse_time(wait[TELL_USER]):
            self.end_wait(seat, "it spent tokens after the step that follows the escalation")
            wait = None
        events_task = open_pull_request_events_task(seat, self.paths.tasks_root)
        due_wake = self.pull_request_events_task_due_a_wake(seat, verdict) if wait and TELL_USER in wait else None
        if due_wake and not self.headless_usage_limit_pause_holds():
            # The user already has that wait's alert, so it has no step left to hold the wake back.
            # With no wait open, nudge sends the wake.
            self.end_wait(seat, "a new pull-request events task opened after the user was told")
            self.wake_for_pull_request_events_task(seat, verdict, stretch, due_wake)
            return
        # The task may be completed by a subagent, whose calls the main transcript lacks. Rule 2
        # sentences on the wait are logged as checked, so ending the wait would lose them: it stays
        # open, and its escalation names those still owed.
        if wait and wait[PULL_REQUEST_EVENTS_TASK_ID] and PROMISE not in wait and (
                not events_task or events_task["id"] != wait[PULL_REQUEST_EVENTS_TASK_ID]):
            self.end_wait(seat, "its pull-request events task is no longer open")
            wait = None
        promise_text, promise_on_wait = None, False
        judged_sentences = rule == 2
        sentences_checked = []
        if judged_sentences and self.headless_usage_limit_pause_holds():
            if wait:
                self.due_step(seat, verdict, wait)
            return
        if judged_sentences:
            outcome, promise, sentences_checked = self.sentences(seat, verdict, wait)
            if outcome == "paused":
                # The check is not logged, so that the next read after the reset still holds the
                # sentences the judge could not judge.
                return
            promise_text, promise_kinds, promise_records = promise or (None, None, ())
            if wait and promise_text:
                # Before the due step, so that the re-check judges these sentences too and the
                # escalation names them: a message on an open wait does not restart its 15 minutes.
                self.sentences_on_open_wait(seat, wait, promise_records)
                promise_on_wait = True
            if (outcome == "failed" or promise_on_wait) and wait:
                wait = self.log.open_wait(seat)
            fallback = verdict.get(fields.IF_EVERY_SENTENCE_BACKED)
            if outcome == "all backed" and fallback is not None:
                rule, text = fallback[fields.RULE], fallback.get(fields.TEXT)
            elif not promise_text:
                rule = None
        if not judged_sentences:
            self.checked(seat, verdict, transcript_read_at, check_is_new)
        # Nothing to do settles the open tasks a rule 3 or 5 message was about, but not a promise
        # a rule 2 message named, whatever message opened the wait it was sent on.
        if rule == 4 and wait and PROMISE not in wait:
            self.end_wait(seat, "nothing to do")
            wait = None
        step = self.due_step(seat, verdict, wait) if wait else None
        if step in (WAIT_ENDED_BY_RECHECK, WAIT_ENDED_UNTIL_THE_USER_TYPES):
            wait = None
            if promise_on_wait and step == WAIT_ENDED_BY_RECHECK:
                # The re-check judged these sentences too, and found them backed.
                promise_text = None
        if wait and promise_on_wait:
            # An escalation, this invocation's or one an invocation stopped after before logging
            # these sentences as checked, was the message of each sentence it named: the promise
            # message names only the others.
            wait = self.log.open_wait(seat)
            named = {entry["record"] for entry in wait[SENTENCES_WITH_NO_MESSAGE_EVENT]
                     if entry.get("named_by_escalation")}
            promise_records = [item for item in promise_records
                               if (item["record_uuid"], item["sentence"]) not in named]
            if promise_records:
                promise_text, promise_kinds, promise_records = self.promise_message(promise_records)
            else:
                promise_text = None
        paused = self.headless_usage_limit_pause_holds()
        # An escalation stopped at a usage limit can start the pause after the sentences were
        # judged. When it holds back their promise message, the unbacked sentences and the check
        # are not logged, so that after the reset they are judged again and the message is sent.
        # Every other sentence checked is logged, so that a second judge cannot answer
        # differently about it and add a wrong line to that message.
        if judged_sentences and paused and promise_text:
            unbacked_keys = {(item["record_uuid"], item["sentence"]) for item in promise_records}
            self.sentences_checked(seat, [item for item in sentences_checked
                                          if (item["record_uuid"], item["sentence"]) not in unbacked_keys])
        elif judged_sentences:
            self.sentences_checked(seat, sentences_checked)
            self.checked(seat, verdict, transcript_read_at, check_is_new)
        if paused:
            return
        if promise_text:
            promise_sentences = [item["sentence"] for item in promise_records]
            earliest_sentence_at = earliest_sentence_time(promise_records)
            # A promise given in answer to a message goes on the open wait, so that repeated
            # promises cannot put off its escalation.
            if not wait:
                # Logged before the send: the escalation quotes the nudge that opened the wait, so
                # a promise message that did not arrive still reaches the agent-seat. The
                # sentences go in the nudge's own event, so that no stop leaves a wait that no task
                # call can settle.
                self.start_wait(seat, verdict, stretch, promise_text, 2, promise_message={
                    "kinds": promise_kinds, "sentences": promise_sentences,
                    "earliest_sentence_at": earliest_sentence_at})
                self.send(seat, verdict, promise_text, NUDGE, mark_irrelevant_offered=True)
            else:
                records = [[item["record_uuid"], item["sentence"]] for item in promise_records]
                sent = self.send(seat, verdict, promise_text, NUDGE, mark_irrelevant_offered=True)
                if sent:
                    self.record({"event": PROMISE_MESSAGE, "agent_seat": seat, "records": records,
                                 "kinds": promise_kinds, "sentences": promise_sentences,
                                 "send_started_at": sent["send_started_at"],
                                 "earliest_sentence_at": earliest_sentence_at})
        elif not wait:
            self.nudge(seat, verdict, rule, text, stretch)

    def end_wait(self, seat, why, **details):
        self.record({"event": "wait_ended", "agent_seat": seat, "why": why, **details})

    def start_wait(self, seat, verdict, stretch, step_text, rule, events_task_id=None,
                   promise_message=None, open_task_ids_raised=(), open_tasks_listing=""):
        self.record({"event": "wait_step", "agent_seat": seat, "step": NUDGE, "rule": rule,
                     "session_id": verdict[fields.SESSION_ID], "first_idle_at": stretch,
                     "text": step_text, OPEN_TASK_IDS_RAISED: list(open_task_ids_raised),
                     **({NUDGE_OPEN_TASKS_RAISED_LISTING_SENTENCE: open_tasks_listing} if open_tasks_listing else {}),
                     **({PULL_REQUEST_EVENTS_TASK_ID: events_task_id} if events_task_id else {}),
                     **({PROMISE_MESSAGE: promise_message} if promise_message else {})})

    def sentences_on_open_wait(self, seat, wait, items):
        """Log that the open wait answers for these sentences, before they are logged as checked,
        so that no failure after that can lose them. A sentence already on the wait, which an
        invocation stopped before logging it as checked left, is not logged again."""
        on_wait = {entry["record"] for entry in wait[SENTENCES_WITH_NO_MESSAGE_EVENT]}
        new = [item for item in items if (item["record_uuid"], item["sentence"]) not in on_wait]
        if not new:
            return
        self.record({"event": RULE_2_SENTENCES_ON_WAIT, "agent_seat": seat,
                     "kinds": sorted({item["kind"] for item in new}),
                     "sentences": [item["sentence"] for item in new],
                     "records": [[item["record_uuid"], item["sentence"]] for item in new],
                     "earliest_sentence_at": earliest_sentence_time(new)})

    def sentences_unbacked_at_recheck(self, seat, verdict, wait, messages):
        """Have the judge re-check every sentence of messages, the groups the wait answers for,
        against what the agent-seat did since the earliest of them, and end the wait when it finds
        each backed. Returns None when the wait ended, else the set of sentences not found backed,
        every (message time, sentence) pair of messages when the judge or the read failed. A judge that fails leaves
        the wait open for the escalation, which a usage-limit pause the judge started holds until
        the reset, when the re-check is asked again."""
        raised = [(message["at"], sentence) for message in messages
                  for sentence in message["sentences"]]
        # From the sentence, not the nudge: an agent-seat may keep its word between the two, after
        # the turn the rule 2 judge looked at.
        since = min(parse_time(message["earliest_sentence_at"] or message["at"])
                    for message in messages)
        try:
            done = verdicts_print.transcript_tool_calls_and_assistant_texts_since(
                Path(verdict[fields.TRANSCRIPT_PATH]), since)
        except verdicts_print.ReadFailure as error:
            # As a failed judge: the escalation goes ahead, and later agent-seats are still swept.
            self.read_failure(seat, str(error))
            return set(raised)
        facts = dict(
            self.facts(seat, verdict, judged_text), step=ESCALATE, nudge_at=wait[NUDGE], since=iso(since),
            sentences=[{"index": index, "raised_at": raised_at,
                        "kind": verdicts_print.sentence_kind(sentence), "sentence": sentence}
                       for index, (raised_at, sentence) in enumerate(raised)],
            tool_calls_since=done["tool_calls"],
            text_messages_since=[dict(item, text=judged_text(item["text"]))
                                 for item in done["assistant_texts"]],
            successful_task_tool_calls_setting_prerequisites_or_blocked_by_since=[
                call for call in verdict.get(
                    fields.SUCCESSFUL_TASK_TOOL_CALLS_SETTING_PREREQUISITES_OR_BLOCKED_BY) or []
                if call["time"] and parse_time(call["time"]) > since],
            open_tasks_with_prerequisites_or_blocked_by=verdict.get(
                fields.OPEN_TASKS_WITH_PREREQUISITES_OR_BLOCKED_BY, []))
        prompt = RECHECK_JUDGE_PROMPT.format(
            seat=seat, nudge_time=parse_time(wait[NUDGE]).strftime("%Y-%m-%d %H:%MZ"),
            since=since.strftime("%Y-%m-%d %H:%MZ"),
            facts=json.dumps(facts, indent=1, ensure_ascii=False))
        outcome = run_headless(prompt, SENTENCES_ANSWER_SCHEMA, "", self.working_directory,
                               self.timeout_seconds)
        problem = outcome.error or sentence_answer_problem(outcome.answer, len(raised))
        if problem:
            self.headless_failed(seat, "re-check whether the sentences its promise messages named "
                                 "are backed", problem, outcome.error_kind or JUDGE_ANSWER_UNUSABLE,
                                 outcome)
            return set(raised)
        answers = sorted(outcome.answer["sentences"], key=lambda answer: answer["index"])
        self.record({"event": "judge_answer", "agent_seat": seat, "rule": 2, "step": ESCALATE,
                     "answers": answers})
        unbacked = {raised[answer["index"]] for answer in answers if not answer["backed"]}
        if unbacked:
            return unbacked
        self.end_wait(seat, "the judge found every sentence its promise messages named backed",
                      sentences=[sentence for _, sentence in raised],
                      judge_reasons=[answer["reason"] for answer in answers])
        return None

    def due_step(self, seat, verdict, wait):
        """The step of an open wait that is due: the escalation 15 minutes after the nudge, unless
        the re-check ends the wait or escalation_withheld ends it, then the step that follows it
        15 minutes later, which sends
        nothing and writes no user-alert; after that, none. The escalation is a send, so a headless
        usage-limit pause holds it. Returns WAIT_ENDED_BY_RECHECK when the re-check ended the
        wait, WAIT_ENDED_UNTIL_THE_USER_TYPES when escalation_withheld did, else None.

        The escalation names every sentence no message event holds, so that a sentence still owed
        is named whether or not a message for it was tried."""
        if TELL_USER in wait:
            return None
        minutes = int(seconds_between(wait["first_idle_at"] or wait[NUDGE], self.now) // 60)
        unsent = wait[SENTENCES_WITH_NO_MESSAGE_EVENT]
        if ESCALATE in wait:
            if seconds_between(wait[ESCALATE], self.now) >= WAIT_STEP_SECONDS:
                self.record({"event": "wait_step", "agent_seat": seat, "step": TELL_USER})
            return None
        if (seconds_between(wait[NUDGE], self.now) >= WAIT_STEP_SECONDS
                and not self.headless_usage_limit_pause_holds()):
            if self.escalation_withheld(seat, verdict, wait):
                # An open wait would hold back every later nudge, about a newly free task or a
                # put-off handoff too; the nudge's reminder_sent record, not the wait, keeps its
                # subjects from being raised again before the user types.
                if wait[PULL_REQUEST_EVENTS_TASK_ID]:
                    # A wake logs no reminder, so that a tool call ending its wait hands the task
                    # to the judge; a wake left unanswered must not be followed by the judge's own.
                    self.reminder_sent(seat, verdict, self.delivered_wake_naming_events_task(
                        seat, wait), [open_task_subject(wait[PULL_REQUEST_EVENTS_TASK_ID])])
                self.end_wait(seat, "its escalation waits for the user to type")
                return WAIT_ENDED_UNTIL_THE_USER_TYPES
            # None: a rule 2 message's sentences are not in the log, so no judge can answer for them.
            messages = (sentence_groups_wait_answers_for(wait)
                        if wait[PROMISE_MESSAGES] is not None else [])
            unbacked = (self.sentences_unbacked_at_recheck(seat, verdict, wait, messages)
                        if messages else set())
            if unbacked is None:
                return WAIT_ENDED_BY_RECHECK
            # A message sent on the wait, which the nudge does not quote, may name what is still
            # owed after the nudge's own reason has gone, such as a completed events task.
            owed = [sentence for message in wait[PROMISE_MESSAGES] or []
                    if not message["quoted_by_nudge"]
                    for sentence in message["sentences"] if (message["at"], sentence) in unbacked]
            if self.headless_usage_limit_pause_holds():
                return None
            open_events_task = (open_pull_request_events_task(seat, self.paths.tasks_root)
                                if wait[PULL_REQUEST_EVENTS_TASK_ID] else None)
            events_task_closed = bool(wait[PULL_REQUEST_EVENTS_TASK_ID]) and (
                not open_events_task or open_events_task["id"] != wait[PULL_REQUEST_EVENTS_TASK_ID])
            text = ESCALATION_TEXT.format(
                minutes=minutes, nudge_time=parse_time(wait[NUDGE]).strftime("%Y-%m-%d %H:%MZ"),
                quoted_nudge=quoted(wait["nudge_text"])) + (
                    EVENTS_TASK_CLOSED_ESCALATION_TEXT.format(
                        task_id=wait[PULL_REQUEST_EVENTS_TASK_ID]) if events_task_closed else "") + (UNSENT_SENTENCES_ESCALATION_TEXT.format(
                        quoted_text=quoted("\n".join(sentence for entry in unsent
                                                      for sentence in entry["sentences"])))
                        if unsent else "") + (SENT_PROMISE_MESSAGES_ESCALATION_TEXT.format(
                            quoted_text=quoted("\n".join(owed))) if owed else "")
            self.record({"event": "wait_step", "agent_seat": seat, "step": ESCALATE, "text": text})
            # A send reported failed leaves a rule 2 message due in this step to be sent: one
            # stopped at a usage limit holds it back until the reset.
            sent = self.send(seat, verdict, text, ESCALATE, unsent, mark_irrelevant_offered=True)
            # The escalation quotes the nudge, listing included, so it reminds of every listed task
            # when the nudge did not arrive or its sender dropped the listing. A wait opened before
            # nudges logged their listing finds the entries in the nudge's stored text.
            self.open_tasks_reminder_sent(
                seat, verdict, sent,
                wait[NUDGE_OPEN_TASKS_RAISED_LISTING_SENTENCE] or wait["nudge_text"],
                wait[OPEN_TASK_IDS_RAISED])
        return None

    def nudge(self, seat, verdict, rule, text, stretch):
        """The message for an agent-seat with no open wait. An events task's wake comes first,
        whichever rule the verdict picked, since the user was told this wake happens: under rule 3,
        a handoff nudge that did not arrive does not count as reminded, so the rule would send the
        handoff text again in its place."""
        events_task = self.pull_request_events_task_due_a_wake(seat, verdict)
        if events_task:
            self.wake_for_pull_request_events_task(seat, verdict, stretch, events_task)
        elif rule == 3:
            subject = f"handoff put off: {text}"
            if subject in self.reminded_subjects(seat, verdict):
                if (verdict.get(fields.OPEN_TASKS_NOTHING_HOLDS)
                        or open_pull_request_events_task(seat, self.paths.tasks_root)):
                    self.judge_idle_seat(
                        seat, {**verdict, fields.HANDOFF_DEFERRED_MARKER: None}, stretch)
                return
            self.start_wait(seat, verdict, stretch, text, 3)
            self.reminder_sent(seat, verdict, self.send(seat, verdict, text, NUDGE), [subject])
        elif rule == 5:
            self.judge_idle_seat(seat, verdict, stretch)

    def pull_request_events_task_due_a_wake(self, seat, verdict):
        """The open events task no agent-session of the agent-seat was woken for, or None. When
        nothing runs, the verdict lists the open tasks nothing holds, prerequisites included, and
        the task must be among them; while something runs the verdict asks GitHub nothing, so only
        the task's blockers are checked. Running work whose description opening names the task
        holds it too, whether or not anything else runs."""
        task = open_pull_request_events_task(seat, self.paths.tasks_root)
        if (not task or self.woken_for_pull_request_events_task(seat, task)
                or task["id"] in tasks_named_by_running_work(verdict)):
            return None
        free = verdict.get(fields.OPEN_TASKS_NOTHING_HOLDS)
        if free is not None and task["id"] not in {entry["id"] for entry in free}:
            return None
        return task

    def woken_for_pull_request_events_task(self, seat, task):
        """Whether any agent-session of the agent-seat was woken for this task: one wake per task,
        as the judge reminds once per subject; the wait's escalation follows that wake unless
        escalation_withheld withholds it. A wake
        with no send, or that the delivery check did not find, woke no one."""
        not_found = self.delivery_not_found(seat)
        return any(event.get(PULL_REQUEST_EVENTS_TASK_ID) == task["id"] and event["send"]
                   and event.get("message_id") not in not_found
                   for event in self.log.of_seat(seat, "judge_answer"))

    def wake_for_pull_request_events_task(self, seat, verdict, stretch, task):
        text = PULL_REQUEST_EVENTS_WAKE_TEXT.format(task_id=task["id"])
        self.start_wait(seat, verdict, stretch, text, 5, events_task_id=task["id"])
        sent = self.send(seat, verdict, text, NUDGE)
        self.record({"event": "judge_answer", "agent_seat": seat, "rule": 5,
                     "session_id": verdict[fields.SESSION_ID], "last_activity": stretch,
                     "send": bool(sent), "reason": "an open pull-request events task, decided by code",
                     "failed": False, RUNNING_WORK_ASKED_ABOUT: [],
                     PULL_REQUEST_EVENTS_TASK_ID: task["id"],
                     **({"message_id": sent["message_id"]} if sent else {})})

    def reminded_subjects(self, seat, verdict):
        last_held_at = {}
        holds = [(call["time"], call["task"]) for call in verdict.get(
            fields.SUCCESSFUL_TASK_TOOL_CALLS_SETTING_PREREQUISITES_OR_BLOCKED_BY) or []]
        holds += [(call["time"], task) for call in verdict.get(
            fields.IDLE_SWEEP_VERDICT_FIELD_LISTING_SUCCESSFUL_TASK_UPDATE_TOOL_CALLS_SETTING_ADD_BLOCKS_WITH_BLOCKED_TASKS) or []
            for task in call["blocked_tasks"]]
        for time, task in holds:
            moment = parse_time(time)
            if moment:
                subject = open_task_subject(task)
                last_held_at[subject] = max(moment, last_held_at.get(subject, moment))
        return self.log.reminded_subjects(seat, verdict[fields.SESSION_ID],
                                          verdict.get(fields.LAST_USER_TYPED_AT), last_held_at)

    def escalation_withheld(self, seat, verdict, wait):
        """Whether the wait's escalation, now due, waits for the user to type in the agent-session:
        a wait no rule 2 message was sent on, not yet escalated, whose nudge reached the
        agent-seat, while the user has not typed between the nudge's arrival and the escalation's
        due time. Such a wait ends with no escalation, and a later nudge may raise its subjects
        once the user has typed. A nudge whose send was not made, or that the delivery check did
        not find, is not withheld, since the escalation is then its only delivery; nor is an events
        task's wake whose last text, the one the delivery check looks for, leaves the task out,
        since a sender may rewrite the text.

        Only the last typing is known, so typing both before the due time and after it, before a
        late sweep, counts as typing after it: the wait ends unescalated, and the user's typing
        makes its subjects free for a fresh nudge."""
        if PROMISE in wait or ESCALATE in wait:
            return False
        if wait[PULL_REQUEST_EVENTS_TASK_ID]:
            delivered = self.delivered_wake_naming_events_task(seat, wait)
            if not delivered:
                return False
            arrived = self.arrival(delivered)
        else:
            not_found = self.delivery_not_found(seat)
            arrivals = [self.arrival(event) for event in self.log.of_seat(seat, "message_sent")
                        if event["message_id"] in wait[MESSAGE_IDS]
                        and event["message_id"] not in not_found]
            if not arrivals:
                return False
            arrived = min(arrivals)
        typed = verdict.get(fields.LAST_USER_TYPED_AT)
        due = parse_time(wait[NUDGE]) + timedelta(seconds=WAIT_STEP_SECONDS)
        return not typed or not arrived < parse_time(typed) <= due

    def delivery_not_found(self, seat):
        return {event["message_id"] for event in self.log.of_seat(seat, "delivery_checked")
                if not event["found"]}

    def arrival(self, sent):
        """When the message_sent event's last text reached the agent-seat: the time the delivery
        check found it, or, before that check, the time the send was logged, as
        reminded_subjects has it."""
        received = next((event["received_at"] for event in self.log.of_seat(
            sent["agent_seat"], "delivery_checked")
            if event["message_id"] == sent["message_id"] and event.get("received_at")), None)
        return parse_time(received or sent["at"])

    def delivered_wake_naming_events_task(self, seat, wait):
        """The message_sent event of a message sent on the wait, not reported undelivered, whose
        last text names the wait's events task as the wake's text does, or None. Only the last
        text is matched, because the delivery check looks for that text alone, and runs of
        whitespace count as one space, as that check has it."""
        not_found = self.delivery_not_found(seat)
        named = re.compile(rf"(?<![\w#-])Task {re.escape(wait[PULL_REQUEST_EVENTS_TASK_ID])} on "
                           "your task list")
        return next((event for event in self.log.of_seat(seat, "message_sent")
                     if event["message_id"] in wait[MESSAGE_IDS]
                     and event["message_id"] not in not_found
                     and named.search(" ".join(event["text"].split()))), None)

    def open_tasks_reminder_sent(self, seat, verdict, sent, listed_in, task_ids):
        """Count as reminded of each task whose listing entry, as listed_in holds it, is in the text
        the delivery check looks for, compared as that check compares. Only the entries are
        compared, not the rest of the text: a sender that rewords the judge's words, or drops the
        closing sentence, still counts for every entry it keeps, and one that drops or changes an
        entry loses the credit for that task alone, so a later rule 5 message may name it again.
        Not handled: a subject that holds another task's whole entry, `#<id> "<subject>"`, also
        counts that other task as reminded when only this one is sent."""
        if not sent:
            return
        sent_text = " ".join(sent["text"].split())
        entries = open_tasks_listing_entries(listed_in, task_ids)
        self.reminder_sent(seat, verdict, sent,
                           [open_task_subject(task_id) for task_id in task_ids
                            if task_id in entries and " ".join(entries[task_id].split()) in sent_text])

    def reminder_sent(self, seat, verdict, sent, subjects):
        if sent and subjects:
            self.record({"event": REMINDER_SENT, "agent_seat": seat,
                         "session_id": verdict[fields.SESSION_ID], "subjects": subjects,
                         "message_id": sent["message_id"],
                         "send_started_at": sent["send_started_at"]})

    def facts(self, seat, verdict, cut_text=lambda text: text[-JUDGED_TEXT_CHARACTERS:]):
        """The facts a judge is handed. By default the last message is cut to its end, where an
        agent-seat says what it waits for, as the rule 5 judge is handed it; the rule 2 judges pass
        judged_text, since an announced thing may be told at the start."""
        running = verdict.get(fields.RUNNING) or {}
        def with_minutes(items):
            own = fields.SUBAGENT_OWN_RUNNING_BACKGROUND_COMMANDS
            running_own = fields.RUNNING_SUBAGENT_OWN_RUNNING_BACKGROUND_COMMAND_DESCRIPTIONS
            return [{**{key: value for key, value in item.items() if key != running_own},
                     "minutes_running": int(seconds_between(item["started"], self.now) // 60)
                     if item.get("started") else None,
                     **({own: with_minutes(item[own])} if own in item else {})} for item in items]
        last_message = dict(verdict.get(fields.LAST_TURN_ENDING_MESSAGE) or {})
        if last_message.get("text"):
            last_message["text"] = cut_text(last_message["text"])
        return {"agent_seat": seat, "tmux_session": seat, "now": iso(self.now),
                "last_token_spent_at": (verdict.get(fields.LAST_ACTIVITY) or {}).get("time"),
                "last_turn_ending_message": last_message or None,
                "open_tasks_nothing_holds": verdict.get(fields.OPEN_TASKS_NOTHING_HOLDS),
                "handoff_deferral_marker_file": verdict.get(fields.HANDOFF_DEFERRED_MARKER),
                "approval_walk_items_waiting_on_the_user":
                    verdict.get(fields.APPROVAL_WALK_ITEMS_WAITING_ON_THE_USER),
                "running_subagents": with_minutes(running.get("subagents", [])),
                "running_background_commands": with_minutes(running.get("background_commands", [])),
                "running_workflows": with_minutes(running.get("workflows", []))}

    def running_work_to_ask_about(self, facts, asked_about):
        """The facts less the running work not to ask the agent-seat about: each background
        command whose own timeout has not yet ended it, since it ends by itself; each command,
        subagent and workflow a rule 5 message has already asked about, since the sweep asks once
        about each; and each stopped subagent left with no other command."""
        own = fields.SUBAGENT_OWN_RUNNING_BACKGROUND_COMMANDS
        ends_at = fields.BACKGROUND_COMMAND_TIMEOUT_ENDS_AT

        def to_ask_about(commands):
            return [command for command in commands if command["id"] not in asked_about
                    and not (command.get(ends_at) and parse_time(command[ends_at]) > self.now)]
        subagents = []
        for entry in facts["running_subagents"]:
            if own in entry:
                entry = {**entry, own: to_ask_about(entry[own])}
                if not entry[own]:
                    continue
            elif entry["id"] in asked_about:
                continue
            subagents.append(entry)
        return {**facts, "running_subagents": subagents,
                "running_background_commands": to_ask_about(facts["running_background_commands"]),
                "running_workflows": [workflow for workflow in facts["running_workflows"]
                                      if workflow["id"] not in asked_about]}

    def judge_idle_seat(self, seat, verdict, stretch):
        answer = self.log.last_judge_answer(seat)
        if (answer and answer["session_id"] == verdict[fields.SESSION_ID]
                and answer["last_activity"] == stretch
                and seconds_between(agent_seat_idle_sweep_invocation_started_at(answer), self.now)
                < JUDGE_ASK_AGAIN_SECONDS):
            return
        all_facts = self.facts(seat, verdict)
        facts = dict(self.running_work_to_ask_about(all_facts, self.log.running_work_asked_about(seat)),
                     step=NUDGE)
        running_keys = ("running_subagents", "running_background_commands", "running_workflows")
        if any(all_facts[key] for key in running_keys) and not any(facts[key] for key in running_keys):
            return
        reminded = self.reminded_subjects(seat, verdict)
        open_tasks = all_facts["open_tasks_nothing_holds"] or []
        facts["open_tasks_nothing_holds"] = [task for task in open_tasks
                                             if open_task_subject(task["id"]) not in reminded]
        if open_tasks and not facts["open_tasks_nothing_holds"] and not any(
                facts[key] for key in running_keys):
            return
        idle_minutes = int(seconds_between(stretch, self.now) // 60) if stretch else None
        prompt = IDLE_JUDGE_PROMPT.format(seat=seat, idle_minutes=idle_minutes,
                                          facts=json.dumps(facts, indent=1, ensure_ascii=False))
        outcome = run_headless(prompt, IDLE_JUDGE_ANSWER_SCHEMA, "", self.working_directory,
                               self.timeout_seconds)
        problem = outcome.error or idle_judge_answer_problem(
            outcome.answer, [task["id"] for task in facts["open_tasks_nothing_holds"] or []])
        answer = outcome.answer or {}
        send = not problem and answer["send"]
        sent = False
        if send:
            raised = [task for task in facts["open_tasks_nothing_holds"]
                      if task["id"] in answer[OPEN_TASK_IDS_RAISED]]
            listing = open_tasks_raised_listing(raised)
            message = answer["message"] + listing
            if running_work_named_in(facts, answer["message"]):
                message = f"{message}\n\n{RUNNING_WORK_TRACKED_AUTOMATICALLY_TEXT}"
            self.start_wait(seat, verdict, stretch, message, 5,
                            open_task_ids_raised=[task["id"] for task in raised],
                            open_tasks_listing=listing)
            sent = self.send(seat, verdict, message, NUDGE, mark_irrelevant_offered=True)
            self.open_tasks_reminder_sent(seat, verdict, sent, listing,
                                          [task["id"] for task in raised])
        # Work counts as asked about only by the text the delivery check looks for, which a sender
        # can have reworded: work it leaves out, and work no send was made for, is handed to the
        # judge again at a later sweep.
        self.record({"event": "judge_answer", "agent_seat": seat, "rule": 5,
                     "session_id": verdict[fields.SESSION_ID], "last_activity": stretch,
                     "send": send, "reason": answer.get("reason"), "failed": bool(problem),
                     RUNNING_WORK_ASKED_ABOUT: running_work_named_in(facts, sent["text"])
                     if sent else [], **({"message_id": sent["message_id"]} if sent else {}),
                     # An offered task left out comes back to the judge at the next sweep, which can
                     # wake the agent-seat again with no typing: this shows which.
                     **({OPEN_TASK_IDS_OFFERED_NOT_RAISED: [
                         task["id"] for task in facts["open_tasks_nothing_holds"]
                         if task["id"] not in answer[OPEN_TASK_IDS_RAISED]]} if send else {})})
        if problem:
            self.headless_failed(seat, "judge whether it could act now", problem,
                                 outcome.error_kind or JUDGE_ANSWER_UNUSABLE, outcome)

    def checked(self, seat, verdict, transcript_read_at, check_is_new):
        """Log the check, which moves where the next read of the agent-seat's transcript starts."""
        if check_is_new:
            self.record({"event": "checked", "agent_seat": seat, "session_id": verdict[fields.SESSION_ID],
                         "transcript_read_at": iso(transcript_read_at),
                         "last_activity": (verdict.get(fields.LAST_ACTIVITY) or {}).get("time"),
                         "rule": verdict[fields.RULE], "decision": verdict.get(fields.DECISION)})

    def sentences(self, seat, verdict, wait):
        """Rule 2: judge what code could not settle, and word one message naming every unbacked
        sentence. Returns ("unbacked", (the message, the sorted kinds of the sentences it names,
        their records), the sentences checked), ("failed", None, []), ("paused", None, []) or
        ("all backed", None, the sentences checked). The caller logs the sentences checked, except,
        when a pause a later launch starts holds back the promise message, the unbacked ones, which
        are judged again after the reset; a judge stopped by the pause logs none. A failed judge logs
        the sentences it was to judge, and puts them on the open wait, if one is, for its re-check;
        the sentences code settled unbacked still get their message, so the outcome is "failed" only
        when there are none."""
        checked = self.log.checked_sentences(seat)
        new_by_code_reading = fields.verdict_sentences_grouped_by_code_reading(
            item for item in verdict.get(fields.SENTENCES, [])
            if (item["record_uuid"], item["sentence"]) not in checked)
        judged = new_by_code_reading.get(fields.JUDGE, [])
        unbacked = new_by_code_reading.get(fields.UNBACKED, [])
        new = judged + unbacked
        if not new:
            return "all backed", None, []
        backed = {}
        if judged:
            facts = dict(self.facts(seat, verdict, judged_text),
                         sentences=[{"index": index, "time": item["time"], "kind": item["kind"],
                                     "sentence": item["sentence"]}
                                    for index, item in enumerate(judged)],
                         tool_calls_since_start_of_earliest_turn_with_sentence_to_judge=verdict.get(
                             fields.TOOL_CALLS_SINCE_START_OF_EARLIEST_TURN_WITH_SENTENCE_TO_JUDGE, []),
                         assistant_text_messages_since_start_of_earliest_turn_with_sentence_to_judge=[
                             dict(item, text=judged_text(item["text"]))
                             for item in verdict.get(
                                 fields.ASSISTANT_TEXT_MESSAGES_SINCE_START_OF_EARLIEST_TURN_WITH_SENTENCE_TO_JUDGE,
                                 [])],
                         open_tasks_with_prerequisites_or_blocked_by=verdict.get(
                             fields.OPEN_TASKS_WITH_PREREQUISITES_OR_BLOCKED_BY, []))
            prompt = SENTENCES_JUDGE_PROMPT.format(
                seat=seat, facts=json.dumps(facts, indent=1, ensure_ascii=False))
            outcome = run_headless(prompt, SENTENCES_ANSWER_SCHEMA, "", self.working_directory,
                                   self.timeout_seconds)
            problem = outcome.error or sentence_answer_problem(outcome.answer, len(judged))
            if problem and self.headless_failed(seat, "judge whether its promises are backed",
                                                problem, outcome.error_kind or JUDGE_ANSWER_UNUSABLE,
                                                outcome):
                return "paused", None, []
            if problem:
                if wait:
                    self.sentences_on_open_wait(seat, wait, judged)
                self.sentences_checked(seat, judged)
                if not unbacked:
                    return "failed", None, []
                return "unbacked", self.promise_message(unbacked), unbacked
            for answer in outcome.answer["sentences"]:
                backed[answer["index"]] = answer["backed"]
            self.record({"event": "judge_answer", "agent_seat": seat, "rule": 2,
                         "answers": outcome.answer["sentences"]})
        unbacked += [item for index, item in enumerate(judged) if not backed[index]]
        if not unbacked:
            return "all backed", None, new
        return "unbacked", self.promise_message(unbacked), new

    def promise_message(self, items):
        """One rule 2 message naming every one of items: (its text, the sorted kinds of the
        sentences it names, items)."""
        return ("\n".join(UNBACKED_SENTENCE_LINES[item["kind"]].format(
            sentence=item["sentence"],
            minutes=int(seconds_between(item["time"], self.now) // 60) if item["time"] else "some")
            for item in items), sorted({item["kind"] for item in items}), items)

    def sentences_checked(self, seat, items):
        for item in items:
            self.record({"event": "sentence_checked", "agent_seat": seat,
                         "record_uuid": item["record_uuid"], "sentence": item["sentence"]})

    def usage_limit(self, seat, verdict):
        limit = verdict[fields.USAGE_LIMIT]
        record_uuid, account_now = limit["record_uuid"], limit["account_now_logged_in"]
        account, seen = self.log.limit_account(seat, record_uuid)
        if not seen or (account is None and account_now):
            self.record({"event": "limit_seen", "agent_seat": seat, "record_uuid": record_uuid,
                         "account": account_now})
            account = account or account_now
        if record_uuid in self.log.limit_wakes(seat):
            return
        if limit["reset_time_passed"]:
            why = LIMIT_ENDED_BY_RESET
        elif account and account_now and account_now != account:
            why = LIMIT_ENDED_BY_ACCOUNT.format(machine=self.machine)
        else:
            return
        text = LIMIT_WAKE_TEXT.format(why=why)
        self.record({"event": "limit_wake", "agent_seat": seat, "record_uuid": record_uuid,
                     "why": why})
        self.send(seat, verdict, text, LIMIT_WAKE)


def sentence_answer_problem(answer, count):
    items = answer.get("sentences") if isinstance(answer, dict) else None
    if not (isinstance(items, list) and all(
            isinstance(item, dict) and type(item.get("index")) is int
            and isinstance(item.get("backed"), bool) and isinstance(item.get("reason"), str)
            for item in items) and sorted(item["index"] for item in items) == list(range(count))):
        return f"the judge's answer does not give backed true or false and a reason once for each " \
               f"of {count} sentences: {json.dumps(answer)[:500]}"
    return None


def tasks_named_by_running_work(verdict):
    """The task ids the description openings of the verdict's running work name: each running
    background command, each subagent still running and the commands it launched that still run,
    and the commands a stopped subagent launched that still run, but not that stopped subagent's
    own description, since nothing of it runs but those commands. The work holds them."""
    own = fields.SUBAGENT_OWN_RUNNING_BACKGROUND_COMMANDS
    running_own = fields.RUNNING_SUBAGENT_OWN_RUNNING_BACKGROUND_COMMAND_DESCRIPTIONS
    running = verdict.get(fields.RUNNING) or {}
    subagents = running.get("subagents", [])
    descriptions = [entry.get(fields.BACKGROUND_COMMAND_DESCRIPTION)
                    for entry in running.get("background_commands", [])]
    descriptions += [entry.get(fields.SUBAGENT_DESCRIPTION) for entry in subagents if own not in entry]
    descriptions += [description for entry in subagents for description in entry.get(running_own, [])]
    descriptions += [command.get(fields.BACKGROUND_COMMAND_DESCRIPTION)
                     for entry in subagents for command in entry.get(own, [])]
    return {task for description in descriptions for task in (
        description_opening.claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse(
            description) or ([], []))[0]}


def running_work_named_in(facts, message):
    """The ids of the running work handed to the judge that its message names: the prompt asks it
    to name each by id, and one it left out is asked about at the next rule 5 nudge instead of
    never."""
    own = fields.SUBAGENT_OWN_RUNNING_BACKGROUND_COMMANDS
    ids = [command["id"] for entry in facts["running_subagents"] for command in entry.get(own, [])]
    ids += [entry["id"] for entry in facts["running_subagents"] if own not in entry]
    ids += [entry["id"] for key in ("running_background_commands", "running_workflows")
            for entry in facts[key]]
    return sorted(work_id for work_id in set(ids) if work_id in message)


def open_task_subject(task_id):
    return f"open task: {task_id}"


def open_task_listing_entry(task):
    """A task's entry in the listing. Its subject goes on one line, since the escalation's quote of
    the nudge marks the start of each line, which would split the entry."""
    return f'#{task["id"]} "{" ".join((task.get("subject") or "").split())}"'


def open_tasks_raised_listing(tasks):
    """The sentence code adds to a rule 5 message naming every open task the judge raised, or ""."""
    if not tasks:
        return ""
    return (OPEN_TASKS_LISTING_OPENING + "; ".join(open_task_listing_entry(task) for task in tasks)
            + ".")


def open_tasks_listing_entries(text, task_ids):
    """Each listed task's entry as text holds it, by task id: the listing is found by its opening
    and its first task's entry, each entry runs to the next task's, and the last to its closing
    quote and full stop. An entry text does not hold is left out. Not handled: a subject that
    holds the listing's delimiters, the next task's entry opening or a quote and full stop, cuts
    its entry short, so a send that drops the rest of that subject still counts it as reminded;
    and the first listing in text is taken, so when the judge's prose quotes an earlier listing
    for the same task, that one is read in place of the listing code appended."""
    if not task_ids:
        return {}
    start = text.find(f'{OPEN_TASKS_LISTING_OPENING}#{task_ids[0]} "')
    if start < 0:
        return {}
    position = start + len(OPEN_TASKS_LISTING_OPENING)
    entries = {}
    for index, task_id in enumerate(task_ids):
        if index + 1 < len(task_ids):
            end = text.find(f'"; #{task_ids[index + 1]} "', position)
            if end < 0:
                break
            entries[task_id] = text[position:end + 1]
            position = end + 3
        else:
            end = text.find('".', position)
            if end >= 0:
                entries[task_id] = text[position:end + 1]
    return entries


def idle_judge_answer_problem(answer, open_task_ids):
    if not isinstance(answer.get("send"), bool) or not isinstance(answer.get("message"), str) or (
            answer["send"] and not answer["message"].strip()):
        return f"the judge's answer does not give send true or false, with a message when true: " \
               f"{json.dumps(answer)[:500]}"
    raised = answer.get(OPEN_TASK_IDS_RAISED)
    if not isinstance(raised, list) or any(task_id not in open_task_ids for task_id in raised):
        return f"the judge's answer does not list, in {OPEN_TASK_IDS_RAISED}, only ids of the " \
               f"open tasks it was given, {open_task_ids}: {json.dumps(answer)[:500]}"
    return None


def message_received(record):
    """Whether the record is one by which the agent-seat's model received a message: a user turn,
    or a message queued into a running turn. Claude Code's queue-operation record is written when
    a message is queued, before the model has it, and the message is lost if the agent-session
    ends first."""
    attachment = record.get("attachment")
    return record.get("type") == "user" or (
        record.get("type") == "attachment" and isinstance(attachment, dict)
        and attachment.get("type") == "queued_command")


def message_in_transcript(path, text, sent_at):
    """The time of the first record by which the agent-seat received a message, written at or after
    the send, that holds the text, compared with all runs of whitespace made one space; or None."""
    needle = " ".join(text.split())
    for record in verdicts_print.transcript_records(path):
        if not message_received(record):
            continue
        moment = parse_time(record.get("timestamp"))
        if moment is None or (sent_at - moment).total_seconds() > DELIVERY_CLOCK_SLACK_SECONDS:
            continue
        if any(needle in " ".join(value.split()) for value in strings_in(record)):
            return moment
    return None


def message_in_transcripts(paths, text, sent_at):
    """message_in_transcript over each path, the first found. A transcript that cannot be read raises
    only when no other holds the text."""
    failure = None
    for path in paths:
        try:
            moment = message_in_transcript(path, text, sent_at)
        except verdicts_print.ReadFailure as error:
            failure = failure or error
            continue
        if moment is not None:
            return moment
    if failure:
        raise failure
    return None


def strings_in(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings_in(item)


# --- The program ---

def sweep(arguments, now):
    paths = verdicts_print.Paths(arguments)
    log = SweepLog(Path(arguments.log_file).expanduser())
    machine = arguments.machine_name or socket.gethostname()
    run = Sweep(log, now, paths, Path(arguments.state_directory).expanduser(),
                arguments.headless_timeout_seconds, machine)
    seats = verdicts_print.agent_seats(paths.handoff_directory)
    answers_file = (Path(arguments.state_directory).expanduser()
                    / TASK_PREREQUISITE_GITHUB_CONDITION_ANSWERS_CACHE_FILE_NAME)
    due_task_hook = verdicts_print.due_task_hook
    checker = due_task_hook.GitHubConditionChecker(
        due_task_hook.read_state(answers_file)["checks"], now.timestamp())
    parser = verdicts_print.walk_finder.markdown_parser()
    verdicts, read_times = {}, {}

    def limit_records_to_skip(seat):
        return {record_uuid for record_uuid, woken_at in log.limit_wakes(seat).items()
                if seconds_between(woken_at, now) >= LIMIT_WAKE_GRACE_SECONDS}

    for seat in seats:
        check = log.last_check(seat)
        skipped = limit_records_to_skip(seat)
        # Sentences only from the turns that ended since the last check of the same agent-session;
        # a new agent-session is read again with its last turn-ending message only. Since the read,
        # not the record: judge calls for other agent-seats run between the two, and a turn that
        # ends then must be read next time.
        since = parse_time(check["transcript_read_at"]) if check else None
        read_times[seat] = run.current()
        verdict = verdicts_print.verdict_for_seat(seat, paths, now, since, checker, parser, skipped)
        budget_skips = list(verdict.get(fields.GITHUB_CONDITIONS_SKIPPED_FOR_BUDGET, []))
        if since and verdict.get(fields.SESSION_ID) not in (None, check["session_id"]):
            verdict = verdicts_print.verdict_for_seat(seat, paths, now, None, checker, parser,
                                                      skipped)
            # The reread decides the wake, but the first read's skips happened too.
            budget_skips += [condition for condition
                             in verdict.get(fields.GITHUB_CONDITIONS_SKIPPED_FOR_BUDGET, [])
                             if condition not in budget_skips]
        verdicts[seat] = verdict
        run.launched_agent_session_seen(seat, verdict)
        if budget_skips:
            run.record({"event": fields.GITHUB_CONDITIONS_SKIPPED_FOR_BUDGET, "agent_seat": seat,
                        "conditions": budget_skips})
    run.account_change(verdicts, lambda seat: verdicts_print.verdict_for_seat(
        seat, paths, now, None, checker, parser, limit_records_to_skip(seat)))
    if checker.changed:
        # A failed answer is not kept, since the checker would replay it, and the agent-seat's read
        # failure with it, at every invocation in the recheck interval.
        due_task_hook.write_state_atomically(answers_file, {"checks": {
            key: answer for key, answer in checker.checks.items() if "gh_failure" not in answer}})
    run.delivery_checks(verdicts)
    for seat, verdict in verdicts.items():
        for error in verdict.get(fields.ERRORS, []):
            run.read_failure(seat, error)
        if verdict.get(fields.ERRORS) or not verdict.get(fields.IDLE) or verdict.get(fields.RULE) is None:
            continue
        run.handle_seat(seat, verdict, read_times[seat])
    run.read_failures_end()
    return 1 if run.failed else 0


def run_failure_report(state_directory, tasks_root, error_text):
    """A task on OWNING_AGENT_SEAT's task list for a failure of a whole invocation, which may be
    the log itself; when the task cannot be written, one user-alert for each distinct failure,
    recorded in the state directory."""
    try:
        owning_agent_seat_task_opened_unless_open(
            tasks_root, f"Idle sweep: an invocation failed: {error_text}",
            f"The idle sweep, {PROGRAM_PATH_IN_REPOSITORY}, failed: {error_text}\nThe traceback is "
            "in the cron output log ~/.claude/agent-seat-idle-sweep-headless-judge-wake-messages-"
            "send-and-user-alerts-write.log on ned-box; until the cause is fixed, no idle agent-seat "
            "is woken. Find the cause and fix it.\n" + OWNING_AGENT_SEAT_TASK_LAST_LINES)
        return
    except OSError as error:
        task_error = f"{type(error).__name__}: {error}"
    alerted_file = state_directory / RUN_FAILURES_ALERTED_FILE_NAME
    alerted = alerted_file.read_text(encoding="utf-8").splitlines() if alerted_file.exists() else []
    if error_text in alerted:
        return
    user_alerts.user_alert_write_to_pending(
        "The idle sweep failed", f"The idle sweep, {Path(__file__).name}, failed: {error_text}. "
        f"It could not give {OWNING_AGENT_SEAT} a task about it: {task_error}",
        "An agent on ned-box can read the traceback in the cron output log "
        "~/.claude/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.log "
        "and fix the cause; until then no idle agent-seat is woken.")
    with alerted_file.open("a", encoding="utf-8") as stream:
        stream.write(error_text + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--now", default=None, help="ISO time to act at, for tests")
    parser.add_argument("--log-file", default=str(LOG_FILE))
    parser.add_argument("--state-directory", default=str(STATE_DIRECTORY))
    parser.add_argument("--headless-timeout-seconds", type=float, default=HEADLESS_TIMEOUT_SECONDS)
    parser.add_argument("--machine-name", default=None, help="the machine named in messages")
    parser.add_argument("--handoff-directory", default="~/.claude/handoffs")
    parser.add_argument("--agents-root", default="~/agents")
    parser.add_argument("--projects-root", default="~/.claude/projects")
    parser.add_argument("--tasks-root", default="~/.claude/tasks")
    parser.add_argument("--claude-json", default="~/.claude.json")
    parser.add_argument("--due-task-raise-state-directory",
                        default=str(Path("~") / verdicts_print.due_task_hook.STATE_DIRECTORY_UNDER_HOME))
    arguments = parser.parse_args(argv)
    now = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
    if now is None:
        parser.error("--now is not an ISO time")
    state_directory = Path(arguments.state_directory).expanduser()
    state_directory.mkdir(parents=True, exist_ok=True)
    with (state_directory / "run.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"{iso(now)} an earlier invocation is still running; this one does nothing",
                  flush=True)
            return 0
        try:
            return sweep(arguments, now)
        except Exception as error:
            run_failure_report(state_directory, Path(arguments.tasks_root).expanduser(),
                               f"{type(error).__name__}: {error}")
            raise


if __name__ == "__main__":
    sys.exit(main())
