#!/usr/bin/env python3
"""Cases for the UserPromptSubmit hook that claims the user's pending alerts and adds them to his approval-walk.

Each case runs the hook as a subprocess, its real stdin-to-stdout path, with HOME pointed at a scratch directory
holding the alerts, in a scratch checkout. The hook claims alerts only on Linux, so each case sets the hook's
sys.platform, and the suite passes on the Mac too. Prints one line per case and exits non-zero if any case fails.
"""
import importlib.util
import json
import os
import shlex
import site
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().parents[4] / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()
_attendance_check_spec = importlib.util.spec_from_file_location(
    "agent_session_unattended_by_user_check__common",
    Path(__file__).resolve().parents[4] / "nn-systems" / "general-tools"
    / "agent_session_unattended_by_user_check__common.py")
attendance_check = importlib.util.module_from_spec(_attendance_check_spec)
_attendance_check_spec.loader.exec_module(attendance_check)

HERE = Path(__file__).resolve().parents[1]
HOOK = HERE / "walk-me-through-pending-user-alerts-claim-and-insert-as-approval-walk-items-user-prompt-submit-hook.py"
INSERT_PROGRAM = HERE / "walk-me-through-user-alert-insert-as-unnumbered-item-after-waiting-item-and-record-in-walk-minutes.py"
_alerts_spec = importlib.util.spec_from_file_location(
    "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common",
    HERE.parents[1] / "general-tools"
    / "user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py")
user_alerts = importlib.util.module_from_spec(_alerts_spec)
_alerts_spec.loader.exec_module(user_alerts)
WALK = "alerts-hook-test-walk-2026-10-27"
AGENT_SEAT_VARIABLE = "NEDSNODES_HANDOFF_SUPERVISOR_AGENT_NAME"
SESSION_ID_VARIABLE = "NEDSNODES_HANDOFF_SUPERVISOR_SESSION_ID"
# The Claude Code session id of the agent-session each case runs the hook in.
SESSION_ID = "session-under-test"
# The agent-seat whose agent-session claims an alert naming none.
DEFAULT_SEAT = user_alerts.USER_ALERT_AGENT_SEAT_WHEN_ALERT_NAMES_NONE
failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


class Case:
    def __init__(self, root, name, walk_open=False, waiting="item 1 of 2"):
        self.home = root / name / "home"
        self.alerts = self.home / ".local/state/nedsnodes/user-alerts"
        (self.alerts / "pending").mkdir(parents=True)
        self.checkout = root / name / "checkout"
        walk = self.checkout / "docs" / "walk"
        walk.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        (walk / f"{WALK}.md").write_text("# A walk\n\n## Item 1 of 2: one\n\n## Item 2 of 2: summary\n",
                                         encoding="utf-8")
        marker = waiting if walk_open else "none, closed"
        self.document = walk / f"{WALK}.md"
        self.minutes = walk / f"{WALK}-minutes.md"
        (walk / f"{WALK}-minutes.md").write_text(f"#next_to_present {marker}\n", encoding="utf-8")
        self.transcript = root / name / "transcript.jsonl"

    def alert(self, alert_id, title="merge-lane-2 is down", directory="pending", agent_seat=None):
        path = self.alerts / directory / f"{alert_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": alert_id, "written_at": "2026-10-27T12:00:00+00:00", "title": title,
                                    "alert_text": "text", "action": "act", "claiming_agent_seat_name": agent_seat}),
                        encoding="utf-8")
        return path

    def turn_record(self, origin, text):
        with self.transcript.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"type": "user", "turnOrigin": origin,
                                     "message": {"role": "user", "content": text}}) + "\n")

    def run(self, prompt, stdin=None, platform="linux", insert_run="", environment_extra=None, agent_seat=DEFAULT_SEAT,
            launched_session_id=SESSION_ID, hook=HOOK):
        """environment_extra is added to the hook's environment, which holds neither variable that marks an
        agent-session headless, so a case reads the same in a headless reviewer as in an attended agent-session.
        agent_seat is the agent-session's agent-seat, set whatever agent-seat runs the suite; None leaves it unset.
        launched_session_id is the session id the handoff-supervisor recorded for the agent-session it launched;
        the payload's is always SESSION_ID, so another value runs the hook in a child of that agent-session.
        insert_run, when given, is a Python expression of the arguments a and k that takes the place of the
        hook's subprocess.run of the insert program, so a case can make that program time out, fail to start or
        die by a signal, which a real run cannot be made to; every other subprocess.run, such as git's, runs."""
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(self.checkout),
                   "session_id": SESSION_ID, "transcript_path": str(self.transcript)}
        # Only the hook module's sys gets the case's platform: setting sys.platform itself would also reach the
        # interpreter, whose sysconfig names its data module after it.
        run_hook_as_platform = ("import importlib.util, subprocess, sys; "
                                + ("subprocess.run = (lambda real: lambda *a, **k: "
                                   f"({insert_run}) if 'user-alert-insert' in str(a[0]) else real(*a, **k))"
                                   "(subprocess.run); " if insert_run else "")
                                + "specification = importlib.util.spec_from_file_location('hook', sys.argv[2]); "
                                "hook = importlib.util.module_from_spec(specification); "
                                "specification.loader.exec_module(hook); "
                                "hook.sys = type('SysWithCasePlatform', (), {'platform': sys.argv[1], "
                                "'__getattr__': lambda self, name: getattr(sys, name)})(); "
                                "sys.exit(hook.main())")
        environment = attendance_check.environment_without_agent_session_attendance_variables(os.environ)
        environment.pop(AGENT_SEAT_VARIABLE, None)
        environment.pop(SESSION_ID_VARIABLE, None)
        if agent_seat is not None:
            environment[AGENT_SEAT_VARIABLE] = agent_seat
            environment[SESSION_ID_VARIABLE] = launched_session_id
        # Python finds the user's site-packages from HOME, and on the Mac markdown-it-py is installed there.
        environment.update({"HOME": str(self.home), "PYTHONUSERBASE": site.getuserbase()},
                           **(environment_extra or {}))
        result = subprocess.run([sys.executable, "-c", run_hook_as_platform, platform, str(hook)],
                                input=stdin or json.dumps(payload),
                                capture_output=True, text=True, env=environment, check=False)
        self.output = json.loads(result.stdout) if result.stdout else {}
        context = self.output["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
        return result, context

    def names(self, directory):
        return sorted(path.stem for path in (self.alerts / directory).glob("*.json"))


def run_timeout_case():
    settings = json.loads((HERE.parents[2] / ".claude" / "settings.json").read_text(encoding="utf-8"))
    timeouts = [hook.get("timeout") for entry in settings["hooks"]["UserPromptSubmit"] for hook in entry["hooks"]
                if HOOK.name in hook.get("command", "")]
    specification = importlib.util.spec_from_file_location("user_alerts_hook", HOOK)
    hook_module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(hook_module)
    check("the insert program's limit is at most half the hook's timeout in .claude/settings.json, so a stalled "
          "insert is reported before Claude Code kills the hook",
          len(timeouts) == 1 and isinstance(timeouts[0], (int, float))
          and hook_module.INSERT_TIMEOUT_SECONDS * 2 <= timeouts[0],
          f"settings timeouts {timeouts}, INSERT_TIMEOUT_SECONDS {hook_module.INSERT_TIMEOUT_SECONDS}")


def run_transcript_lookup_and_quoting_cases(root):
    specification = importlib.util.spec_from_file_location("user_alerts_hook_lookup", HOOK)
    hook_module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(hook_module)
    unreachable = root / "unreachable dir" / "transcript.jsonl"
    saved_stat = hook_module.os.stat

    def stat_raises(path, *arguments, **keywords):
        if Path(path) == unreachable:
            raise PermissionError(13, "Permission denied", str(path))
        return saved_stat(path, *arguments, **keywords)
    # Injected at os.stat, below Path.is_file(), which on Python 3.14 swallows this error and returns False.
    hook_module.os.stat = stat_raises
    try:
        typed, error = hook_module.prompt_typed_by_user_and_transcript_read_error(
            {"prompt": "hello", "transcript_path": str(unreachable)})
    finally:
        hook_module.os.stat = saved_stat
    check("a transcript whose lookup raises PermissionError, as os.stat does for a file in a directory the hook may "
          "not enter, is a failed read: the prompt is judged by its opening and the error is returned",
          typed is True and isinstance(error, PermissionError), repr((typed, error)))
    typed, error = hook_module.prompt_typed_by_user_and_transcript_read_error(
        {"prompt": "hello", "transcript_path": str(root / "absent" / "transcript.jsonl")})
    check("a transcript that is absent is no failed read", typed is True and error is None, repr((typed, error)))
    if os.geteuid() == 0:
        return  # root enters a directory whatever its mode, so the lookup failure cannot be caused here
    case = Case(root, "transcript-in-unsearchable-directory")
    directory = root / "transcript-in-unsearchable-directory" / "unsearchable dir"
    directory.mkdir()
    case.transcript = directory / "transcript.jsonl"
    case.turn_record("human", "hello")
    directory.chmod(0)
    try:
        result, context = case.run("hello")
    finally:
        directory.chmod(0o700)
    commands = {line.split()[0] + " " + line.split()[1]: shlex.split(line) for line in context.split("`")
                if line.startswith(("ls -ld ", "chmod "))}
    check("a transcript in a directory the hook may not enter is a failed lookup, reported with a remedy whose "
          "commands reach the directory and the file, each path shell-quoted as one word, and no other remedy",
          result.returncode == 0 and "PermissionError" in context
          and commands.get("ls -ld") == ["ls", "-ld", str(directory), str(case.transcript)]
          and commands.get("chmod u+x") == ["chmod", "u+x", str(directory)]
          and commands.get("chmod u+r") == ["chmod", "u+r", str(case.transcript)]
          and "UTF-8" not in context and "turnOrigin" not in context, result.stderr + context)


def run_typed_prompt_cases(root):
    case = Case(root, "nothing-pending")
    result, context = case.run("hello")
    check("with no alert pending, a typed prompt gets no output", result.returncode == 0 and result.stdout == "",
          result.stdout + result.stderr)

    case = Case(root, "no-walk")
    case.alert("alert-a")
    result, context = case.run("hello")
    check("a typed prompt with no approval-walk open claims the alert",
          case.names("claimed") == ["alert-a"] and case.names("pending") == [], repr(case.names("claimed")))
    check("with no approval-walk open, the agent is told to answer the prompt first, then open an approval-walk "
          "with the alerts alone, and is given each `#user_alert` line whole",
          result.returncode == 0 and "No approval-walk is open" in context
          and "First answer the user's prompt" in context and "\n  #user_alert alert-a" in context
          and "merge-lane-2 is down (alert alert-a" in context and str(INSERT_PROGRAM) not in context, context)

    case = Case(root, "walk-open", walk_open=True)
    case.alert("alert-a")
    case.alert("alert-b", title="the crash watcher failed")
    result, context = case.run("A")
    document = case.document.read_text(encoding="utf-8")
    minutes = case.minutes.read_text(encoding="utf-8")
    headings = ("## Item 1 of 2: one", "## merge-lane-2 is down", "## the crash watcher failed",
                "## Item 2 of 2: summary")
    check("with an approval-walk open, the hook runs the insert program itself: both alerts become items right "
          "after the waiting item, and the walk-minutes name both",
          all(heading in document for heading in headings)
          and [document.index(heading) for heading in headings]
          == sorted(document.index(heading) for heading in headings)
          and "#user_alert alert-a" in minutes and "#user_alert alert-b" in minutes, document + minutes)
    check("with an approval-walk open, the agent is told what the hook added, with the insert program's output, "
          "and is not told to run the program",
          result.returncode == 0 and f"approval-walk {WALK}" in context
          and "The hook added these alerts" in context
          and "Added the unnumbered item `## merge-lane-2 is down`" in context
          and "Before you act on the user's prompt, add the alerts" not in context
          and "No approval-walk is open" not in context, context)

    case = Case(root, "insert-fails", walk_open=True, waiting="item 5 of 9")
    case.alert("alert-a")
    before = case.document.read_text(encoding="utf-8")
    result, context = case.run("A")
    # "run: " anchors the command's start: with sys.executable, such as /usr/bin/python3, put after "python3",
    # the text "python3 <program>" would still appear inside the command.
    check("when the insert program fails, the agent gets its exit code, its message and the command to run "
          "again, python3 then the program, and no item is added",
          result.returncode == 0 and "failed, so no item was added. The program exited 1" in context
          and "waiting item cannot be found" in context
          and f"then run: python3 {INSERT_PROGRAM} --cwd {case.checkout} alert-a\n" in context
          and case.document.read_text(encoding="utf-8") == before, context)

    for name, insert_run, code in (
            ("killed by a signal", "subprocess.CompletedProcess(a[0], -9, '', '')", "exited -9"),
            ("timed out", "(_ for _ in ()).throw(subprocess.TimeoutExpired(a[0], 60))", "exited no code"),
            ("could not start", "(_ for _ in ()).throw(OSError('no python3'))", "exited no code")):
        case = Case(root, f"insert-{name.replace(' ', '-')}", walk_open=True)
        case.alert("alert-a")
        result, context = case.run("A", insert_run=insert_run)
        check(f"when the insert program {name}, the agent is told it failed, with the command to run again, "
              "python3 then the program",
              result.returncode == 0 and f"failed, so no item was added. The program {code}" in context
              and f"then run: python3 {INSERT_PROGRAM} --cwd {case.checkout} alert-a\n" in context
              and f"or of {DEFAULT_SEAT} when it names none." in context,
              context + result.stderr)

    case = Case(root, "recorded-typed")
    case.alert("alert-a")
    case.turn_record("human", "please go on")
    case.run("please go on")
    check("a prompt the transcript records as the user's claims", case.names("claimed") == ["alert-a"])

    case = Case(root, "previous-turn-not-typed")
    case.alert("alert-a")
    case.turn_record("task_notification", "<task-notification>done</task-notification>")
    case.run("hello")
    check("when the transcript's newest turn is a previous one, the prompt decides, and a typed one claims",
          case.names("claimed") == ["alert-a"])


def run_agent_seat_cases(root):
    case = Case(root, "for-seat-x")
    case.alert("alert-x", agent_seat="seat-x")
    case.alert("alert-none")
    result, context = case.run("hello", agent_seat="seat-y")
    check("a typed prompt in seat-y's agent-session claims neither an alert for seat-x nor one naming none",
          result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-none", "alert-x"],
          result.stdout + result.stderr)
    result, context = case.run("hello", agent_seat="seat-x")
    check("a typed prompt in seat-x's agent-session claims the alert for seat-x and not the one naming none",
          case.names("claimed") == ["alert-x"] and case.names("pending") == ["alert-none"]
          and "alert alert-x" in context and "alert-none" not in context, context + result.stderr)
    result, context = case.run("hello", agent_seat=DEFAULT_SEAT)
    check(f"a typed prompt in {DEFAULT_SEAT}'s agent-session claims the alert naming none",
          case.names("claimed") == ["alert-none", "alert-x"] and "alert alert-none" in context,
          context + result.stderr)
    check(f"with no approval-walk open, the agent is told an alert naming none is offered again in {DEFAULT_SEAT}'s "
          "agent-session", f"or of {DEFAULT_SEAT} when it names none:" in context, context)

    case = Case(root, "child-agent-session")
    case.alert("alert-none")
    result, context = case.run("hello", launched_session_id="parent-session")
    check(f"a typed prompt in a child of {DEFAULT_SEAT}'s agent-session, which inherits its agent-seat, claims nothing",
          result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-none"],
          result.stdout + result.stderr)

    case = Case(root, "no-agent-seat")
    case.alert("alert-none")
    result, context = case.run("hello", agent_seat=None)
    check("a typed prompt in an agent-session no handoff-supervisor named claims nothing",
          result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-none"],
          result.stdout + result.stderr)


def run_not_typed_cases(root):
    for name, prompt in (
            ("task-notice", "<task-notification>\n<status>completed</status>\n</task-notification>"),
            ("peer", "Another Claude session sent a message:\n<cross-session-message from-name=\"merge-lane-2\">"
                     "PR merged</cross-session-message>"),
            ("peer-bare", "<cross-session-message from-name=\"merge-lane-2\">hi</cross-session-message>"),
            ("hand-back", "<agent-message from=\"ac7f5\">\n[Subagent hand-back] done\n</agent-message>")):
        case = Case(root, name)
        case.alert("alert-a")
        result, context = case.run(prompt)
        check(f"a turn started by {name} claims nothing and prints nothing",
              result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-a"],
              result.stdout + repr(case.names("claimed")))

    case = Case(root, "recorded-peer")
    case.alert("alert-a")
    case.turn_record("peer", "please restart merge-lane-2")
    case.run("please restart merge-lane-2")
    check("a prompt the transcript records as another agent-seat's message claims nothing, whatever its text",
          case.names("pending") == ["alert-a"], repr(case.names("claimed")))

    case = Case(root, "handoff-first-prompt")
    case.alert("alert-a")
    first_prompt = ("Read /home/nedlern/.claude/handoffs/ned-box-helper-dialog-0058.md — the dialog from the session "
                    "you are continuing, written at 2026-11-25T20:32:08Z.")
    case.turn_record("human", first_prompt)
    case.run(first_prompt)
    check("the handoff-supervisor's first prompt, which the transcript records as human, claims nothing",
          case.names("pending") == ["alert-a"], repr(case.names("claimed")))

    case = Case(root, "stale-human-record")
    case.alert("alert-a")
    case.turn_record("human", "the user's previous prompt")
    case.run("<task-notification>done</task-notification>")
    check("a background-task notice claims nothing when the transcript's newest turn is the user's previous one",
          case.names("pending") == ["alert-a"], repr(case.names("claimed")))

    read_error_opening = "The user-alerts hook could not read this agent-session's transcript"
    for pending in (True, False):
        case = Case(root, f"string-message-record-{'alert' if pending else 'none'}-pending")
        if pending:
            case.alert("alert-a")
        with case.transcript.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"type": "user", "turnOrigin": "human", "message": "hello"}) + "\n")
        result, context = case.run("hello")
        check(f"a transcript record whose message is a string is a failed read, so a prompt that opens as no "
              f"program's message counts as typed, and with {'an alert' if pending else 'no alert'} pending and no "
              f"approval-walk open the hook exits 0, {'claims the alert' if pending else 'claims nothing'}, and "
              f"its first line tells the agent the read error, which no other hook reports then; with an alert "
              f"claimed that line is a one-line summary and the full message follows the claim's lines",
              result.returncode == 0 and case.names("claimed") == (["alert-a"] if pending else [])
              and read_error_opening in context and "not an object" in context.splitlines()[0]
              and context.startswith(read_error_opening)
              and context.startswith(f"{read_error_opening} {case.transcript}:") != pending
              and (not pending or context.index("#user_alert alert-a")
                   < context.index(f"{read_error_opening} {case.transcript}:"))
              and str(case.transcript) in context and "counted it as his" in context
              and ("claimed the alerts the lines above name" if pending
                   else "claimed no alert, since none was pending for this agent-seat") in context
              and "read the newest record in that transcript that carries `turnOrigin`" in context
              and "chmod" not in context and "UTF-8" not in context and "systemMessage" not in case.output
              and ("#user_alert alert-a" in context) == pending,
              result.stderr + result.stdout + repr(case.names("claimed")))

    case = Case(root, "string-message-record-not-typed")
    case.alert("alert-a")
    with case.transcript.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"type": "user", "turnOrigin": "task", "message": "x"}) + "\n")
    result, context = case.run("<task-notification>done</task-notification>")
    check("after a failed transcript read, a prompt that opens as a program's message claims nothing, and the hook "
          "still tells the agent the read error, saying it counted the prompt as not his",
          result.returncode == 0 and case.names("pending") == ["alert-a"]
          and context.startswith(read_error_opening) and "counted it as not his, and claimed no alert" in context,
          result.stderr + result.stdout)

    case = Case(root, "string-message-record-claim-fails")
    (case.alerts / "pending" / "alert-bad.json").write_text("[not an object]", encoding="utf-8")
    with case.transcript.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"type": "user", "turnOrigin": "human", "message": "hello"}) + "\n")
    result, context = case.run("hello")
    check("a failed transcript read and a failed claim on one prompt: a one-line summary of the read error comes "
          "first, then the claim failure, then the read error's full message, which points back to it, and the "
          "user's systemMessage is the claim failure's",
          result.returncode == 0 and context.startswith(read_error_opening)
          and context.index("failed while claiming alerts")
          < context.index(f"{read_error_opening} {case.transcript}:")
          and "failed while claiming alerts, as the lines above say" in context
          and "may be waiting unseen" in case.output.get("systemMessage", ""), result.stderr + result.stdout)

    case = Case(root, "string-message-record-many-alerts-pending")
    for number in range(70):
        case.alert(f"alert-{number:02d}")
    with case.transcript.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"type": "user", "turnOrigin": "human", "message": "hello"}) + "\n")
    result, context = case.run("hello")
    preview = context[:2000]  # Claude Code's preview of a hook's additionalContext
    check("with 70 alerts claimed, whose lines run far past Claude Code's 2,000-character preview, the preview "
          "still shows the read error and where its full message is",
          result.returncode == 0 and len(case.names("claimed")) == 70 and len(context) > 2000
          and read_error_opening in preview and "not an object" in preview
          and "follow the claim's lines below" in preview
          and f"{read_error_opening} {case.transcript}:" in context[2000:],
          result.stderr + result.stdout)

    case = Case(root, "transcript-not-utf-8")
    case.alert("alert-a")
    case.transcript.write_bytes(b"\xff\n{}\n")
    result, context = case.run("hello")
    check("a transcript line that is not UTF-8 is a failed read: the hook exits 0, claims the alert on a prompt "
          "that opens as no program's message, and tells the agent the UnicodeDecodeError",
          result.returncode == 0 and case.names("claimed") == ["alert-a"]
          and "UnicodeDecodeError" in context and "#user_alert alert-a" in context
          and "the transcript is damaged" in context and "chmod" not in context,
          result.stderr + result.stdout)

    if os.geteuid() != 0:
        case = Case(root, "transcript-unreadable")
        case.turn_record("human", "hello")
        case.transcript.chmod(0)
        result, context = case.run("hello")
        check("a transcript the hook may not open is a failed read: with no alert pending the hook exits 0 and "
              "tells the agent the PermissionError and the command that shows the file's permissions",
              result.returncode == 0 and "PermissionError" in context.splitlines()[0]
              and f"ls -ld {shlex.quote(str(case.transcript.parent))} {shlex.quote(str(case.transcript))}" in context,
              result.stderr + result.stdout)


def run_headless_cases(root):
    commission = "You are the independent reviewer for the nedschorus project. Review pull request 2891."
    for name, record_origin, environment_extra in (
            ("headless-first-prompt-no-record", None, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}),
            ("headless-first-prompt-sdk-record", "sdk", {"CLAUDE_CODE_SESSION_ATTENDED": "0"}),
            ("caller-owned-child", None, {"NEDSNODES_SESSION_REINCARNATION_OWNED_BY_CALLER": "1"})):
        case = Case(root, name)
        case.alert("alert-a")
        if record_origin:
            case.turn_record(record_origin, commission)
        result, context = case.run(commission, environment_extra=environment_extra)
        check(f"a headless agent-session's first prompt ({name}) claims nothing and prints nothing",
              result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-a"]
              and case.names("claimed") == [], result.stdout + result.stderr + repr(case.names("claimed")))

    case = Case(root, "headless-leaves-old-claim")
    path = case.alert("alert-old", directory="claimed")
    old = time.time() - 31 * 60
    os.utime(path, (old, old))
    case.run("hello", environment_extra={"CLAUDE_CODE_SESSION_ATTENDED": "0"})
    check("a headless agent-session's prompt neither releases nor claims again an alert claimed over 30 minutes ago",
          case.names("claimed") == ["alert-old"] and abs(path.stat().st_mtime - old) < 1, repr(case.names("claimed")))

    for name, attended in (("attended-first-prompt", "1"), ("attendance-unset-first-prompt", None)):
        case = Case(root, name)
        case.alert("alert-a")
        result, context = case.run("hello", environment_extra={} if attended is None
                                   else {"CLAUDE_CODE_SESSION_ATTENDED": attended})
        check(f"an attended agent-session's first typed prompt, with no record yet ({name}), claims the alert",
              case.names("claimed") == ["alert-a"] and "alert alert-a" in context, context + result.stderr)


def run_mac_cases(root):
    case = Case(root, "mac")
    case.alert("alert-a")
    result, context = case.run("hello", platform="darwin")
    check("on the Mac a typed prompt claims nothing and prints nothing",
          result.returncode == 0 and result.stdout == "" and case.names("pending") == ["alert-a"],
          result.stdout + result.stderr + repr(case.names("claimed")))


def run_case_platform_reaches_only_the_hook_case(root):
    other_platform = "linux" if sys.platform == "darwin" else "darwin"
    probe = root / "platform-probe-hook.py"
    probe.write_text(
        "import json, sys, sysconfig\n"
        "def main():\n"
        "    sysconfig._get_sysconfigdata()\n"
        "    print(json.dumps({'hookSpecificOutput': {'additionalContext': "
        "sys.platform + ' ' + sys.modules['sys'].platform}}))\n"
        "    return 0\n", encoding="utf-8")
    case = Case(root, "platform-probe")
    result, context = case.run("hello", platform=other_platform, hook=probe)
    check("the case's platform reaches only the hook module, so the interpreter's own sysconfig lookups still work",
          result.returncode == 0 and context == f"{other_platform} {sys.platform}", result.stdout + result.stderr)


def run_release_cases(root):
    case = Case(root, "returned")
    path = case.alert("alert-old", directory="claimed")
    old = time.time() - 31 * 60
    os.utime(path, (old, old))
    result, context = case.run("hello")
    check("a claimed alert no walk-minutes name, claimed over 30 minutes ago, is offered again on the next "
          "typed prompt and claimed afresh",
          "alert alert-old" in context and case.names("claimed") == ["alert-old"]
          and path.stat().st_mtime > old + 60, context)


def run_failure_cases(root):
    case = Case(root, "claim-fails")
    (case.alerts / "pending" / "alert-bad.json").write_text("[not an object]", encoding="utf-8")
    result, context = case.run("hello")
    system_message = case.output.get("systemMessage", "")
    check("a failure while claiming shows the user, as a systemMessage, that alerts may wait unseen",
          result.returncode == 0 and "may be waiting unseen" in system_message
          and str(case.alerts) in system_message, json.dumps(case.output) + result.stderr)
    check("a failure while claiming tells the agent what failed and that the user has been shown it",
          "failed while claiming alerts" in context and "has shown the user this sentence" in context
          and system_message in context, context)

    case = Case(root, "walk-unreadable")
    case.alert("alert-a")
    (case.checkout / "docs/walk" / f"{WALK}-minutes.md").write_bytes(b"#next_to_present item 1 of 2 \xff\n")
    result, context = case.run("hello")
    check("when the walk files cannot be read, the agent gets both instructions, each under its condition",
          "could not tell whether an approval-walk is open" in context and "If an approval-walk is open:" in context
          and "If no approval-walk is open:" in context and "#user_alert alert-a" in context, context)

    case = Case(root, "two-walks-unclosed", walk_open=True)
    case.alert("alert-a")
    second_minutes = case.checkout / "docs/walk" / "a-second-walk-minutes.md"
    second_minutes.write_text("#next_to_present item 4 of 9\n", encoding="utf-8")
    result, context = case.run("hello")
    check("with two approval-walks unclosed, the agent gets both instructions and the error naming each "
          "walk-minutes file",
          result.returncode == 0 and "MoreThanOneUnclosedApprovalWalk" in context
          and str(second_minutes.resolve()) in context and f"{WALK}-minutes.md" in context
          and "If an approval-walk is open:" in context and "If no approval-walk is open:" in context
          and "#user_alert alert-a" in context and case.names("claimed") == ["alert-a"], context + result.stderr)

    case = Case(root, "bad-payload")
    result, _ = case.run("", stdin="not json")
    check("a payload that is not JSON is reported on stderr with exit 1",
          result.returncode == 1 and "no alert was claimed" in result.stderr, result.stderr)


with tempfile.TemporaryDirectory() as temporary_directory:
    scratch = Path(temporary_directory)
    run_transcript_lookup_and_quoting_cases(scratch)
    run_typed_prompt_cases(scratch)
    run_agent_seat_cases(scratch)
    run_not_typed_cases(scratch)
    run_headless_cases(scratch)
    run_mac_cases(scratch)
    run_case_platform_reaches_only_the_hook_case(scratch)
    run_release_cases(scratch)
    run_failure_cases(scratch)
    run_timeout_case()

if failures:
    print(f"\n{len(failures)} case(s) failed")
    sys.exit(1)
print("\nall cases passed")
