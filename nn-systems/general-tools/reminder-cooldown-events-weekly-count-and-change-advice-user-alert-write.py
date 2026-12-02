#!/usr/bin/env python3
"""Count each reminder's reminder-cooldown events of the 7 days that ended a day before this run, and write one
user-alert, which becomes an item of the user's approval-walk, only when the counts point to a change.

    python3 <this file>

The events are those
nn-systems/general-tools/reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py writes, read
from both machines' files in the log-store, REMINDER_COOLDOWN_EVENTS_FILES_IN_LOG_STORE there; a machine whose file
does not exist yet has no events. The week ends a day before the run because the Mac's file reaches the log-store
only when the transcript mirror next copies it, so an event of the week's last minutes may arrive after the run; it is
counted by the next run. For each reminder it counts the showings, the `knew` and `useless` replies, at most one reply
per agent-session key, and the triggers held back soon after a showing: held back by the reminder-cooldown with fewer
tokens used since the showing than half the reminder-cooldown the event names.

THE ADVICE. A count points to a change when it is at least MINIMUM_COUNT_FOR_ADVICE and at least half the reminder's
showings that week; a reminder with no showings that week needs only the minimum:
  - `knew` replies: a longer reminder-cooldown, as agents already knew what it said;
  - triggers held back soon after a showing: a shorter one, as agents soon triggered it again;
  - `useless` replies: rewording or removing the reminder.
One reminder can get several of these in one week, even a longer and a shorter reminder-cooldown at once; the user
weighs them. The user-alert holds every reminder with advice, its counts and the advice; no advice, no alert. The
counts are printed either way.

It runs once a week on ned-box, from the table nn-systems/general-tools/scheduled-jobs-on-each-machine.json,
which nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py installs as this cron line:
    0 6 * * 1 /usr/bin/python3 /home/nedlern/Projects/nedsnodes/nn-systems/general-tools/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py >> /home/nedlern/.claude/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.log 2>&1

Exit status: 0 when every events file was read and any alert due was written. 1 when an events file cannot be read,
writing a user-alert saying so and counting nothing; or when a user-alert cannot be written. A line that is not a JSON
object, or an event lacking a field the count reads, is skipped, and the count says how many were.
"""
import argparse
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
THIS_PROGRAM = "nn-systems/general-tools/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py"
MODULE = "nn-systems/general-tools/reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py"
DAYS_COUNTED = 7
DAYS_LEFT_FOR_THE_MIRROR = 1
MINIMUM_COUNT_FOR_ADVICE = 5


def _load(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


reminder_cooldown = _load("reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common",
                          HERE / "reminder_cooldown_show_or_hold_back_per_agent_session_and_events_log__common.py")
user_alerts = _load("user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common",
                    HERE / "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py")

ADVICE_TITLE = "The reminder-cooldown's weekly count points to a change in a reminder"
ADVICE_ACTION = (
    "Only the user can decide whether to change a reminder. Present each reminder below as an approval-walk item, "
    "with the counts and the advice as your recommendation. For an approved reminder-cooldown, an agent on ned-box "
    "changes that reminder's entry in REMINDER_COOLDOWN_TOKENS_BY_HOOK_RULE_ID in " + MODULE + " in a pull request; "
    "for an approved rewording or removal, it changes the program whose message opens with that reminder's "
    "`[rule <hook rule ID>]`.")
FAILED_TITLE = "The reminder-cooldown's weekly count could not be made"
FAILED_ACTION = (
    "The user has nothing to decide: this week's count is missing, and no reminder changes. An agent on ned-box can "
    f"run python3 {THIS_PROGRAM} by hand, read the error it prints, and fix its cause; the job runs again next week.")
ADVICE = (
    ("knew", "a longer reminder-cooldown: agents answered knew, so they already knew what it says"),
    ("held_back_soon", "a shorter reminder-cooldown: agents did again, soon after the reminder, what it reminds of"),
    ("useless", "rewording or removing the reminder: agents answered useless"),
)


def events_read(paths):
    """Return (events, lines skipped as not JSON objects); an events file that cannot be read raises OSError."""
    events, skipped = [], 0
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        for line in text.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                event = None
            if isinstance(event, dict):
                events.append(event)
            elif line.strip():
                skipped += 1
    return events, skipped


def counts_by_reminder(events, since, until):
    """Return (counts by hook rule ID, events skipped as lacking a field or holding one of the wrong type)."""
    counts, malformed, replied = {}, 0, set()
    for event in events:
        try:
            if not since <= datetime.fromisoformat(event["time"]) < until:
                continue
            count = counts.setdefault(event["rule_id"],
                                      {"shown": 0, "knew": 0, "useless": 0, "held_back_soon": 0})
            if event["event"] == "shown":
                count["shown"] += 1
            elif event["event"] == "reply" and event.get("answer") in ("knew", "useless"):
                if (event["rule_id"], event["agent_session_key"]) not in replied:
                    replied.add((event["rule_id"], event["agent_session_key"]))
                    count[event["answer"]] += 1
            elif (event["event"] == "held_back" and event.get("held_back_by") == "reminder_cooldown"
                  and event["tokens_since_shown"] < event["reminder_cooldown_tokens"] / 2):
                count["held_back_soon"] += 1
        except (KeyError, TypeError, ValueError):
            malformed += 1
    return counts, malformed


def advice_for(count):
    return [advice for kind, advice in ADVICE
            if count[kind] >= MINIMUM_COUNT_FOR_ADVICE and count[kind] >= count["shown"] / 2]


def counts_text(counts, skipped):
    lines = [f"Reminder-cooldown events of the {DAYS_COUNTED} days that ended {DAYS_LEFT_FOR_THE_MIRROR} day before "
             f"this run, by reminder: showings, knew, useless, triggers held back soon after a showing."]
    for rule_id in sorted(counts):
        count = counts[rule_id]
        lines.append(f"- {rule_id}: {count['shown']} shown, {count['knew']} knew, {count['useless']} useless, "
                     f"{count['held_back_soon']} held back soon after")
    if not counts:
        lines.append("- no events")
    if skipped:
        lines.append(f"{skipped} line(s) of the events files were skipped, as not JSON objects or as events "
                     f"lacking a field or holding one of the wrong type.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--events-file", type=Path, action="append", help=argparse.SUPPRESS)
    parser.add_argument("--now", type=datetime.fromisoformat, help=argparse.SUPPRESS)
    arguments = parser.parse_args(argv)
    now = arguments.now or datetime.now(timezone.utc)
    paths = arguments.events_file or list(reminder_cooldown.REMINDER_COOLDOWN_EVENTS_FILES_IN_LOG_STORE)
    try:
        events, skipped = events_read(paths)
    except OSError as error:
        text = (f"No reminder-cooldown events were counted: an events file could not be read: "
                f"{type(error).__name__}: {error}")
        print(text, file=sys.stderr)
        try:
            user_alerts.user_alert_write_to_pending(FAILED_TITLE, text, FAILED_ACTION)
        except OSError as alert_error:
            print(f"The user-alert saying so could not be written either, so no alert reached pending/: "
                  f"{type(alert_error).__name__}: {alert_error}", file=sys.stderr)
        return 1
    until = now - timedelta(days=DAYS_LEFT_FOR_THE_MIRROR)
    counts, malformed = counts_by_reminder(events, until - timedelta(days=DAYS_COUNTED), until)
    text = counts_text(counts, skipped + malformed)
    print(text)
    advised = {rule_id: advice_for(count) for rule_id, count in counts.items() if advice_for(count)}
    if not advised:
        print("No count points to a change, so no user-alert was written.")
        return 0
    alert_text = text + "\n\nThe counts point to these changes. Each comes from a count of knew replies, useless " \
        f"replies or triggers held back soon after a showing that is at least {MINIMUM_COUNT_FOR_ADVICE} and at least " \
        "half the reminder's showings:\n" + "\n".join(
            f"- {rule_id}: {'; '.join(advice)}" for rule_id, advice in sorted(advised.items()))
    try:
        alert_id = user_alerts.user_alert_write_to_pending(ADVICE_TITLE, alert_text, ADVICE_ACTION)
    except OSError as error:
        print(f"The advice's user-alert could not be written, so no alert reached pending/; the job runs again "
              f"next week: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"This program wrote user-alert {alert_id} into the user-alerts pending/ folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
