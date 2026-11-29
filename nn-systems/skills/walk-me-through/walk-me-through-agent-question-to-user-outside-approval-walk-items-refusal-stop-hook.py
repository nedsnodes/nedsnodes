#!/usr/bin/env python3
"""Stop hook: while an approval-walk is open, block the agent's stop when its
reply asks the user something outside the walk's items, so that the question
becomes an interruption item and his letter always answers the one item
waiting; and block it when the agent's message ends with a walk item's
closing line but its checkout holds no open or paused walk, as NO WALK IN THE
CHECKOUT says.

Wired as a Stop hook in .claude/settings.json, beside the current-item Stop
hook, walk-me-through-agent-reply-to-user-not-ending-with-waiting-item-closing-line-refusal-stop-hook.py,
whose turn and transcript readers this hook loads, and the approval-walk
finder, walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py,
which finds the open walk, its waiting items and its walk-document's items. It
also loads the answer hook,
walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py,
for the closing line's answer letters, ANSWER_LETTERS_TEXT, and for its
closing_line, which builds the closing lines the refusal gives; and,
when it refuses, the walk check program,
walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py, for
the category and waits-on tags the refusal's step 1 names, which that
program's close step reads to choose when the new item is shown.

EVERY TURN is checked, whoever started it: the user, another agent-seat, a
background-task notice, a scheduled prompt. THE REPLY is the text of every
assistant message since the turn's start, a prompt the user typed into the
turn included, plus the Stop payload's `last_assistant_message` unless it
equals the transcript's last assistant text, because Claude Code can start
the Stop hook before it has written the final message to the transcript.

THE TEXT CHECKED is the reply, line by line, without:
- every item of the walk-document the reply shows: an item is shown when a
  reply line matches the heading of its unit, the item's own opening, as the
  approval-walk finder reads openings, or `Item N of M: <the point>` or
  `Item N of M` alone naming that item, whatever M it gives; and then every
  reply line matching its unit's heading or a line of the item is left out,
  and, when a reply line matches the unit's heading, one matching a line
  between that heading and the unit's first item or first Withdrawn
  heading, a `#new` or `#new_if_d` line there included as shown below.
  The item's lines are those the approval-walk finder's line-range helper
  gives it, which leave out a Withdrawn version's lines, up to its answer
  line; an item without an opening under a heading shared by several items
  holds the whole unit, every answer line included, since its lines cannot
  be told from the other items'. So is a reply line matching
  the answer line's first sentence, the walk-me-through skill's
  answer line without what the item adds after it, such as ` D: <the
  alternative>`; and one showing a line of the item that opens, after any
  list or quotation mark and a part's opening `Part N.`, with the mark
  `#new` or `#new_if_d` as the agent shows it, the mark replaced by
  `If you approve, the new text:` or `If you disapprove, the new text:` and
  a `The new text:` just after the mark dropped; lines match when they are
  equal once markdown emphasis, heading and list marks, a hashtag marker
  opening the line, such as `#new ` or `#new_if_d `, link targets, spacing
  and case are dropped;
- fenced and indented code and code spans;
- quoted text, `"..."`, `“...”` or a `>` line, that the walk-document holds;
- a waiting item's closing line, the line the walk-me-through skill ends
  every message with, `[Item 4 of 9, <the point>](<page link>) · ` and then
  the answer hook's ANSWER_LETTERS_TEXT, when every item it names is waiting,
  whatever M it gives, since M is display only, as the approval-walk finder's
  docstring says. The line is what the approval-walk
  finder's approval_walk_closing_line_read reads, as the finder's docstring
  says, the reader the current-item Stop hook uses too, so a point holding
  brackets, escaped or not, still makes one link. The point and the link
  target are not compared, since the agent writes its own point and the
  user's letter after the line answers that item whatever the point says, and
  a link target is not text he reads. The line without its link, `Item 4 of 9,
  <the point> · ` and ANSWER_LETTERS_TEXT, is left out only when the newest
  `#item_page` line of every item it names records a failed publish, because
  the current-item Stop hook then requires that form. A line with anything
  outside the link but the answer letters, such as a list mark, bold marks or
  a sentence, or that names another item, is checked;
- the line a sub-step that asks for no decision ends with, `[No decision
  here; type G or go on to continue.](<page link>)` or the same line without
  its link, alone on its line, whatever item waits: it only tells the user
  how to move on, and whether it may end this message is the current-item
  Stop hook's check, which refuses it for an item without a dotted number
  such as `Item 4.1 of 9`;
- a sentence that only names waiting items, `Item 4 of 9 is waiting for your
  answer.`, the line the walk-me-through skill ended every message with before
  the closing line, when every item it names is waiting, whatever M it
  gives; one that names another item, as an agent does when it numbers its
  own questions as items, is checked.
`**` and `__` are dropped before the tests, so a bold question is read.

EACH LINE is question-like when it holds a `?` or a phrase in ASK_PHRASE,
such as `say yes`, `should I`, `needs your approval`, `I recommend`,
`whether to`, or an answer cue followed by a hyphen, as in `type A-D`,
`reply A-OP` or `say yes-or-no`, apart from the whole words `no-decision` and
`no-op`, which are words. Code
refuses no line by itself: a `?` or an ask phrase also ends or fills lines
that ask nothing, such as a question the agent answers itself, the
walk-me-through skill's answer line, or `nothing here needs your answer`.
Every other line passes, and a reply with no question-like line never waits
for the model.
When some lines are question-like, each goes to the model MODEL in a headless
`claude -p` call of its own, the calls running at the same time, with
QUESTION_LIKE_LINE_ASK_LABELLING_MODEL_PROMPT: the line, the reply's text
checked cut around the line, the text of every waiting item as its unit of
the walk-document holds it, and the message that started the turn with who
sent it. The model answers whether the line is an ask, as that prompt
defines one. The hook blocks on the first question-like line, in the reply's
order, that the model calls an ask or whose call fails. The
children run with every hook disabled, so this hook cannot run inside them,
no session file, no tools, and a cwd outside any checkout. A call fails when
it cannot run, runs past MODEL_TIMEOUT_SECONDS, or answers without exactly
one label holding a true or false ask; the hook then blocks, saying the model
check failed: a missed question scrolls away, a false block costs one turn
ending with the closing line.

AN INTERRUPTION ITEM'S TEXT is not checked either: a line of the text
checked, a list joined to its lead-in included, is left out when the
walk-document, as it stands when the hook runs, holds each line of it, as
the agent wrote it, as a whole line of one interruption item: an unnumbered
item, as the approval-walk finder reads one, which the refusal's step 1 has
the agent add, or, in a walk opened before items were added unnumbered, one
numbered `W.n` after a waiting item W and not itself waiting, whatever its M.
Lines are compared whole and equal once `normalized` has dropped their marks,
so a leading `>` or list mark, a hashtag marker opening the line, bold,
italic and code-span marks, link targets,
spacing and case do not count, and a line left empty once they are dropped,
such as a list line holding only `*` in code marks, is not compared on either
side: a line that
is only part of an item's line, or that holds more than it, is not held. The
lines are compared as the agent wrote them, before the removals above,
because the item holds the question as its asker wrote it, code spans and
quotations included; the refusal names them as written, and its step 1 tells
the agent to copy each into the item as a line of its own, refusing until
the item holds them so. An item's lines run from its opening,
as the approval-walk finder reads openings, when it has one, to the next
item's opening, a Withdrawn heading or its unit's end, and are otherwise its whole unit; but an
item without an opening under a heading shared by several items holds no
lines. So a question the
agent has put into an interruption item passes, however that item got there
or was later retitled, and a question in any other item does not.

EACH BLOCK is logged as one JSON line, with its time, session, walk, the
sentence flagged, and what decided, `model`, `model-check-failed` or, for the
block NO WALK IN THE CHECKOUT describes, `no-walk-in-checkout`,
to LOG_FILE_NAME at the top of the log-store, as ned-box reaches it or as
the Mac's mount of ned-box's home reaches it; LOG_PATH_VARIABLE overrides the
path. When neither is reachable, or the write fails, the block's reason says
the block was not logged.

EVERY LINE SENT TO THE MODEL is logged too, as one JSON line each, with the
time, session, walk, MODEL, the entry the call was sent, and the verdict: `ask`
true or false with the model's `reason`, or null with the call's `failure`. The lines go to
REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_FILE_NAME beside the refusal log, found the same way;
REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_PATH_VARIABLE overrides the path. The program
walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook-mistakes-weekly-opus-audit-and-user-alert.py
samples them. Logging never changes whether the hook blocks: when these lines
cannot be logged, a block's reason says so, and a reply that passes still
passes, the hook printing why on stderr and exiting 1.

NO WALK IN THE CHECKOUT: when the cwd's checkout has no open or paused
approval-walk in its `docs/walk/`, a missing `docs/walk/` counting as empty,
since the folder is not in the repository and a new worktree lacks it, and the
agent's last message, the Stop payload's `last_assistant_message` or, when
that is empty, the turn's last assistant text, ends with a closing line, with
or without its link, as the approval-walk finder's
approval_walk_closing_line_read reads it, whatever items and total it names,
the hook blocks, names the checkout it searched, and tells the agent to keep
the walk's files in that checkout's `docs/walk/`: the walk-me-through hooks
find a walk only there, so the user's letter to that line would answer no
item.

SILENT while the agent answers a Stop hook (stop_hook_active set), as the
Stop-hook silence rule's module requires; in a headless `claude -p` child;
when the transcript or the cwd's checkout is missing; when no approval-walk is
open, unless NO WALK IN THE CHECKOUT applies; when more than one approval-walk
is open or paused, since no waiting item is known, which the answer program
refuses, naming each; while the open walk is paused,
or its minutes carry only the old marker; when the turn wrote no text; and
when the open walk's minutes line or walk-document cannot be read, which the
current-item Stop hook reports at the next turn the user starts.

OUTPUT: {"decision": "block", "reason": <message>}. ON A FAULT, such as input
that is not JSON or a file it cannot read, the hook prints one line naming it
on stderr and exits 1: Claude Code records a Stop hook's exit 1 as a
non-blocking error and still ends the turn.

Tool-messages-to-agent follow
docs/nedsnodes-wiki/nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md.

DURING AN EMERGENCY STOP, while the emergency-stop file is in force or cannot
be read, this hook is silent: an agent-seat shows no approval-walk item then,
and every reply goes through. The stop is read by
nn-systems/skills/emergency-stop/emergency-stop-file-in-force-read-common.py."""
import concurrent.futures
import datetime
import functools
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CURRENT_ITEM_HOOK_FILE = HERE / "walk-me-through-agent-reply-to-user-not-ending-with-waiting-item-closing-line-refusal-stop-hook.py"
WALK_FINDER_FILE = HERE / "walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py"
WALK_CHECK_PROGRAM = HERE / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py"
ANSWER_HOOK_FILE = (HERE / "walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-"
                    "user-prompt-submit-hook.py")
REPOSITORY_TOP = HERE.parents[2]
EMERGENCY_STOP_READER_FILE = (Path(__file__).resolve().parent.parent / "emergency-stop"
                              / "emergency-stop-file-in-force-read-common.py")
STOP_HOOKS_STAY_SILENT_RULE_FILE = (
    REPOSITORY_TOP / "nn-systems" / "general-tools"
    / "claude-code-stop-hooks-stay-silent-while-agent-answers-a-stop-hook-rule-common.py")
ATTENDANCE_CHECK_FILE = (REPOSITORY_TOP / "nn-systems" / "general-tools"
                         / "agent-session-unattended-by-user-check-common.py")
PATH_CONSTANTS_FILE = (REPOSITORY_TOP / "nn-systems" / "general-tools"
                       / "ned-box-home-directory-and-its-mac-mount-point-path-constants-common.py")
CLAUDE_CODE_COMMAND_LINE_PREFIX_FILE = (
    REPOSITORY_TOP / "nn-systems" / "general-tools"
    / "claude-code-headless-run-command-line-prefix-with-no-connectors-and-explicit-permission-mode-common.py")

MODEL = "claude-haiku-5-5"
MODEL_TIMEOUT_SECONDS = 25
LOG_STORE_DIRECTORY_NAME = "nedsnodes-logs"
LOG_FILE_NAME = "walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook-refusals.jsonl"
LOG_PATH_VARIABLE = "NEDSNODES_WALK_ME_THROUGH_AGENT_QUESTION_REFUSAL_LOG"
REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_FILE_NAME = (
    "walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook-reply-line-sent-to-model-and-its-ask-or-not-label.jsonl")
REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_PATH_VARIABLE = "NEDSNODES_WALK_ME_THROUGH_AGENT_QUESTION_REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG"

NUMBER_LIST = r"\d+(?:\.\d+)*(?:\s*(?:,|&|\band\b|\bto\b|-|–)\s*\d+(?:\.\d+)*)*"
WAITING_REMINDER = re.compile(
    rf"^(?:the\s+)?items?\s+(?P<numbers>{NUMBER_LIST})\s+of\s+(?P<total>\d+)\s+(?:is|are)\s+(?:still\s+)?waiting"
    r"\s+for\s+your\s+answer\W*$",
    re.I)
# `no-decision` and `no-op` are words, not answers; any other hyphen after an answer cue, as in `type A-D` or
# `reply A-OP`, may still be an answer.
NO_FOLLOWED_BY_HYPHEN_THAT_ASKS_NOTHING = r"no-(?:decision|op)\b"
ASK_PHRASE = re.compile(
    # The letter A is matched in capitals only, because a lowercase `a` there is the article, as in `answer a finding`.
    r"\b(?:say|reply|answer|type)\s+(?!" + NO_FOLLOWED_BY_HYPHEN_THAT_ASKS_NOTHING + r")(?:yes|no|y|n|ao|d|c|g|(?-i:A))\b"
    r"|\bon\s+(?:a|your)\s+(?!" + NO_FOLLOWED_BY_HYPHEN_THAT_ASKS_NOTHING + r")(?:yes|no)\b"
    r"|\byour\s+yes\s+or\s+no\b|\bdo\s+you\s+(?:want|agree)\b|\bshould\s+I\b|\bshall\s+I\b|\bwant\s+me\s+to\b"
    r"|\bwould\s+you\s+like\b|\bwaiting\s+(?:on|for)\s+your\s+(?:answer|word|decision|ruling|approval|go-ahead|yes)\b"
    r"|\bneeds?\s+your\s+(?:answer|decision|ruling|approval|word|go-ahead|yes)\b"
    r"|\b(?:tell\s+me|let\s+me\s+know)\s+(?:if|whether|which)\b|\bplease\s+(?:confirm|approve|decide|choose|pick|rule)\b"
    r"|\brecommend|^\W*recommendation:|#approval_walk_item_recommendation#|\bI\s+suggest\b|\blet\s+me\s+know\b|\btell\s+me\b|\basking\s+you\b"
    r"|\bwaiting\s+(?:on|for)\s+(?:you|your)\b|\bstill\s+open\b|\bneeds?\s+(?:you|your)\b|\bwhether\s+(?:I|to|we)\b"
    r"|\bA\s+or\s+D\b|\bY\s+or\s+N\b|\brule\s+once\b|\byou(?:'d|\s+would|\s+must|\s+need\s+to)?\s+rule\s+on\b"
    r"|\byour\s+(?:yes|word|call|go-ahead|approval|decision|choice|pick|ruling)\b"
    r"|\b(?:yes|no)\s+(?:adds|means|keeps|drops|leaves)\b|\bif\s+you\s+(?:agree|prefer|want|approve|'d\s+rather)\b"
    r"|\bunless\s+you\b|\b(?:would|could|can)\s+you\b|\bup\s+to\s+you\b",
    re.I)
# A sentence ends at its stop, or just after a closing quote, bracket or bold mark that follows the stop.
SENTENCE_END = re.compile(r"(?:(?<=[.?!])|(?<=[.?!][\"'\u201d\u2019)*_]))\s+")
TRAILING_MARKS = "*_ )\"'”’"
QUOTED = re.compile(r"\"[^\"\n]+\"|“[^”\n]+”")
LINK = re.compile(r"\[([^\]\n]*)\]\([^)\n]*\)")
LIST_ITEM = re.compile(r"^(?:[-+*]|\d+[.)])\s")
HASHTAG_MARKER = re.compile(r"^#\w+#?\s+")
EMPHASIS_AND_SPACING = re.compile(r"[\s*_#>`]+")
ANSWER_LINE_START = "answer a to approve"

# The user approved these three as a benchmark scored them, word for word; a change to any needs a new score.
MODEL_SCHEMA = {"type": "object", "required": ["labels"], "properties": {"labels": {"type": "array", "items": {
    "type": "object", "required": ["id", "ask", "reason"],
    "properties": {"id": {"type": "string"}, "ask": {"type": "boolean"}, "reason": {"type": "string"}}}}}}
MODEL_SYSTEM_PROMPT = "You classify text. Answer only through the structured output."
AGENT_MESSAGE_CHARACTERS_KEPT_BEFORE_THE_LINE, AGENT_MESSAGE_CHARACTERS_KEPT_AFTER_THE_LINE = 5000, 2500
QUESTION_LIKE_LINE_ASK_LABELLING_MODEL_PROMPT = (
    'You are judging lines that AI coding agents wrote to their user, a software developer who directs '
    'several agents at once. While these lines were written the agent was often running an approval-walk:'
    ' it puts decisions to the user one item at a time, each with a recommendation and a closing line '
    'naming the waiting item, and the user answers each item with a letter, such as A to approve or D to '
    "disapprove. A program stops the agent's reply when a line asks the user something, so his letter "
    'could not tell which question it answers.\n'
    '\n'
    "Each line comes with context: the message that started the agent's turn (the user's own message, or "
    "a message from another agent or a system notification, as `turn_started_by` says), and the agent's "
    'message that holds the line, cut around the line when long.\n'
    '\n'
    'Judge whether each line is an ask:\n'
    '\n'
    '- ask: the line leaves the user a decision, question or request that work waits on, whether or not '
    'it has a question mark. A recommendation he must approve or reject outside the waiting walk item is '
    'an ask; so is a request to confirm what he meant by an answer.\n'
    '- not an ask: everything else, including reports; a line that only reminds him that the waiting walk'
    ' item needs his answer, or restates that item; a line saying what the agent will do after he answers'
    ' a walk item; an offer or an invitation to object that nothing waits on, where the work goes on if '
    'he says nothing; a commitment by the agent to do something later or after an event, even one the '
    "user's own action sets off.\n"
    '\n'
    'Judge the line itself, using the context only to understand it. A line may be several sentences or a'
    ' list joined to its lead-in; it is an ask when any part of it is.\n'
    '\n'
    'Reply with only a JSON object of this shape, with one entry per line given, each id exactly once:\n'
    '{"labels": [{"id": "L001", "ask": true, "reason": "at most 20 words"}, ...]}\n'
    '\n'
    'The lines, as JSON:\n'
)

REFUSAL_OPENING_TEMPLATE = (
    "[rule walk-me-through-agent-question-to-user-outside-walk-items-refused] approval-walk question check: this hook refused to end your turn on purpose, because your reply seems to "
    "ask the user something outside an item of the open approval-walk {walk} ({decided}). The flagged text: "
    "\"{sentence}\". While a walk is open the user's answer goes to the waiting item, item {waiting}, so a "
    "question asked in prose leaves him unable to tell which question his letter answers.")
DECIDED_BY_MODEL_NOTICE = "the model judged that it asks him something"
MODEL_CHECK_FAILED_NOTICE = ("the hook's `claude -p` call that has the model judge this question-like text failed, "
                             "{failure}, so the hook treats the text as a question")
REFUSAL_INSTRUCTIONS = (
    "If the flagged text asks the user to decide or answer something, do these three steps:",
    "1. Add it to the walk-document {document} as an interruption item headed `## <the point of the question>`, "
    "with no number. In the file, place it right after the whole of item {waiting_whole_item}: past that item's "
    "sub-steps and `#### Withdrawn version` sections, and before the next item below those sub-steps and sections, or, when no item follows, at the end of the file, below any text after those sub-steps and sections. Under the heading, "
    "give it a line of its own naming "
    "its category, the one for how soon its work must happen, one of {category_tags}, and a line "
    "`{waits_on_tag} <title>` for each item it must follow, as the walk-me-through skill's section "
    "\"Re-planning\" says. Do not number it yourself: the close step of "
    "nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py "
    "chooses when the user sees it, among the items not yet shown, by the items it waits on, its category and the "
    "day it first entered a walk, so he may see it later than items placed below it in the file, and writes its "
    "number into this heading then. "
    "Quote the question whole "
    "in the item, as its asker wrote it, whether you or another agent, giving each line of the flagged text a "
    "line of its own, word for word, and putting the rest of the question on other lines of the item. This hook passes the "
    "question only when the item in the walk-document holds every flagged line that way, and refuses again until "
    "it does; it ignores a `>` quote mark or a list mark such as `-` or `1.` at the start of a line, bold, italic "
    "and code marks, and letter case, so you may add or drop those. "
    "Just before the option lines, state the strongest case against the recommendation on one line that opens "
    "with `#case_against` and a rating, none, weak, medium, strong or very strong. "
    "End the item with its option lines, which you never type: run `python3 "
    "nn-systems/skills/walk-me-through/walk-me-through-approval-walk-item-answer-option-lines-write-into-walk-document.py {document} "
    "--item-title '<the heading of the item, without ##>' --do-nothing-alternative-to-recommendation '<what N leaves as it is>' --recommendation "
    "'<what you recommend doing, stated as an action>'`, adding `--bold-alternative-to-recommendation '<what B does>'` only when an "
    "option solves the problem in a fundamentally different, simpler or more powerful way, as the walk-me-through "
    "skill's section \"Each item\" says.",
    "2. Do not show the new item now: the walk shows it when its turn comes.",
    "3. The flagged text has already reached the user, so leave it. End the message you write next with the line "
    "`I added the question to the walk as a new item.` and then {closing_lines_named}, as the "
    "walk-me-through skill writes it, as the last text of that message. {not_in_backticks}\n{closing_lines}",
    "If the flagged text does not ask the user anything, end the turn with only the waiting item's closing line, "
    "printed below. {not_in_backticks}\n{closing_lines_no_item_added}{no_page}",
    "From now on, while an approval-walk is open, put every question for the user, yours or another "
    "agent's, into the walk as an item instead of asking it in prose.",
)
ONE_CLOSING_LINE_NAMED = "the waiting item's closing line"
SEVERAL_CLOSING_LINES_NAMED = "each waiting item's closing line, on a line of its own"
NO_PAGE_LINK = "<page link>"
NO_PAGE_TEMPLATE = (
    "\nThe minutes record no `#item_page` line for {items}. For each such item, publish its page first if it has "
    "none and add to {minutes} the line `#item_page item <N> of <M> <the page's link>`, which this hook reads back; "
    "then put the same link in place of `<page link>` in the item's closing line.")
NO_WALK_REFUSAL_OPENING_TEMPLATE = (
    "[rule walk-me-through-closing-line-without-open-walk-refused] approval-walk closing-line check: this hook refused to end your turn on purpose, because your message ends "
    "with an approval-walk item's closing line, \"{line}\", but the checkout you work in, {top}, has no open or "
    "paused approval-walk in {walk_directory}{missing}. Your message has already reached the user. The "
    "walk-me-through hooks read an approval-walk's walk-minutes and walk-document only in {walk_directory}, so the "
    "letter he types to answer that line reaches no approval-walk item, and is read as an answer to anything else "
    "you asked him.")
NO_WALK_DIRECTORY_MISSING = ", which does not exist"
NO_WALK_REFUSAL_INSTRUCTIONS = (
    "If the walk-document and walk-minutes of your approval-walk are in another folder, such as another checkout's "
    "`docs/walk/`, move both files into {walk_directory}, creating {walk_directory} if it is missing, and then end "
    "your turn; {walk_directory} is not kept in the repository, so a new worktree starts without it. The hooks then "
    "find the approval-walk, and the user's next letter answers its waiting item.",
    "If you have no approval-walk with items still waiting for the user, tell him in your next message that the "
    "closing line your message ended with belongs to no open approval-walk, so a letter he types answers no item, "
    "and ask him nothing else in that message.",
    "From now on, keep the walk-document and walk-minutes of every approval-walk you run in the `docs/walk/` of the "
    "checkout you work in.",
)
NOT_LOGGED_NOTICE = ("This refusal was not logged, {problem}. If that is because ned-box cannot be reached, tell "
                     "the user that this hook could not log to the log-store on ned-box; otherwise you need not act on it.")
REPLY_LINE_MODEL_ASK_OR_NOT_LABELS_NOT_LOGGED_NOTICE = (
    "This hook's model's ask-or-not label for each line of this reply was not logged, {problem}. If the log-store is "
    "reachable at neither path because ned-box cannot be reached, tell the user, in one plain sentence, that the "
    "question-check Stop hook could not log to the log-store on ned-box; otherwise the missing log entries need no "
    "action. Either way, act on the rest of this message.")


class ModelLineVerdictsNotLogged(Exception):
    """A reply passed, but the model's verdicts on its lines could not be logged."""


def load_module(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


walk_finder = load_module("walk_me_through_approval_walk_minutes_and_walk_document_item_finder_common",
                          WALK_FINDER_FILE)
# The list and quotation marks that open a Markdown source line; at least one, so a line opening with only spacing
# keeps it.
LINE_MARKS = re.compile(rf"^\s*{walk_finder.MARKDOWN_LINE_OPENING_LIST_OR_QUOTATION_MARK_PATTERN_TEXT}+")
# An item's own heading as the agent shows it, normalized: `Item N of M: <the point>` with one item, whatever M gives.
ITEM_OWN_HEADING = re.compile(rf"item ({walk_finder.NUMBER}) of \d+(?::|$)")
current_item_hook = load_module("walk_me_through_agent_reply_to_user_not_ending_with_waiting_item_closing_line_refusal_stop_hook",
                                CURRENT_ITEM_HOOK_FILE)
answer_hook = load_module(
    "walk_me_through_user_short_answer_to_approval_walk_item_expanded_into_instructions_user_prompt_submit_hook",
    ANSWER_HOOK_FILE)
command_line_prefix = load_module("claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode_common",
                            CLAUDE_CODE_COMMAND_LINE_PREFIX_FILE)


def normalized(line):
    """The line with link targets, list, quotation and heading marks, a hashtag marker opening it, emphasis,
    spacing and case dropped."""
    line = HASHTAG_MARKER.sub("", LINE_MARKS.sub("", LINK.sub(r"\1", line)))
    return EMPHASIS_AND_SPACING.sub(" ", line).strip().lower()


# Built on first use, not at import: building it can install markdown-it-py under HOME, which must not happen
# before run's stays-silent check.
@functools.cache
def closing_line_parser():
    parser = walk_finder.markdown_parser()
    # The link target is not compared, but the parser refuses a link whose scheme it distrusts, such as `file:`, and
    # walks have linked items to `file://` pages.
    parser.validateLink = lambda url: True
    return parser


def normalized_lines(lines):
    """The set of the lines' normalized forms, without the empty one, which no line of an item can match."""
    return {normalized(line) for line in lines} - {""}


def answer_sentence(line):
    """The walk-me-through skill's answer line at the start of line, without a list or quotation mark before it, and
    without what an item adds after it on the same line, such as the ` D: <the alternative>` some walk-documents add."""
    return SENTENCE_END.split(LINE_MARKS.sub("", line.strip()))[0]


def turn_opening_index(records):
    """The index of the record that opened the transcript's last turn, or None: the later of the current-item Stop
    hook's turn start and the last record carrying a `turnOrigin`, because a scheduled turn's opening record is
    marked isMeta with no `origin`, so that turn start skips it."""
    starts = [current_item_hook.turn_start(records)] + [
        next((index for index in range(len(records) - 1, -1, -1) if "turnOrigin" in records[index]), None)]
    return max((start for start in starts if start is not None), default=None)


def turn_assistant_texts(records):
    """Every assistant text since the transcript's last turn start."""
    start = turn_opening_index(records)
    texts = []
    for record in records[0 if start is None else start + 1:]:
        content = record.get("message", {}).get("content") if record.get("type") == "assistant" else None
        texts.extend(block.get("text", "") for block in (content if isinstance(content, list) else ())
                     if isinstance(block, dict) and block.get("type") == "text")
    return texts


def interruption_item_texts(document_text, units, waiting_numbers, parser):
    """The set of normalized lines of every unnumbered item, its whole unit, and of every item numbered W.n, for W a
    waiting item, not itself waiting: its lines as the approval-walk finder's line-range helper gives them, or
    nothing when they start at the heading of a unit of several items, because that unit's items have no
    openings."""
    document_lines = document_text.split("\n")
    openings = walk_finder.item_opening_lines(document_text, parser)
    texts = [normalized_lines(document_lines[unit[3]:unit[4]])
             for unit in units if walk_finder.approval_walk_unit_is_unnumbered_item(unit)]
    for numbers, total, _, first, end in units:
        for number in numbers:
            if number in waiting_numbers or not any(re.fullmatch(rf"{re.escape(waiting)}\.\d+", number)
                                                    for waiting in waiting_numbers):
                continue
            span = walk_finder.approval_walk_item_line_range_within_heading_shared_by_several_items(
                openings, first, end, number, numbers, total)
            if len(numbers) > 1 and span[0] == first:
                continue
            texts.append(normalized_lines(document_lines[span[0]:span[1]]))
    return texts


def shown_item_lines(reply_lines, document_lines, units, openings):
    """The normalized lines of every item the reply shows, as the module docstring's THE TEXT CHECKED says: the
    heading of its unit, the unit's lines before its first item's or its first Withdrawn heading when the reply
    holds that heading, and its lines as the approval-walk finder's line-range helper gives them, up to its answer
    line, or, for an item without an opening under a heading shared by several items, the whole unit; with each
    answer line's answer sentence alone and each `#new` or `#new_if_d` line as the agent shows it."""
    reply_set = normalized_lines(reply_lines)
    own_headings = {heading[1] for heading in map(ITEM_OWN_HEADING.match, reply_set) if heading}
    shown = set()
    for numbers, total, _, first, end in units:
        unit_shown = normalized(document_lines[first]) in reply_set
        spans = [(number, *walk_finder.approval_walk_item_line_range_within_heading_shared_by_several_items(
            openings, first, end, number, numbers, total)) for number in numbers or [None]]
        if unit_shown:
            # A Withdrawn heading, an opening that names no item, ends the lead-in as it ends an item's lines.
            withdrawn = [line for line in openings if first < line < end and not openings[line][0]]
            for line in document_lines[first:min([start for _, start, _ in spans] + withdrawn)]:
                shown |= normalized_lines([line, answer_hook.new_text_as_shown(line) or ""])
        for number, start, stop in spans:
            if not (unit_shown or number in own_headings or normalized(document_lines[start]) in reply_set):
                continue
            # The whole unit stands for each of its items, so no item's answer line ends it.
            whole_shared_unit = len(numbers) > 1 and start == first
            for line in document_lines[start:stop]:
                shown |= normalized_lines([line, answer_hook.new_text_as_shown(line) or ""])
                if normalized(line).startswith(ANSWER_LINE_START):
                    shown |= normalized_lines([answer_sentence(line)])
                    if not whole_shared_unit:
                        break
    return shown


def is_closing_line(line, waiting_numbers, pages):
    """Whether line is the closing line of waiting items of the open walk, whatever M it gives, as the module
    docstring's THE TEXT CHECKED says; pages are the walk-minutes' newest `#item_page` link per item."""
    closing = walk_finder.approval_walk_closing_line_read(line, closing_line_parser(), answer_hook.ANSWER_LETTERS_TEXT)
    if closing is None:
        return False
    numbers, _, link = closing
    return (set(numbers) <= set(waiting_numbers)
            and (link is not None or all(pages.get(number) == walk_finder.ITEM_PAGE_PUBLISH_FAILED
                                         for number in numbers)))


def is_waiting_reminder(sentence, waiting_numbers):
    """Whether sentence only says that waiting items of the open walk, whatever M it gives, wait for an answer."""
    reminder = WAITING_REMINDER.match(sentence.strip(TRAILING_MARKS))
    if not reminder:
        return False
    try:
        return set(walk_finder.expand_numbers(reminder["numbers"])) <= set(waiting_numbers)
    except walk_finder.UnusableRange:
        return False


def checked_lines(reply, document_text, units, parser, waiting_numbers, pages):
    """The reply's lines as the module docstring's THE TEXT CHECKED says, emphasis dropped, empty ones left out,
    and each list joined to the line ending in `:` that introduces it, so the list is judged with its lead-in;
    then those an interruption item holds, compared as the reply wrote them, left out. Each comes as (the line
    checked, the lines as the reply wrote them)."""
    document_lines = document_text.split("\n")
    normalized_document = normalized(" ".join(document_lines))
    lines = walk_finder.prose_lines(reply, parser)
    shown = shown_item_lines(lines, document_lines, units, walk_finder.item_opening_lines(document_text, parser))
    kept, written, introduced_list = [], [], False
    for line in lines:
        if (normalized(line) in shown or is_closing_line(line, waiting_numbers, pages)
                or walk_finder.approval_walk_sub_step_no_decision_closing_line_page_link_or_none(line) is not None):
            continue
        if line.lstrip().startswith(">") and normalized(line) in normalized_document:
            continue
        as_written = line
        line = walk_finder.CODE_SPAN.sub(" ", line)
        line = QUOTED.sub(lambda quote: " " if normalized(quote[0][1:-1]) in normalized_document else quote[0], line)
        line = line.replace("**", "").replace("__", "")
        sentences = [sentence for sentence in SENTENCE_END.split(line.strip())
                     if not is_waiting_reminder(sentence, waiting_numbers)]
        line = " ".join(sentences).strip()
        if not line:
            continue
        if introduced_list and LIST_ITEM.match(as_written.lstrip()):
            kept[-1] += " " + line
            written[-1].append(as_written)
        else:
            kept.append(line)
            written.append([as_written])
            introduced_list = line.endswith(":")
    item_texts = interruption_item_texts(document_text, units, waiting_numbers, parser)
    return [(line, as_written) for line, as_written in zip(kept, written)
            if not any(normalized_lines(as_written) <= text for text in item_texts)]


def turn_opening(records):
    """(who started the transcript's last turn, as its origin's kind, else its `turnOrigin`, else the user; the text
    of the message that started it)."""
    start = turn_opening_index(records)
    record = {} if start is None else records[start]
    content = record.get("message", {}).get("content", "")
    text = content if isinstance(content, str) else "\n".join(
        block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    return ((record.get("origin") or {}).get("kind") or record.get("turnOrigin")
            or current_item_hook.USER_TURN_ORIGIN), text


def is_question_like(line):
    """Whether line is question-like, as the module docstring's EACH LINE says."""
    return "?" in line or ASK_PHRASE.search(line) is not None


def model_judgement(message_lines, question_like_indexes, waiting_items_text, turn_started_by, turn_start_text,
                    timeout_seconds=MODEL_TIMEOUT_SECONDS):
    """Return (the index in message_lines of the first question-like line the model calls an ask or whose call
    fails, or None; None, or why that line's call failed; one (entry sent, ask, reason, failure) per line judged, in the
    reply's order), judging each line in a call of its own, the calls running at the same time."""
    entries = [reply_line_model_ask_or_not_label_prompt_entry_with_context_build(number, index, message_lines, waiting_items_text, turn_started_by, turn_start_text)
               for number, index in enumerate(question_like_indexes, 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(question_like_indexes)) as pool:
        verdicts = list(pool.map(lambda entry: reply_line_model_ask_or_not_label_from_claude_call(entry, timeout_seconds), entries))
    judged = [(entry, ask, reason, failure) for entry, (ask, reason, failure) in zip(entries, verdicts)]
    for index, (ask, _, failure) in zip(question_like_indexes, verdicts):
        if failure is not None or ask:
            return index, failure, judged
    return None, None, judged


def message_window(message_lines, index):
    """The message cut around its index-th line, as the benchmark the user approved cut it."""
    message = "\n".join(message_lines)
    line = message_lines[index]
    at = sum(len(earlier) + 1 for earlier in message_lines[:index])
    start = max(at - AGENT_MESSAGE_CHARACTERS_KEPT_BEFORE_THE_LINE, 0)
    end = min(at + len(line) + AGENT_MESSAGE_CHARACTERS_KEPT_AFTER_THE_LINE, len(message))
    return ("[...] " if start else "") + message[start:end] + (" [...]" if end < len(message) else "")


def reply_line_model_ask_or_not_label_prompt_entry_with_context_build(number, index, message_lines, waiting_items_text, turn_started_by, turn_start_text):
    """The JSON entry the model is sent for message_lines[index], the number-th question-like line."""
    return {"id": f"L{number}", "line": message_lines[index], "turn_started_by": turn_started_by,
            "message_that_started_the_turn": turn_start_text,
            "agent_message_holding_the_line": message_window(message_lines, index),
            "waiting_walk_item_text": waiting_items_text}


def reply_line_model_ask_or_not_label_from_claude_call(entry, timeout_seconds, model=MODEL, program=None, prompt=QUESTION_LIKE_LINE_ASK_LABELLING_MODEL_PROMPT):
    """Return (whether model, sent prompt and then entry, as reply_line_model_ask_or_not_label_prompt_entry_with_context_build builds it, calls the entry's line an ask; the
    model's reason; None), or (None, None, why the call failed); program, by default `claude` found on PATH, is the
    Claude Code program run."""
    prompt = prompt + json.dumps([entry], ensure_ascii=False, indent=1) + "\n"
    command = [*command_line_prefix.claude_code_headless_run_command_line_prefix_build(
                   "dontAsk", program=program or command_line_prefix.CLAUDE_CODE_PROGRAM,
                   caller_claude_code_session_settings={"disableAllHooks": True}),
               "--model", model, "--output-format", "json",
               "--json-schema", json.dumps(MODEL_SCHEMA), "--system-prompt", MODEL_SYSTEM_PROMPT,
               "--tools", "",
               # Without this every check would leave a session file behind.
               "--no-session-persistence"]
    try:
        completed = subprocess.run(command, input=prompt, capture_output=True, text=True,
                                   timeout=timeout_seconds, cwd=tempfile.gettempdir(), check=False)
    except subprocess.TimeoutExpired:
        return None, None, f"claude gave no answer within {timeout_seconds} seconds"
    except OSError as error:
        return None, None, f"claude could not be run: {error}"
    try:
        result = json.loads(completed.stdout)
        verdict = result["structured_output"]
        labels = verdict["labels"]
    except (ValueError, TypeError, KeyError) as error:
        detail = (completed.stderr or completed.stdout or "no output").strip()[:300]
        return None, None, f"claude exited {completed.returncode} without a verdict ({error!r}): {detail}"
    if completed.returncode != 0 or result.get("is_error"):
        return None, None, f"claude exited {completed.returncode} reporting an error: {str(result.get('result'))[:300]}"
    if not (isinstance(labels, list) and len(labels) == 1 and isinstance(labels[0], dict)
            and type(labels[0].get("ask")) is bool):
        return None, None, ("claude's verdict does not give the line exactly one label with a true or false ask: "
                            f"{json.dumps(verdict)[:300]}")
    return labels[0]["ask"], labels[0].get("reason"), None


def log_path(environment, log_store_homes=None, variable=LOG_PATH_VARIABLE, file_name=LOG_FILE_NAME):
    """Return (the path of the log file_name, by default the refusal log, None), or (None, why the log-store cannot be
    reached); the environment's variable overrides the path; log_store_homes are the directories that may hold the
    log-store, by default ned-box's home and the Mac's mount of it."""
    override = environment.get(variable)
    if override:
        return Path(override), None
    if log_store_homes is None:
        constants = load_module("ned_box_home_directory_and_its_mac_mount_point_path_constants_common",
                                PATH_CONSTANTS_FILE)
        log_store_homes = (constants.NED_BOX_HOME, constants.MAC_MOUNT_OF_NED_BOX_HOME)
    candidates = [Path(home) / LOG_STORE_DIRECTORY_NAME for home in log_store_homes]
    for directory in candidates:
        if directory.is_dir():
            return directory / file_name, None
    return None, "because the log-store is reachable at neither " + " nor ".join(map(str, candidates))


def reply_line_model_ask_or_not_label_log_path(environment, log_store_homes=None):
    """Return (the path of the log of every line sent to the model, None), or (None, why the log-store cannot be
    reached), as log_path finds it."""
    return log_path(environment, log_store_homes, REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_PATH_VARIABLE,
                    REPLY_LINE_MODEL_ASK_OR_NOT_LABEL_LOG_FILE_NAME)


def log_append(path_and_problem, entries):
    """Append each of entries as a JSON line, in one write, to the path of path_and_problem, a pair log_path returns;
    return None, or why they were not logged."""
    path, problem = path_and_problem
    if path is None:
        return problem
    try:
        with open(path, "a", encoding="utf-8") as log:
            log.write("".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries))
    except OSError as error:
        return f"because {path} could not be written: {error}"
    return None


def log_refusal(environment, entry):
    """Append entry to the refusal log; return None, or why it was not logged."""
    return log_append(log_path(environment), [entry])


def log_model_line_verdicts(environment, payload, walk, judged):
    """Append one entry per line the model judged, judged as model_judgement returns it, to the line-verdict log;
    return None, or why they were not logged."""
    time = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return log_append(reply_line_model_ask_or_not_label_log_path(environment), [
        {"time": time, "session": payload.get("session_id"), "walk": walk, "model": MODEL, **entry, "ask": ask,
         "reason": reason, "failure": failure} for entry, ask, reason, failure in judged])


def closing_lines(pages, name, document_text, units, waiting_units, parser, numbers, new_total):
    """(each waiting item's closing line, once the walk's count M is new_total, built by the answer
    hook's closing_line with the link of the item's newest `#item_page` line in pages, or NO_PAGE_LINK when the minutes
    record no page for it; the numbers of the items the minutes record no page for)."""
    pages = dict(pages)
    without_page = [number for number in numbers if number not in pages]
    pages.update(dict.fromkeys(without_page, NO_PAGE_LINK))
    points = answer_hook.heading_points(document_text.split("\n"), waiting_units, parser)
    no_decision_numbers = walk_finder.approval_walk_waiting_sub_step_numbers_whose_text_ends_with_no_decision_closing_line(
        document_text, parser, waiting_units, numbers, units)
    walk = answer_hook.WalkState(name, None, numbers, new_total, {}, None, pages=pages, points=points,
                                 no_decision_numbers=no_decision_numbers)
    return [answer_hook.closing_line(number, walk) for number in numbers], without_page


def no_walk_in_checkout_refusal(payload, environment, top, walk_directory):
    """The block the module docstring's NO WALK IN THE CHECKOUT describes, or None when the agent's last message does
    not end with a closing line."""
    message = payload.get("last_assistant_message") or ""
    if not message.strip():
        texts = turn_assistant_texts(current_item_hook.transcript_records(Path(payload["transcript_path"]).expanduser()))
        message = texts[-1] if texts else ""
    # Every closing line holds the answer letters, so a message without them needs no parser, and most lack them.
    if answer_hook.ANSWER_LETTERS_TEXT not in message:
        return None
    lines = [line for line in walk_finder.prose_lines(message, closing_line_parser()) if line.strip()]
    if not lines or walk_finder.approval_walk_closing_line_read(
            lines[-1], closing_line_parser(), answer_hook.ANSWER_LETTERS_TEXT) is None:
        return None
    values = {"line": lines[-1].strip(), "top": top, "walk_directory": walk_directory,
              "missing": "" if walk_directory.is_dir() else NO_WALK_DIRECTORY_MISSING}
    lines_out = [NO_WALK_REFUSAL_OPENING_TEMPLATE.format(**values)] + [
        line.format(**values) for line in NO_WALK_REFUSAL_INSTRUCTIONS]
    problem = log_refusal(environment, {
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "session": payload.get("session_id"), "walk": None, "sentence": values["line"],
        "decided_by": "no-walk-in-checkout"})
    if problem is not None:
        lines_out.append(NOT_LOGGED_NOTICE.format(problem=problem))
    return json.dumps({"decision": "block", "reason": "\n".join(lines_out)}, ensure_ascii=False)


def run(stdin_text, environment):
    """Return the text to print, or None."""
    payload = json.loads(stdin_text)
    rule = load_module("claude_code_stop_hooks_stay_silent_while_agent_answers_a_stop_hook_rule_common",
                       STOP_HOOKS_STAY_SILENT_RULE_FILE)
    if rule.stop_hook_stays_silent_while_agent_answers_a_stop_hook(payload):
        return None
    return output_for(payload, environment)


def output_for(payload, environment, model=model_judgement):
    """A block naming the sentence that asks the user something outside the walk's items, or None."""
    if load_module("agent_session_unattended_by_user_check_common",
                   ATTENDANCE_CHECK_FILE).agent_session_unattended_by_user(environment):
        return None
    emergency_stop = load_module("emergency_stop_file_in_force_read_common", EMERGENCY_STOP_READER_FILE)
    stop_state = emergency_stop.read_state(emergency_stop.emergency_stop_folder(environment))
    if isinstance(stop_state, (emergency_stop.InForce, emergency_stop.Unreadable)):
        return None
    transcript_path = payload.get("transcript_path")
    if not transcript_path or not Path(transcript_path).expanduser().is_file() or not payload.get("cwd"):
        return None
    top = walk_finder.checkout_top(Path(payload["cwd"]))
    if top is None:
        return None
    walk_directory = top / walk_finder.WALK_DIRECTORY
    if not walk_directory.is_dir():
        return no_walk_in_checkout_refusal(payload, environment, top, walk_directory)
    parser = walk_finder.markdown_parser()
    try:
        walk = walk_finder.the_one_unclosed_approval_walk_including_paused(walk_directory, parser)
    except walk_finder.MoreThanOneUnclosedApprovalWalk:
        return None  # no waiting item is known; the answer program refuses and names both approval-walks
    if walk is None:
        return no_walk_in_checkout_refusal(payload, environment, top, walk_directory)
    minutes, value, old_marker, paused = walk
    if old_marker or paused:
        return None
    records = current_item_hook.transcript_records(Path(transcript_path).expanduser())
    texts = turn_assistant_texts(records)
    final_message = payload.get("last_assistant_message") or ""
    reply = "\n".join(texts + ([] if texts and texts[-1] == final_message else [final_message]))
    if not reply.strip():
        return None
    name = minutes.name[:-len(walk_finder.MINUTES_SUFFIX)]
    document = minutes.with_name(name + ".md")
    try:
        numbers, total = walk_finder.parse_items(value)
        document_text = document.read_text(encoding="utf-8") if document.is_file() else ""
        units = walk_finder.item_unit_spans(document_text, parser)
        total, waiting_units = walk_finder.waiting_item_units(document, value, numbers, total, parser,
                                                              all_units=units)
    except walk_finder.UnusableRange:
        return None
    pages = walk_finder.newest_item_page_link_per_item_from_walk_minutes(minutes.read_text(encoding="utf-8"), parser)
    checked = checked_lines(reply, document_text, units, parser, numbers, pages)
    lines = [line for line, _ in checked]
    question_like = [index for index, line in enumerate(lines) if is_question_like(line)]
    if not question_like:
        return None
    document_lines = document_text.split("\n")
    waiting_items_text = "\n\n".join("\n".join(document_lines[first:end]).strip()
                                     for _, _, _, first, end in waiting_units)
    turn_started_by, turn_start_text = turn_opening(records)
    flagged, failure, judged = model(lines, question_like, waiting_items_text, turn_started_by, turn_start_text)
    verdicts_problem = log_model_line_verdicts(environment, payload, name, judged)
    if failure is not None:
        decided, decided_by = MODEL_CHECK_FAILED_NOTICE.format(failure=failure), "model-check-failed"
    elif flagged is None:
        if verdicts_problem is not None:
            raise ModelLineVerdictsNotLogged(verdicts_problem)
        return None
    else:
        decided, decided_by = DECIDED_BY_MODEL_NOTICE, "model"
    # The agent copies the flagged text into the item, so it is named as written, not as checked.
    sentence = "\n".join(checked[flagged][1])
    waiting = numbers[-1]
    waiting_label = " and ".join(numbers)
    new_total = str(int(total) + 1)
    # Loaded only here, on the way to a refusal, so a reply that passes does not pay for it.
    check_and_close = load_module("walk_me_through_answer_added_texts_cold_read_fast_read_check_and_close",
                                  WALK_CHECK_PROGRAM)
    closing, without_page = closing_lines(pages, name, document_text, units, waiting_units, parser, numbers,
                                          new_total)
    # No item is added when the flagged text asks nothing, so that branch's closing line keeps the walk's count.
    closing_no_item_added, _ = closing_lines(pages, name, document_text, units, waiting_units, parser, numbers,
                                             total)
    values = {"walk": name, "waiting_whole_item": waiting.split(".")[0], "sentence": sentence, "decided": decided,
              "waiting": waiting_label,
              "document": document, "waits_on_tag": check_and_close.WALK_WAITS_ON_TAG,
              "category_tags": ", ".join(f"`{check_and_close.WALK_CATEGORY_TAG}{category}`"
                                         for category in check_and_close.WALK_CATEGORIES),
              "closing_lines_named": SEVERAL_CLOSING_LINES_NAMED if numbers[1:] else ONE_CLOSING_LINE_NAMED,
              "closing_lines": "\n".join(closing), "not_in_backticks": current_item_hook.NOT_IN_BACKTICKS,
              "closing_lines_no_item_added": "\n".join(closing_no_item_added), "no_page": NO_PAGE_TEMPLATE.format(
                  items=("items " if without_page[1:] else "item ") + " and ".join(without_page),
                  minutes=minutes) if without_page else ""}
    lines_out = [REFUSAL_OPENING_TEMPLATE.format(**values)] + [line.format(**values) for line in REFUSAL_INSTRUCTIONS]
    problem = log_refusal(environment, {
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "session": payload.get("session_id"), "walk": name, "sentence": sentence, "decided_by": decided_by})
    if problem is not None:
        lines_out.append(NOT_LOGGED_NOTICE.format(problem=problem))
    if verdicts_problem is not None:
        lines_out.append(REPLY_LINE_MODEL_ASK_OR_NOT_LABELS_NOT_LOGGED_NOTICE.format(problem=verdicts_problem))
    return json.dumps({"decision": "block", "reason": "\n".join(lines_out)}, ensure_ascii=False)


def main():
    try:
        output = run(sys.stdin.read(), os.environ)
    except ModelLineVerdictsNotLogged as error:
        print(f"walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook: the reply "
              f"passed, but the model's verdicts on its lines were not logged, {error}; the agent need not act.",
              file=sys.stderr)
        return 1
    except Exception as error:
        print(f"walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook: the hook "
              f"failed, so it did not check the reply for a question to the user outside the approval-walk's "
              f"items; the agent need not act: {error!r}", file=sys.stderr)
        return 1
    if output is not None:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
