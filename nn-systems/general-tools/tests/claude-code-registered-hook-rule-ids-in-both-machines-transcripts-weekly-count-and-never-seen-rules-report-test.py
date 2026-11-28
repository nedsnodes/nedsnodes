#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py.

Each case builds a scratch git repository holding a registered hook, scratch transcripts and a
scratch report directory, so the real log-store and the real transcripts are never read or written.
NEDSNODES_MAINTENANCE_JOB_REPORTS_DIRECTORY is set to a scratch directory before the program is
loaded, so a run that loses its --report-directory still cannot write into the log-store.

Run: python3 nn-systems/general-tools/tests/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report-test.py
Prints one line per case and exits non-zero if any case fails.
"""
import contextlib
import datetime
import importlib.util
import io
import json
import re
import socket
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Kept in a variable so the directory is removed at exit even when a case raises.
_SCRATCH_REPORT_DIRECTORY_HOLDER = tempfile.TemporaryDirectory(prefix="hook-rule-ids-weekly-reports-")
SCRATCH_REPORT_DIRECTORY = Path(_SCRATCH_REPORT_DIRECTORY_HOLDER.name)
os.environ["NEDSNODES_MAINTENANCE_JOB_REPORTS_DIRECTORY"] = str(SCRATCH_REPORT_DIRECTORY)
PROGRAM = (Path(__file__).resolve().parents[1]
           / "claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py")
_specification = importlib.util.spec_from_file_location("hook_rule_ids_weekly_count", PROGRAM)
program = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(program)
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().parents[3] / "scripts" / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

FAILURES = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        print(f"      {detail!r}")
        FAILURES.append(name)


def git(repository, *arguments, author="seat-a", when="2026-11-01T00:00:00+00:00"):
    environment = dict(os.environ, GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=f"{author}@example.invalid",
                       GIT_COMMITTER_NAME=author, GIT_COMMITTER_EMAIL=f"{author}@example.invalid",
                       GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    return subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True,
                          text=True, env=environment).stdout


def merge_branch(repository, branch, number, author, when):
    git(repository, "checkout", "-q", "main", author=author, when=when)
    git(repository, "merge", "-q", "--no-ff", "-m", f"Merge pull request #{number} from org/{branch}", branch,
        author=author, when=when)


def commit_on_branch(repository, branch, hook_text, author, when):
    git(repository, "checkout", "-q", "-B", branch, author=author, when=when)
    (repository / "hooks" / "guard-hook.py").write_text(hook_text, encoding="utf-8")
    git(repository, "add", "-A", author=author, when=when)
    git(repository, "commit", "-q", "-m", f"change by {author}", author=author, when=when)


def fixture_repository(base):
    """A repository whose registered hook gained a rule in PR 5 by seat-a, and its ID in PR 6 by seat-b,
    with a second ID written outside any constant."""
    repository = base / "repository"
    (repository / ".claude").mkdir(parents=True)
    (repository / "hooks").mkdir()
    git(repository, "init", "-q", "-b", "main")
    (repository / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command",
                                       "command": 'python3 "$CLAUDE_PROJECT_DIR"/hooks/guard-hook.py'}]}]}}))
    (repository / "hooks" / "guard-hook.py").write_text("X = 1\n", encoding="utf-8")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "start")
    commit_on_branch(repository, "add-rule", 'DENY_MESSAGE = (\n    "Refused: no."\n)\n', "seat-a",
                     "2026-10-01T00:00:00+00:00")
    merge_branch(repository, "add-rule", 5, "merge-lane-2", "2026-10-01T01:00:00+00:00")
    commit_on_branch(repository, "add-ids",
                     'DENY_MESSAGE = (\n    "[rule fixture-deny] Refused: no."\n)\n\n\n'
                     'def note():\n    return "[rule fixture-inline-note] see"\n',
                     "seat-b", "2026-11-10T00:00:00+00:00")
    merge_branch(repository, "add-ids", 6, "merge-lane-2", "2026-11-10T01:00:00+00:00")
    return repository


def renamed_fixture_repository(base):
    """A repository whose hook gained rule fixture-first, written with its ID, in PR 5 by seat-a in
    hooks/old-hook.py under the constant FIRST; in PR 6 seat-b moved the file to hooks/new-hook.py and
    renamed the constant; in PR 7 seat-c added rule fixture-second, whose message opens with the same
    words as fixture-first's."""
    repository = base / "renamed-repository"
    (repository / ".claude").mkdir(parents=True)
    (repository / "hooks").mkdir()
    git(repository, "init", "-q", "-b", "main")
    (repository / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command",
                                       "command": 'python3 "$CLAUDE_PROJECT_DIR"/hooks/new-hook.py'}]}]}}))
    padding = "".join(f"PADDING_{number} = {number}\n" for number in range(30))
    first = '"[rule fixture-first] Refused: {name} is the first rule."\n'
    (repository / "hooks" / "old-hook.py").write_text(padding, encoding="utf-8")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "start")
    when = "2026-10-01T00:00:00+00:00"
    git(repository, "checkout", "-q", "-b", "add-first", author="seat-a", when=when)
    (repository / "hooks" / "old-hook.py").write_text(padding + "FIRST = " + first, encoding="utf-8")
    git(repository, "commit", "-q", "-am", "add the first rule", author="seat-a", when=when)
    merge_branch(repository, "add-first", 5, "merge-lane-2", "2026-10-01T01:00:00+00:00")
    when = "2026-10-10T00:00:00+00:00"
    git(repository, "checkout", "-q", "-b", "move", author="seat-b", when=when)
    git(repository, "mv", "hooks/old-hook.py", "hooks/new-hook.py", author="seat-b", when=when)
    git(repository, "commit", "-q", "-m", "move the hook", author="seat-b", when=when)
    (repository / "hooks" / "new-hook.py").write_text(padding + "FIRST_REFUSAL = " + first, encoding="utf-8")
    git(repository, "commit", "-q", "-am", "rename the constant", author="seat-b", when=when)
    merge_branch(repository, "move", 6, "merge-lane-2", "2026-10-10T01:00:00+00:00")
    when = "2026-11-10T00:00:00+00:00"
    git(repository, "checkout", "-q", "-b", "add-second", author="seat-c", when=when)
    (repository / "hooks" / "new-hook.py").write_text(
        padding + "FIRST_REFUSAL = " + first
        + 'SECOND_REFUSAL = "[rule fixture-second] Refused: {name} is the second rule."\n', encoding="utf-8")
    git(repository, "commit", "-q", "-am", "add the second rule", author="seat-c", when=when)
    merge_branch(repository, "add-second", 7, "merge-lane-2", "2026-11-10T01:00:00+00:00")
    return repository


def squash_and_direct_fixture_repository(base):
    """A repository whose hook gained rule fixture-squashed in a commit on main that GitHub squash-merged
    from PR 8, committed under the merging user's two-word name; then a direct commit by seat-d on main
    added rule fixture-direct; then PR 9 merged an unrelated change."""
    repository = base / "squash-repository"
    (repository / ".claude").mkdir(parents=True)
    (repository / "hooks").mkdir()
    git(repository, "init", "-q", "-b", "main")
    (repository / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command",
                                       "command": 'python3 "$CLAUDE_PROJECT_DIR"/hooks/guard-hook.py'}]}]}}))
    hook = repository / "hooks" / "guard-hook.py"
    hook.write_text("X = 1\n", encoding="utf-8")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "start")
    squashed = 'SQUASHED_REFUSAL = "[rule fixture-squashed] Refused: squashed."\n'
    hook.write_text("X = 1\n" + squashed, encoding="utf-8")
    git(repository, "commit", "-q", "-am", "Add the squashed rule (#8)", author="Merging User",
        when="2026-10-01T00:00:00+00:00")
    hook.write_text("X = 1\n" + squashed + 'DIRECT_NOTE = "[rule fixture-direct] see."\n', encoding="utf-8")
    git(repository, "commit", "-q", "-am", "Add the direct rule", author="seat-d", when="2026-10-02T00:00:00+00:00")
    git(repository, "checkout", "-q", "-b", "unrelated", author="seat-e", when="2026-10-03T00:00:00+00:00")
    (repository / "other.txt").write_text("other\n", encoding="utf-8")
    git(repository, "add", "-A", author="seat-e", when="2026-10-03T00:00:00+00:00")
    git(repository, "commit", "-q", "-m", "unrelated", author="seat-e", when="2026-10-03T00:00:00+00:00")
    merge_branch(repository, "unrelated", 9, "merge-lane-2", "2026-10-03T01:00:00+00:00")
    return repository


def merge_resolution_fixture_repository(base):
    """A repository where branch-side, by seat-f, and main both changed the hook's first line, and merge-lane-2's
    resolution of that conflict added rule fixture-merge-added, which no other commit adds."""
    repository = base / "merge-resolution-repository"
    (repository / ".claude").mkdir(parents=True)
    (repository / "hooks").mkdir()
    git(repository, "init", "-q", "-b", "main")
    (repository / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command",
                                       "command": 'python3 "$CLAUDE_PROJECT_DIR"/hooks/guard-hook.py'}]}]}}))
    hook = repository / "hooks" / "guard-hook.py"
    hook.write_text("X = 1\n", encoding="utf-8")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "start")
    commit_on_branch(repository, "branch-side", "X = 2\n", "seat-f", "2026-10-01T00:00:00+00:00")
    git(repository, "checkout", "-q", "main")
    hook.write_text("X = 3\n", encoding="utf-8")
    git(repository, "commit", "-q", "-am", "main side", author="seat-g", when="2026-10-02T00:00:00+00:00")
    subprocess.run(["git", "-C", str(repository), "merge", "-q", "--no-ff", "--no-commit", "branch-side"],
                   capture_output=True)
    hook.write_text('X = 4\nMERGED = "[rule fixture-merge-added] Refused: merged."\n', encoding="utf-8")
    git(repository, "add", "-A", author="merge-lane-2", when="2026-10-03T00:00:00+00:00")
    git(repository, "commit", "-q", "-m", "Merge pull request #11 from org/branch-side", author="merge-lane-2",
        when="2026-10-03T00:00:00+00:00")
    return repository


def run_program(arguments, now):
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = program.main(arguments, now=now)
    return status, output.getvalue(), errors.getvalue()


def record(kind, when, **fields):
    # Compact, as Claude Code writes a transcript record.
    return json.dumps({"type": kind, "timestamp": when, **fields}, separators=(",", ":"))


def write_transcript(path, records, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(records) + "\n", encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


AFTER = "2026-11-12T00:00:00Z"
BEFORE = "2026-11-05T00:00:00Z"


# Which records count: only the text a hook handed the agent.
check("hook_additional_context content counts",
      program.counted_texts(json.loads(record("attachment", AFTER, attachment={
          "type": "hook_additional_context", "content": ["[rule a-b] note", 7]}))) == ["[rule a-b] note"])
check("hook_blocking_error's blockingError counts",
      program.counted_texts(json.loads(record("attachment", AFTER, attachment={
          "type": "hook_blocking_error", "blockingError": {"blockingError": "[rule a-b] stop"}}))) == ["[rule a-b] stop"])
check("hook_success, which repeats hook_additional_context, does not count",
      program.counted_texts(json.loads(record("attachment", AFTER, attachment={
          "type": "hook_success", "stdout": "[rule a-b] note", "content": "[rule a-b] note"}))) == [])
check("a PreToolUse refusal's tool result counts, as a string or as text parts",
      program.counted_texts(json.loads(record("user", AFTER, message={"content": [
          {"type": "tool_result", "content": "PreToolUse:Bash hook error: [rule a-b] Refused"},
          {"type": "tool_result", "content": [{"type": "text", "text": "PreToolUse:Edit hook error: [command hook 3]: "
                                                                       "[rule c-d] Refused"}]}]})))
      == ["PreToolUse:Bash hook error: [rule a-b] Refused",
          "PreToolUse:Edit hook error: [command hook 3]: [rule c-d] Refused"])
check("a tool result showing a hook's source does not count",
      program.counted_texts(json.loads(record("user", AFTER, message={"content": [
          {"type": "tool_result", "content": '1\tDENY = "[rule a-b] Refused"'}]}))) == [])
check("the Stop hook feedback message, which repeats hook_blocking_error, does not count",
      program.counted_texts(json.loads(record("user", AFTER, message={
          "content": "Stop hook feedback:\n[rule a-b] stop"}))) == [])

# Which IDs in a hook's text are firings: only one opening the text or a line.
check("an ID opening the text, a line, or a refusal after its hook-error prefix is a firing",
      program.firing_rule_ids_in_hook_text("[rule a-b] note\n  [rule c-d] more") == ["a-b", "c-d"]
      and program.firing_rule_ids_in_hook_text("PreToolUse:Edit hook error: [command hook 3]: [rule e-f] Refused") == ["e-f"])
check("an ID further into a line, as in a quoted diff of a hook's source, is not a firing",
      program.firing_rule_ids_in_hook_text('[rule a-b] a changed hook:\n+    DENY = "[rule c-d] Refused"\nsee [rule e-f]')
      == ["a-b"])

# The recorded origins of the rules written before their IDs, checked against this checkout.
REAL_REPOSITORY = PROGRAM.parents[2]
recorded = program.hook_rule_id_to_origin_commit_pull_request_and_agent_seat_of_rules_whose_message_predates_its_id_json_load()
registered_ids = {rule["id"] for rule in program.registered_rules(REAL_REPOSITORY)}
check("every recorded rule's ID still opens a message of a registered hook",
      set(recorded) <= registered_ids, sorted(set(recorded) - registered_ids))
check("every recorded rule names its commit, its pull request or null, and its agent-seat",
      all(set(row) == {"commit", "pull_request", "agent_seat"} and row["agent_seat"]
          and (row["pull_request"] is None or row["pull_request"].isdigit()) for row in recorded.values()),
      recorded)
missing_commits = [rule_id for rule_id, row in recorded.items()
                   if subprocess.run(["git", "-C", str(REAL_REPOSITORY), "merge-base", "--is-ancestor", row["commit"], "HEAD"],
                                     capture_output=True).returncode != 0]
check("every recorded commit is in this checkout's history", missing_commits == [], missing_commits)
real_first_parent = subprocess.run(["git", "-C", str(REAL_REPOSITORY), "log", "--first-parent", "--format=%H %s", "HEAD"],
                                   capture_output=True, text=True, check=True).stdout
real_first_parent_subjects = dict(line.split(" ", 1) for line in real_first_parent.splitlines() if " " in line)
wrong_squash_rows = {}
for rule_id, row in recorded.items():
    if row["commit"] in real_first_parent_subjects:
        subject_number = re.search(r"\(#(\d+)\)\s*$", real_first_parent_subjects[row["commit"]])
        if row["pull_request"] != (subject_number.group(1) if subject_number else None):
            wrong_squash_rows[rule_id] = (row, real_first_parent_subjects[row["commit"]])
check("a recorded commit on main's first-parent history names the pull request its subject's (#<number>) "
      "names, or null when the subject names none", wrong_squash_rows == {}, wrong_squash_rows)
# docs/nedsnodes-wiki/nedsnodes-agent-seat-model.md: an agent-seat name is one word; a person's git name is not.
not_one_word_seats = {rule_id: row["agent_seat"] for rule_id, row in recorded.items() if not row["agent_seat"]
                      or any(character.isspace() for character in row["agent_seat"])}
check("every recorded agent-seat is one word, as an agent-seat name is", not_one_word_seats == {}, not_one_word_seats)
check("rules whose message words or constant changed since are recorded with the commit that wrote them",
      [(recorded[rule_id]["commit"][:9], recorded[rule_id]["agent_seat"], recorded[rule_id]["pull_request"])
       for rule_id in ("bash-guard-git-push-and-pr-merge-during-emergency-stop",
                       "checkout-freshness-changed-instructions-read-again",
                       "github-link-text-not-matching-item-title-warning",
                       "checkout-freshness-branch-behind-main-update")]
      == [("a2062a926", "prime-intellect", "3605"), ("f45aaaae2", "cold-read-research", "1327"),
          ("26486c5ad", "reboot-test", "1265"), ("b1ae51007", "new-vp", "87")], recorded)

SQUASH_NOTE = "squash-merged, so its agent-seat is in the pull request's description"
with tempfile.TemporaryDirectory() as scratch:
    squash_repository = squash_and_direct_fixture_repository(Path(scratch))
    squash_rules = program.registered_rules(squash_repository)
    squash_failures = program.rule_origins(squash_repository, squash_rules, {})
    squash_by_id = {rule["id"]: rule for rule in squash_rules}
    squashed, direct = squash_by_id.get("fixture-squashed", {}), squash_by_id.get("fixture-direct", {})
    check("a rule added by a squash merge on main is credited to the pull request its subject names, not to "
          "the next merge, and its agent-seat is not taken from the merging user's name",
          squash_failures == [] and (squashed.get("pull_request"), squashed.get("seat")) == ("8", None)
          and squashed.get("origin_note") == SQUASH_NOTE and "unknown: " + SQUASH_NOTE + " | PR 8"
          in program.report_text("2026-11-16", [squashed], {}, {}, [], 0, []), (squash_failures, squash_rules))
    check("a rule added by a commit straight to main has no pull request, and its author as agent-seat",
          (direct.get("pull_request"), direct.get("seat"), direct.get("origin_note"))
          == (None, "seat-d", "committed to main without a pull request"), squash_rules)

with tempfile.TemporaryDirectory() as scratch:
    base = Path(scratch)
    renamed = renamed_fixture_repository(base)
    renamed_rules = program.registered_rules(renamed)
    failures = program.rule_origins(renamed, renamed_rules, {})
    by_id = {rule["id"]: rule for rule in renamed_rules}
    first, second = by_id.get("fixture-first", {}), by_id.get("fixture-second", {})
    check("in a hook renamed in its history, a rule written with its ID is dated and credited by the commit "
          "that added the ID, though its constant was renamed since",
          failures == [] and first.get("added") == datetime.datetime(2026, 10, 1, tzinfo=datetime.timezone.utc)
          and (first.get("seat"), first.get("pull_request"), first.get("origin_note")) == ("seat-a", "5", ""),
          (failures, renamed_rules))
    check("a later rule whose message opens with an earlier rule's words is credited to its own commit",
          (second.get("seat"), second.get("pull_request")) == ("seat-c", "7"), renamed_rules)

with tempfile.TemporaryDirectory() as scratch:
    base = Path(scratch)
    repository = fixture_repository(base)
    rules = program.registered_rules(repository)
    check("the registered hook's two rule IDs are found",
          [rule["id"] for rule in rules] == ["fixture-deny", "fixture-inline-note"], rules)
    message_commit = git(repository, "log", "--format=%H", "--author=seat-a", "-1", "add-rule").strip()
    failures = program.rule_origins(repository, rules, {
        "fixture-deny": {"commit": message_commit, "pull_request": "5", "agent_seat": "seat-a"}})
    by_id = {rule["id"]: rule for rule in rules}
    deny = by_id["fixture-deny"]
    check("no git lookup fails on the fixture", failures == [], failures)
    check("a recorded rule's agent-seat and pull request come from its recorded origin, not its ID's commit",
          (deny["seat"], deny["pull_request"], deny["origin_note"]) == ("seat-a", "5", ""), deny)
    check("a rule's ID is dated by the commit that added the ID",
          deny["added"] == datetime.datetime(2026, 11, 10, tzinfo=datetime.timezone.utc), deny["added"])
    inline = by_id["fixture-inline-note"]
    check("a rule not recorded is credited to the commit that added its ID",
          (inline["seat"], inline["pull_request"], inline["origin_note"]) == ("seat-b", "6", ""), inline)
    no_pull_request_rules = program.registered_rules(repository)
    program.rule_origins(repository, no_pull_request_rules, {
        "fixture-deny": {"commit": message_commit, "pull_request": None, "agent_seat": "seat-a"}})
    check("a recorded rule committed to main without a pull request says so",
          no_pull_request_rules[0]["origin_note"] == "committed to main without a pull request"
          and "seat-a | committed to main without a pull request"
          in program.report_text("2026-11-16", no_pull_request_rules, {}, {}, [], 0, []), no_pull_request_rules)

    transcripts = base / "transcripts"
    write_transcript(transcripts / "-seat" / "one.jsonl", [
        record("attachment", AFTER, attachment={"type": "hook_blocking_error",
                                               "blockingError": {"blockingError": "[rule fixture-deny] Refused"}}),
        record("user", AFTER, message={"content": "Stop hook feedback:\n[rule fixture-deny] Refused"}),
        record("attachment", BEFORE, attachment={"type": "hook_additional_context",
                                                "content": ["[rule fixture-deny] before the ID was added"]}),
        record("attachment", AFTER, attachment={"type": "hook_additional_context",
                                               "content": ["[rule removed-rule] old"]}),
        record("attachment", AFTER, attachment={"type": "hook_additional_context", "content": [
            '[rule removed-rule] a changed hook:\n+    NOTE = "[rule fixture-inline-note] see"']}),
        "not json [rule fixture-deny]",
    ])
    write_transcript(transcripts / "-seat" / "sub" / "subagents" / "agent-x.jsonl", [
        record("user", AFTER, message={"content": [
            {"type": "tool_result", "content": "PreToolUse:Bash hook error: [rule fixture-deny] Refused"}]})])
    write_transcript(transcripts / "-seat" / "old.jsonl", [
        record("attachment", AFTER, attachment={"type": "hook_additional_context",
                                               "content": ["[rule fixture-inline-note] see"]})],
        mtime=datetime.datetime(2026, 11, 1).timestamp())
    write_transcript(transcripts / "-seat" / "empty.jsonl", [])
    (transcripts / "-seat" / "empty.jsonl").write_text("", encoding="utf-8")
    counts, unknown, _, read, problems = program.count_firings([transcripts], rules)
    check("firings count once each, in subagents' transcripts too, and not before the ID was added",
          counts == {"fixture-deny": 2}, counts)
    check("an ID no registered hook writes is counted apart, and an ID quoted in a hook's text is not counted",
          unknown == {"removed-rule": 2} and "fixture-inline-note" not in counts, (unknown, counts))
    check("a transcript last changed before the earliest ID was added is not read", read == 3, read)
    check("a clean scan reports no problem", problems == [], problems)

    missing = base / "no-such-directory"
    _, _, _, _, problems = program.count_firings([missing], rules)
    check("a missing transcript directory is reported, not taken as no firings",
          len(problems) == 1 and str(missing) in problems[0], problems)

    unreadable = transcripts / "-seat" / "unreadable.jsonl"
    write_transcript(unreadable, [record("attachment", AFTER, attachment={})])
    os.chmod(unreadable, 0)
    try:
        readable_anyway = os.access(unreadable, os.R_OK)
        _, _, _, _, problems = program.count_firings([transcripts], rules)
        check("a transcript that cannot be read is reported",
              readable_anyway or any(str(unreadable) in problem for problem in problems), problems)
    finally:
        os.chmod(unreadable, 0o644)
        unreadable.unlink()

    not_a_repository = base / "plain"
    not_a_repository.mkdir()
    plain_rules = [{"id": "x-y", "hook": "hooks/h.py", "line": 1}]
    failures = program.rule_origins(not_a_repository, plain_rules, {})
    check("a git lookup that fails is returned, and the rule's origin says it could not be read",
          failures and plain_rules[0]["origin_note"] == "its origin could not be read", (failures, plain_rules))
    check("a git lookup that fails quotes the whole git command, so it can be run again by hand",
          failures and failures[0].startswith(f"`git -C {not_a_repository} log --first-parent --merges --reverse "),
          failures)

    text = program.report_text("2026-11-16", rules, counts, unknown, [transcripts], read, [])
    unseen_section = text.split("## Each rule's count")[0]
    check("the report lists the rule never seen, with its agent-seat and pull request, and not the rule seen",
          "| `fixture-inline-note` | `hooks/guard-hook.py` | 2026-11-10 | seat-b | PR 6" in unseen_section
          and "`fixture-deny`" not in unseen_section, text)
    check("the report calls the rules not seen candidates, not verdicts",
          program.CANDIDATES_NOT_VERDICTS_LINE in text, text)
    check("the report lists the ID no registered hook writes", "| `removed-rule` | 2 |" in text, text)

    # The whole program, on the fixture repository.
    program.REPOSITORY = repository
    reports = base / "reports"
    now = datetime.datetime(2026, 11, 16, 5, 30, tzinfo=datetime.timezone.utc)
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = program.main(["--transcript-directory", str(transcripts), "--report-directory", str(reports)], now=now)
    report = reports / f"{program.JOB_NAME}-2026-11-16-report.md"
    check("a clean run exits 0, writes the dated report and prints its path",
          status == 0 and report.is_file() and output.getvalue().strip() == str(report), (status, errors.getvalue()))

    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = program.main(["--transcript-directory", str(transcripts), "--transcript-directory", str(missing),
                               "--report-directory", str(reports)], now=now)
    check("a run that cannot read a transcript directory still writes the report, says so in it, and exits 1",
          status == 1 and str(missing) in report.read_text(encoding="utf-8")
          and str(missing) in errors.getvalue(), (status, errors.getvalue()))
    rerun = (f"python3 {Path(program.__file__).resolve()} --transcript-directory {transcripts} "
             f"--transcript-directory {missing} --report-directory {reports}")
    check("a run that cannot read a transcript directory gives a next step for each kind of line and the exact "
          "command to run again",
          "For each `not read:` line above that names a transcript or a directory: run `ls -ld <that path>`" in errors.getvalue()
          and "For each `not read: git lookup:` line above: run the git command it quotes" in errors.getvalue()
          and f"Then run, on {socket.gethostname()}:\n    {rerun}" in errors.getvalue(), errors.getvalue())

    working_directory = os.getcwd()
    os.chdir(base)
    try:
        status, _, errors = run_program(["--transcript-directory", "transcripts", "--transcript-directory", missing.name,
                                         "--report-directory", "reports"], now)
    finally:
        os.chdir(working_directory)
    # The working directory is base with symbolic links resolved, as a test sandbox's temporary directory can be one.
    resolved = base.resolve()
    check("an invocation given relative paths prints a command to run again, and a path to check, that work from "
          "any directory",
          status == 1 and f"Then run, on {socket.gethostname()}:\n    {rerun.replace(str(base), str(resolved))}" in errors
          and f"not read: {resolved / missing.name}: not a directory" in errors, errors)

    hook_file = repository / "hooks" / "guard-hook.py"
    committed_hook = hook_file.read_text(encoding="utf-8")
    hook_file.write_text(committed_hook + 'LATER = "[rule fixture-uncommitted] later"\n', encoding="utf-8")
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = program.main(["--transcript-directory", str(transcripts), "--report-directory", str(reports)], now=now)
    hook_file.write_text(committed_hook, encoding="utf-8")
    check("a rule whose ID is in no commit and not recorded fails the run loudly, and the report says so",
          status == 1 and "FAILED: hooks/guard-hook.py writes `[rule fixture-uncommitted]`" in errors.getvalue()
          and program.REPORT_NOTE_AUTHOR_UNKNOWN_FOR_HOOK_RULE_WHOSE_ID_IS_IN_NO_GIT_COMMIT in report.read_text(encoding="utf-8"), (status, errors.getvalue()))
    rerun = f"python3 {Path(program.__file__).resolve()} --transcript-directory {transcripts} --report-directory {reports}"
    arguments = ["--transcript-directory", str(transcripts), "--report-directory", str(reports)]
    case_openings = {"merge": "HEAD's copy of hooks/guard-hook.py holds the ID",
                     "main": "which is on main.", "detached": "whose HEAD is detached",
                     "branch": "not committed on branch topic.", "pushed": "not by amending or rebasing"}

    def only_case(errors, *cases):
        return (all(case_openings[case] in errors for case in cases)
                and not any(opening in errors for case, opening in case_openings.items() if case not in cases)
                and "git rebase" not in errors and "rebase origin" not in errors)

    hook_file.write_text(committed_hook + 'LATER = "[rule fixture-uncommitted] later"\n', encoding="utf-8")
    status, _, errors = run_program(arguments, now)
    check("an uncommitted edit holding the ID, on main, gets only the main case: commit on a topic branch, "
          "or leave another's edit",
          status == 1 and only_case(errors, "main") and "scripts/agent-seat-worktree-create-with-owner-file.py <topic branch name>" in errors
          and f"git -C {repository} restore --staged --worktree --source=HEAD -- hooks/guard-hook.py" in errors
          and "leave it to whoever is making it" in errors, errors)
    worktree_command = re.search(r"`([^`]*agent-seat-worktree-create-with-owner-file\.py <topic branch name>)`", errors)
    fake_helper = repository / "scripts" / "agent-seat-worktree-create-with-owner-file.py"
    fake_helper.parent.mkdir()
    fake_helper.write_text("import subprocess\nsubprocess.run(['git', 'rev-parse', '--path-format=absolute', "
                           "'--git-common-dir'], check=True)\n", encoding="utf-8")
    elsewhere = base / "elsewhere"
    elsewhere.mkdir()
    helper_run = (subprocess.run(["bash", "-c", worktree_command.group(1).replace("<topic branch name>", "topic-x")],
                                 cwd=elsewhere, capture_output=True, text=True) if worktree_command else None)
    fake_helper.unlink()
    fake_helper.parent.rmdir()
    check("the printed worktree command, run from a directory outside the checkout, runs the helper in the checkout",
          helper_run is not None and helper_run.returncode == 0
          and helper_run.stdout.strip() == str((repository / ".git").resolve()),
          (worktree_command and worktree_command.group(1), helper_run))

    def step_of(errors, rule_id):
        return next((line for line in errors.splitlines() if line.startswith(f"- `[rule {rule_id}]`")), "")

    def printed_undo(errors):
        found = re.search(r"undo the edit here(?: with|: run) `([^`]*)`", errors)
        return found.group(1) if found else None

    def run_printed_undo(errors):
        undo = printed_undo(errors)
        return undo is not None and subprocess.run(["bash", "-c", undo], capture_output=True).returncode == 0

    git(repository, "add", "hooks/guard-hook.py")
    status, _, errors = run_program(arguments, now)
    undone = run_printed_undo(errors)
    check("an edit already staged on main gets an undo that, run as printed, puts the hook back as HEAD has it "
          "in both the index and the working tree",
          status == 1 and only_case(errors, "main") and undone
          and hook_file.read_text(encoding="utf-8") == committed_hook
          and git(repository, "status", "--porcelain").strip() == "", (errors, git(repository, "status", "--porcelain")))

    settings_file = repository / ".claude" / "settings.json"
    committed_settings = settings_file.read_text(encoding="utf-8")
    new_hook = repository / "hooks" / "new-hook.py"
    new_hook.write_text('NEW = "[rule fixture-new-hook] new"\n', encoding="utf-8")
    other_new_hook = repository / "hooks" / "other-new-hook.py"
    other_new_hook.write_text('OTHER = "[rule fixture-other-new-hook] other"\n', encoding="utf-8")
    registered = json.loads(committed_settings)
    for name in ("new-hook.py", "other-new-hook.py"):
        registered["hooks"]["PreToolUse"][0]["hooks"].append(
            {"type": "command", "command": f'python3 "$CLAUDE_PROJECT_DIR"/hooks/{name}'})
    settings_file.write_text(json.dumps(registered), encoding="utf-8")
    both_registered = settings_file.read_text(encoding="utf-8")
    status, _, errors = run_program(arguments, now)
    new_hook_step = step_of(errors, "fixture-new-hook")
    undone = run_printed_undo(new_hook_step)
    check("two new hooks registered by one uncommitted settings.json edit, on main: the step for one copies only "
          "its hook and its registration, and its undo, run as printed, deletes that hook and leaves settings.json, "
          "with the other hook's registration, to be edited by hand",
          status == 1 and only_case(errors, "main") and undone
          and f"copy {repository}/hooks/new-hook.py to the same path" in new_hook_step
          and "any changes that register hooks/new-hook.py" in new_hook_step
          and "other-new-hook.py" not in new_hook_step
          and not new_hook.exists() and other_new_hook.exists()
          and settings_file.read_text(encoding="utf-8") == both_registered, (errors, git(repository, "status", "--porcelain")))
    other_new_hook.unlink()
    settings_file.write_text(committed_settings, encoding="utf-8")
    check("the two-new-hooks case leaves the fixture clean", git(repository, "status", "--porcelain").strip() == "",
          git(repository, "status", "--porcelain"))

    git(repository, "mv", "hooks/guard-hook.py", "hooks/moved-hook.py")
    moved_hook = repository / "hooks" / "moved-hook.py"
    moved_hook.write_text(committed_hook + 'MOVED = "[rule fixture-renamed] moved"\n', encoding="utf-8")
    settings_file.write_text(committed_settings.replace("guard-hook.py", "moved-hook.py"), encoding="utf-8")
    git(repository, "add", "-A")
    status, _, errors = run_program(arguments, now)
    renamed_step = step_of(errors, "fixture-renamed")
    undone = run_printed_undo(renamed_step)
    check("a hook staged as a rename, on main, gets a step that deletes the rename's source in the topic "
          "worktree, and an undo that, run as printed, puts back the source and removes the renamed hook",
          status == 1 and only_case(errors, "main") and undone
          and "run `git -C <that worktree's path> rm -q -- hooks/guard-hook.py`" in renamed_step
          and "any changes that register hooks/moved-hook.py in place of hooks/guard-hook.py" in renamed_step
          and hook_file.read_text(encoding="utf-8") == committed_hook and not moved_hook.exists()
          and git(repository, "status", "--porcelain").strip() == "M  .claude/settings.json",
          (renamed_step, git(repository, "status", "--porcelain")))
    git(repository, "restore", "--staged", "--worktree", "--source=HEAD", "--", ".claude/settings.json")
    hook_file.write_text(committed_hook + 'LATER = "[rule fixture-uncommitted] later"\n', encoding="utf-8")

    git(repository, "checkout", "-q", "-b", "topic")
    status, _, errors = run_program(arguments, now)
    check("an uncommitted edit holding the ID, on a branch not pushed, gets only the commit-and-run-again step",
          status == 1 and only_case(errors, "branch")
          and f"commit it on topic, then run, on {socket.gethostname()}:\n    {rerun}" in errors, errors)

    git(repository, "update-ref", "refs/remotes/origin/topic/sub", "HEAD")
    status, _, errors = run_program(arguments, now)
    git(repository, "update-ref", "-d", "refs/remotes/origin/topic/sub")
    check("a branch not pushed, while origin has a branch named under it, such as topic/sub, is not read as pushed",
          status == 1 and only_case(errors, "branch"), errors)

    git(repository, "update-ref", "refs/remotes/origin/topic", "HEAD")
    status, _, errors = run_program(arguments, now)
    check("an uncommitted edit holding the ID, on a pushed pull-request branch, says to add a new commit and "
          "never to rebase or amend the frozen-head",
          status == 1 and only_case(errors, "branch", "pushed")
          and "pushed as origin/topic" in errors and "frozen-head" in errors, errors)

    git(repository, "checkout", "-q", "--detach")
    status, _, errors = run_program(arguments, now)
    check("an uncommitted edit holding the ID, on a detached HEAD, says to put the edit on a branch first",
          status == 1 and only_case(errors, "detached")
          and f"git -C {repository} switch -c <topic branch name>" in errors, errors)
    git(repository, "checkout", "-q", "main")

    real_git = program.git

    def git_failing_on_branch(repository_path, *git_arguments):
        if git_arguments[:1] == ("branch",):
            raise program.GitLookupFailed("`git branch --show-current` exited 128: injected")
        return real_git(repository_path, *git_arguments)

    program.git = git_failing_on_branch
    try:
        status, _, errors = run_program(arguments, now)
    finally:
        program.git = real_git
    hook_file.write_text(committed_hook, encoding="utf-8")
    check("a git failure while choosing the case is printed with its command and the rerun, and no case is guessed",
          status == 1 and "which case holds could not be read, because `git branch --show-current` exited 128" in errors
          and f"Then run, on {socket.gethostname()}:\n    {rerun}".lower() in errors.lower()
          and not any(opening in errors for opening in case_openings.values()), errors)

    merged = merge_resolution_fixture_repository(base)
    program.REPOSITORY = merged
    check("an ID that only a merge's conflict resolution added is found in no commit by the ID search",
          "fixture-merge-added" not in program.commits_adding_each_rule_id(merged))
    merged_hook = merged / "hooks" / "guard-hook.py"
    merged_hook.write_text(merged_hook.read_text(encoding="utf-8") + "# an unrelated edit\n", encoding="utf-8")
    status, _, errors = run_program(arguments, now)
    check("an ID added by a merge's own change, with an uncommitted edit to the hook that does not hold the ID, "
          "gets only the step to add the rule to the .json origin table",
          status == 1 and only_case(errors, "merge")
          and f"to nn-systems/general-tools/{program.RULES_WRITTEN_BEFORE_THEIR_IDS_PATH.name}, keyed "
              f"\"fixture-merge-added\"" in errors
          and "Ask the user which commit first wrote the rule's message" in errors, errors)
    merge_step = next((line for line in errors.splitlines() if line.startswith("- `[rule fixture-merge-added]`")), "")
    fixture_hashes = git(merged, "rev-list", "--all").split()
    named = ([sha[:7] for sha in fixture_hashes if sha[:7] in merge_step]
             + [name for name in ("seat-f", "merge-lane-2", "#11", "11") if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", merge_step)])
    check("the merge case names no commit, pull request or agent-seat as the rule's writer, and gives the agent "
          "no git command to run",
          merge_step and named == [] and "git " not in merge_step, (named, merge_step))
    origin_table = base / "origin-table.json"
    origin_table.write_text(json.dumps({"fixture-merge-added": {
        "commit": git(merged, "rev-parse", "HEAD").strip(), "pull_request": "11", "agent_seat": "seat-h"}}),
        encoding="utf-8")
    real_origin_table = program.RULES_WRITTEN_BEFORE_THEIR_IDS_PATH
    program.RULES_WRITTEN_BEFORE_THEIR_IDS_PATH = origin_table
    try:
        status, _, errors = run_program(arguments, now)
    finally:
        program.RULES_WRITTEN_BEFORE_THEIR_IDS_PATH = real_origin_table
    check("once the merge-added rule is in the .json origin table, the run exits 0 and the report names its "
          "agent-seat and pull request",
          status == 0 and "| `fixture-merge-added` | `hooks/guard-hook.py` | no commit adds it | seat-h | PR 11 |"
          in report.read_text(encoding="utf-8"), (status, errors))
    program.REPOSITORY = repository

    check("the default report directory is the one NEDSNODES_MAINTENANCE_JOB_REPORTS_DIRECTORY names",
          program.DEFAULT_REPORT_DIRECTORY == SCRATCH_REPORT_DIRECTORY, program.DEFAULT_REPORT_DIRECTORY)
    if program.DEFAULT_REPORT_DIRECTORY == SCRATCH_REPORT_DIRECTORY:
        status, output, _ = run_program(["--transcript-directory", str(transcripts)], now)
        check("a run without --report-directory writes into the directory the environment variable names",
              status == 0 and output.strip() == str(SCRATCH_REPORT_DIRECTORY / report.name), (status, output))

    blocked = base / "blocked"
    blocked.write_text("a file where the report directory should be", encoding="utf-8")
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = program.main(["--transcript-directory", str(transcripts), "--report-directory", str(blocked)],
                              now=now)
    check("a report that cannot be written is printed as FAILED and exits 1",
          status == 1 and "FAILED: the report could not be written" in errors.getvalue(), errors.getvalue())
    rerun = f"python3 {Path(program.__file__).resolve()} --transcript-directory {transcripts} --report-directory {blocked}"
    check("a report that cannot be written gives the next step and the exact command to run again",
          f"Make {blocked} a directory that user" in errors.getvalue()
          and "if a file that is not a directory is there, find out what wrote it" in errors.getvalue()
          and f"Then run, on {socket.gethostname()}:\n    {rerun}" in errors.getvalue(), errors.getvalue())


# The agents' ratings: only a tag line the agent wrote, one answer per transcript and rule.
def assistant(when, text, **fields):
    return record("assistant", when, sessionId="session-1", **fields, message={"content": [{"type": "text", "text": text}]})


def hook_note(when, text):
    return record("attachment", when, attachment={"type": "hook_additional_context", "content": [text]})


def question(rule_id):
    return program.HOOK_RULE_HINT_RATING_QUESTION_TO_AGENT_TEXT_TEMPLATE.format(rule_id=rule_id)


def answer(relevant, reason="", timestamp=AFTER):
    return {"relevant": relevant, "reason": reason, "transcript": "t", "timestamp": timestamp, "message": "[rule r] m",
            "text_before_message": "before", "text_with_rating": "with"}


def fake_claude(directory, name, body):
    """A stand-in for claude: a Python program that reads the prompt on stdin and then runs body."""
    path = Path(directory) / name
    path.write_text(f"#!{sys.executable}\nimport json, sys, time\nprompt = sys.stdin.read()\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def result_body(structured_output, **fields):
    event = {"type": "result", "subtype": "success", "is_error": False, "structured_output": structured_output, **fields}
    return f"print(json.dumps({{'type': 'system'}}))\nprint(json.dumps({event!r}))"


check("a tag line in the agent's text is a rating, with its reason, and a tag further into a line is not",
      program.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(json.loads(assistant(AFTER, "Done.\n#hint_not_relevant# a-b: already knew\n"
                                                             "  #hint_relevant# c-d: caught a stale branch\n"
                                                             "see #hint_relevant# e-f: quoted")))
      == [("a-b", False, "already knew"), ("c-d", True, "caught a stale branch")])
check("a tag with no reason is still a rating, with an empty reason",
      program.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(json.loads(assistant(AFTER, "#hint_relevant# a-b"))) == [("a-b", True, "")])
check("a tag in a hook's text, a tool's input, the agent's thinking or a user's message is not a rating",
      program.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(json.loads(hook_note(AFTER, "#hint_relevant# a-b: x"))) == []
      and program.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(json.loads(record("assistant", AFTER, message={"content": [
          {"type": "tool_use", "input": {"command": "echo '#hint_relevant# a-b: x'"}},
          {"type": "thinking", "thinking": "#hint_relevant# a-b: x"}]}))) == []
      and program.hook_rule_hint_ratings_parsed_from_agent_text_in_transcript_record(json.loads(record("user", AFTER, message={"content": "#hint_relevant# a-b: x"})))
      == [])

with tempfile.TemporaryDirectory() as directory:
    transcripts = Path(directory) / "transcripts"
    program.HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY = Path(directory) / "spot-check-working-directory"
    rated_rules = [{"id": rule_id, "hook": "hooks/a.py", "line": line, "added": None, "seat": None,
                    "pull_request": None, "origin_note": ""}
                   for line, rule_id in enumerate(("noisy-rule", "useful-rule", "quiet-rule",
                                                   program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID), start=1)]
    for number in range(20):
        when = f"2026-11-{12 + number % 10:02d}T{number:02d}:00:00Z"
        verdict = "hint_relevant" if number == 0 else "hint_not_relevant"
        write_transcript(transcripts / "-seat" / f"noisy-{number}.jsonl", [
            assistant(when, f"working on step {number}"),
            hook_note(when, f"[rule noisy-rule] message {number}\n"
                            f"[rule {program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID}] {question('noisy-rule')}. "
                            f"{question(program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID)}."),
            assistant(when, f"#{verdict}# noisy-rule: answer {number}\n"
                            f"#hint_not_relevant# {program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID}: asked again")])
    write_transcript(transcripts / "-seat" / "repeat.jsonl", [
        assistant(AFTER, "#hint_relevant# quiet-rule: rated before any question"),
        hook_note(AFTER, f"[rule useful-rule] note\n{question('useful-rule')}\n{question('gone-rule')}"),
        assistant(AFTER, "#hint_relevant# useful-rule: first"),
        assistant("2026-11-13T00:00:00Z", "#hint_not_relevant# useful-rule: second\n"
                                          "#hint_not_relevant# gone-rule: removed since\n"
                                          "#hint_relevant# quiet-rule: never asked")])
    # A subagent's transcript carries the sessionId of the agent-session that started it.
    write_transcript(transcripts / "-seat" / "repeat" / "subagents" / "agent-1.jsonl", [
        hook_note(AFTER, question("useful-rule")),
        assistant(AFTER, "#hint_not_relevant# useful-rule: the subagent's", agentId="1")])
    # A kept agent line that is not JSON gives no text before the message, and the rating still counts.
    write_transcript(transcripts / "-seat" / "broken.jsonl", [
        '{"type":"assistant","message":{"content":[{"type":"text","text":"cut off',
        hook_note(AFTER, f"[rule useful-rule] note\n{question('useful-rule')}"),
        assistant(AFTER, "#hint_relevant# useful-rule: after a broken line")])
    write_transcript(transcripts / "-seat" / "unrated.jsonl", [
        hook_note(AFTER, f"[rule useful-rule] note\n{question('useful-rule')}"), assistant(AFTER, "carried on")])
    _, _, ratings, read, problems = program.count_firings([transcripts], rated_rules)
    check("every transcript is read", read == 24 and problems == [], (read, problems))
    broken = ratings[(str(transcripts / "-seat" / "broken.jsonl"), "useful-rule")]
    check("an agent line kept before a message that is not JSON gives no text before the message",
          broken["text_before_message"] == "" and broken["message"].startswith("[rule useful-rule] note"), broken)
    check("only the first answer per transcript and rule counts, and a subagent's transcript answers apart",
          {Path(key[0]).name: value and value["reason"] for key, value in ratings.items() if key[1] == "useful-rule"}
          == {"repeat.jsonl": "first", "agent-1.jsonl": "the subagent's", "unrated.jsonl": None,
              "broken.jsonl": "after a broken line"}, ratings)
    check("a rating of a rule no hook asked about earlier in its transcript does not count",
          not any(key[1] == "quiet-rule" for key in ratings), ratings)
    noisy_five = ratings[(str(transcripts / "-seat" / "noisy-5.jsonl"), "noisy-rule")]
    check("an answer carries the rule's last message before it, the agent's text before that message, and its own text",
          noisy_five["message"].startswith("[rule noisy-rule] message 5\n")
          and noisy_five["text_before_message"] == "working on step 5"
          and noisy_five["text_with_rating"].startswith("#hint_not_relevant# noisy-rule: answer 5"), noisy_five)
    rates = program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(ratings)
    check("answers and questions about the rule that asks for the ratings are left out of the rates",
          program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID not in rates
          and any(key[1] == program.HOOK_RULE_FIRING_RELEVANCE_RATING_REQUEST_TO_AGENT_RULE_ID for key in ratings), sorted(rates))
    check("a question with no rating after it in its transcript counts as unrated",
          rates["useful-rule"]["unrated"] == 1 and rates["useful-rule"]["answers"] == 3, rates["useful-rule"])
    check("a rule with 19 of 20 answers not relevant, 95%, is flagged for review with ten samples spread over them",
          rates["noisy-rule"]["group"] == "review" and rates["noisy-rule"]["not_relevant"] == 19
          and len(rates["noisy-rule"]["samples"]) == program.SAMPLE_ANSWERS_PER_FLAGGED_RULE
          and len({sample["reason"] for sample in rates["noisy-rule"]["samples"]}) == 10, rates["noisy-rule"])
    check("a rule with fewer than 20 answers is not flagged, however many call it not relevant",
          rates["useful-rule"]["group"] is None and rates["useful-rule"]["samples"] == [], rates["useful-rule"])
    check("a rule with 17 of 20 answers not relevant, 85%, is flagged worth a look, with samples",
          program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(
              {(str(n), "r"): answer(n < 3) for n in range(20)})["r"]["group"] == "worth a look")
    check("a rule with exactly 80% of exactly 20 answers not relevant is flagged worth a look, and 75% is not",
          program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(
              {(str(n), "r"): answer(n < 4) for n in range(20)})["r"]["group"] == "worth a look"
          and program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(
              {(str(n), "r"): answer(n < 5) for n in range(20)})["r"]["group"] is None)
    looked = program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(
        {(str(n), "r"): answer(n < 3, f"reason {n}") for n in range(20)})
    program.HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH = str(Path(directory) / "no-such-claude")
    looked_text = "\n".join(program.hook_rule_hint_rating_report_section_markdown_lines([], looked))
    check("a rule flagged worth a look is listed with its samples and is not spot-checked",
          program.hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples(looked) == []
          and '## Rules flagged "worth a look" (1)' in looked_text and "Spot-check" not in looked_text
          and program.REPORT_NOTE_SAYING_REVIEW_FLAGGED_HOOK_RULES_HINT_RATING_SAMPLES_WERE_SPOT_CHECKED_BY_FRESH_HEADLESS_CLAUDE_SESSION not in looked_text
          and looked_text.count("\n- ") == 10, looked_text)
    check("a rule with exactly 90% of exactly 20 answers not relevant is flagged",
          program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples({(str(n), "r"): answer(n < 2) for n in range(20)})["r"]["group"] == "review")

    # The spot-check, each run against a stand-in for claude.
    def spot_checked(body):
        program.HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH = fake_claude(directory, "claude", body)
        checked = program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(ratings)
        return checked, program.hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples(checked)

    all_right = {"answers": [{"number": n, "state": "RATING_CORRECT", "why": f"fits {n}"} for n in range(1, 11)]}
    prompt_copy = Path(directory) / "prompt.txt"
    checked, failures = spot_checked(f"open({str(prompt_copy)!r}, 'w').write(prompt)\n"
                                     f"import os\nopen({str(Path(directory) / 'argv.txt')!r}, 'w').write("
                                     f"json.dumps([os.getcwd(), sys.argv]))\n" + result_body(all_right))
    check("a spot-check whose every answer has a listed state sets each sample's state and fails nothing",
          failures == [] and [sample["spot_check_state"] for sample in checked["noisy-rule"]["samples"]]
          == ["RATING_CORRECT"] * 10 and checked["noisy-rule"]["samples"][3]["spot_check_why"] == "fits 4"
          and "spot_check_state" not in str(checked["useful-rule"]), (failures, checked["noisy-rule"]))
    prompt = prompt_copy.read_text(encoding="utf-8")
    working_directory, argv = json.loads((Path(directory) / "argv.txt").read_text(encoding="utf-8"))
    check("the spot-check session is given each sample's message and the agent's texts, and no tools",
          "## Answer 10" in prompt and "[rule noisy-rule] message 0" in prompt and "working on step 0" in prompt
          and "#hint_relevant# noisy-rule: answer 0" in prompt and argv[argv.index("--tools") + 1] == ""
          and "--strict-mcp-config" in argv
          and Path(working_directory).resolve() == program.HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_EMPTY_WORKING_DIRECTORY.resolve(), (argv, prompt[:300]))
    text = program.report_text("2026-11-16", rated_rules, {}, {}, [transcripts], read, [], checked)
    check("the report gives each rated rule's rate and counts the rules with no answer",
          "| `noisy-rule` | 20 | 19 | 95% | 0 | review | `hooks/a.py` |" in text
          and "| `useful-rule` | 3 | 1 | 33% | 1 |  | `hooks/a.py` |" in text
          and "2 of 4 rules have no answer and no question." in text, text)
    flagged_section = text.split('## Rules flagged "review" (1)')[1] if '## Rules flagged "review" (1)' in text else ""
    check("the report lists the flagged rule with the spot-check's counts and each sample's state, for review only",
          program.REPORT_NOTE_FLAGGED_HOOK_RULES_ARE_FOR_REVIEW_NEVER_AUTOMATIC_REMOVAL in flagged_section
          and "### `noisy-rule`, 95% of 20 answers not relevant" in flagged_section
          and "Spot-check of the samples: RATING_CORRECT 10, RATING_INCORRECT 0, RATING_CANNOT_BE_JUDGED 0." in flagged_section
          and flagged_section.count("\n- ") == 10
          and f"- relevant: answer 0 ({transcripts / '-seat' / 'noisy-0.jsonl'}, " in flagged_section
          and ". RATING_CORRECT: fits 1" in flagged_section, text)
    check("the report lists a rated ID that no registered hook writes apart",
          "## Rated IDs that no registered hook writes" in text and "| `gone-rule` | 1 | 1 | 0 |" in text, text)
    check("the report's legend gives each group's range",
          '"review": at least 20 answers, 90% or more not relevant; "worth a look": at least 20 answers, 80% or '
          'more not relevant, under 90%.' in text, text)
    check("a report with no ratings says no rule is flagged",
          '## Rules flagged "review" (0)\n\nNone.' in program.report_text("2026-11-16", rated_rules, {}, {}, [], 0, []))

    unlisted = {"answers": [*all_right["answers"][:9], {"number": 10, "state": "MAYBE", "why": ""}]}
    duplicated = {"answers": [*all_right["answers"], all_right["answers"][0]]}
    out_of_range = {"answers": [*all_right["answers"], {"number": 11, "state": "RATING_CORRECT", "why": ""}]}
    failing_sessions = {
        "an unlisted state": (result_body(unlisted), "the state 'MAYBE', which is not listed"),
        "a missing answer": (result_body({"answers": all_right["answers"][:8]}), "gave no state for answer 9, 10"),
        "two states for one answer": (result_body(duplicated), "gave answer 1 more than one state"),
        "an answer for a sample that does not exist": (result_body(out_of_range), "other than answers 1 to 10"),
        "no list of answers": (result_body({"verdict": "fine"}), "holds no list of answers"),
        "no structured answer": (result_body(None), "gave no structured answer"),
        "an error result": (result_body(all_right, is_error=True), "claude reported an error"),
        "no result event": ("print('not json')", "claude gave no result event"),
        "a nonzero exit": ("print('Not logged in', file=sys.stderr)\nsys.exit(1)", "claude exited 1: Not logged in"),
    }
    for case, (body, expected) in failing_sessions.items():
        checked, failures = spot_checked(body)
        check(f"a spot-check session with {case} is a failure of that rule's spot-check",
              len(failures) == 1 and failures[0].startswith("noisy-rule: ") and expected in failures[0]
              and expected in checked["noisy-rule"]["spot_check_failure"]
              and "spot_check_state" not in str(checked["noisy-rule"]["samples"]), failures)
    timeout = program.HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS
    program.HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS = 1
    try:
        _, failures = spot_checked("time.sleep(30)")
    finally:
        program.HOOK_RULE_HINT_RATING_SPOT_CHECK_HEADLESS_SESSION_TIMEOUT_SECONDS = timeout
    check("a spot-check session that runs past its time limit is stopped and is a failure",
          len(failures) == 1 and "stopped after 1 seconds" in failures[0], failures)
    program.HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH = str(Path(directory) / "no-such-claude")
    failures = program.hook_rule_hint_rating_spot_check_of_each_flagged_rule_samples(program.hook_rule_hint_rating_tally_per_rule_with_not_relevant_share_review_flag_and_samples(ratings))
    check("a claude that cannot be started is a failure", len(failures) == 1 and "could not start" in failures[0],
          failures)
    checked, _ = spot_checked("sys.exit(1)")
    check("the report says beside the rule that its spot-check failed",
          "Spot-check FAILED: claude exited 1" in program.report_text("2026-11-16", rated_rules, {}, {}, [], 0, [],
                                                                       checked))

    # The whole program: a failed spot-check still writes the report, prints FAILED with a next step, and exits 1.
    program.HOOK_RULE_HINT_RATING_SPOT_CHECK_CLAUDE_EXECUTABLE_PATH = fake_claude(directory, "claude", "sys.exit(1)")
    program.REPOSITORY = fixture_repository(Path(directory))
    reports = Path(directory) / "reports"
    status, output, errors = run_program(["--transcript-directory", str(transcripts), "--report-directory",
                                          str(reports)], datetime.datetime(2026, 11, 16, tzinfo=datetime.timezone.utc))
    check("a run whose spot-check fails still writes the report, prints FAILED with a next step, and exits 1",
          status == 1 and Path(output.strip()).is_file()
          and "FAILED: the spot-check of the rule noisy-rule: claude exited 1" in errors
          and "For each spot-check FAILED line above" in errors and "Then run, on " in errors, (status, errors))

print()
if FAILURES:
    print(f"{len(FAILURES)} case(s) failed: {', '.join(FAILURES)}")
    sys.exit(1)
print("all cases passed")
