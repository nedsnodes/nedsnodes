#!/usr/bin/env python3
"""Tests for .claude/guard-hooks/gh-api-graphql-paginate-without-endcursor-variable-refusal-hook.py.

Each case drives main() with the JSON payload the harness sends, and two cases
pipe a payload into the hook as a real process.

Run: python3 .claude/guard-hooks/gh-api-graphql-paginate-without-endcursor-variable-refusal-hook-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK_SCRIPT = Path(__file__).with_name("gh-api-graphql-paginate-without-endcursor-variable-refusal-hook.py")
_spec = importlib.util.spec_from_file_location("gh_api_graphql_paginate_refusal", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

# The user approved both messages word for word; each line break below is a <br> of the approved text.
APPROVED_REFUSAL = (
    "[rule bash-guard-gh-api-graphql-paginate-without-endcursor-variable] Refused: `gh api graphql "
    "--paginate` advances only a variable named `$endCursor`, and this query asks for `hasNextPage` but "
    "has no `$endCursor` variable, so whenever there is a second page gh would fetch the first page "
    "again and again.\n"
    "If you need only the first page, drop `--paginate`.\n"
    "Otherwise name the query's cursor variable `$endCursor`, adding one if the query has none, and "
    "pass it to the paged field as `after: $endCursor`.")
APPROVED_PARSER_UNAVAILABLE_NEXT_STEP_LINES = (
    "If this command ran `gh api graphql --paginate` with a query that asks for `hasNextPage` but has "
    "no `$endCursor` variable, gh may have fetched the first page again and again:\n"
    "If the command is still running in the background, stop it.\n"
    "Do not use its output, even if the command ended, such as when `| head -300` cut it short, "
    "because the output may be the first page repeated.\n"
    "Run it again without `--paginate` if you need only the first page, or else with the query's "
    "cursor variable named `$endCursor` and passed to the paged field as `after: $endCursor`.\n"
    "If the command ran anything else, use its output as it is.")

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def hook_output(payload_text):
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = hook.main(stdin=io.StringIO(payload_text))
    return code, stdout.getvalue().strip()


def refusal_reason(command, cwd, tool_name="Bash"):
    """Return the deny reason, None when the command is let through, or "<exit N>" on a nonzero exit."""
    code, text = hook_output(json.dumps({"tool_name": tool_name, "cwd": cwd, "tool_input": {"command": command}}))
    if code != 0:
        return f"<exit {code}>"
    if not text:
        return None
    output = json.loads(text)["hookSpecificOutput"]
    return output.get("permissionDecisionReason") if output.get("permissionDecision") == "deny" else None


def refused(command, cwd, tool_name="Bash"):
    reason = refusal_reason(command, cwd, tool_name)
    if reason is not None and reason.startswith("<exit"):
        return reason
    return reason == hook.GH_API_GRAPHQL_PAGINATE_WITHOUT_END_CURSOR_REFUSAL


QUERY_WITH_C = ("query($c:String){repository(owner:\"nedsnodes\",name:\"nedsnodes\"){pullRequests(states:OPEN,"
                "first:100,after:$c){pageInfo{hasNextPage endCursor} nodes{number}}}}")
QUERY_WITH_END_CURSOR = QUERY_WITH_C.replace("$c", "$endCursor")
QUERY_WITH_C_WITHOUT_HAS_NEXT_PAGE = QUERY_WITH_C.replace("pageInfo{hasNextPage endCursor} ", "")

with tempfile.TemporaryDirectory() as directory:
    Path(directory, "c.graphql").write_text(QUERY_WITH_C, encoding="utf-8")
    Path(directory, "end-cursor.graphql").write_text(QUERY_WITH_END_CURSOR, encoding="utf-8")
    Path(directory, "not-utf-8.graphql").write_bytes(b"\xff\xfe query")

    REFUSED = [
        ("a query whose cursor variable is $c, as -f query='...'", f"gh api graphql --paginate -f query='{QUERY_WITH_C}'"),
        ("--paginate after the query", f"gh api graphql -f query='{QUERY_WITH_C}' --paginate"),
        ("--raw-field query=...", f"gh api graphql --paginate --raw-field query='{QUERY_WITH_C}'"),
        ("--raw-field=query=...", f"gh api graphql --paginate --raw-field='query={QUERY_WITH_C}'"),
        ("-fquery=... attached", f"gh api graphql --paginate -fquery='{QUERY_WITH_C}'"),
        ("-F query=@file whose query has $c", "gh api graphql --paginate -F query=@c.graphql"),
        ("--field query=@file by absolute path", f"gh api graphql --paginate --field query=@{directory}/c.graphql"),
        ("piped into head", f"gh api graphql --paginate -f query='{QUERY_WITH_C}' | head -300"),
        ("behind timeout", f"timeout 60 gh api graphql --paginate -f query='{QUERY_WITH_C}'"),
        ("inside bash -c", f"bash -c \"gh api graphql --paginate -f query='{QUERY_WITH_C}'\""),
        ("inside an ssh remote command", f"ssh nedlern@ned-box \"gh api graphql --paginate -f query='{QUERY_WITH_C}'\""),
        ("a double-quoted query with no expansion",
         "gh api graphql --paginate -f query=\"query(\\$c:String){viewer{repositories(first:100,after:\\$c)"
         "{pageInfo{endCursor hasNextPage} nodes{name}}}}\""),
    ]
    for name, command in REFUSED:
        check(f"refused: {name}", refused(command, directory) is True, command)

    reason = refusal_reason(f"gh api graphql --paginate -f query='{QUERY_WITH_C}'", directory)
    check("a query that asks for hasNextPage without $endCursor is refused with the approved text",
          reason == APPROVED_REFUSAL, repr(reason))

    ALLOWED = [
        ("a query with $endCursor", f"gh api graphql --paginate -f query='{QUERY_WITH_END_CURSOR}'"),
        ("-F query=@file whose query has $endCursor", "gh api graphql --paginate -F query=@end-cursor.graphql"),
        ("a one-page query, {viewer{login}}", "gh api graphql --paginate -f query='{viewer{login}}'"),
        ("a $c query that does not ask for hasNextPage",
         f"gh api graphql --paginate -f query='{QUERY_WITH_C_WITHOUT_HAS_NEXT_PAGE}'"),
        ("no --paginate", f"gh api graphql -f query='{QUERY_WITH_C}'"),
        ("a REST endpoint with --paginate", "gh api repos/nedsnodes/nedsnodes/pulls --paginate -f state=open"),
        ("graphql only as a field value", f"gh api repos/x/y --paginate -f note=graphql -f query='{QUERY_WITH_C}'"),
        ("a query file that does not exist", "gh api graphql --paginate -F query=@missing.graphql"),
        ("a query file that is not UTF-8", "gh api graphql --paginate -F query=@not-utf-8.graphql"),
        ("a query on standard input", f"echo '{QUERY_WITH_C}' | gh api graphql --paginate -F query=@-"),
        ("a query file named in an ssh remote command", "ssh nedlern@ned-box 'gh api graphql --paginate -F query=@c.graphql'"),
        ("a query given only by --input", "gh api graphql --paginate --input body.json"),
        ("a query in a shell variable", "gh api graphql --paginate -f query=\"$QUERY\""),
        ("a query in an unquoted shell variable", "gh api graphql --paginate -f query=$QUERY"),
        ("a query from a command substitution", "gh api graphql --paginate -f query=\"$(cat c.graphql)\""),
        ("a query with a shell variable inside it",
         "gh api graphql --paginate -f query=\"query(\\$c:String){repository(owner:\\\"$OWNER\\\")"
         "{pullRequests(after:\\$c){pageInfo{hasNextPage} nodes{number}}}}\""),
        ("gh api graphql --paginate as text in a grep pattern", "grep -n 'gh api graphql --paginate -f query=x' notes.md"),
        ("an echo of the command", f"echo gh api graphql --paginate -f query='{QUERY_WITH_C}'"),
    ]
    for name, command in ALLOWED:
        check(f"allowed: {name}", refused(command, directory) is False, command)

    check("a tool other than Bash is ignored",
          refused(f"gh api graphql --paginate -f query='{QUERY_WITH_C}'", directory, tool_name="Read") is False)

    for name, payload_text in [("a payload that is a JSON list", "[]"),
                               ("a command that is not a string",
                                json.dumps({"tool_name": "Bash", "tool_input": {"command": ["gh", "api"]}})),
                               ("a payload with no tool_input", json.dumps({"tool_name": "Bash"}))]:
        code, text = hook_output(payload_text)
        check(f"{name} exits 0 and prints nothing", code == 0 and text == "", f"exit {code}, stdout {text!r}")

    saved_simple_commands = hook.shell_reader.simple_commands

    def parser_missing(*_arguments, **_keywords):
        raise hook.shell_reader.ShellParserUnavailable("pip: no network")

    hook.shell_reader.simple_commands = parser_missing
    try:
        code, text = hook_output(json.dumps({"tool_name": "Bash", "cwd": directory, "tool_input": {
            "command": f"gh api graphql --paginate -f query='{QUERY_WITH_C}'"}}))
    finally:
        hook.shell_reader.simple_commands = saved_simple_commands
    output = json.loads(text or "{}").get("hookSpecificOutput", {})
    check("without the shell parser the hook exits 0, lets the command through and says so",
          code == 0 and "permissionDecision" not in output
          and "gh api graphql --paginate guard" in output.get("additionalContext", "")
          and "pip: no network" in output.get("additionalContext", ""), repr(output))
    check("without the shell parser the hook gives the approved next steps",
          APPROVED_PARSER_UNAVAILABLE_NEXT_STEP_LINES in output.get("additionalContext", ""), repr(output))

    process = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=json.dumps({"tool_name": "Bash", "cwd": directory, "tool_input": {
            "command": f"gh api graphql --paginate -f query='{QUERY_WITH_C}'"}}),
        capture_output=True, text=True, check=False, timeout=60)
    decision = json.loads(process.stdout)["hookSpecificOutput"] if process.stdout.strip() else {}
    check("as a process, the hook denies the $c query and exits 0",
          process.returncode == 0 and decision.get("permissionDecision") == "deny",
          f"exit {process.returncode}, stdout {process.stdout!r}, stderr {process.stderr!r}")

    process = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=json.dumps({"tool_name": "Bash", "cwd": directory, "tool_input": {
            "command": f"gh api graphql --paginate -f query='{QUERY_WITH_END_CURSOR}'"}}),
        capture_output=True, text=True, check=False, timeout=60)
    check("as a process, the hook allows the $endCursor query silently",
          process.returncode == 0 and not process.stdout.strip(),
          f"exit {process.returncode}, stdout {process.stdout!r}, stderr {process.stderr!r}")

if failures:
    print(f"{len(failures)} case(s) failed: " + ", ".join(failures))
    sys.exit(1)
print("all cases passed")
