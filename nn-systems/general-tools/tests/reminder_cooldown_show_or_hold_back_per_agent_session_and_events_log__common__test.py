#!/usr/bin/env python3
"""Cases for the reminder-cooldown's module, its reply program and its weekly count.

Every case points the state directory, the events file and HOME into a directory this suite made, so no case writes
the live log-store, ~/.local/state/claude or the user-alerts folder. The reply program and the weekly count run as
subprocesses, their real argv-to-exit path. scripts/absence-claim-locator-reminder-hook-test.py covers the module
through the hook that uses it.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

GENERAL_TOOLS = Path(__file__).resolve().parents[1]
MODULE_PATH = GENERAL_TOOLS / "reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py"
REPLY_PROGRAM = GENERAL_TOOLS / "reminder-cooldown-knew-or-useless-reply-stops-reminder-for-agent-session.py"
WEEKLY_COUNT = GENERAL_TOOLS / "reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py"
RULE_ID = "absence-claim-run-locator-before-saying-missing"

specification = importlib.util.spec_from_file_location("reminder_cooldown", MODULE_PATH)
reminder_cooldown = importlib.util.module_from_spec(specification)
specification.loader.exec_module(reminder_cooldown)

failures = []
SUITE_ROOT = Path(tempfile.mkdtemp(prefix="reminder-cooldown-test-"))


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


class Case:
    counter = 0

    def __init__(self):
        Case.counter += 1
        self.root = SUITE_ROOT / f"case-{Case.counter}"
        self.root.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()
        self.transcript = self.root / "transcript.jsonl"
        self.events = self.root / "events.jsonl"
        self.environment = dict(os.environ, HOME=str(self.home),
                                NEDSNODES_REMINDER_COOLDOWN_STATE_DIRECTORY=str(self.root / "state"),
                                NEDSNODES_REMINDER_COOLDOWN_EVENTS_FILE=str(self.events))
        self.records = []

    def context(self, tokens, dropped=None):
        if dropped is not None:
            self.records.append({"type": "system", "subtype": "compact_boundary",
                                 "compactMetadata": {"cumulativeDroppedTokens": dropped}})
        self.records.append({"type": "assistant", "message": {"role": "assistant", "content": [],
                                                              "usage": {"input_tokens": tokens}}})
        self.transcript.write_text("".join(json.dumps(record) + "\n" for record in self.records))
        return self

    def decide(self, key="session-one"):
        return reminder_cooldown.reminder_cooldown_show_or_hold_back(
            RULE_ID, key, self.transcript, environment=self.environment, home=self.home)

    def event_lines(self):
        return [json.loads(line) for line in self.events.read_text().splitlines()] if self.events.is_file() else []

    def reply(self, *arguments):
        return subprocess.run([sys.executable, str(REPLY_PROGRAM), *arguments], capture_output=True, text=True,
                              env=self.environment, timeout=60)

    def weekly(self, *arguments):
        return subprocess.run([sys.executable, str(WEEKLY_COUNT), *arguments], capture_output=True, text=True,
                              env=self.environment, timeout=60)

    def pending_alerts(self):
        pending = self.home / ".local" / "state" / "nedsnodes" / "user-alerts" / "pending"
        return [json.loads(path.read_text()) for path in sorted(pending.glob("*.json"))] if pending.is_dir() else []


# --- the decision -------------------------------------------------------------------

check("the absence-claim reminder's reminder-cooldown is 100,000 tokens",
      reminder_cooldown.REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID[RULE_ID] == 100_000)

case = Case().context(30_000)
outcomes = [case.decide().outcome]
case.context(129_999)
outcomes.append(case.decide().outcome)
case.context(130_000)
outcomes.append(case.decide().outcome)
case.context(140_000)
outcomes.append(case.decide().outcome)
check("shown, held back until 100,000 more tokens, shown at 100,000, held back again from that showing",
      outcomes == ["shown", "held_back_by_reminder_cooldown", "shown", "held_back_by_reminder_cooldown"], outcomes)
check("each decision is an event with the tokens used, and a held-back one with the tokens since the showing",
      [(line["event"], line["tokens_used"], line.get("tokens_since_shown")) for line in case.event_lines()]
      == [("shown", 30_000, None), ("held_back", 129_999, 99_999), ("shown", 130_000, None),
          ("held_back", 140_000, 10_000)]
      and all(line["rule_id"] == RULE_ID and line["reminder_cooldown_tokens"] == 100_000
              and line["agent_session_key"] == "session-one" for line in case.event_lines()),
      case.event_lines())
check("another agent-session key has its own reminder-cooldown", case.decide("session-two").outcome == "shown")

case = Case().context(50_000)
case.decide()
case.context(20_000, dropped=129_999)
check("tokens a compaction dropped count: 129,999 dropped plus 20,000 is 99,999 more, held back",
      case.decide().outcome == "held_back_by_reminder_cooldown")
case.context(20_000, dropped=130_000)
check("tokens a compaction dropped count: 130,000 dropped plus 20,000 is 100,000 more, shown",
      case.decide().outcome == "shown")

case = Case()
case.transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}) + "\n")
check("a transcript with no assistant message yet counts 0 tokens, and is shown",
      case.decide().outcome == "shown" and case.event_lines()[0]["tokens_used"] == 0, case.event_lines())

case = Case()
try:
    case.decide()
    raised = None
except OSError as error:
    raised = error
check("a transcript that does not exist raises, for the caller to report", isinstance(raised, FileNotFoundError),
      raised)

try:
    reminder_cooldown.reminder_cooldown_show_or_hold_back("no-such-rule", "s", Case().context(1).transcript)
    raised = None
except ValueError as error:
    raised = error
check("a hook rule ID the table lacks raises ValueError naming the IDs on it",
      raised is not None and RULE_ID in str(raised), raised)

case = Case().context(1)
case.decide("work.reply")
case.decide("work")
reply = case.reply("knew", "--rule-id", RULE_ID, "--agent-session", "work")
check("a reply for the key work leaves the key work.reply's showing state alone: work.reply is held back, not shown",
      reply.returncode == 0 and case.decide("work.reply").outcome == "held_back_by_reminder_cooldown",
      (reply.returncode, reply.stderr))

case = Case().context(1)
state_file = case.root / "state" / RULE_ID / "session-one.json"
state_file.parent.mkdir(parents=True)
state_file.write_text("[1]\n")
try:
    case.decide()
    raised = None
except ValueError as error:
    raised = error
check("a state file holding JSON that is not an object raises ValueError naming it",
      raised is not None and str(state_file) in str(raised), raised)

case = Case().context(1)
case.events.mkdir()
decision = case.decide()
check("an events file that cannot be written: still decides, and returns why the event was not written",
      decision.outcome == "shown" and "IsADirectoryError" in (decision.events_log_failure or ""), decision)

check("an agent-session key with characters a file name cannot hold is made safe, not refused",
      reminder_cooldown.reminder_cooldown_show_or_hold_back(
          RULE_ID, "a/b c", Case().context(1).transcript, environment=case.environment, home=case.home).outcome
      == "shown")

# --- the reply lines and the reply program --------------------------------------------

lines = reminder_cooldown.reminder_cooldown_knew_or_useless_reply_command_lines_build(RULE_ID, "session one", False)
check("the reply lines give the absolute reply program, the hook rule ID and the quoted key, and the cooldown",
      f"python3 {REPLY_PROGRAM} knew --rule-id {RULE_ID} --agent-session 'session one'\n" in lines
      and f"run: python3 {REPLY_PROGRAM} useless --rule-id {RULE_ID} --agent-session 'session one'\n" in lines
      and "100,000 more tokens" in lines
      and "this agent-session" in lines and "whole report" not in lines, lines)
subagent_lines = reminder_cooldown.reminder_cooldown_knew_or_useless_reply_command_lines_build(RULE_ID, "s-a", True)
check("a subagent's reply lines name the subagent and keep its whole report last",
      "this subagent" in subagent_lines and subagent_lines.endswith("before you end with your whole report again."),
      subagent_lines)
check("the reply lines do not open a line with [rule, which only a message's first line does",
      not any(line.startswith("[rule") for line in lines.splitlines()))

for answer in ("knew", "useless"):
    case = Case().context(1_000)
    case.decide()
    result = case.reply(answer, "--rule-id", RULE_ID, "--agent-session", "session-one")
    check(f"reply {answer}: exit 0, says it was recorded", result.returncode == 0
          and f"Recorded '{answer}'" in result.stdout and result.stderr == "", (result.returncode, result.stderr))
    case.context(900_000)
    check(f"after {answer}: held back for the rest of the agent-session, whatever the tokens",
          case.decide().outcome == "held_back_by_reply")
    check(f"after {answer}: the reply and the trigger it held back are events",
          [(line["event"], line.get("answer"), line.get("held_back_by")) for line in case.event_lines()]
          == [("shown", None, None), ("reply", answer, None), ("held_back", None, "reply")], case.event_lines())
    check(f"after {answer}: another agent-session key is still shown", case.decide("session-two").outcome == "shown")

case = Case().context(1_000)
case.decide()
case.context(200_000)
original_state_write = reminder_cooldown._state_write


def state_write_after_a_reply_lands(path, state):
    # The reply lands after the decision has read the state and before it writes the new showing.
    if not path.name.endswith("+reply.json"):
        reminder_cooldown._state_write = original_state_write
        reminder_cooldown.reminder_cooldown_knew_or_useless_reply_save_for_agent_session_and_log(
            RULE_ID, "session-one", "knew", environment=case.environment, home=case.home)
    original_state_write(path, state)


reminder_cooldown._state_write = state_write_after_a_reply_lands
try:
    raced = case.decide().outcome
finally:
    reminder_cooldown._state_write = original_state_write
case.context(900_000)
check("a reply saved while a decision runs survives the decision's write: shown then, held back by the reply after",
      raced == "shown" and case.decide().outcome == "held_back_by_reply", raced)

case = Case().context(1)
result = case.reply("knew", "--rule-id", RULE_ID, "--agent-session", "never-shown")
check("a reply for a key never shown the reminder: REFUSED, exit 1, nothing recorded",
      result.returncode == 1 and "REFUSED" in result.stderr and "never shown" in result.stderr
      and case.event_lines() == [], (result.returncode, result.stderr))
case.decide()
result = case.reply("knew", "--rule-id", "no-such-rule", "--agent-session", "session-one")
check("a reply for a hook rule ID not on the reminder-cooldown: REFUSED, exit 1",
      result.returncode == 1 and "REFUSED" in result.stderr and "no-such-rule" in result.stderr, result.stderr)
result = case.reply("maybe", "--rule-id", RULE_ID, "--agent-session", "session-one")
check("a reply that is neither knew nor useless: argparse refuses it, exit 2", result.returncode == 2,
      result.returncode)
try:
    reminder_cooldown.reminder_cooldown_knew_or_useless_reply_save_for_agent_session_and_log(
        RULE_ID, "session-one", "maybe", environment=case.environment, home=case.home)
    raised = None
except ValueError as error:
    raised = error
check("the module refuses an answer that is neither knew nor useless", raised is not None, raised)
check("no refused reply changed the state", case.decide().outcome == "held_back_by_reminder_cooldown")

case = Case().context(1)
case.decide()
(case.root / "state" / RULE_ID).chmod(0o500)
try:
    result = case.reply("knew", "--rule-id", RULE_ID, "--agent-session", "session-one")
finally:
    (case.root / "state" / RULE_ID).chmod(0o700)
if os.geteuid() == 0:
    print("SKIP  a state directory that cannot be written: root writes through it")
else:
    check("a reply whose state cannot be written: REFUSED, exit 1",
          result.returncode == 1 and "REFUSED" in result.stderr and "PermissionError" in result.stderr,
          (result.returncode, result.stderr))

case = Case().context(1)
case.decide()
case.events.unlink()
case.events.mkdir()
result = case.reply("useless", "--rule-id", RULE_ID, "--agent-session", "session-one")
check("a reply whose event cannot be written: exit 0, recorded, and stderr says the weekly count will miss it",
      result.returncode == 0 and "Recorded" in result.stdout and "will miss it" in result.stderr
      and case.decide().outcome == "held_back_by_reply", (result.returncode, result.stdout, result.stderr))

# --- the weekly count ----------------------------------------------------------------------

NOW = datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc)


def event(kind, days_ago=2, **fields):
    return dict({"time": (NOW - timedelta(days=days_ago)).isoformat(), "rule_id": RULE_ID,
                 "agent_session_key": "s", "event": kind}, **fields)


def held_back(tokens_since_shown, by="reminder_cooldown"):
    return event("held_back", held_back_by=by, tokens_since_shown=tokens_since_shown, reminder_cooldown_tokens=100_000)


def weekly_case(events, extra_lines=()):
    case = Case()
    case.events.write_text("".join(json.dumps(item) + "\n" for item in events) + "".join(extra_lines))
    result = case.weekly("--events-file", str(case.events), "--events-file", str(case.root / "absent.jsonl"),
                         "--now", NOW.isoformat())
    return case, result


shown_ten = [event("shown") for _ in range(10)]
for case_name, events, advice in (
        ("5 knew of 10 showings: a longer reminder-cooldown",
         shown_ten + [event("reply", answer="knew", agent_session_key=f"s{n}") for n in range(5)],
         "a longer reminder-cooldown"),
        ("5 useless of 10 showings: rewording or removing",
         shown_ten + [event("reply", answer="useless", agent_session_key=f"s{n}") for n in range(5)],
         "rewording or removing"),
        ("5 held back under 50,000 tokens after 10 showings: a shorter reminder-cooldown",
         shown_ten + [held_back(49_999)] * 5, "a shorter reminder-cooldown")):
    case, result = weekly_case(events)
    alerts = case.pending_alerts()
    check(f"weekly: {case_name}: exit 0, one user-alert with the counts and the advice",
          result.returncode == 0 and len(alerts) == 1 and advice in alerts[0]["alert_text"]
          and f"- {RULE_ID}: 10 shown" in alerts[0]["alert_text"]
          and "REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID" in alerts[0]["action"],
          (result.returncode, result.stdout, result.stderr, alerts))

for case_name, events in (
        ("4 knew of 4 showings, under the minimum of 5",
         [event("shown")] * 4 + [event("reply", answer="knew", agent_session_key=f"s{n}") for n in range(4)]),
        ("5 knew of 11 showings, under half",
         [event("shown")] * 11 + [event("reply", answer="knew", agent_session_key=f"s{n}") for n in range(5)]),
        ("5 knew replies from one agent-session key count once",
         shown_ten + [event("reply", answer="knew")] * 5),
        ("held back at 50,000 tokens or more is not soon after", shown_ten + [held_back(50_000)] * 10),
        ("held back by a reply is not soon after", shown_ten + [held_back(1, by="reply")] * 10),
        ("events more than 8 days before the run are not counted",
         shown_ten + [event("reply", days_ago=8.01, answer="knew", agent_session_key=f"s{n}") for n in range(10)]),
        ("events of the day before the run are left to the next run",
         shown_ten + [event("reply", days_ago=0.99, answer="knew", agent_session_key=f"s{n}") for n in range(10)]),
        ("no events at all", [])):
    case, result = weekly_case(events)
    check(f"weekly: {case_name}: exit 0, no user-alert",
          result.returncode == 0 and case.pending_alerts() == [] and "no user-alert was written" in result.stdout,
          (result.returncode, result.stdout, result.stderr))

late = shown_ten + [event("reply", days_ago=1 / 1440, answer="knew", agent_session_key=f"s{n}") for n in range(5)]
case, result = weekly_case(late)
next_run = case.weekly("--events-file", str(case.events), "--now", (NOW + timedelta(days=7)).isoformat())
check("weekly: replies of the minute before a run are counted by the next run",
      result.returncode == 0 and f"- {RULE_ID}: 10 shown, 0 knew" in result.stdout
      and next_run.returncode == 0 and "5 knew" in next_run.stdout, (result.stdout, next_run.stdout))

case, result = weekly_case(shown_ten, extra_lines=["not json\n", "[1]\n", json.dumps({"event": "shown"}) + "\n"])
check("weekly: lines that are not JSON objects, and an event lacking fields, are skipped and counted",
      result.returncode == 0 and "3 line(s) of the events files were skipped" in result.stdout
      and f"- {RULE_ID}: 10 shown" in result.stdout, result.stdout)

case = Case()
case.events.mkdir()
result = case.weekly("--events-file", str(case.events), "--now", NOW.isoformat())
alerts = case.pending_alerts()
check("weekly: an events file that cannot be read: exit 1, and a user-alert saying no count was made",
      result.returncode == 1 and "IsADirectoryError" in result.stderr and str(case.events) in result.stderr
      and len(alerts) == 1
      and alerts[0]["title"] == "The reminder-cooldown's weekly count could not be made",
      (result.returncode, result.stderr, alerts))

case = Case()
case.events.mkdir()
(case.home / ".local" / "state" / "nedsnodes").mkdir(parents=True)
(case.home / ".local" / "state" / "nedsnodes" / "user-alerts").write_text("not a directory")
result = case.weekly("--events-file", str(case.events), "--now", NOW.isoformat())
check("weekly: an unreadable events file whose user-alert cannot be written either: exit 1, stderr says both",
      result.returncode == 1 and "could not be written either" in result.stderr, result.stderr)

case = Case()
case.events.write_text("".join(json.dumps(item) + "\n" for item in shown_ten
                               + [event("reply", answer="knew", agent_session_key=f"s{n}") for n in range(5)]))
(case.home / ".local" / "state" / "nedsnodes").mkdir(parents=True)
(case.home / ".local" / "state" / "nedsnodes" / "user-alerts").write_text("not a directory")
result = case.weekly("--events-file", str(case.events), "--now", NOW.isoformat())
check("weekly: advice whose user-alert cannot be written: exit 1, stderr says no alert reached pending/",
      result.returncode == 1 and "no alert reached pending/" in result.stderr, result.stderr)

shutil.rmtree(SUITE_ROOT, ignore_errors=True)
print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("all cases passed")
